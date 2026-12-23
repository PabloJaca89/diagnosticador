"""SENCILLO AJUSTADO frente a hoy y sencillo. Base:  las reglas de hoy (Gamma Global al 5 %): salir o no por «bolsa muy cara», y reglas publicadas frente a SENCILLA. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib, zipfile
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np, op_ref as M, op_original as Z, op_ajust as J
S, R = o.S, o.R; sem = list(S.index); F = [w.date() for w in sem]
g = 0.00363 / 52
RD = {"index": (R["SP"] - 0.002 / 52).values, "tercio": R["TS"].values, "gamma": R["L"].values, "tendencia": (R["D"] - g).values, "neutral": (R["A"] - g).values, "ga": (R["G"] - g).values, "oro": (R["O"] - g).values}
W = o.W; vix = o.vix_d.resample("W-FRI").last().dropna(); vix = vix[(vix.index >= W[0]) & (vix.index <= W[-1])]
d200 = (o.clo / o.clo.rolling(200).mean() - 1).dropna()
em = o.SH["ECY"].dropna().copy(); em = em[em.index >= "1993-01-01"]; em.index = pd.to_datetime(em.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
def pc(s, w):
    x = s[s.index <= w]; return 100 * float((x <= x.iloc[-1]).mean())
CAP = np.array([(100 - pc(em, w) + 100 - pc(vix, w) + pc(d200, w)) / 3 < 20 for w in sem])
P = S["compra"].values - 10 * S["cap_largo"].astype(int).values + 10 * CAP
E = S["ecy"].values; SA = (S["sahm"] >= 0.5).values; BA = S["bajo40"].values.astype(bool); AV = SA & BA
FILAS = [{k: RD[k][t] for k in RD} for t in range(len(sem))]
def desde(ini): return next(k for k, w in enumerate(sem) if w >= pd.Timestamp(ini))
def pub(i, **k): return M.simular(F[i:], E[i:], P[i:], AV[i:], FILAS[i:], **k)
def sen(i, **k): return M.sencilla(F[i:], E[i:], SA[i:], BA[i:], FILAS[i:], **k)
def med(f, i, **k):
    x = [M.resultado(F[i:], f(i, **{**k, "fase": j})) for j in range(4)]
    return {q: float(np.mean([z[q] for z in x])) for q in ("anual", "caida", "mov", "final")}
INI = ["1998-01-02", "2003-01-03", "2009-01-02", "2012-01-06", "2015-01-02"]; II = [desde(i) for i in INI]
t_ = [Z.resultado(F[i:], Z.simular(F[i:], E[i:], P[i:], AV[i:], FILAS[i:])) for i in II]; u_ = [M.resultado(F[i:], pub(i)) for i in II]
print("CONTROL original:", [(round(z["anual"], 2), round(z["caida"], 1), z["mov"]) for z in t_], "· copia idéntica:", all(a == b for a, b in zip(t_, u_)))
NO = -99.0
V = {"A hoy": (pub, {}), "B hoy sin muy cara": (pub, {"muy": NO}), "C sencilla": (sen, {}), "D sencilla sin muy cara": (sen, {"muy": NO}),
     "E sencilla, volver solo si no está muy cara": (sen, {"volver": "media y no muy cara"})}
def fila(nom, f, k, primero=False):
    x = [M.resultado(F[i:], f(i, **k)) if primero else med(f, i, **k) for i in II]
    print(f"{nom:<46}", " | ".join(f"{z['anual']:5.2f} {z['caida']:5.1f} m{z['mov']:4.1f} {z['final'] / 1000:4.0f}k" for z in x), flush=True)

def aj(i, bajo=None, av=None, **k):
    b = BA if bajo is None else bajo; a = (SA & b) if av is None else av
    return J.ajustado(F[i:], E[i:], P[i:], a[i:], b[i:], FILAS[i:], **k)
P0 = P.copy()
def con(u): return np.where(P0 >= u, np.maximum(P0, 40), np.minimum(P0, 39))
sp = o.clo.reindex(S.index); X = {}
for u in (40, 45):
    P = con(u); fila(f"AJ {u}, primer viernes", aj, {"puntos_vuelven": True}, True); fila(f"AJ {u}, media", aj, {"puntos_vuelven": True}); fila(f"AJ {u}, 100.000 €, media", aj, {"puntos_vuelven": True, "capital": 100000.0})
    for fa in range(4):
        r = aj(0, puntos_vuelven=True, fase=fa); X[u, fa] = r; print(u, fa, {k: round(float(v), 2) for k, v in M.resultado(F, r).items()}, [(f"{d:%d-%m-%Y}", q, f"{100 * sp.iloc[t] / sp[pd.Timestamp('2008-05-09')]:.0f}") for t, (d, h) in enumerate(zip(F, r["hechos"])) for q, z in h if q.startswith(("venta", "vuelta"))])
        if u == 45: print("   órdenes distintas de 40:", [(str(F[t]), [q for q, _ in a], [q for q, _ in b]) for t, (a, b) in enumerate(zip(X[40, fa]["hechos"], r["hechos"])) if [q for q, _ in a] != [q for q, _ in b]])
us = o.adj.reindex(S.index).ffill()
for a, b in ((35, 39), (40, 44), (45, 49), (50, 100), (40, 100), (45, 100)):
    k = [t for t in range(len(sem) - 52) if a <= P0[t] <= b]; f12 = np.array([us.iloc[t + 52] / us.iloc[t] - 1 for t in k]); pe = np.array([us.iloc[t:t + 53].min() / us.iloc[t] - 1 for t in k])
    print("PUNTOS", a, b, "semanas", len(k), f"media 12 meses {100 * f12.mean():+.1f} %, negativos {100 * (f12 < 0).mean():.0f} %, caída añadida media {100 * pe.mean():.1f}, peor {100 * pe.min():.1f}", sorted({(sem[t].year) for t in k}))
