"""Comparación con las reglas de hoy (Gamma Global al 5 %): salir o no por «bolsa muy cara», y reglas publicadas frente a SENCILLA. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib, zipfile
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np, op_ref as M, op_original as Z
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
print("PRIMER VIERNES"); [fila(n, f, k, True) for n, (f, k) in V.items()]
print("MEDIA DE LOS 4 VIERNES"); [fila(n, f, k) for n, (f, k) in V.items()]
print("100.000 €"); [fila(n, f, {**k, "capital": 100000.0}) for n, (f, k) in V.items()]
M.COSTE = 0.005; print("COSTE 0,5 %"); [fila(n, f, k) for n, (f, k) in V.items()]; M.COSTE = 0.001
print("UMBRAL DE MUY CARA (media de 4 viernes)")
for u in (NO, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
    fila(f"hoy {u}", pub, {"muy": u}); fila(f"sencilla {u}", sen, {"muy": u})
print("CADA AÑO DE INICIO (primer viernes): A, B, C, D anual; caídas; mov")
for y in range(1998, 2025):
    i = desde(f"{y}-01-01"); x = [M.resultado(F[i:], f(i, **k)) for f, k in list(V.values())[:4]]
    print(y, " ".join(f"{z['anual']:6.2f}" for z in x), "|", " ".join(f"{z['caida']:6.1f}" for z in x), "|", " ".join(str(z["mov"]) for z in x), f"| A-B {x[0]['anual'] - x[1]['anual']:+.2f} C-A {x[2]['anual'] - x[0]['anual']:+.2f}")
# ---- por tramos de años, con dinero
def ix(r, i):
    ap = {}
    for d, a in r["flujos"][1:]: ap[d] = ap.get(d, 0) + a
    s, out = 1.0, [1.0]
    for t in range(1, len(r["serie"])): s *= (r["serie"][t] - ap.get(F[i + t], 0.0)) / r["serie"][t - 1]; out.append(s)
    return pd.Series(out, index=sem[i:])
i = 0; X = {n: ix(f(i, **k), i) for n, (f, k) in V.items()}
print("AÑO A AÑO desde 1998 (%): A B C D")
X = pd.DataFrame(X); an = X.resample("YE").last(); an = (an / an.shift(1).fillna(1) - 1) * 100
for y, z in an.iterrows(): print(y.year, " ".join(f"{q:6.1f}" for q in z.values[:4]))
# ---- los episodios: qué hizo cada parte mientras duró la salida
print("EPISODIOS: indexación frente a ANTIFRÁGIL (25 % cada bloque, reajustado cada semana), en euros, con gastos")
AN = np.mean([RD[b] for b in M.BLOQUES], axis=0)
def tr(r, a, b):
    k0, k1 = desde(a), (desde(b) if b else len(sem) - 1); x = np.cumprod(1 + np.r_[0.0, r[k0 + 1:k1 + 1]]); return f"{100 * (x[-1] - 1):+.1f} % (caída {100 * (x / np.maximum.accumulate(x) - 1).min():.1f})"
for a, b in (("1998-01-02", "2002-11-01"), ("2006-06-02", "2008-03-07"), ("2023-12-01", None), ("1998-01-02", "2000-03-24"), ("2000-03-24", "2002-11-01")):
    print(a, b, "indexación", tr(RD["index"], a, b), "· ANTIFRÁGIL", tr(AN, a, b), "·", {q: tr(RD[q], a, b) for q in M.BLOQUES}, "ECY", round(E[desde(a)], 2))
m = E < 1.5
for nom, q in (("todas", np.ones(len(sem), bool)), ("1998-2002", S.index.year <= 2002), ("2006-2007", (S.index.year >= 2006) & (S.index.year <= 2007)), ("2023-2026", S.index.year >= 2023)):
    k = np.where(m & q)[0]; k = k[k + 1 < len(sem)] + 1
    print("SEMANAS CON ECY < 1,5", nom, len(k), f"indexación {100 * (np.prod(1 + RD['index'][k]) ** (52 / len(k)) - 1):.1f} % anual · ANTIFRÁGIL {100 * (np.prod(1 + AN[k]) ** (52 / len(k)) - 1):.1f} %")
print("semanas con 40 puntos y ECY < 1,5:", int(((P >= 40) & m).sum()))
for n in ("A hoy", "C sencilla", "D sencilla sin muy cara", "B hoy sin muy cara"):
    f, k = V[n]; r = f(0, **k); print("MOVIMIENTOS", n, [(f"{d:%d-%m-%Y}", q, round(z)) for d, h in zip(F, r["hechos"]) for q, z in h if not q.startswith(("aportación", "adelanto"))])
    x = r["cartera"]; print("   hoy en indexación:", round(100 * x.x["index"] / x.total(), 1), "%")
# ---- antes de 1998: bolsa o letras de EE. UU., mensual, dólares
zf = zipfile.ZipFile(o.D + "french_F-F_Research_Data_Factors_CSV.zip"); L = zf.read(zf.namelist()[0]).decode("latin-1").splitlines(); i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [z.strip() for z in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = ((float(q[1]) + float(q[4])) / 100, float(q[4]) / 100)
fr = pd.DataFrame(fr, index=["m", "rf"]).T; ec = o.SH["ECY"].dropna(); ec.index = pd.to_datetime(ec.index).to_period("M").to_timestamp(); ec = ec.shift(2).reindex(fr.index).ffill()
mu = ec < 1.5; gr = (mu != mu.shift()).cumsum()
print("MESES CON ECY < 1,5 (dos meses de retraso):", [(f"{q.index[0]:%m-%Y}", f"{q.index[-1]:%m-%Y}") for _, q in mu[mu].groupby(gr[mu])])
def larga(a, b, regla):
    d, v, ser, n = 1.0, 1.0, [], 0
    for x in fr[a:b].index:
        if regla:
            if ec[x] < 1.5 and d > 0: d = max(0.0, d - 1 / 6); n += 1
            elif ec[x] > 2.5 and d < 1: d = min(1.0, d + 1 / 6); n += 1
        v *= 1 + d * fr.at[x, "m"] + (1 - d) * fr.at[x, "rf"]; ser.append(v)
    s = pd.Series(ser); return f"{100 * (s.iloc[-1] ** (12 / len(s)) - 1):.2f} % caída {100 * (s / s.cummax() - 1).min():.1f} mov {n}"
for a, b in (("1927", "1959"), ("1960", "1997"), ("1927", "1997"), ("1998", "2026"), ("1960", "2026"), ("1927", "2026")): print("LARGA", a, b, "siempre en bolsa", larga(a, b, False), "· saliendo a letras si muy cara", larga(a, b, True))
