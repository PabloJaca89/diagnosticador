"""Comprobación 16: umbral relativo (salidas de al menos el 0,10 % / 0,15 % / 0,20 % del patrimonio en bolsa de los fondos)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
fq = (dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000)
tq = (dg.fred("BOGZ1LM653064100Q").add(dg.fred("BOGZ1LM563064100Q"), fill_value=0) / 1000)
fq.index = fq.index + pd.offsets.QuarterEnd(0); tq.index = tq.index + pd.offsets.QuarterEnd(0)
pc = (fq / tq.shift(1) * 100).dropna()
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
def tras(fe):
    fut = spy[spy.index > fe]; p0 = spy[spy.index <= fe]
    if len(p0) == 0 or len(fut) < 26: return {}
    p0 = p0.iloc[-1]; s6 = fut.iloc[:26]
    o = {"r6m": round((s6.iloc[-1] / p0 - 1) * 100, 1), "caida_max_6m": round((s6.min() / p0 - 1) * 100, 1)}
    if len(fut) >= 52: o["r12m"] = round((fut.iloc[51] / p0 - 1) * 100, 1)
    return o
out = {}
for u in (0.10, 0.15, 0.20):
    casos = [{"trim": f"{f:%m-%Y}", "salida": round(float(fq[f]), 1), "pct": round(float(pc[f]), 3), **tras(f + pd.Timedelta(days=72))}
             for f in pc.index if f >= pd.Timestamp("1993-03-31") and pc[f] <= -u]
    v = [c for c in casos if "r6m" in c]
    out[str(u)] = {"n": len(v), "r6m": round(np.mean([c["r6m"] for c in v]), 1), "r12m": round(np.mean([c["r12m"] for c in v if "r12m" in c]), 1),
                   "caidas_10": int(sum(c["caida_max_6m"] <= -10 for c in v)), "peor": min(c["caida_max_6m"] for c in v), "casos": casos}
json.dump(out, open("sonda/retro16.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(out, indent=1, ensure_ascii=False, default=float))
