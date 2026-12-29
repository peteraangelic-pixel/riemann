//! fire_mc: Monte Carlo deszczu granulek suchego lodu (CO2) nad pozarem.
//!
//! Port `simulate_task` z symulacja_v2.py. Rownolegla petla po zadaniach
//! (komorka siatki x chunk) idzie przez rayon. Eksport C ABI do ctypes.
//!
//! Model jest koncepcyjny (rzad wielkosci). RNG to splitmix64 (bez crate'ow),
//! wiec strumien losowy NIE jest bit-w-bit taki jak w Pythonie.

use rayon::prelude::*;
use std::f64::consts::PI;

const G: f64 = 9.81;
const P_ATM: f64 = 101_325.0;
const R_CO2: f64 = 188.9;
const T_AMB: f64 = 298.15;
const RHO_AIR: f64 = P_ATM / (287.05 * T_AMB);
const RHO_ICE: f64 = 1560.0;
const L_SUB: f64 = 571_000.0;
const T_SUB: f64 = 194.65;
const H_MIX: f64 = 3.0;
const GPRIME_COLD: f64 = G * (2.30 - RHO_AIR) / RHO_AIR;
const T_COLD_GROUND: f64 = 233.0;
const H_CONV: f64 = 80.0;
const CD: f64 = 0.5;

/// splitmix64 - maly, szybki, deterministyczny generator bez zaleznosci.
struct Rng(u64);

impl Rng {
    fn new(seed: u64) -> Self {
        Rng(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0xD1B5_4A32_D192_ED03)
    }

    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// Liczba z [a, b).
    fn uniform(&mut self, a: f64, b: f64) -> f64 {
        let u = (self.next_u64() >> 11) as f64 / (1u64 << 53) as f64;
        a + (b - a) * u
    }
}

fn terminal_velocity(d: f64) -> f64 {
    let m = RHO_ICE * PI / 6.0 * d.powi(3);
    let area = PI * d * d / 4.0;
    (4.0 * G * m / (CD * RHO_AIR * area)).sqrt()
}

/// Strumien sublimacji [kg/s] kulki o srednicy d w gazie o temp. t_gas [K].
fn sublimation_rate(d: f64, t_gas: f64) -> f64 {
    let area = PI * d * d / 4.0;
    H_CONV * area * (t_gas - T_SUB) / L_SUB
}

/// Stezenie O2 [ulamek] po wymieszaniu masy CO2 m [kg] z objetoscia strefy zone [m3].
fn o2_in_zone(m: f64, zone: f64) -> f64 {
    let v_gas = m * R_CO2 * T_AMB / P_ATM;
    let phi = v_gas / (v_gas + zone);
    0.209 * (1.0 - phi)
}

#[derive(Default, Clone, Copy)]
struct Acc {
    n: f64,
    s_fc: f64,
    s_o2g: f64,
    s_o2c: f64,
    eg: f64,
    ec: f64,
}

impl Acc {
    fn add(&mut self, o: &Acc) {
        self.n += o.n;
        self.s_fc += o.s_fc;
        self.s_o2g += o.s_o2g;
        self.s_o2c += o.s_o2c;
        self.eg += o.eg;
        self.ec += o.ec;
    }
}

