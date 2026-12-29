#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SYMULACJA v2 (Monte Carlo, rozproszona przez Ray / multiprocessing / serial)
Temat: deszcz granulek suchego lodu (CO2) zrzucanych na pozar lasu.
Pytania, na ktore odpowiada:
  * jaka czesc CO2 laduje PRZY ZIEMI, a jaka w KORONACH drzew?
  * czy przy "wielu tonach" gaz faktycznie dochodzi do koron (silny ogien)?
  * ile ton trzeba, zeby zdusic ogien przy ziemi i w koronach?

Backend: --backend ray | mp | serial   (ray wymaga zainstalowanego pakietu)
Model jest KONCEPCYJNY (rzad wielkosci), ale oparty na fizyce:
  - suchy lód: rho=1560 kg/m3, L_sub=571 kJ/kg, T_sub=-78.5 C
  - predkosc terminalowa kulki w powietrzu
  - sublimacja w locie (warstwa koronowa) vs na goracym gruncie
  - prad grawitacyjny gestej chmury przy ziemi (Huppert)
  - unoszenie (entrainment) czesci CO2 z ziemi w gore przez pioropusz
"""

import math, random, time, argparse

# ============= STALE =============
G = 9.81
P_ATM = 101325.0
R_CO2 = 188.9          # J/(kg K)
T_AMB = 298.15
RHO_AIR = P_ATM / (287.05 * T_AMB)      # ~1.184 kg/m3
RHO_ICE = 1560.0       # suchy lód (staly CO2)
L_SUB = 571000.0       # J/kg
T_SUB = 194.65         # -78.5 C (sublimacja)
H_MIX = 3.0            # wysokosc mieszania przy ziemi [m]
GPRIME_COLD = G * (2.30 - RHO_AIR) / RHO_AIR   # ~9.27 m/s2

def terminal_velocity(d):
    m = RHO_ICE * (math.pi/6) * d**3
    A = math.pi * d**2 / 4
    Cd = 0.5
    return math.sqrt(4 * G * m / (Cd * RHO_AIR * A))

def subl_rate(d, T_gas):
    A = math.pi * d**2 / 4
    h = 80.0                       # W/m2K (efektywne)
    return h * A * (T_gas - T_SUB) / L_SUB   # kg/s

def gas_vol(m_kg, T=T_AMB):
    return m_kg * R_CO2 * T / P_ATM

def o2_in_zone(m_kg, zone_vol):
    V = gas_vol(m_kg)
    phi = V / (V + zone_vol)       # frakcja CO2 po wymieszaniu
    return 0.209 * (1 - phi), phi

def simulate_task(M, R_fire, n, seed):
    """Jeden chunk Monte Carlo. Zwraca zagregowane sumy."""
    rng = random.Random(seed)
    s_fc = s_o2g = s_o2c = 0.0
    eg = ec = 0
    for _ in range(n):
        d = rng.uniform(0.005, 0.05)        # 0.5 - 5 cm
        H_drop = rng.uniform(40, 120)        # wys. zrzutu [m]
        Hc = rng.uniform(8, 20)              # wys. koron [m]
        T_crown = rng.uniform(700, 950) + 273.15
        T_ground = rng.uniform(300, 600) + 273.15
        u = rng.uniform(0, 8)               # wiatr [m/s]
        Q = rng.uniform(50, 500)            # moc pożaru [MW]
        v_t = terminal_velocity(d)
        m_p = RHO_ICE * (math.pi/6) * d**3
        # frakcja sublimujaca w locie w warstwie koronowej
        t_crown = Hc / v_t
        dm_crown = subl_rate(d, T_crown) * t_crown
        fc = min(1.0, dm_crown / m_p)       # CO2 w koronach (w locie)
        # unoszenie CO2 z ziemi w gore przez pioropusz
        eps = 0.35 * Q / (Q + 150.0) / (1 + u/4.0)
        eps = max(0.0, min(0.45, eps))
        crown_frac = fc + (1 - fc) * eps     # calk. frakcja idaca w korony
        m_crown = M * crown_frac
        m_ground = M * (1 - crown_frac)
        # PRZY ZIEMI: prad grawitacyjny (chmura zimna)
        V_cold = m_ground * R_CO2 * 233.0 / P_ATM
        Rg = 1.14 * (GPRIME_COLD * V_cold)**0.25 * 10.0**0.5   # t=10 s
        zone_g = math.pi * Rg**2 * H_MIX / (1 + u/2.0)         # rozmycie wiatrem
        o2g, _ = o2_in_zone(m_ground, zone_g)
        # W KORONACH: plyta nad powierzchnia ognia
        zone_c = math.pi * R_fire**2 * Hc / (1 + u/2.0)
        o2c, _ = o2_in_zone(m_crown, zone_c)
        s_fc += crown_frac
        s_o2g += o2g
        s_o2c += o2c
        if o2g < 0.15: eg += 1
        if o2c < 0.15: ec += 1
    return (n, s_fc, s_o2g, s_o2c, eg, ec)

def run_grid(grid, N, backend, chunks=24):
    tasks = []
    for (M, Rf) in grid:
        base = N // chunks
        rem = N % chunks
        for k in range(chunks):
            nn = base + (1 if k < rem else 0)
            tasks.append((M, Rf, nn, (hash((M, Rf, k)) % 1_000_000) + 1))
    if backend == 'ray':
        import ray
        if not ray.is_initialized():
            ray.init(ignore_reinit_error=True, logging_level='ERROR')
        @ray.remote
        def rt(M, Rf, nn, s):
            return simulate_task(M, Rf, nn, s)
        futs = [rt.remote(*t) for t in tasks]
        res = ray.get(futs)
    elif backend == 'mp':
        from multiprocessing import Pool
        with Pool() as p:
            res = p.starmap(simulate_task, tasks)
    else:
        res = [simulate_task(*t) for t in tasks]
    agg = {}
    for t, r in zip(tasks, res):
        M, Rf = t[0], t[1]
        a = agg.setdefault((M, Rf), [0, 0.0, 0.0, 0.0, 0, 0])
        a[0] += r[0]; a[1] += r[1]; a[2] += r[2]; a[3] += r[3]; a[4] += r[4]; a[5] += r[5]
    out = []
    for (M, Rf), a in agg.items():
        nt = a[0]
        out.append({
            'M_t': M/1000.0, 'R_fire': Rf,
            'mean_crown_frac': a[1]/nt,
            'o2_ground': a[2]/nt,
            'o2_crown': a[3]/nt,
            'P_ext_ground': a[4]/nt,
            'P_ext_crown': a[5]/nt,
        })
    out.sort(key=lambda x: (x['R_fire'], x['M_t']))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--backend', default='mp', choices=['ray', 'mp', 'serial'])
    ap.add_argument('--N', type=int, default=3000)
    args = ap.parse_args()

    masses = [154, 500, 1000, 2000, 5000, 10000, 20000]   # kg (154 = oryginalna beczka)
    radii = [10, 25, 50]                                   # m promien ogniska
    grid = [(M, R) for R in radii for M in masses]

    t0 = time.time()
    results = run_grid(grid, args.N, args.backend)
    dt = time.time() - t0

    print(f"Backend: {args.backend} | realizacji/kl: {args.N} | czas: {dt:.2f} s | rdzenie: {__import__('os').cpu_count()}")
    print("=" * 104)
    print(f"{'M[t]':>6} {'R[m]':>6} | {'CO2->korony':>11} | {'O2 ziemia':>9} {'P(gas)ziem':>9} | {'O2 korona':>9} {'P(gas)korona':>12}")
    print("-" * 104)
    for r in results:
        print(f"{r['M_t']:6.2f} {r['R_fire']:6d} | {r['mean_crown_frac']*100:10.1f}% | "
              f"{r['o2_ground']:9.3f} {r['P_ext_ground']*100:8.1f}% | "
              f"{r['o2_crown']:9.3f} {r['P_ext_crown']*100:11.1f}%")
    print("=" * 104)
    print("O2<0.15 => zdlawienie (gaszenie). Uwaga: model KONSERWATYWNY (CO2 miesza sie z")
    print("warstwa powietrza); w cienkiej, niemieszanej warstwie przy ziemi frakcja CO2 bylaby")
    print("wyzsza (blizej 50%), wiec realny efekt przy ziemi jest lepszy niz wskazuje O2 ziemia.")

    with open("wyniki_v2.txt", "w", encoding="utf-8") as f:
        f.write(f"backend={args.backend} N={args.N} time={dt:.2f}\n")
        for r in results:
            f.write(str(r) + "\n")

if __name__ == '__main__':
    main()
