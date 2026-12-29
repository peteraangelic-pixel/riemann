#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SCENARIUSZ: beczka(i) CO2 wybucha na wysokosci H nad lasem/laka.
Model KONCEPCYJNY (rzad wielkosci), stdlib only.

Fizyka:
  * Masa CO2 M [kg] -> objetosc gazu V_g [m3] w 25 C (V_g = M*R*T/P).
  * Wybuch rozprasza chmure do promienia R0 [m] (energia eksplozji).
  * Zimna chmura opada: g' = G*C*(rho_cold - rho_air)/rho_air, C = udzial CO2.
  * Mieszanie (entrainment): dR/dt = alpha * v, v = predkosc opadania.
  * Stezenie C = V_g / V_chmury, V_chmury = 4/3 pi R^3 (objetosc zachowana).
  * Wiatr u [m/s] znosi chmure: zasieg dryfu = u * t_opadania.
Wyniki: stezenie CO2 przy ziemi po opadnieciu, dryf, oraz czy >= progi
(20% gasi plomien otwarty, 34% powierzchniowy ogien, 75% glebokie tlenie).
"""

import math

G = 9.81
R_CO2 = 188.9
P_ATM = 101325.0
T_GAS = 298.15
RHO_AIR = 1.18
RHO_COLD = 2.30  # zimna chmura CO2 (~ -40 C)
ALPHA = 0.15     # wspolczynnik mieszania (entrainment)
DT = 0.005       # krok czasowy [s]


def gas_volume(mass_kg):
    return mass_kg * R_CO2 * T_GAS / P_ATM


def drop_one(mass_kg, H, R0, wind=0.0):
    """Symulacja opadania jednej chmury. Zwraca (C_ziemia, t_opadania, dryf_m)."""
    Vg = gas_volume(mass_kg)
    z = H
    R = R0
    t = 0.0
    # gwarancja konca: max 60 s
    while z > 0.0 and t < 60.0:
        V = 4.0 / 3.0 * math.pi * R ** 3
        C = min(1.0, Vg / V)
        gprime = G * C * (RHO_COLD - RHO_AIR) / RHO_AIR
        v = 0.6 * math.sqrt(max(gprime, 1e-6) * R)   # predkosc opadania
        z -= v * DT
        R += ALPHA * v * DT
        t += DT
    V = 4.0 / 3.0 * math.pi * R ** 3
    C_ground = min(1.0, Vg / V)
    return C_ground, t, wind * t


def main():
    masses = [154, 1000, 5000]    # 1 beczka 200 L, 1 t, 5 t
    heights = [5, 10, 20, 40]     # wysokosc wybuchu [m]
    radii = [4.0, 8.0]            # promien rozprasznia (slaby / mocny wybuch) [m]
    wind = 3.0                    # m/s (umiarkowany wiatr)

    print("SCENARIUSZ: wybuch CO2 na wysokosci H, opad na las / laka")
    print(f"wiatr {wind} m/s | alpha={ALPHA} | gaz: 154 kg -> {gas_volume(154):.0f} m3")
    print("=" * 96)
    print(f"{'M[kg]':>6} {'H[m]':>5} {'R0[m]':>6} | {'C przy ziemi':>12} {'t opad[s]':>9} {'dryf[m]':>8} | "
          f"{'>=20%':>5} {'>=34%':>5} {'>=75%':>5}")
    print("-" * 96)
    rows = []
    for M in masses:
        for R0 in radii:
            for H in heights:
                C, t, dr = drop_one(M, H, R0, wind)
                ok20 = "tak" if C >= 0.20 else "nie"
                ok34 = "tak" if C >= 0.34 else "nie"
                ok75 = "tak" if C >= 0.75 else "nie"
                print(f"{M:6d} {H:5d} {R0:6.1f} | {C*100:11.1f}% {t:9.2f} {dr:8.1f} | "
                      f"{ok20:>5} {ok34:>5} {ok75:>5}")
                rows.append((M, H, R0, C, t, dr))
    print("=" * 96)
    print("Interpretacja: C = udzial CO2 w warstwie przy ziemi PO wymieszaniu z powietrzem.")
    print("Model NIE uwzglednia sublimacji suchego lodu w locie ani temperatury eksplozji.")

    with open("wyniki_wybuch.txt", "w", encoding="utf-8") as f:
        f.write("M_kg,H_m,R0_m,C_ground,t_fall_s,drift_m\n")
        for r in rows:
            f.write(",".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in r) + "\n")


if __name__ == "__main__":
    main()
