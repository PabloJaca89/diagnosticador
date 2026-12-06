"""Sonda/comprobación 6: GEX gratuito de SqueezeMetrics (DIX.csv). Frescura y utilidad para la volatilidad."""
import importlib.util, io, json, sys
import numpy as np, pandas as pd, requests
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
OUT = {}
r = requests.get("https://squeezemetrics.com/monitor/static/DIX.csv", timeout=60, headers={"User-Agent": "diagnosticador (github actions)"})
OUT["status"] = r.status_code; OUT["tipo"] = r.headers.get("content-type"); OUT["bytes"] = len(r.content)
d = pd.read_csv(io.BytesIO(r.content), parse_dates=["date"]).set_index("date").sort_index()
OUT["columnas"] = list(d.columns); OUT["primera"] = str(d.index[0].date()); OUT["ultima"] = str(d.index[-1].date())
OUT["ultimas_filas"] = d.tail(5).reset_index().astype(str).values.tolist()
g = d["gex"]
vix = dg.cboe_indice("VIX")
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha")["adj"].astype(float).sort_index()
vixy = df[df.ticker == "VIXY"].set_index("fecha")["adj"].astype(float).sort_index()
idx = g.index.intersection(vix.index).intersection(spy.index)
g, v, s = g.reindex(idx), vix.reindex(idx), spy.reindex(idx)
ret = np.log(s).diff()
rv_f = {h: ret[::-1].rolling(h).std()[::-1].shift(-1) * np.sqrt(252) * 100 for h in (5, 20)}   # vol realizada de los próximos h días
dv = {h: v.shift(-h) - v for h in (5, 20)}
dvixy = {h: (vixy.reindex(idx).shift(-h) / vixy.reindex(idx) - 1) * 100 for h in (5, 20)}
neg = g < 0
def t(m):
    o = {"dias": int(m.sum())}
    for h in (5, 20):
        o[f"vol_real_{h}d"] = round(float(rv_f[h][m].mean()), 1)
        o[f"cambio_vix_{h}d"] = round(float(dv[h][m].mean()), 2)
        x = dvixy[h][m].dropna(); o[f"vixy_{h}d_%"] = round(float(x.mean()), 1) if len(x) else None
        o[f"vixy_{h}d_sube_%"] = round(100 * float((x > 0).mean()), 0) if len(x) else None
    return o
OUT["gex_negativa"] = t(neg); OUT["gex_positiva"] = t(~neg); OUT["todos"] = t(pd.Series(True, index=idx))
# a igualdad de VIX: VIX entre 18 y 25
mid = (v >= 18) & (v <= 25)
OUT["vix_18_25_gex_neg"] = t(neg & mid); OUT["vix_18_25_gex_pos"] = t(~neg & mid)
# primer día de gex negativa tras 10 días positiva
ep = neg & ~neg.rolling(10, min_periods=1).max().shift(1).fillna(0).astype(bool)
OUT["primer_dia_negativa"] = t(ep)
json.dump(OUT, open("sonda/retro6.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
