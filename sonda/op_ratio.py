"""Beneficio frente a riesgo de exigir el 75, 80 u 85 %, siguiendo las reglas. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_compras3 as Q
import numpy as np, pandas as pd
M, T, S3, AV, sem, EC, N, Solo, Completa, Z, G = Q.M, Q.T, Q.S3, Q.AV, Q.sem, Q.EC, Q.N, Q.Solo, Q.Completa, Q.Z, Q.G
n1 = M.n1
class Espera(Completa):
    """El mismo dinero, sin comprar ese dia: empieza en ANTIFRAGIL a partes iguales."""
    def __init__(self, capital, indexacion=0.0, pias=0.0):
        self.x = {k: 0.0 for k in ("pias", "tercio", "gamma", "index")}; self.x.update({b: capital / 4 for b in S3["BLOQUES"]})
def corre(t, punt, parte, clase, anios=None, k=0):
    S3["Cartera"] = clase; S3["APORTE"] = 1000.0 if clase is Completa else 0.0; n = N - k if anios is None else min(N, t + 52 * anios + 1); g = lambda s: s[t + k:n + k]
    v = [w.date() for w in sem[t:n]]; rend = [{q: T.RD[q][j + k] for q in T.RD} for j in range(t, n)]
    return S3["simular"](v, g(T.EC), g(punt), g(AV), rend, 10000.0, 0.0, sobre=g(T.SO), fondo=g(T.FO), parte=g(parte), ecymin=1.5), v
en = lambda s, a: s[52 * a] if len(s) > 52 * a else np.nan
for u in (75, 80, 85):
    p = G[f"g{u}"].values.astype(float); comp, ult = [], -99
    for t in M.pv:
        if p[t] and EC[t] >= 1.5:
            if t - ult > 26: comp.append(t)
            ult = t
    A = [np.array(corre(t, p * 40, p, Solo, 10)[0]["serie"]) / 1e4 - 1 for t in comp]; E = [np.array(corre(t, p * 0, p * 0, Espera, 10)[0]["serie"]) / 1e4 - 1 for t in comp]
    print(f"\n{u} %: {len(comp)} compras")
    for t, a, e in zip(comp, A, E): print(f"   {sem[t]:%m-%Y} compra 1/3/5/10: " + " ".join(f"{100*en(a,k):+.0f}" for k in (1,3,5,10)) + " | sin compra fuerte: " + " ".join(f"{100*en(e,k):+.0f}" for k in (1,3,5,10)) + f" | peor momento en 1 año {100*a[1:53].min():+.0f}")
    for k in (1, 3, 5, 10):
        x = np.array([en(a, k) for a in A]); d = np.array([(1 + en(a, k)) / (1 + en(e, k)) - 1 for a, e in zip(A, E)]); x, d = x[~np.isnan(x)], d[~np.isnan(d)]
        print(f"   {k} a: ganado {100*x[x>0].sum():.0f}, perdido {100*-x[x<0].sum():.0f} | FRENTE A NO COMPRAR: media {100*d.mean():+.1f}, suma a favor {100*d[d>0].sum():.0f} ({(d>0).sum()}), en contra {100*-d[d<0].sum():.0f} ({(d<0).sum()})")
    pe = np.array([min(0, a[1:53].min()) for a in A]); print(f"   bajada media por debajo del precio de compra en el año {100*pe.mean():.1f}, peor {100*pe.min():.0f}; ganancia media a 1 año / bajada media = {np.nanmean([en(a,1) for a in A])/-pe.mean():.1f}")
g75, g80, g85 = (G[c].values.astype(float) for c in ("g75", "g80", "g85")); print("\nESTRATEGIA COMPLETA")
def linea(nom, punt, parte):
    o, m = [], []
    for ini in T.INI:
        t = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); z = [Z.resultado(v, r) for r, v in (corre(t, punt, parte, Completa, None, k) for k in range(4))]; o.append(f"{z[0]['anual']:.2f} ({z[0]['caida']:.1f}, m{z[0]['mov']})"); m.append(np.mean([x["anual"] for x in z]))
    print(f"{nom:36s}", " | ".join(o), "|| media 4 viernes", " ".join(f"{x:.2f}" for x in m), f"| media {np.mean(m):.2f}")
for u, g in ((75, g75), (80, g80), (85, g85)): linea(f"todo con {u}", g * 40, g)
for f in (.25, 1/3, .5): linea(f"{f:.2f} con 75, todo con 85", n1, np.where(g85 > 0, 1.0, np.where(g75 > 0, f, 0.0)))
linea("0.50 con 80, todo con 85", n1, np.where(g85 > 0, 1.0, np.where(g80 > 0, .5, 0.0)))
