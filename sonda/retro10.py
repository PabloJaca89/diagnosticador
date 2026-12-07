"""Comprobación 10: salidas de dinero de fondos y ETF de bolsa (Fed Z.1, trimestral) y caídas en los 6 meses siguientes."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
res = {"series": {}}
def f(sid):
    try:
        s = dg.fred(sid); res["series"][sid] = [str(s.index[0].date()), str(s.index[-1].date()), float(s.iloc[-1])]; return s
    except Exception as ex:
        res["series"][sid] = f"error {ex}"; return None
mf_f, etf_f = f("BOGZ1FA653064100Q"), f("BOGZ1FA563064100Q")      # compras netas de acciones (millones $, tasa anual)
mf_l, etf_l = f("BOGZ1LM653064100Q"), f("BOGZ1LM563064100Q")      # tenencia de acciones (valor de mercado)
flujo = mf_f.add(etf_f, fill_value=0) / 4 / 1000                 # miles de millones $ en el trimestre
tenencia = mf_l.add(etf_l, fill_value=0) / 1000
pctf = (flujo / tenencia.shift(1) * 100).dropna()                # % de lo que tenían al empezar el trimestre
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna()
def tras(fecha):
    fut = spy[spy.index > fecha]; p0 = spy[spy.index <= fecha]
    if len(p0) == 0 or len(fut) < 26: return None
    p0 = p0.iloc[-1]; s6 = fut.iloc[:26]
    o = {"r6m": round((s6.iloc[-1] / p0 - 1) * 100, 1), "caida_max_6m": round((s6.min() / p0 - 1) * 100, 1)}
    if len(fut) >= 52: o["r12m"] = round((fut.iloc[51] / p0 - 1) * 100, 1)
    return o
filas = []
for q, v in pctf.items():
    fin = q + pd.offsets.QuarterEnd(0)
    if fin < spy.index[0]: continue
    filas.append({"trimestre": f"{fin:%Y-%m}", "flujo_mm": round(float(flujo.loc[q]), 1), "pct": round(float(v), 2),
                  "desde_fin_trimestre": tras(fin), "desde_publicacion": tras(fin + pd.Timedelta(days=72))})
t = pd.DataFrame(filas)
umbral = float(np.percentile(t["pct"], 10))
res["umbral_peor_10pct"] = round(umbral, 2)
res["peores_10pct"] = [x for x in filas if x["pct"] <= umbral]
res["salidas_mayores_20mm"] = [x for x in filas if x["flujo_mm"] <= -20]
def resumen(lst, clave):
    v = [x[clave] for x in lst if x[clave]]
    if not v: return None
    return {"n": len(v), "r6m_media": round(np.mean([a["r6m"] for a in v]), 1),
            "caida_max_6m_media": round(np.mean([a["caida_max_6m"] for a in v]), 1),
            "con_caida_6m_peor_que_10pct": int(sum(a["caida_max_6m"] <= -10 for a in v)),
            "r12m_media": round(np.mean([a["r12m"] for a in v if "r12m" in a]), 1)}
for nom, lst in [("todos", filas), ("peores_10pct", res["peores_10pct"]), ("salidas_mayores_20mm", res["salidas_mayores_20mm"])]:
    res["resumen_" + nom] = {"desde_fin_trimestre": resumen(lst, "desde_fin_trimestre"), "desde_publicacion": resumen(lst, "desde_publicacion")}
json.dump(res, open("sonda/retro10.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in res.items()}, indent=1, ensure_ascii=False))
