"""La tabla de puntos propuesta (B: hundimiento + recuperación + tendencia o capitulación), en la estrategia completa. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_nueva_tabla as N
import numpy as np, pandas as pd
T, S2, Z, AV = N.T, N.S2, N.Z, N.AV
P = pd.read_csv("sonda/puntos_nuevos_b.csv", parse_dates=["viernes"]).set_index("viernes"); assert list(P.index) == list(T.sem)
def corre(ini, punt, freno=None, fuerte=None, capital=10000.0, k=0):
    i = next(j for j, w in enumerate(T.sem) if w >= pd.Timestamp(ini)); n = len(T.sem) - k; v = [w.date() for w in T.sem[i:n]]; rend = [{q: T.RD[q][j + k] for q in T.RD} for j in range(i, n)]
    g = lambda s: None if s is None else s[i + k:n + k]
    r = S2["simular"](v, g(T.EC), g(punt), g(AV), rend, capital, 0.0, sobre=g(T.SO), fondo=g(T.FO), freno=g(freno), fuerte=dict(fuerte) if fuerte else None); return Z.resultado(v, r), r, v
def linea(nom, *a, **k):
    uno = [corre(i, *a, **k)[0] for i in T.INI]; m4 = [np.mean([corre(i, *a, k=q, **k)[0]["anual"] for q in range(4)]) for i in T.INI]
    print(f"{nom:58s} " + " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in uno) + " || media 4 viernes " + " ".join(f"{x:.2f}" for x in m4), flush=True)
hoy, A, B, BI = (P[c].values for c in ("hoy", "A", "B", "BI")); h1, h4 = P.h1.values.astype(bool), P.h4.values.astype(bool); F1 = {"ecy": 1.5, "partes": 1}
linea("HOY", hoy); linea("A (tendencia obligatoria)", A); linea("B (tendencia o capitulación)", B); linea("B + impulso", BI)
for nom, p in (("A", A), ("B", B), ("B + impulso", BI)):
    linea(f"{nom}; freno: 40 puntos o hundimiento esa semana", p, freno=(p >= 40) | h1); linea(f"{nom}; freno: 40 puntos o hundimiento en 4 semanas", p, freno=(p >= 40) | h4)
linea("HOY + COMPRA FUERTE", hoy, fuerte=F1)
for nom, p in (("A", A), ("B", B), ("B + impulso", BI)):
    linea(f"{nom} + COMPRA FUERTE", p, fuerte=F1); linea(f"{nom} + COMPRA FUERTE; freno h1", p, fuerte=F1, freno=(p >= 40) | h1)
def movs(r): return [f"{v:%m-%Y} {q}" for v, h in zip(r[2], r[1]["hechos"]) for q, _ in h if not q.startswith("aportación")]
print("B:", movs(corre("1998-01-02", B))); print("B + FUERTE:", movs(corre("1998-01-02", B, fuerte=F1)))
