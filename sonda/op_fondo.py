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
    a, b = T.corre(ini)[0], corre(ini, "S&P 500")[0]; assert abs(a["anual"] - b["anual"]) < 1e-6 and a["mov"] == b["mov"]
g0 = RD["index"]; RD["index"] = ac; z0 = [T.corre(i)[0]["anual"] for i in T.INI]; RD["index"] = g0
assert all(abs(q - corre(i, "ACWI")[0]["anual"]) < 1e-6 for q, i in zip(z0, T.INI)); print("CONTROLES: bien")
for cap in (10000.0, 100000.0):
    for op in parte: print(f"FONDO {cap:.0f} {op:<12}", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} {z['final']:.0f}" for z in (corre(i, op, cap)[0] for i in T.INI)), flush=True)
print("MEDIA de mirar 0-3 semanas después"); 
for op in parte: print(f"  {op:<12}", " | ".join(f"{np.mean([corre(i, op, k=k)[0]['anual'] for k in range(4)]):.2f}" for i in T.INI))
print("INICIO en enero de cada año: anual")
for y in range(1998, 2024): print(" ", y, " ".join(f"{op} {corre(f'{y}-01-01', op)[0]['anual']:.2f}" for op in parte))
for i in ("1998-01-02", "2015-01-02"):
    z, e_ = corre(i, "dólar"); print("ENTRADAS", i[:4], [(f"{a:%m-%Y}", round(m), "ACWI" if p else "S&P") for a, m, p in e_ if m > 1500], "aportaciones pequeñas", sum(1 for q in e_ if q[1] <= 1500), "a ACWI", sum(1 for q in e_ if q[1] <= 1500 and q[2]))
