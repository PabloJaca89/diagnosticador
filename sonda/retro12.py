"""Comprobación 12: flujos del SPY (participaciones en circulación diarias de State Street, gratis) como estimación diaria de salidas de dinero.
Reglas fijadas antes de mirar: flujo = cambio de participaciones x NAV; en % del patrimonio. Señal = suma de 4 semanas en el peor 5 % / 2 %
de su historia hasta esa fecha (sin mirar el futuro). Se mide desde el viernes de la señal. Episodios separados por 13 semanas."""
import importlib.util, io, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
r = dg.get("https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-spy.xlsx", timeout=(10, 90))
x = pd.read_excel(io.BytesIO(r.content), header=None)
fila = x.index[x.iloc[:, 0].astype(str).str.strip() == "Date"][0]
d = x.iloc[fila + 1:, :4]; d.columns = ["f", "nav", "sh", "tna"]
d["f"] = pd.to_datetime(d["f"], format="%d-%b-%Y", errors="coerce")
d = d.dropna(subset=["f"]).set_index("f").sort_index().apply(pd.to_numeric, errors="coerce").dropna()
res = {"desde": str(d.index[0].date()), "hasta": str(d.index[-1].date()), "n": len(d)}
flujo = (d["sh"].diff() * d["nav"]).dropna()                       # $ diarios
w = pd.DataFrame({"flujo": flujo.resample("W-FRI").sum() / 1e9, "tna": d["tna"].resample("W-FRI").last() / 1e9}).dropna()
w["f4"] = w["flujo"].rolling(4).sum()
w["p4"] = w["f4"] / w["tna"].shift(4) * 100
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
def tras(fe):
    fut = spy[spy.index > fe]; p0 = spy[spy.index <= fe]
    if len(p0) == 0 or len(fut) < 26: return None
    p0 = p0.iloc[-1]; s6 = fut.iloc[:26]
    o = {"r6m": round((s6.iloc[-1] / p0 - 1) * 100, 1), "caida_max_6m": round((s6.min() / p0 - 1) * 100, 1)}
    if len(fut) >= 52: o["r12m"] = round((fut.iloc[51] / p0 - 1) * 100, 1)
    return o
base = [tras(f) for f in w.index[52:]]; base = [b for b in base if b]
res["base"] = {"n": len(base), "r6m": round(np.mean([b["r6m"] for b in base]), 1), "caida10_pct": round(100 * np.mean([b["caida_max_6m"] <= -10 for b in base]), 1),
               "r12m": round(np.mean([b["r12m"] for b in base if "r12m" in b]), 1)}
for q in (5, 2):
    sen = []
    for i in range(104, len(w)):
        hist = w["p4"].iloc[:i + 1].dropna()
        if w["p4"].iloc[i] <= np.percentile(hist, q):
            sen.append(w.index[i])
    ep = []
    for f in sen:
        if not ep or (f - ep[-1]).days > 91: ep.append(f)
    filas = []
    for f in ep:
        t = tras(f)
        filas.append({"semana": str(f.date()), "salida_4s_mm": round(float(w.loc[f, "f4"]), 1), "pct": round(float(w.loc[f, "p4"]), 2), **(t or {})})
    v = [a for a in filas if "r6m" in a]
    res[f"peor_{q}pct"] = {"episodios": filas, "n": len(v),
        "r6m": round(np.mean([a["r6m"] for a in v]), 1) if v else None,
        "con_caida_10_en_6m": int(sum(a["caida_max_6m"] <= -10 for a in v)),
        "r12m": round(np.mean([a["r12m"] for a in v if "r12m" in a]), 1) if v else None}
# ¿se parece a los flujos trimestrales de la Fed (fondos + ETF)?
try:
    z = (dg.fred("BOGZ1FA653064100Q").add(dg.fred("BOGZ1FA563064100Q"), fill_value=0) / 4 / 1000)
    z.index = z.index + pd.offsets.QuarterEnd(0)
    sq = w["flujo"].resample("QE").sum()
    j = pd.concat([z, sq], axis=1).dropna()
    res["correlacion_con_Z1_trimestral"] = round(float(j.corr().iloc[0, 1]), 2)
except Exception as ex:
    res["correlacion_con_Z1_trimestral"] = str(ex)[:80]
res["ultimas_8_semanas"] = [[str(i.date()), round(float(a), 1)] for i, a in w["flujo"].iloc[-8:].items()]
json.dump(res, open("sonda/retro12.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
