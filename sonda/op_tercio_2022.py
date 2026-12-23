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
def peso(i, **k):
    out = []; o_ = M.Cartera.crece
    def cr(c, r): o_(c, r); T = c.total(); out.append((c.x["index"] / T, c.x["tercio"] / T, c.x["gamma"] / T, c.anti() / T))
    J.Cartera.crece = cr
    try: r = aj(i, **{**K, **k})
    finally: J.Cartera.crece = o_
    return np.array(out), r
yy = np.array([d.year for d in F[1:]])
print("PESOS POR AÑO (indexación, Tercio, Gamma, ANTIFRÁGIL), desde 1998")
for p_ in (0.0, .08):
    w, r = peso(0, piso=p_); print("piso", p_, {int(y): [round(100 * float(v), 1) for v in w[yy == y].mean(axis=0)] for y in sorted(set(yy))}, "media", [round(100 * float(v), 1) for v in w.mean(axis=0)], "veces completado", sum(1 for h in r["hechos"] for q, _ in h if q == "completa Tercio"), "tope", sum(1 for h in r["hechos"] for q, _ in h if q == "tope de Tercio"))
for p_ in (0.0, .05, .08, .09, .10):
    fila(f"Tercio: completar al 10 % si baja del {p_}, primer viernes", aj, {**K, "piso": p_}, True); fila("   media 4 viernes", aj, {**K, "piso": p_}); fila("   100.000 €, media", aj, {**K, "piso": p_, "capital": 100000.0})
# ---- beta de Tercio, con su valor liquidativo real
q = pd.read_csv(o.D + "tercio_a_publico.csv", parse_dates=["fecha"]).set_index("fecha")["vl"].resample("W-FRI").last(); q = q[q.index <= S.index[-1]]
z = pd.concat([q, S["px"]], axis=1).dropna(); 
for n_, c_ in (("semanal", 1), ("4 semanas", 4)):
    v = z.pct_change(c_).dropna(); v = v.iloc[::c_]; print("BETA TERCIO frente a S&P 500 en euros", n_, z.index[0].date(), len(v), round(float(v.cov().iloc[0, 1] / v.iloc[:, 1].var()), 2), "correlación", round(float(v.corr().iloc[0, 1]), 2))
for a_, b_ in (("2022-03-25", "2022-12-30"), ("2025-02-07", "2025-04-04")): print("TERCIO", a_, b_, [round(100 * float(z.iloc[:, j].asof(pd.Timestamp(b_)) / z.iloc[:, j].asof(pd.Timestamp(a_)) - 1), 1) for j in (0, 1)])
# ---- 2022: aviso añadido por inflación alta con la bolsa bajo su media
ip = o.FR["CPIAUCSL"].dropna().copy(); ip.index = pd.to_datetime(ip.index); ip = ip.asfreq("MS").interpolate(limit_area="inside"); yo = (ip / ip.shift(12) - 1) * 100; pub_ = yo.copy(); pub_.index = pub_.index + pd.Timedelta(days=48); inf = pub_.resample("D").last().ffill().reindex(S.index, method="ffill").values
for u in (99, 3, 4, 5, 6, 7):
    a_ = AV | ((inf >= u) & BA); fila(f"aviso añadido: inflación ≥ {u} y bajo su media, primer viernes", aj, {**K, "av": a_}, True); fila("   media 4 viernes", aj, {**K, "av": a_})
fila("aviso solo con la media (sin paro ni inflación), media", aj, {**K, "av": BA})
r0, r5 = aj(0, **K), aj(0, **K, av=AV | ((inf >= 5) & BA)); print("ÓRDENES CON INFLACIÓN ≥ 5:", [(f"{d:%d-%m-%Y}", q) for d, h in zip(F, r5["hechos"]) for q, _ in h if q.startswith(("venta", "vuelta"))])
def ixx(r):
    ap = dict(r["flujos"][1:]); s, out = 1.0, [1.0]
    for t in range(1, len(r["serie"])): s *= (r["serie"][t] - ap.get(F[t], 0.0)) / r["serie"][t - 1]; out.append(s)
    return pd.Series(out, index=sem)
X = pd.DataFrame({"sin": ixx(r0), "con": ixx(r5)}); a = X.resample("YE").last(); a = (a / a.shift(1).fillna(1) - 1) * 100; print("AÑOS", {y.year: [round(float(v), 1) for v in l] for y, l in a.iterrows() if y.year in (2008, 2009, 2021, 2022, 2023, 2024)})
# ---- 1960-1997 (años no usados para elegir): bolsa o letras, mensual, dólares
zf = zipfile.ZipFile(o.D + "french_F-F_Research_Data_Factors_CSV.zip"); L = zf.read(zf.namelist()[0]).decode("latin-1").splitlines(); i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [x.strip() for x in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = ((float(q[1]) + float(q[4])) / 100, float(q[4]) / 100)
fr = pd.DataFrame(fr, index=["m", "rf"]).T; me = lambda s: s.set_axis(pd.to_datetime(s.index).to_period("M").to_timestamp())
Pm = me(o.SH["P"].dropna()); m10 = Pm.rolling(10).mean(); sh = me(o.FR["SAHMREALTIME"].dropna())
def larga(a, b, modo, u=5):
    d, v, ser, ven = 1.0, 1.0, [], []
    for x in fr[a:b].index:
        p1, p2 = x - pd.DateOffset(months=1), x - pd.DateOffset(months=2); bj = Pm.get(p1, np.nan) < m10.get(p1, np.nan)
        av = bj and ((modo in ("paro", "las dos") and sh.get(p2, 0) >= .5) or (modo in ("inflación", "las dos") and yo.get(p2, 0) >= u) or modo == "media"); d0 = d
        if av: d = 0.0
        elif not bj: d = 1.0
        if d < d0: ven.append(f"{x:%m-%Y}")
        v *= 1 + d * fr.at[x, "m"] + (1 - d) * fr.at[x, "rf"] - .001 * abs(d - d0); ser.append(v)
    s = pd.Series(ser); return f"{100 * (s.iloc[-1] ** (12 / len(s)) - 1):.2f} % caída {100 * (s / s.cummax() - 1).min():.1f} ventas {len(ven)}", ven
for a_, b_ in (("1960", "1997"), ("1960", "1979"), ("1980", "1997"), ("1998", "2026"), ("1960", "2026")):
    print("LARGA", a_, b_, {**{m: larga(a_, b_, m)[0] for m in ("nunca", "paro", "media")}, **{f"{m} {u}": larga(a_, b_, m, u)[0] for m in ("inflación", "las dos") for u in (4, 5, 6)}})
print("ventas por inflación ≥ 5, 1960-2026:", larga("1960", "2026", "inflación", 5)[1])
