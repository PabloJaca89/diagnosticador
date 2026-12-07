"""Comprobación 13: huida a la liquidez (fondos monetarios minoristas, FRED WRMFNS, semanal) como estimación de salidas de bolsa.
Regla fijada antes de mirar: crecimiento de 4 semanas en el mejor 5 % / 2 % de su historia hasta esa fecha. Episodios separados 13 semanas."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
m = dg.fred("WRMFNS")
m.index = m.index + pd.Timedelta(days=4)            # semana que termina en lunes → viernes siguiente (dato ya conocido no antes)
g4 = (m / m.shift(4) - 1) * 100
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
def tras(fe):
    fut = spy[spy.index > fe]; p0 = spy[spy.index <= fe]
    if len(p0) == 0 or len(fut) < 26: return None
    p0 = p0.iloc[-1]; s6 = fut.iloc[:26]
    o = {"r6m": round((s6.iloc[-1] / p0 - 1) * 100, 1), "caida_max_6m": round((s6.min() / p0 - 1) * 100, 1)}
    if len(fut) >= 52: o["r12m"] = round((fut.iloc[51] / p0 - 1) * 100, 1)
    return o
res = {"desde": str(m.index[0].date()), "hasta": str(m.index[-1].date())}
for q in (95, 98):
    sen = []
    for i in range(260, len(g4)):
        h = g4.iloc[:i + 1].dropna()
        if g4.index[i] >= spy.index[0] and g4.iloc[i] >= np.percentile(h, q):
            sen.append(g4.index[i])
    ep = []
    for f in sen:
        if not ep or (f - ep[-1]).days > 91: ep.append(f)
    filas = [{"semana": str(f.date()), "crec_4s": round(float(g4.loc[f]), 1), **(tras(f) or {})} for f in ep]
    v = [a for a in filas if "r6m" in a]
    res[f"mejor_{100-q}pct"] = {"episodios": filas, "n": len(v), "r6m": round(np.mean([a["r6m"] for a in v]), 1) if v else None,
        "con_caida_10_en_6m": int(sum(a["caida_max_6m"] <= -10 for a in v)),
        "r12m": round(np.mean([a["r12m"] for a in v if "r12m" in a]), 1) if v else None}
json.dump(res, open("sonda/retro13.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
