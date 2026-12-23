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
V = {"hoy": (pub, {}), "sencillo": (sen, {}), "AJ tercios": (aj, {}), "AJ sextos (sin recompra)": (aj, {"volver": "sextos"}),
     "AJ sextos, reserva 20 %": (aj, {"volver": "sextos", "reserva": .20}), "AJ tercios, reserva 20 %": (aj, {"reserva": .20}),
     "AJ tercios, venta de una vez": (aj, {"partes": 1}), "AJ tercios sin freno de compra": (aj, {"veto": False}), "AJ tercios sin salida muy cara": (aj, {"muy": NO})}
print("DOS CÁLCULOS IGUALES:", max(abs(x - y) / x for w in ("tercios", "sextos") for i in II for f in range(4) for ix_ in (0, .85) for x, y in zip(aj(i, volver=w, fase=f, indexacion=ix_)["serie"], J.ajustado_b(F[i:], E[i:], P[i:], AV[i:], BA[i:], FILAS[i:], 10000.0, ix_, f, w))))
print("PRIMER VIERNES"); [fila(n, f, k, True) for n, (f, k) in V.items()]
print("MEDIA DE LOS 4 VIERNES"); [fila(n, f, k) for n, (f, k) in V.items()]
print("100.000 €"); [fila(n, f, {**k, "capital": 100000.0}) for n, (f, k) in list(V.items())[:6]]
M.COSTE = 0.005; print("COSTE 0,5 %"); [fila(n, f, k) for n, (f, k) in V.items() if n in ("hoy", "AJ tercios", "AJ sextos (sin recompra)")]; M.COSTE = 0.001
print("CADA AÑO DE INICIO, primer viernes: hoy, sencillo, AJ tercios, AJ sextos | S&P")
for y in range(1998, 2025):
    i = desde(f"{y}-01-01"); x = [M.resultado(F[i:], f(i, **k)) for f, k in list(V.values())[:4]]
    q = np.cumprod(1 + np.r_[0.0, RD["index"][i + 1:]]); an = (sem[-1] - sem[i]).days / 365.25
    print(y, " ".join(f"{z['anual']:6.2f}" for z in x), "|", " ".join(f"{z['caida']:6.1f}" for z in x), "|", " ".join(str(z["mov"]) for z in x), f"| {100 * (q[-1] ** (1 / an) - 1):.2f} {100 * (q / np.maximum.accumulate(q) - 1).min():.1f}")
print("EMPEZANDO YA INDEXADO (85 %)")
def senx(i, **k):
    o_ = M.Cartera; ini = k.pop("indexacion", 0.0); M.Cartera = lambda c, *_: o_(c, ini)
    try: return sen(i, **k)
    finally: M.Cartera = o_
for ini in ("1998-01-02", "1999-01-01", "2000-01-07", "2001-01-05", "2006-01-06", "2007-01-05", "2008-01-04"):
    i = desde(ini); hasta = next(k for k, w in enumerate(sem) if w >= sem[i] + pd.Timedelta(days=5 * 365))
    for nom, f, k in (("hoy", pub, {}), ("sencillo", senx, {}), ("AJ tercios", aj, {}), ("AJ sextos", aj, {"volver": "sextos"})):
        a5, c5 = [], []
        for fa in range(4):
            r = f(i, indexacion=.85, fase=fa, **k); z = {**r, "serie": r["serie"][:hasta - i], "flujos": [q for q in r["flujos"] if q[0] <= F[hasta - 1]], "hechos": r["hechos"][:hasta - i]}; q = M.resultado(F[i:hasta], z); a5.append(q["anual"]); c5.append(q["caida"])
        tot = [M.resultado(F[i:], f(i, indexacion=.85, fase=fa, **k)) for fa in range(4)]
        print(ini, f"{nom:<11} 5 años {np.mean(a5):6.2f} caída {np.mean(c5):6.1f} | hasta hoy {np.mean([q['anual'] for q in tot]):6.2f} caída {np.mean([q['caida'] for q in tot]):6.1f} mov {np.mean([q['mov'] for q in tot]):.1f}")
print("ÓRDENES HECHAS k SEMANAS DESPUÉS")
for k_ in (0, 1, 2, 4):
    for nom, w in (("tercios", "tercios"), ("sextos", "sextos")):
        x = []
        for i in II:
            n = len(sem) - k_; x.append(M.resultado(F[i:n], J.ajustado(F[i:n], E[i:n], P[i:n], AV[i:n], BA[i:n], [FILAS[t + k_] for t in range(i, n)], volver=w)))
        print(k_, nom, " | ".join(f"{z['anual']:.2f} {z['caida']:.1f}" for z in x))
