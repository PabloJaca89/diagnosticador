"""Capitulación a largo (percentiles desde 1993): episodios y qué pasó después. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np
W = o.W; vix = o.vix_d.resample("W-FRI").last().dropna(); vix = vix[(vix.index >= W[0]) & (vix.index <= W[-1])]
d200 = (o.clo / o.clo.rolling(200).mean() - 1).dropna()
em = o.SH["ECY"].dropna().copy(); em = em[em.index >= "1993-01-01"]; em.index = pd.to_datetime(em.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
def pc(s, w):
    x = s[s.index <= w]; return 100 * float((x <= x.iloc[-1]).mean())
w0 = [w for w in W if w >= d200.index[52]]
sen = pd.Series({w: (100 - pc(em, w) + 100 - pc(vix, w) + pc(d200, w)) / 3 for w in w0})
act = sen < 20; adj = o.adj
print("semanas", int(act.sum()), "de", len(act), "desde", w0[0].date())
for hueco in (13, 26, 52, 104):
    ep = [w for i, w in enumerate(act.index) if act.iloc[i] and not act.iloc[max(0, i - hueco):i].any()]
    r = []
    for w in ep:
        k = adj.index.get_loc(w); f = lambda n: 100 * (adj.iloc[k + n] / adj.iloc[k] - 1) if k + n < len(adj) else None
        r.append((f"{w:%d-%m-%Y}", *[None if f(n) is None else round(f(n), 1) for n in (52, 156, 260)], round(100 * (o.clo.iloc[k:k + 104].min() / o.clo.iloc[k] - 1), 1)))
    print("separados", hueco, "semanas:", len(ep)); [print("   ", x) for x in r]
base = lambda n: (adj.shift(-n) / adj - 1).dropna()
for n in (52, 156, 260):
    b = base(n); print(n, "cualquier semana: media", round(100 * b.mean(), 1), "en positivo", round(100 * (b > 0).mean(), 1)); s = b.reindex(act.index[act]).dropna(); print("   con señal: media", round(100 * s.mean(), 1), "en positivo", round(100 * (s > 0).mean(), 1), "semanas", len(s))