/// Jeden chunk Monte Carlo dla masy m_total [kg] i promienia ogniska r_fire [m].
fn sim_chunk(m_total: f64, r_fire: f64, n: u64, seed: u64) -> Acc {
    let mut rng = Rng::new(seed);
    let mut acc = Acc::default();

    for _ in 0..n {
        let d = rng.uniform(0.005, 0.05); // srednica granulki [m]
        let hc = rng.uniform(8.0, 20.0); // wysokosc koron [m]
        let t_crown = rng.uniform(700.0, 950.0) + 273.15;
        let u = rng.uniform(0.0, 8.0); // wiatr [m/s]
        let q = rng.uniform(50.0, 500.0); // moc pozaru [MW]

        // Frakcja sublimujaca w locie w warstwie koronowej.
        let v_t = terminal_velocity(d);
        let m_p = RHO_ICE * PI / 6.0 * d.powi(3);
        let dm_crown = sublimation_rate(d, t_crown) * (hc / v_t);
        let fc = (dm_crown / m_p).min(1.0);

        // Unoszenie (entrainment) CO2 z ziemi przez pioropusz.
        let eps = (0.35 * q / (q + 150.0) / (1.0 + u / 4.0)).clamp(0.0, 0.45);
        let crown_frac = fc + (1.0 - fc) * eps;
        let m_crown = m_total * crown_frac;
        let m_ground = m_total * (1.0 - crown_frac);

        // Przy ziemi: prad grawitacyjny Hupperta po 10 s.
        let v_cold = m_ground * R_CO2 * T_COLD_GROUND / P_ATM;
        let rg = 1.14 * (GPRIME_COLD * v_cold).powf(0.25) * 10f64.sqrt();
        let zone_g = PI * rg * rg * H_MIX / (1.0 + u / 2.0);
        let o2g = o2_in_zone(m_ground, zone_g);

        // W koronach: plyta nad ogniskiem.
        let zone_c = PI * r_fire * r_fire * hc / (1.0 + u / 2.0);
        let o2c = o2_in_zone(m_crown, zone_c);

        acc.n += 1.0;
        acc.s_fc += crown_frac;
        acc.s_o2g += o2g;
        acc.s_o2c += o2c;
        if o2g < 0.15 {
            acc.eg += 1.0;
        }
        if o2c < 0.15 {
            acc.ec += 1.0;
        }
    }
    acc
}

/// Liczy siatke (masy x promienie) rownolegle przez rayon.
///
/// Uklad wyjscia `out` (dlugosc nr*nm*5), indeks komorki c = i*nm + j:
///   out[c*5+0] = srednia frakcja CO2 idaca do koron
///   out[c*5+1] = srednie O2 przy ziemi
///   out[c*5+2] = srednie O2 w koronach
///   out[c*5+3] = P(zdlawienie przy ziemi)
///   out[c*5+4] = P(zdlawienie w koronach)
///
/// Zwraca 0 gdy OK, -1 przy bledzie argumentow.
///
/// # Safety
/// Wskazniki musza byc niepuste i wskazywac na bufory o odpowiednich dlugosciach.
#[no_mangle]
pub unsafe extern "C" fn fire_grid(
    masses: *const f64,
    nm: usize,
    radii: *const f64,
    nr: usize,
    n_per_chunk: u64,
    chunks: u64,
    out: *mut f64,
) -> i32 {
    if masses.is_null() || radii.is_null() || out.is_null() || nm == 0 || nr == 0 || chunks == 0 {
        return -1;
    }
    let ms = std::slice::from_raw_parts(masses, nm);
    let rs = std::slice::from_raw_parts(radii, nr);
    let out = std::slice::from_raw_parts_mut(out, nr * nm * 5);

    let tasks: Vec<(usize, usize, u64)> = (0..nr)
        .flat_map(|i| (0..nm).flat_map(move |j| (0..chunks).map(move |k| (i, j, k))))
        .collect();

    let results: Vec<(usize, Acc)> = tasks
        .par_iter()
        .map(|&(i, j, k)| {
            let cell = i * nm + j;
            let seed = (cell as u64) * 1_000_003 + k + 1;
            (cell, sim_chunk(ms[j], rs[i], n_per_chunk, seed))
        })
        .collect();

    let mut cells = vec![Acc::default(); nr * nm];
    for (c, a) in &results {
        cells[*c].add(a);
    }

    for (c, a) in cells.iter().enumerate() {
        let n = a.n.max(1.0);
        out[c * 5] = a.s_fc / n;
        out[c * 5 + 1] = a.s_o2g / n;
        out[c * 5 + 2] = a.s_o2c / n;
        out[c * 5 + 3] = a.eg / n;
        out[c * 5 + 4] = a.ec / n;
    }
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cold_cloud_sinks() {
        // Zimna chmura CO2 jest gestsza od powietrza.
        assert!(GPRIME_COLD > 0.0);
    }

    #[test]
    fn o2_drops_with_mass() {
        assert!(o2_in_zone(1000.0, 500.0) < o2_in_zone(10.0, 500.0));
    }
}
