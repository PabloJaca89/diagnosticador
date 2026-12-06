"""Comprobación 8: ¿hay VIX a 3 meses antes de 2009 (VXV) para ver 2008 con la regla de estrés extremo?"""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
res = {}
for n in ["VIX3M", "VXV"]:
    try:
        s = dg.cboe_indice(n); res[n] = [str(s.index[0].date()), str(s.index[-1].date()), len(s)]
    except Exception as ex:
        res[n] = f"error: {ex}"
v3 = None
for n in ["VXV", "VIX3M"]:
    try:
        s = dg.cboe_indice(n)
        v3 = s if v3 is None else pd.concat([v3, s[s.index > v3.index[-1]]]) if s.index[0] > v3.index[0] else s
    except Exception:
        pass
if v3 is not None and v3.index[0] < pd.Timestamp("2009-01-01"):
    df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
    spy_w = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
    baa = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
    vix = dg.cboe_indice("VIX")
    rv = (vix.resample("W-FRI").last() / v3.resample("W-FRI").last()).dropna()
    idx = spy_w.index.intersection(baa.index).intersection(rv.index)
    idx = idx[idx < pd.Timestamp("2009-09-18")]
    ext = ((baa > baa.shift(13)) & (rv > 1)).reindex(idx).fillna(False)
    filas = []
    for w in idx[ext.values]:
        p0 = spy_w.loc[w]; fut = spy_w[spy_w.index > w]
        f = {"semana": str(w.date())}
        for k, nm in [(13, "r3m"), (52, "r12m")]:
            f[nm] = round((fut.iloc[k - 1] / p0 - 1) * 100, 1) if len(fut) >= k else None
        f["caida_max_12m"] = round((fut.iloc[:52].min() / p0 - 1) * 100, 1)
        filas.append(f)
    res["antes_2009"] = {"desde": str(idx[0].date()), "semanas": filas}
json.dump(res, open("sonda/retro8.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
