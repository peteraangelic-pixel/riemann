#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Symulacja koncepcyjna (rząd wielkości) pomysłu: "beczka z ciekłym CO2
wybuchająca nad ogniem". Model odpowiada na pytanie: czy uwolniony CO2
poleci w górę (obawa autora), czy w dół/otoczy ogień?

Modely (uproszczone, ale oparte na fizyce):
  1) Termodynamika zrzutu: masa, objętość gazu, chłodzenie Joule-Thomsona,
     gęstość i pływalność (reduced gravity) chmury.
  2) Rozprzestrzenianie się gęstej chmury na ziemi jako prąd grawitacyjny
     (Huppert 1982): R(t) = 1.14 * (g' * V)^{1/4} * t^{1/2}.
  3) Scenariusz A: zamknięte pomieszczenie -> mieszanie, spadek O2.
  4) Scenariusz B: otwarty pożar lasu -> zasięg, czas trwania, wrażliwość
     na wiatr (persystencja).

Wszystko w czystym Pythonie stdlib -> generuje wykres.svg i wyniki.txt.
"""

import math

# ===================== STAŁE =====================
g = 9.81
P_atm = 101325.0          # Pa
R_co2 = 188.9             # J/(kg·K)  stała gazowa CO2
R_air = 287.05            # J/(kg·K)  powietrze
T_amb = 298.15            # K (25 °C)
rho_air = P_atm / (R_air * T_amb)   # kg/m^3  ~1.184

# ===================== 1. TERMODYNAMIKA ZRZUTU =====================
V_liq = 0.200             # m^3  == 200 L ciekłego CO2
rho_liq = 770.0           # kg/m^3  ciekły CO2 przy ~20°C / 57 bar
m = V_liq * rho_liq       # kg

# Objętość gazu po ogrzaniu do temperatury otoczenia (brak suchego lodu)
V_gas_amb = m * R_co2 * T_amb / P_atm

# Chłodzenie Joule-Thomsona: CO2 mi ~1.1 K/bar przy 300K/60bar
mu_jt = 1.1
P_store = 57.0            # bar
dT = mu_jt * (P_store - 1.0)
T_after_jt = 293.15 - dT  # K (tylko estymacja JT, realnie tworzy się suchy lód)

# Reprezentatywna temperatura zimnej chmury CO2 po zrzucie (suchy lód + gaz)
T_cold = 233.0            # K  (-40 °C)
v_cold = R_co2 * T_cold / P_atm          # m^3/kg
rho_cold = 1.0 / v_cold                  # gęstość zimnego gazu CO2

# Ułamek masy przekształcający się w śnieg z suchego lodu (literatura: kilkadziesiąt %)
dry_ice_frac = 0.35
m_gas = m * (1 - dry_ice_frac)
V_cloud = m_gas * v_cold   # objętość zimnej chmury gazowej (podstawa prądu graw.)

# Pływalność (zredukowane g') -- ujemna => chmura TONIE (nie unosi się!)
gprime_cold = g * (rho_cold - rho_air) / rho_air
rho_co2_amb = P_atm / (R_co2 * T_amb)
gprime_warm = g * (rho_co2_amb - rho_air) / rho_air   # nawet ciepły CO2 też cięższy

# Prędkość opadania (estymacja z równowagi siły wyporu i oporu ~ kuleczka)
def settling_velocity(rho_p, rho_f, d=0.05, Cd=0.5):
    # d = średnica kdropki/grudki, uproszczenie
    return math.sqrt(4 * g * (rho_p - rho_f) * d / (3 * Cd * rho_f))

v_settle = settling_velocity(rho_cold, rho_air)

# ===================== 2. PRĄD GRAWITACYJNY (otwarty ogień) =====================
def r_front(t, gprime, V):
    """Front promieniowy gęstego prądu grawitacyjnego (Huppert, oś symetrii)."""
    return 1.14 * (gprime * V) ** 0.25 * t ** 0.5

def layer_thickness(t, gprime, V):
    R = r_front(t, gprime, V)
    return V / (math.pi * R * R)

times = [1, 2, 3, 5, 10, 20, 30, 60]
rows = []
for t in times:
    R = r_front(t, gprime_cold, V_cloud)
    h = layer_thickness(t, gprime_cold, V_cloud)
    rows.append((t, R, h))

# Wrażliwość na wiatr: czas "wymycia" warstwy ~ R / u_wiatru
def persistence(R, u_wind):
    return R / u_wind

# ===================== 3. SCENARIUSZ A: ZAMKNIĘTE POMIESZCZENIE =====================
def room_mix(V_room):
    V_co2 = V_gas_amb
    total = V_room + V_co2
    co2_frac = V_co2 / total
    o2 = 0.209 * (V_room / total)   # O2 zredukowane przez wyparcie
    return co2_frac, o2

room_volumes = [25, 50, 100, 165, 250, 340, 500, 1000]
room_rows = []
for Vr in room_volumes:
    cf, o2 = room_mix(Vr)
    room_rows.append((Vr, cf, o2))

# Granice według NFPA: powierzchniowy ~34% CO2 (otwarty płomień gaśnie przy ~20%),
# głęboki ~75% CO2.
def room_extinguish(Vr, need_co2):
    cf, _ = room_mix(Vr)
    return cf >= need_co2

V_surface = next((Vr for Vr in sorted(room_volumes, reverse=True)
                 if room_extinguish(Vr, 0.34)), None)
V_openflame = next((Vr for Vr in sorted(room_volumes, reverse=True)
                    if room_extinguish(Vr, 0.20)), None)
V_deep = next((Vr for Vr in sorted(room_volumes, reverse=True)
               if room_extinguish(Vr, 0.75)), None)

# ===================== WYPIS WYNIKÓW =====================
out = []
out.append("=" * 70)
out.append("SYMULACJA: 'BECZKA Z CIECZYM CO2 NAD OGNIEM'  (model rzędu wielkości)")
out.append("=" * 70)
out.append("")
out.append("1) TERMODYNAMIKA ZRZUTU (200 L ciekłego CO2)")
out.append(f"   masa CO2                : {m:6.1f} kg")
out.append(f"   objętość gazu @25°C     : {V_gas_amb:6.1f} m^3  (~{V_gas_amb*1000:,.0f} L)")
out.append(f"   --> UWAGA: to ~{V_gas_amb/0.2:,.0f} x więcej niż 200 L; nie 'kilkaset litrów'")
out.append(f"   est. spadek T (Joule-Th): {dT:5.1f} K  ->  {T_after_jt-273.15:6.1f} °C (przed suchym lodem)")
out.append(f"   realnie: suchy lód @ -78.5 °C + gaz ok. -40 °C")
out.append(f"   gestosc zimnej chmury   : {rho_cold:5.2f} kg/m^3  (powietrze {rho_air:.2f})")
out.append("")
out.append("2) CZY POLECI W GÓRĘ, CZY W DÓŁ? (pływalność)")
out.append(f"   g' zimnej chmury  : {gprime_cold:+.2f} m/s^2  (DODATNIA=gestsza => TONIE / OTACZA)")
out.append(f"   g' ciepłego CO2   : {gprime_warm:+.2f} m/s^2  (też dodatnia => nadal tonie)")
out.append(f"   predk. opadania   : {v_settle:.2f} m/s (grudka ~5 cm)")
out.append("   WNIOSEK: CO2 z ciekłego zrzutu NIE unosi się w górę - jest")
out.append("            zimny i cięższy od powietrza, więc opada i tworzy")
out.append("            dywan przy ziemi (dokładnie to, co dusi ogień).")
out.append("            W górę niesie go TYLKO silny pióropusz konwekcyjny")
out.append("            ognia (entrainment) - ta część jest 'tracona'.")
out.append("")
out.append("3) OTWARTY POŻAR LASU - prąd grawitacyjny gęstej chmury")
out.append(f"   V chmury (zimna)  : {V_cloud:.1f} m^3   g' = {gprime_cold:.2f}")
out.append(f"   {'t[s]':>6} {'R[m]':>8} {'h[cm]':>8}")
for t, R, h in rows:
    out.append(f"   {t:6d} {R:8.1f} {h*100:8.1f}")
out.append("")
out.append("   Porównanie z wiatrem (czas 'wymycia' warstwy = R / u):")
for u in [1.0, 2.0, 5.0]:
    R30 = r_front(30, gprime_cold, V_cloud)
    out.append(f"   u={u:1.0f} m/s -> warstwa przetrwa ok. {persistence(R30,u):5.1f} s (do R@30s)")
out.append("")
out.append("4) ZAMKNIĘTE POMIESZCZENIE - mieszanie, spadek O2")
out.append(f"   {'V[m^3]':>8} {'CO2[%]':>8} {'O2[%]':>8}")
for Vr, cf, o2 in room_rows:
    out.append(f"   {Vr:8d} {cf*100:8.1f} {o2*100:8.1f}")
out.append("")
out.append(f"   Granica 34% CO2 (pow.ognisko) : pomieszczenie <= ~{V_surface} m^3")
out.append(f"   Granica 20% CO2 (otw.płomień) : pomieszczenie <= ~{V_openflame} m^3")
out.append(f"   Granica 75% CO2 (głębokie)     : pomieszczenie <= ~{V_deep} m^3")
out.append("")
out.append("PODSUMOWANIE:")
out.append("  * Budynek/mała zamknięta przestrzeń: 200 L CO2 działa świetnie")
out.append("    (dusi O2, brak pozostałości) - to znane systemy 'total flooding'.")
out.append("  * Otwarty las: 80-170 m^3 gazu to KROPLA wobec pióropusza;")
out.append("    chmura opada i dusi LOKALNIE przez kilka-kilkanaście sekund,")
out.append("    po czym wiatr/entrainment ją rozmywa -> ryzyko RE-IGNITION.")
out.append("    To główny 'ślepy punkt' pomysłu (skala + brak ochrony rezydualnej).")

text = "\n".join(out)
print(text)
with open("wyniki.txt", "w", encoding="utf-8") as f:
    f.write(text)

# ===================== WYKRES SVG (dwa panele) =====================
def svg_line_chart(data, xmax, ymax, w, h, title, xlabel, ylabel,
                   color, yfmt=lambda v: f"{v:.0f}"):
    """Prosty wykres liniowy w SVG (osie + linia + punkty)."""
    pad_l, pad_b, pad_t, pad_r = 55, 40, 30, 20
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    def X(v): return pad_l + (v / xmax) * plot_w
    def Y(v): return pad_t + plot_h - (v / ymax) * plot_h
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">']
    s.append(f'<rect width="{w}" height="{h}" fill="white"/>')
    s.append(f'<text x="{w/2}" y="18" text-anchor="middle" font-size="13" font-family="sans-serif" font-weight="bold">{title}</text>')
    # osie
    s.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h}" stroke="black"/>')
    s.append(f'<line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="black"/>')
    # siatka + etykiety
    for i in range(6):
        gy = pad_t + plot_h - (i/5)*plot_h
        gx = pad_l + (i/5)*plot_w
        s.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l+plot_w}" y2="{gy:.1f}" stroke="#eee"/>')
        s.append(f'<line x1="{gx:.1f}" y1="{pad_t}" x2="{gx:.1f}" y2="{pad_t+plot_h}" stroke="#eee"/>')
        s.append(f'<text x="5" y="{gy+4:.1f}" font-size="10" font-family="sans-serif">{yfmt((i/5)*ymax)}</text>')
        s.append(f'<text x="{gx:.1f}" y="{pad_t+plot_h+15:.1f}" font-size="10" font-family="sans-serif" text-anchor="middle">{int((i/5)*xmax)}</text>')
    s.append(f'<text x="{pad_l+plot_w/2:.1f}" y="{h-5}" text-anchor="middle" font-size="11" font-family="sans-serif">{xlabel}</text>')
    s.append(f'<text x="14" y="{pad_t+plot_h/2:.1f}" text-anchor="middle" font-size="11" font-family="sans-serif" transform="rotate(-90 14 {pad_t+plot_h/2:.1f})">{ylabel}</text>')
    # linia
    pts = " ".join(f'{X(x):.1f},{Y(y):.1f}' for x, y in data)
    s.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.5"/>')
    for x, y in data:
        s.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="3" fill="{color}"/>')
    s.append('</svg>')
    return "\n".join(s)

# Panel górny: R(t)
data_r = [(t, r_front(t, gprime_cold, V_cloud)) for t in times]
svg_top = svg_line_chart(data_r, 60, 50, 460, 230,
                         "Otwarty ogień: zasięg dywanu CO2 R(t)",
                         "czas [s]", "promień R [m]", "#c0392b")

# Panel dolny: O2 vs V pomieszczenia
data_o2 = [(Vr, o2*100) for Vr, _, o2 in room_rows]
svg_bot = svg_line_chart(data_o2, 1000, 21, 460, 230,
                         "Budynek: O2 po wymieszaniu 200 L CO2",
                         "objętość pomieszczenia [m^3]", "O2 [%]", "#2980b9")

combo = (f'<svg xmlns="http://www.w3.org/2000/svg" width="460" height="490">'
         f'<g transform="translate(0,0)">{svg_top}</g>'
         f'<g transform="translate(0,250)">{svg_bot}</g>'
         f'</svg>')
with open("wykres.svg", "w", encoding="utf-8") as f:
    f.write(combo)

print("\n[OK] zapisano: fire_research/wyniki.txt i fire_research/wykres.svg")
