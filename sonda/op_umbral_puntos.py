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
sp = o.clo.reindex(S.index)
for u in (25, 30, 35, 40, 45, 50, 999):
    P = con(u) if u < 999 else np.minimum(P0, 39)
    fila(f"AJ {u} puntos, primer viernes", aj, {"puntos_vuelven": True}, True); fila(f"AJ {u} puntos, media 4 viernes", aj, {"puntos_vuelven": True})
    if u in (35, 40): fila(f"HOY {u} puntos, media 4 viernes", pub, {})
    if u in (35, 40):
        for fa in range(4):
            r = aj(0, puntos_vuelven=True, fase=fa); print("VENTAS Y VUELTAS", u, fa, [(f"{d:%d-%m-%Y}", q, f"S&P {100 * sp.iloc[t] / sp[pd.Timestamp('2008-05-09')]:.0f}") for t, (d, h) in enumerate(zip(F, r["hechos"])) for q, z in h if q.startswith(("venta", "vuelta"))])
print("YA INDEXADO (85 %): 5 años siguientes, media de 4 viernes; anual y caída con 30, 35, 40, 45")
for ini in ("1998-01-02", "2000-01-07", "2001-01-05", "2001-07-06", "2001-10-05", "2002-01-04", "2006-01-06", "2007-07-06", "2008-01-04", "2008-07-04", "2010-01-01", "2020-01-03"):
    i = desde(ini); h_ = next((k for k, w in enumerate(sem) if w >= sem[i] + pd.Timedelta(days=5 * 365)), len(sem)); sal = []
    for u in (30, 35, 40, 45):
        P = con(u); a5, c5 = [], []
        for fa in range(4):
            r = aj(i, puntos_vuelven=True, indexacion=.85, fase=fa); q = M.resultado(F[i:h_], {**r, "serie": r["serie"][:h_ - i], "flujos": [z for z in r["flujos"] if z[0] <= F[h_ - 1]], "hechos": r["hechos"][:h_ - i]}); a5.append(q["anual"]); c5.append(q["caida"])
        sal.append(f"{np.mean(a5):6.2f} {np.mean(c5):6.1f}")
    print(ini, " | ".join(sal))
us = o.adj.reindex(S.index).ffill()
for a, b in ((0, 19), (20, 34), (35, 39), (40, 49), (50, 100)):
    k = [t for t in range(len(sem) - 52) if a <= P0[t] <= b]; f12 = np.array([us.iloc[t + 52] / us.iloc[t] - 1 for t in k]); pe = np.array([us.iloc[t:t + 53].min() / us.iloc[t] - 1 for t in k])
    print("PUNTOS", a, b, "semanas", len(k), f"media 12 meses {100 * f12.mean():+.1f} %, negativos {100 * (f12 < 0).mean():.0f} %, caída añadida media {100 * pe.mean():.1f}, peor {100 * pe.min():.1f}")
