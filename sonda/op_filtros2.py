"""Filtros para el aviso por inflación. La lista está fijada antes de ver resultados; se comparan en 1927-1997 y luego se mira 1998-2026. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
    import op_tabla as T
import numpy as np, pandas as pd
o, S = T.o, T.S; INI = T.INI
print("columnas Shiller", list(o.SH.columns), o.SH.index[0], o.SH.index[-1])
f = o.FR["CPIAUCSL"].dropna().copy(); f.index = pd.to_datetime(f.index).to_period("M").to_timestamp()
c = next((x for x in o.SH.columns if str(x).upper() in ("CPI", "IPC")), None)
if c:
    v = o.SH[c].dropna().copy(); v.index = pd.to_datetime(v.index).to_period("M").to_timestamp(); v = v[v.index < f.index[0]]; f = pd.concat([v * f.iloc[0] / v.iloc[-1], f])
ip = f[~f.index.duplicated()].asfreq("MS").interpolate(limit_area="inside")
y = (ip / ip.shift(12) - 1) * 100; s6 = ((ip / ip.shift(6)) ** 2 - 1) * 100; md, sd = y.rolling(120).mean(), y.rolling(120).std(); m60 = y.rolling(60).max()
FIL = {}
for h in (3, 4, 5, 6, 7, 8, 9, 12):
    for a in (2, 2.5, 3, 3.5, 4): FIL[f"sube {a} puntos en {h} meses"] = y - y.shift(h) >= a
sh0 = T.sh.copy(); Pm, m10, fr = T.Pm, T.m10, T.fr
def episodios(m, a, b, seguidos=1):
    d, r, n = [], None, 0
    for w in fr[a:b].index:
        p1, p2 = w - pd.DateOffset(months=1), w - pd.DateOffset(months=2); bj = Pm.get(p1, np.nan) < m10.get(p1, np.nan); n = n + 1 if bj else 0
        if r is None and n >= seguidos and bool(m.get(p2, False)) and not sh0.get(p2, 0) >= .5: r = [w, 1.0, 1.0]
        elif r is not None and not bj: d.append((f"{r[0]:%m-%Y}", f"{w:%m-%Y}", 100 * (r[1] / r[2] - 1))); r = None
        if r is not None: r[1] *= 1 + fr.at[w, "m"]; r[2] *= 1 + fr.at[w, "rf"]
    if r is not None: d.append((f"{r[0]:%m-%Y}", "sigue", 100 * (r[1] / r[2] - 1)))
    return d
def res(e): return f"{sum(1 for x in e if x[2] < 0):>2}/{len(e):<2} suma {-sum(x[2] for x in e):6.1f}"
sg = lambda n: 2 if "2 meses seguidos" in n else 1
print("CONTROL salir siempre que baja de su media:", {f"{a}-{b}": res(episodios(pd.Series(True, index=ip.index), a, b)) for a, b in (("1927", "1959"), ("1960", "1997"), ("1998", "2026"))})
print("ACIERTOS / veces y puntos ganados frente a no salir")
for n, m in FIL.items(): print(f"{n:<44}", " | ".join(f"{a}-{b} " + res(episodios(m, a, b, sg(n))) for a, b in (("1927", "1959"), ("1960", "1997"), ("1998", "2026"))), flush=True)
def larga(m, a, b):
    ix = sh0.index.union(m.index); s = sh0.reindex(ix).fillna(0); s[m.reindex(ix).fillna(False).astype(bool)] = 1.0; T.sh = s
    try: return T.larga(a, b, True)
    finally: T.sh = sh0
print("TODAS LAS REGLAS, bolsa o letras. Sin aviso nuevo:", {f"{a}-{b}": T.larga(a, b, True) for a, b in (("1960", "1997"), ("1968", "1982"), ("1983", "1997"))})
for n, m in FIL.items():
    if sg(n) == 1: print(f"{n:<44}", " | ".join(larga(m, a, b) for a, b in (("1960", "1997"), ("1968", "1982"), ("1983", "1997"))), flush=True)
BA = S["bajo40"].values.astype(bool)
def sem(m): x = m.astype(float).copy(); x.index = x.index + pd.Timedelta(days=48); return x.resample("D").last().ffill().reindex(S.index, method="ffill").fillna(0).values > 0
print("ESTRATEGIA 1998-2026"); base = [T.corre(i)[0] for i in INI]; print("hoy", [(round(z["anual"], 2), z["mov"]) for z in base])
for n, m in FIL.items(): print(f"{n:<34}", " | ".join(f"{z['anual'] - q['anual']:+.2f} m{z['mov'] - q['mov']:+d}" for z, q in zip((T.corre(i, aviso=T.AV0 | (sem(m) & BA))[0] for i in INI), base)), flush=True)
def ind(r, v):
    ap = dict(r["flujos"][1:]); s, out = 1.0, [1.0]
    for t in range(1, len(v)): s *= (r["serie"][t] - ap.get(v[t], 0.0)) / r["serie"][t - 1]; out.append(s)
    return pd.Series(out, index=pd.to_datetime(v))
(_, a0, v0) = T.corre("1998-01-02")
for n in ("sube 3 puntos en 6 meses", "sube 2.5 puntos en 6 meses", "sube 3.5 puntos en 6 meses", "sube 4 puntos en 12 meses"):
    print("DETALLE", n, [(a, b, round(float(-x), 1)) for a, b, x in episodios(FIL[n], "1927", "2026")])
    _, r, v = T.corre("1998-01-02", aviso=T.AV0 | (sem(FIL[n]) & BA)); X = pd.DataFrame({"sin": ind(a0, v0), "con": ind(r, v)}); q = X.resample("YE").last(); q = (q / q.shift(1).fillna(1) - 1) * 100
    print("   años", {d.year: [round(float(z), 1) for z in l] for d, l in q.iterrows() if abs(l.iloc[0] - l.iloc[1]) > .05}, "órdenes", [(f"{d:%d-%m-%Y}", w) for d, h in zip(v, r["hechos"]) for w, _ in h if d.year in (2021, 2022, 2023) and not w.startswith("aportación")])
print("subida en 6 meses 2021-2023:", {f"{d:%m-%Y}": round(float(z), 2) for d, z in (y - y.shift(6))["2021":"2023-03"].items()}, "hoy", round(float((y - y.shift(6)).dropna().iloc[-1]), 2))
