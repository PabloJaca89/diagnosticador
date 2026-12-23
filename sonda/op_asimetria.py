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
print("CUÁNDO ENTRAR: ECY por encima de"); 
for a_ in (1.5, 1.75, 2.0, 2.25, 2.5, 3.0):
    fila(f"entrar con ECY > {a_}, primer viernes", aj, {**K, "alto": a_}, True); fila(f"entrar con ECY > {a_}, media", aj, {**K, "alto": a_})
def peso(i, **k):
    out = []; o_ = M.Cartera.crece
    def cr(c, r): o_(c, r); out.append(c.x["index"] / c.total())
    J.Cartera.crece = cr
    try: r = aj(i, **{**K, **k})
    finally: J.Cartera.crece = o_
    return np.array(out), r
for a_ in (1.75, 2.0, 2.5):
    w, r = peso(0, alto=a_); f_ = np.array([d.year for d in F[1:]])
    print("PESO EN INDEXACIÓN, entrar >", a_, "medio", round(100 * w.mean()), "% · semanas con más de la mitad", round(100 * (w > .5).mean()), "% · por años", {int(y): round(100 * float(w[f_ == y].mean())) for y in sorted(set(f_))})
z = np.array(["muy cara" if e < 1.5 else "cara" if e <= 2.5 else "barata" for e in E]); print("SEMANAS POR ZONA", {q: round(100 * float((z == q).mean())) for q in ("muy cara", "cara", "barata")})
AN = np.mean([RD[b] for b in M.BLOQUES], axis=0)
x = pd.Series(np.cumprod(1 + np.r_[0.0, RD["index"][1:]]), index=S.index); pico = x.cummax(); g_ = (x == pico).cumsum()
print("CAÍDAS DE LA INDEXACIÓN DE MÁS DEL 12 % (euros), de máximo a mínimo")
for _, q in x.groupby(g_):
    if q.min() / q.iloc[0] - 1 < -.12:
        a_, b_ = q.index[0], q.idxmin(); m = (S.index > a_) & (S.index <= b_); tot = lambda r: round(100 * float(np.prod(1 + r[m]) - 1), 1)
        print(a_.date(), b_.date(), "indexación", tot(RD["index"]), "ANTIFRÁGIL", tot(AN), {k: tot(RD[k]) for k in M.BLOQUES})
tt = lambda r: round(100 * (float(np.prod(1 + r[1:])) ** (365.25 / (S.index[-1] - S.index[0]).days) - 1), 2)
an_ = pd.Series(np.cumprod(1 + np.r_[0.0, AN[1:]]), index=S.index); print("1998-2026 anual: indexación", tt(RD["index"]), "ANTIFRÁGIL", tt(AN), "caída", round(100 * float((an_ / an_.cummax() - 1).min()), 1))
zf = zipfile.ZipFile(o.D + "french_F-F_Research_Data_Factors_CSV.zip"); L = zf.read(zf.namelist()[0]).decode("latin-1").splitlines(); i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [z.strip() for z in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = (float(q[1]) + float(q[4])) / 100
b = pd.Series(fr); c = o.FR["CPIAUCSL"].dropna(); c.index = pd.to_datetime(c.index); c = c.reindex(b.index).interpolate(limit_area="inside").dropna(); v = (1 + b[c.index]).cumprod(); n = (len(v) - 1) / 12
no, inf = (v.iloc[-1] / v.iloc[0]) ** (1 / n) - 1, (c.iloc[-1] / c.iloc[0]) ** (1 / n) - 1; re_ = v / c
print("BOLSA EE. UU.", v.index[0].date(), v.index[-1].date(), f"nominal {100 * no:.2f} · inflación {100 * inf:.2f} · real {100 * ((1 + no) / (1 + inf) - 1):.2f}")
for m in (12, 60, 120): print(m, "meses en positivo: nominal", round(100 * float((v / v.shift(m) - 1).dropna().gt(0).mean())), "real", round(100 * float((re_ / re_.shift(m) - 1).dropna().gt(0).mean())))
