"""¿A qué fondo va el dinero nuevo de indexación: S&P 500, ACWI, mitad y mitad o según el dólar? Con las reglas vigentes. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
    import op_tabla as T
o, Z, S, RD, sem = T.o, T.Z, T.S, T.RD, T.sem
import numpy as np, pandas as pd
ix = S.index
def eur(t):
    p = o.precio(t); p = p[p > 0]; w = p.resample("W-FRI").last().dropna()
    print("cobertura", t, f"{w.index[0]:%d-%m-%Y} a {w.index[-1]:%d-%m-%Y}", len(w))
    x = w.reindex(ix, method="ffill", limit=2) / S["eurusd"]; return x.pct_change(fill_method=None)
A = {}
for t in ("ACWI", "WXUS", "EEM", "VGK"):
    try: A[t] = eur(t)
    except Exception as ex: print("sin", t, ex)
sp = S["px"].pct_change()
fuera = A["WXUS"].copy()
import zipfile
# desarrollados sin EE. UU. (French, seis carteras, media de las dos centrales por tamaño: grandes 90 %) si el índice de MSCI no llega a 1998
cx = {c: o.french("french_Developed_ex_US_6_Portfolios_ME_BE-ME_CSV.zip", c).reindex(o.idx) for c in ("BIG LoBM", "ME2 BM2", "BIG HiBM")}
fr = o.sw(o.a_eur(sum(cx.values()) / 3))
k = pd.concat([fuera, fr], axis=1).dropna(); mm = lambda s: (1 + s).resample("QE").prod() - 1
print("French frente a MSCI World ex USA, trimestral: correlación", round(mm(k.iloc[:, 0]).corr(mm(k.iloc[:, 1])), 3), "· anual", [round(100 * ((1 + k.iloc[:, j]).prod() ** (52 / len(k)) - 1), 2) for j in (0, 1)])
prox = .5 * sp + .5 * (fuera if fuera.first_valid_index() <= ix[5] else fuera.fillna(fr))
j = pd.concat([A["ACWI"], prox], axis=1).dropna()
print("aproximación 50/50 frente a ACWI real:", "correlación semanal", round(j.corr().iloc[0, 1], 3), "anual", [round(100 * ((1 + j.iloc[:, q]).prod() ** (52 / len(j)) - 1), 2) for q in (0, 1)], f"desde {j.index[0]:%m-%Y}")
ac = A["ACWI"].fillna(prox).fillna(0).values; us = RD["index"]
for a, b in (("1998-01-02", "2003-01-03"), ("2003-01-03", "2008-01-04"), ("2008-01-04", "2014-10-03"), ("2014-10-03", "2025-01-03"), ("2025-01-03", "2026-12-04"), ("1998-01-02", "2026-12-04")):
    m = (ix > a) & (ix <= b); f = lambda r: 100 * (np.prod(1 + r[m]) ** (52.18 / m.sum()) - 1)
    print("TRAMO", a[:7], b[:7], f"S&P {f(us):.1f}  ACWI {f(ac):.1f} % anual")
# estado del dólar: cierres de mes, media de 120, colchón del 5 %
d = pd.read_csv("datos/dxy.csv", parse_dates=["fecha"]).set_index("fecha")["dxy"].dropna(); cm = d.resample("ME").last(); cm = cm[cm.index <= "2026-11-30"]
dif = cm / cm.rolling(120).mean() - 1; est, e, camb = {}, "caro", []
for f_, x in dif.items():
    n = "caro" if x >= .05 else "barato" if x <= -.05 else e
    if n != e: camb.append(f"{f_:%m-%Y} {n}")
    e = n; est[f_] = e
print("cambios del dólar:", camb, "hoy", e, f"{100 * dif.iloc[-1]:.1f} %")
est = pd.Series(est); dolar = [est[est.index < pd.Timestamp(w)].iloc[-1] if (est.index < pd.Timestamp(w)).any() else "caro" for w in sem]
parte = {"S&P 500": lambda t: 0.0, "ACWI": lambda t: 1.0, "mitad": lambda t: .5, "dólar": lambda t: 1.0 if dolar[t] == "caro" else 0.0, "dólar suave": lambda t: .5 if dolar[t] == "caro" else 0.0, "al revés": lambda t: 0.0 if dolar[t] == "caro" else 1.0}
def corre(ini, op, capital=10000.0, k=0):
    i = next(q for q, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = len(sem) - k; v = [w.date() for w in sem[i:n]]
    rend = [{q: RD[q][t + k] for q in RD} for t in range(i, n)]; x = [0.0, 0.0]; ent = []
    def dentro(t, c, h):
        if t: x[0] *= 1 + us[i + t + k]; x[1] *= 1 + ac[i + t + k]
        m = c.x["index"] - sum(x)
        if m > 1e-6: p = parte[op](i + t); x[0] += m * (1 - p); x[1] += m * p; ent.append((v[t], m, p))
        elif sum(x) > 0: q = c.x["index"] / sum(x); x[0] *= q; x[1] *= q
        assert abs(sum(x) - c.x["index"]) < 1e-3
        if t + 1 < len(v): rend[t + 1]["index"] = (x[0] * us[i + t + k + 1] + x[1] * ac[i + t + k + 1]) / sum(x) if sum(x) > 1e-9 else us[i + t + k + 1]
    r = Z.simular(v, T.EC[i:n], T.punt_n[i:n], T.AV0[i:n], rend, capital, 0.0, dentro, sobre=T.SO[i:n]); return Z.resultado(v, r), ent
# controles
for ini in T.INI:
    a, b = T.corre(ini)[0], corre(ini, "S&P 500")[0]; print("control", ini, a, b, [int(np.sum(~np.isfinite(q))) for q in (us, ac)], T.EC.shape, len(sem))
g0 = RD["index"]; RD["index"] = ac; z0 = [T.corre(i)[0]["anual"] for i in T.INI]; RD["index"] = g0
print('control ACWI', z0, [corre(i, 'ACWI')[0]['anual'] for i in T.INI])
r1 = T.corre("1998-01-02"); v = r1[2]; h1 = r1[1]["hechos"]
i = next(q for q, w in enumerate(sem) if w >= pd.Timestamp("1998-01-02"))
rend = [{q: RD[q][t] for q in RD} for t in range(i, len(sem))]
for t in range(1, len(rend)): rend[t]["index"] = rend[t]["index"] * (1 + 1e-15)
r2 = Z.simular(v, T.EC[i:], T.punt_n[i:], T.AV0[i:], rend, 10000.0, 0.0, sobre=T.SO[i:]); h2 = r2["hechos"]
for t, (a, b) in enumerate(zip(h1, h2)):
    if [q for q, _ in a] != [q for q, _ in b]: print("DISTINTO", v[t], [(q, repr(float(m))) for q, m in a], [(q, repr(float(m))) for q, m in b], "ecy", T.EC[i + t], "puntos", T.punt_n[i + t])
print("cuántos primeros viernes con venta:", [(str(v[t]), [(q, round(float(m), 6)) for q, m in a if "aport" not in q]) for t, a in enumerate(h1) if any("aport" not in q for q, _ in a)][-14:])
import random
for s in range(12):
    random.seed(s); rr = [{q: x * (1 + random.uniform(-1e-9, 1e-9)) for q, x in d.items()} for d in rend]
    z = Z.resultado(v, Z.simular(v, T.EC[i:], T.punt_n[i:], T.AV0[i:], rr, 10000.0, 0.0, sobre=T.SO[i:])); print("ruido", s, round(z["anual"], 4), round(z["caida"], 3), z["mov"])
