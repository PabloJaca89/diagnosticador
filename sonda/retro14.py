"""Comprobación 14: umbral de 20 mil M$ ajustado por inflación (dólares de hoy, IPC CPIAUCSL)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
fq = (dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000)
tq = (dg.fred("BOGZ1LM653064100Q").add(dg.fred("BOGZ1LM563064100Q"), fill_value=0) / 1000)
fq.index = fq.index + pd.offsets.QuarterEnd(0); tq.index = tq.index + pd.offsets.QuarterEnd(0)
ipc = dg.fred("CPIAUCSL").resample("QE").mean()
fac = float(ipc.iloc[-1]) / ipc                                        # para pasar a dólares de hoy
real = (fq * fac.reindex(fq.index)).dropna()
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
def tras(fe):
    fut = spy[spy.index > fe]; p0 = spy[spy.index <= fe]
    if len(p0) == 0 or len(fut) < 26: return {}
    p0 = p0.iloc[-1]; s6 = fut.iloc[:26]
    o = {"r6m": round((s6.iloc[-1] / p0 - 1) * 100, 1), "caida_max_6m": round((s6.min() / p0 - 1) * 100, 1)}
    if len(fut) >= 52: o["r12m"] = round((fut.iloc[51] / p0 - 1) * 100, 1)
    return o
filas = []
for f in real.index:
    if f < pd.Timestamp("1993-03-31"): continue
    if real[f] <= -20 or fq[f] <= -20:
        pub = f + pd.Timedelta(days=72)
        filas.append({"trim": f"{f:%m-%Y}", "nominal": round(float(fq[f]), 1), "real_hoy": round(float(real[f]), 1),
                      "20_hoy_en_dolares_de_entonces": round(20 / float(fac[f]), 1), "20_pct_patrimonio": round(20 / float(tq.shift(1)[f]) * 100, 2),
                      "salta_nominal": bool(fq[f] <= -20), "salta_real": bool(real[f] <= -20), "desde_pub": tras(pub)})
def res_(lst):
    v = [x["desde_pub"] for x in lst if x["desde_pub"]]
    return {"n": len(v), "r6m": round(np.mean([a["r6m"] for a in v]), 1), "r12m": round(np.mean([a["r12m"] for a in v if "r12m" in a]), 1),
            "caidas_10": int(sum(a["caida_max_6m"] <= -10 for a in v)), "peor": min(a["caida_max_6m"] for a in v)}
out = {"ipc_ultimo": str(ipc.index[-1].date()), "filas": filas,
       "nominal": res_([x for x in filas if x["salta_nominal"]]), "real": res_([x for x in filas if x["salta_real"]])}
json.dump(out, open("sonda/retro14.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(out, indent=1, ensure_ascii=False, default=float))
