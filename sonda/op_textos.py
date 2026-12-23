"""¿Son ciertas las cifras escritas a mano en el panel? Se recalculan con las señales de la simulación. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np
S, W = o.S, o.W; a = o.adj.reindex(W).ffill()
r52, r156, r26 = a.shift(-52) / a - 1, a.shift(-156) / a - 1, a.shift(-26) / a - 1
cai = pd.Series([a.iloc[k + 1:k + 53].min() / a.iloc[k] - 1 if k + 52 < len(a) else np.nan for k in range(len(a))], index=a.index)       # peor momento en los 12 meses siguientes frente a ese día
ideal = ((r52 > 0) & (r156 > 0) & (cai > -0.10)).where(r156.notna())
R = pd.DataFrame({"r26": r26, "r52": r52, "r156": r156, "cai": cai, "ideal": ideal}).reindex(S.index); T = R[R.ideal.notna()]; U = R[R.r52.notna()]
def ver(nom, m):
    x, y = T[m.reindex(T.index).fillna(False)], U[m.reindex(U.index).fillna(False)]
    print(f"{nom:<44} ideal {100 * x.ideal.astype(float).mean():.0f} % ({len(x)}) · 3 años {100 * x.r156.mean():+.0f} % | 12 meses {100 * y.r52.mean():+.1f} % · negativos {100 * (y.r52 < 0).mean():.0f} % · caídas >10 % {100 * (y.cai < -.10).mean():.0f} % · 6 meses {100 * y.r26.mean():+.0f} % · peor {100 * y.r52.min():.1f} ({len(y)})")
tod = pd.Series(True, index=S.index); p = S["compra"]
ver("cualquiera 1998-", tod); ver("cualquiera 2003-", tod & (S.index >= "2003-01-01")); ver("cualquiera 2009-", tod & (S.index >= "2009-01-01"))
for a_, b_ in ((0, 0), (0, 19), (20, 29), (30, 39), (40, 59), (60, 100)): ver(f"puntos {a_}-{b_}", (p >= a_) & (p <= b_))
for k in ("salidas", "estres_extremo", "media200", "credito_giro", "liquidez", "cap_largo", "vix_contango", "confirmacion"):
    ver(k, S[k].astype(bool))
    if k in ("estres_extremo", "vix_contango"): ver("   desde 2009", S[k].astype(bool) & (S.index >= "2009-01-01"))
liq = o.liq; nf = o.FR["NFCI"].resample("W-FRI").last().reindex(liq.index).ffill()
des = ((liq < liq.shift(13)) & (nf > nf.shift(13))).reindex(S.index).fillna(False).astype(bool); ver("liquidez desfavorable", des); ver("liquidez favorable desde 2003", S["liquidez"].astype(bool) & (S.index >= "2003-01-01"))
e = S["estres_extremo"].astype(bool); act = e[e].index; ep = [w for i, w in enumerate(S.index) if e.iloc[i] and not e.iloc[max(0, i - 4):i].any()]; print("episodios de estrés", len(ep), [f"{w:%m-%Y}" for w in ep])
sal = S["salidas"].astype(bool); tri = sorted({(w.year, w.month) for w in S.index if sal[w] and not sal.shift(1, fill_value=False)[w]}); print("empieza la señal de salidas", tri)
