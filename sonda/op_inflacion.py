"""¿Añadir un segundo aviso de venta (inflación de EE. UU. alta y S&P 500 bajo su media)? Con las reglas vigentes. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
    import op_tabla as T
import numpy as np, pandas as pd
o, Z, S, sem = T.o, T.Z, T.S, T.sem; INI = T.INI
ip = o.FR["CPIAUCSL"].dropna().copy(); ip.index = pd.to_datetime(ip.index); ip = ip.asfreq("MS").interpolate(limit_area="inside"); yo = (ip / ip.shift(12) - 1) * 100
pub = yo.copy(); pub.index = pub.index + pd.Timedelta(days=48); inf = pub.resample("D").last().ffill().reindex(S.index, method="ffill").values
BA = S["bajo40"].values.astype(bool); av = lambda u: T.AV0 | ((inf >= u) & BA)
print("HOY: inflación", f"{yo.dropna().index[-1]:%m-%Y} {yo.dropna().iloc[-1]:.2f}", "bajo la media", BA[-1])
def rachas(m): return [f"{g.index[0]:%m-%Y}/{g.index[-1]:%m-%Y}" for _, g in (lambda s: s[s].groupby((~s).cumsum()[s]))(pd.Series(m, index=S.index))]
print("inflación ≥ 5 publicada:", rachas(inf >= 5), "≥ 4:", rachas(inf >= 4))
def linea(n, k=0, **q):
    print(f"{n:<44}", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in (T.corre(i, k=k, **q)[0] for i in INI)), flush=True)
for f in ("dólar", "barato"):
    for u in (99, 3, 4, 5, 6, 7, 8): linea(f"fondo {f}, inflación ≥ {u}", aviso=av(u), fondo=f)
print("MEDIA de mirar 0-3 semanas después")
for u in (99, 4, 5, 6): print("  ", u, " | ".join(f"{np.mean([T.corre(i, aviso=av(u), k=k)[0]['anual'] for k in range(4)]):.2f}" for i in INI))
print("INICIO en enero de cada año, diferencia con ≥ 5:", {y: round(T.corre(f"{y}-01-01", aviso=av(5))[0]["anual"] - T.corre(f"{y}-01-01")[0]["anual"], 2) for y in range(1998, 2025)})
def ind(r, v):
    ap = dict(r["flujos"][1:]); s, out = 1.0, [1.0]
    for t in range(1, len(v)): s *= (r["serie"][t] - ap.get(v[t], 0.0)) / r["serie"][t - 1]; out.append(s)
    return pd.Series(out, index=pd.to_datetime(v))
for ini in ("1998-01-02", "2015-01-02"):
    (_, a, v), (_, b, _) = T.corre(ini), T.corre(ini, aviso=av(5)); X = pd.DataFrame({"sin": ind(a, v), "con": ind(b, v)}); q = X.resample("YE").last(); q = (q / q.shift(1).fillna(1) - 1) * 100
    print("AÑOS", ini[:4], {y.year: [round(float(z), 1) for z in l] for y, l in q.iterrows() if abs(l.iloc[0] - l.iloc[1]) > .05})
    for n, r in (("sin", a), ("con", b)): print("  ", n, [(f"{d:%d-%m-%Y}", w) for d, h in zip(v, r["hechos"]) for w, _ in h if w.startswith(("venta", "vuelta"))])
# --- años no usados: bolsa o letras de EE. UU., mensual, con todas las reglas (ECY incluido) y sin puntuación
sh0 = T.sh.copy()
def con(u, solo=False):
    m = yo.set_axis(pd.to_datetime(yo.index).to_period("M").to_timestamp()); ix = sh0.index.union(m.dropna().index); s = sh0.reindex(ix).fillna(0) * (0 if solo else 1); s[m.reindex(ix) >= u] = 1.0; return s
for a, b in (("1960", "1997"), ("1960", "1969"), ("1968", "1982"), ("1983", "1997"), ("1998", "2026"), ("1960", "2026")):
    out = {"sin vender nunca": T.larga(a, b, False)}
    T.sh = sh0; out["reglas"] = T.larga(a, b, True)
    for u in (4, 5, 6, 8): T.sh = con(u); out[f"+ inflación {u}"] = T.larga(a, b, True)
    T.sh = sh0; print("LARGA", a, b, out)
# --- cada venta por inflación, una a una (solo S&P 500 y letras, sin ECY): fuera desde que salta hasta que la bolsa vuelve sobre su media
def episodios(u):
    m = yo.set_axis(pd.to_datetime(yo.index).to_period("M").to_timestamp()); d, r = [], None
    for w in T.fr["1960":].index:
        p1, p2 = w - pd.DateOffset(months=1), w - pd.DateOffset(months=2); bj = T.Pm.get(p1, np.nan) < T.m10.get(p1, np.nan); paro = sh0.get(p2, 0) >= .5; alta = m.get(p2, 0) >= u
        if r is None and bj and alta and not paro: r = [w, 1.0, 1.0]
        elif r is not None and not bj: d.append((f"{r[0]:%m-%Y}", f"{w:%m-%Y}", round(100 * (r[1] / r[2] - 1), 1))); r = None
        if r is not None: r[1] *= 1 + T.fr.at[w, "m"]; r[2] *= 1 + T.fr.at[w, "rf"]
    return d
for u in (4, 5): e = episodios(u); print(f"EPISODIOS ≥ {u} sin aviso de paro (bolsa menos letras mientras fuera; negativo = acierto):", e, "aciertos", sum(1 for x in e if x[2] < 0), "de", len(e), "media", round(np.mean([x[2] for x in e]), 1))
