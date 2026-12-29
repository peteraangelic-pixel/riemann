#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Runner symulacji: Rust (rayon, przez FFI/ctypes) z fallbackiem na Python multiprocessing.

  python3 sim_ffi.py                  # auto: Rust jesli zbudowany, inaczej multiprocessing
  python3 sim_ffi.py --backend rust   # wymus Rust (blad, jesli brak .so)
  python3 sim_ffi.py --backend mp     # wymus Python multiprocessing

Budowa Rust (wymaga cargo + dostepu do crates.io):
  cd fire_research/rust && cargo build --release
"""

import argparse
import ctypes
import os
import time
from multiprocessing import Pool, cpu_count

import symulacja_v2 as ref  # referencyjny model w Pythonie (ten sam fizyczny model)

HERE = os.path.dirname(os.path.abspath(__file__))
LIB_PATHS = [
    os.path.join(HERE, "rust", "target", "release", "libfire_mc.so"),
    os.path.join(HERE, "rust", "target", "release", "libfire_mc.dylib"),
    os.path.join(HERE, "rust", "target", "release", "fire_mc.dll"),
]


def load_rust_lib():
    for p in LIB_PATHS:
        if os.path.exists(p):
            lib = ctypes.CDLL(p)
            lib.fire_grid.restype = ctypes.c_int
            lib.fire_grid.argtypes = [
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.c_uint64, ctypes.c_uint64,
                ctypes.POINTER(ctypes.c_double),
            ]
            return lib
    return None


def grid_rust(lib, masses, radii, n_total, chunks):
    nm, nr = len(masses), len(radii)
    m_arr = (ctypes.c_double * nm)(*masses)
    r_arr = (ctypes.c_double * nr)(*radii)
    out = (ctypes.c_double * (nr * nm * 5))()
    n_per_chunk = max(1, n_total // chunks)
    rc = lib.fire_grid(m_arr, nm, r_arr, nr, n_per_chunk, chunks, out)
    if rc != 0:
        raise RuntimeError(f"fire_grid zwrocil kod {rc}")
    res = {}
    for i, R in enumerate(radii):
        for j, M in enumerate(masses):
            c = (i * nm + j) * 5
            res[(M, R)] = {
                "mean_crown_frac": out[c],
                "o2_ground": out[c + 1],
                "o2_crown": out[c + 2],
                "P_ext_ground": out[c + 3],
                "P_ext_crown": out[c + 4],
            }
    return res


def grid_python(masses, radii, n_total, chunks):
    tasks = []
    per = max(1, n_total // chunks)
    cells = [(M, R) for R in radii for M in masses]
    for (M, R) in cells:
        for k in range(chunks):
            tasks.append((M, R, per, 1000 * (cells.index((M, R)) + 1) + k + 1))
    with Pool(cpu_count()) as p:
        raw = p.starmap(ref.simulate_task, tasks)
    agg = {c: [0, 0.0, 0.0, 0.0, 0, 0] for c in cells}
    for t, r in zip(tasks, raw):
        a = agg[(t[0], t[1])]
        for idx in range(6):
            a[idx] += r[idx]
    res = {}
    for (M, R), a in agg.items():
        n = a[0]
        res[(M, R)] = {
            "mean_crown_frac": a[1] / n,
            "o2_ground": a[2] / n,
            "o2_crown": a[3] / n,
            "P_ext_ground": a[4] / n,
            "P_ext_crown": a[5] / n,
        }
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto", choices=["auto", "rust", "mp"])
    ap.add_argument("--N", type=int, default=300_000, help="realizacji na komorke siatki")
    ap.add_argument("--chunks", type=int, default=24)
    args = ap.parse_args()

    masses = [154, 500, 1000, 2000, 5000, 10000, 20000]
    radii = [10, 25, 50]

    lib = None
    if args.backend in ("auto", "rust"):
        lib = load_rust_lib()
        if lib is None and args.backend == "rust":
            raise SystemExit("Brak libfire_mc.so - zbuduj: cd fire_research/rust && cargo build --release")
    backend = "rust" if lib is not None else "mp"

    t0 = time.time()
    if backend == "rust":
        res = grid_rust(lib, masses, radii, args.N, args.chunks)
    else:
        res = grid_python(masses, radii, args.N, args.chunks)
    dt = time.time() - t0

    print(f"Backend: {backend} | N/komorke: {args.N} | czas: {dt:.2f} s | rdzenie: {cpu_count()}")
    print("=" * 104)
    print(f"{'M[t]':>6} {'R[m]':>6} | {'CO2->korony':>11} | {'O2 ziemia':>9} {'P(gas)ziem':>10} | {'O2 korona':>9} {'P(gas)korona':>12}")
    print("-" * 104)
    lines = []
    for R in radii:
        for M in masses:
            r = res[(M, R)]
            print(f"{M/1000:6.2f} {R:6d} | {r['mean_crown_frac']*100:10.1f}% | "
                  f"{r['o2_ground']:9.3f} {r['P_ext_ground']*100:9.1f}% | "
                  f"{r['o2_crown']:9.3f} {r['P_ext_crown']*100:11.1f}%")
            lines.append(f"M={M}kg R={R}m {r}")
    print("=" * 104)

    with open(os.path.join(HERE, "wyniki_v2.txt"), "w", encoding="utf-8") as f:
        f.write(f"backend={backend} N={args.N} time={dt:.2f}\n")
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
