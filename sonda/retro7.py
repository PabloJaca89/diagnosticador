"""Comprobación 7: estrés de crédito extremo (Baa sube en 13 semanas y VIX/VIX3M > 1) — ¿alguna vez fue señal de venta?"""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
spy = df[df.ticker == "SPY"].set_index("fecha").sort_index()["adj"].astype(float)
spy_w = spy.resample("W-FRI").last().dropna()
baa = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
vix = dg.cboe_indice("VIX"); vix3 = dg.cboe_indice("VIX3M")
rv = (vix.resample("W-FRI").last() / vix3.resample("W-FRI").last()).dropna()
idx = spy_w.index.intersection(baa.index).intersection(rv.index)
ext = ((baa > baa.shift(13)) & (rv > 1)).reindex(idx).fillna(False)
semanas = [w for w in idx if ext.loc[w]]
def fwd(w, k):
    p0 = spy_w.loc[w]; fut = spy_w[spy_w.index > w]
    if len(fut) < k: return None, None
    seg = fut.iloc[:k]
    return round((seg.iloc[-1] / p0 - 1) * 100, 1), round((seg.min() / p0 - 1) * 100, 1)
filas = []
for w in semanas:
    r1, _ = fwd(w, 4); r3, _ = fwd(w, 13); r6, _ = fwd(w, 26); r12, dd12 = fwd(w, 52)
    filas.append({"semana": str(w.date()), "r1m": r1, "r3m": r3, "r6m": r6, "r12m": r12, "caida_max_12m": dd12})
# episodios: semanas separadas por menos de 9 semanas
ep = []
for f in filas:
    w = pd.Timestamp(f["semana"])
    if ep and (w - pd.Timestamp(ep[-1]["fin"])).days <= 63:
        ep[-1]["fin"] = f["semana"]; ep[-1]["n"] += 1; ep[-1]["sem"].append(f)
    else:
        ep.append({"inicio": f["semana"], "fin": f["semana"], "n": 1, "sem": [f]})
res = {"desde": str(idx[0].date()), "hasta": str(idx[-1].date()), "n_semanas": len(filas), "episodios": []}
for e in ep:
    s = e["sem"]; v12 = [x["r12m"] for x in s if x["r12m"] is not None]
    res["episodios"].append({"inicio": e["inicio"], "fin": e["fin"], "semanas": e["n"],
        "primera_r3m": s[0]["r3m"], "primera_r12m": s[0]["r12m"], "primera_caida_max_12m": s[0]["caida_max_12m"],
        "r12m_media": round(np.mean(v12), 1) if v12 else None, "r12m_min": min(v12) if v12 else None,
        "caida_max_12m_peor": min([x["caida_max_12m"] for x in s if x["caida_max_12m"] is not None], default=None)})
todos = [x["r12m"] for x in filas if x["r12m"] is not None]
res["r12m_media"] = round(np.mean(todos), 1); res["neg_12m"] = sum(1 for x in todos if x < 0)
res["semanas_neg"] = [x for x in filas if x["r12m"] is not None and x["r12m"] < 0]
base = [fwd(w, 52)[0] for w in idx[idx >= idx[0]] if fwd(w, 52)[0] is not None]
res["base_r12m_media"] = round(np.mean(base), 1); res["base_neg_pct"] = round(100 * np.mean([b < 0 for b in base]), 1)
json.dump(res, open("sonda/retro7.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
