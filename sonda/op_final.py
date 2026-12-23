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
K = {"puntos_vuelven": True}
VV = {"ajustado de antes": K, "+ Tercio mínimo": {**K, "piso": .08}, "+ Tercio mínimo y adelanto": {**K, "piso": .08, "adelanto": True}, "+ Tercio, adelanto y Gamma mínimo": {**K, "piso": .08, "adelanto": True, "piso_g": .04}}
print("HOY"); fila("hoy, media", pub, {})
for n, k in VV.items():
    fila(n + ", primer viernes", aj, k, True); fila("   media 4 viernes", aj, k); fila("   100.000 €, media", aj, {**k, "capital": 100000.0})
    dif = max(abs(x - y) / x for i in II for f in range(4) for ix_ in (0, .85) for x, y in zip(aj(i, fase=f, indexacion=ix_, **k)["serie"], J.ajustado_b(F[i:], E[i:], P[i:], AV[i:], BA[i:], FILAS[i:], 10000.0, ix_, f, **k))); print("   dos cálculos, diferencia máxima", dif)
    for cap in (10000.0, 100000.0):
        r = aj(0, capital=cap, **k); por = {}
        for d, h in zip(F, r["hechos"]):
            for q, _ in h:
                if not q.startswith("aportación"): por[d.year] = por.get(d.year, 0) + 1
        x = r["cartera"]; T = x.total(); print("   ", int(cap), "movimientos por año", por, "máximo", max(por.values()), "| peso final", {q: round(100 * v / T, 1) for q, v in x.x.items()}, "| completa", [(f"{d:%m-%Y}", q) for d, h in zip(F, r["hechos"]) for q, _ in h if q.startswith("completa")])