print("MEDIA DE 30, 40, 50 SEMANAS Y SAHM 0,4 / 0,5 / 0,6")
for n_ in (30, 40, 50):
    b = (o.clo < o.clo.rolling(n_).mean()).reindex(S.index).values.astype(bool)
    for q_ in (.4, .5, .6):
        for w in ("tercios", "sextos"): fila(f"{n_} semanas, Sahm {q_}, {w}", aj, {"bajo": b, "av": (S["sahm"] >= q_).values & b, "volver": w})
for n in ("AJ tercios", "AJ sextos (sin recompra)", "AJ tercios, reserva 20 %"):
    f, k = V[n]; r = f(0, **k); print("MOVIMIENTOS", n, [(f"{d:%d-%m-%Y}", q, round(z)) for d, h in zip(F, r["hechos"]) for q, z in h if not q.startswith("aportación")])
def ix(r, i):
    ap = dict(r["flujos"][1:]); s, out = 1.0, [1.0]
    for t in range(1, len(r["serie"])): s *= (r["serie"][t] - ap.get(F[i + t], 0.0)) / r["serie"][t - 1]; out.append(s)
    return pd.Series(out, index=sem[i:])
X = pd.DataFrame({n: ix(f(0, **k), 0) for n, (f, k) in list(V.items())[:4]}); X["SP"] = np.cumprod(1 + np.r_[0.0, RD["index"][1:]])
an = X.resample("YE").last(); an = (an / an.shift(1).fillna(1) - 1) * 100; print("AÑO A AÑO", list(X.columns))
for y, z in an.iterrows(): print(y.year, " ".join(f"{q:6.1f}" for q in z.values))
dd = X / X.cummax() - 1; print("CAÍDAS POR CRISIS", {(a, b): [round(100 * float(dd[c][a:b].min()), 1) for c in X] for a, b in (("2000", "2003"), ("2007", "2009"), ("2010", "2010"), ("2011", "2011"), ("2018", "2018"), ("2020", "2020"), ("2022", "2022"), ("2025", "2026"))})
# ---- 1960-1997: sin puntuación (no existe antes de 1998), bolsa o letras de EE. UU., mensual, dólares
zf = zipfile.ZipFile(o.D + "french_F-F_Research_Data_Factors_CSV.zip"); L = zf.read(zf.namelist()[0]).decode("latin-1").splitlines(); i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [z.strip() for z in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = ((float(q[1]) + float(q[4])) / 100, float(q[4]) / 100)
fr = pd.DataFrame(fr, index=["m", "rf"]).T
me = lambda s: s.set_axis(pd.to_datetime(s.index).to_period("M").to_timestamp())
ec = me(o.SH["ECY"].dropna()); Pm = me(o.SH["P"].dropna()); m10 = Pm.rolling(10).mean(); sh = me(o.FR["SAHMREALTIME"].dropna())
def larga(a, b, modo):
    d, v, ser, n, fuera, vend, vu = 1.0, 1.0, [], 0, False, 0, 0; paso = 0
    for x in fr[a:b].index:
        p1, p2 = x - pd.DateOffset(months=1), x - pd.DateOffset(months=2); e = ec.get(p1, np.nan); bj = Pm.get(p1, np.nan) < m10.get(p1, np.nan); av = sh.get(p2, 0) >= .5 and bj; d0 = d
        if modo != "nunca":
            if av:
                if vu: vu, fuera, vend = 0, False, 0
                if d > 0 and vend < 2: d = d / 2 if vend == 0 else 0.0; vend += 1; fuera = True
            elif fuera and not bj and (modo == "sextos" or e < 1.5): fuera, vend, vu = False, 0, 0
            elif fuera and not bj:
                d = min(1.0, d + (1 - d) / (3 - vu)) if e > 2.5 else min(1.0, d + 1 / 3); vu += 1
                if vu == 3: fuera, vend, vu = False, 0, 0
            if not av and not vu and d0 == d:
                if e > 2.5 and not fuera and d < 1: d = min(1.0, d + 1 / 6)
                elif e < 1.5 and d > 0: d = max(0.0, d - 1 / 6)
        n += d != d0; v *= 1 + d * fr.at[x, "m"] + (1 - d) * fr.at[x, "rf"] - .001 * abs(d - d0); ser.append(v)
    s = pd.Series(ser); return f"{100 * (s.iloc[-1] ** (12 / len(s)) - 1):.2f} % caída {100 * (s / s.cummax() - 1).min():.1f} mov {n}"
for a, b in (("1960", "1997"), ("1998", "2026"), ("1960", "2026")): print("LARGA", a, b, {m: larga(a, b, m) for m in ("nunca", "tercios", "sextos")})
