"""Comprobación 15: umbral de 20 mil M$ fijado en un año base y actualizado con la inflación hacia delante (umbral_t = 20 x IPC_t / IPC_base)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
fq = (dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000)
fq.index = fq.index + pd.offsets.QuarterEnd(0)
ipc = dg.fred("CPIAUCSL").resample("QE").mean()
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
for base in ["1993-03-31", "2002-09-30", "2018-12-31"]:
    b = pd.Timestamp(base); ib = float(ipc[ipc.index <= b].iloc[-1])
    um = 20 * ipc / ib
    casos = []
    for f in fq.index:
        if f < pd.Timestamp("1993-03-31") or f not in um.index: continue
        if fq[f] <= -float(um[f]):
            casos.append({"trim": f"{f:%m-%Y}", "salida": round(float(fq[f]), 1), "umbral": round(float(um[f]), 1), **tras(f + pd.Timedelta(days=72))})
    v = [c for c in casos if "r6m" in c]
    out[base] = {"umbral_hoy": round(float(um.iloc[-1]), 1), "casos": casos, "n": len(v),
                 "r6m": round(np.mean([c["r6m"] for c in v]), 1), "r12m": round(np.mean([c["r12m"] for c in v if "r12m" in c]), 1),
                 "caidas_10": int(sum(c["caida_max_6m"] <= -10 for c in v)), "peor": min(c["caida_max_6m"] for c in v)}
json.dump(out, open("sonda/retro15.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(out, indent=1, ensure_ascii=False, default=float))
