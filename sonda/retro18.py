"""Comprobación 18: cada señal de entrada del S&P 500 por separado (1998–2026), con las reglas tal cual están en la web.
Para cada semana se calcula si cada señal estaba activa (en las últimas 13 semanas), con los datos conocidos hasta esa semana.
Se mide la rentabilidad del S&P 500 (con dividendos) a 6, 12 y 36 meses y el % de años negativos, frente a una semana cualquiera,
y cuánto empeora o mejora el sistema de puntos si se quita cada señal."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
g = df[df.ticker == "SPY"].set_index("fecha").sort_index()
adj = g["adj"].astype(float).resample("W-FRI").last().dropna(); clo = g["close"].astype(float).resample("W-FRI").last().dropna()
FIN = adj.index[-1] - pd.Timedelta(days=7); adj, clo = adj[adj.index <= FIN], clo[clo.index <= FIN]
baa_w = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
ratio_w = (dg.cboe_indice("VIX").resample("W-FRI").last() / dg.cboe_indice("VIX3M").resample("W-FRI").last()).dropna()
fwd = {h: adj.shift(-h) / adj - 1 for h in (26, 52, 156)}
filas = []
for w in adj.index:
    if w < pd.Timestamp("1997-12-31"): continue
    rv = ratio_w.loc[:w]
    com = dg.puerta_comun(baa_w.loc[:w], rv if len(rv) > 40 else None)
    pu = dg.puerta_indice(clo.loc[:w], com)
    filas.append({"w": w, "ma200": bool(pu["ma200"]), "credito": bool(com["credito"]), "vix": bool(com["vix"]), "rsi": bool(pu["rsi"]),
                  "vix_disp": len(rv) > 40, "puntos": pu["puntos"], **{f"f{h}": fwd[h].get(w, np.nan) for h in fwd}})
C = pd.DataFrame(filas).set_index("w")
def res(x):
    x = x.dropna(subset=["f52"])
    if not len(x): return None
    return {"semanas": int(len(x)), "f26": round(100 * x["f26"].mean(), 1), "f52": round(100 * x["f52"].mean(), 1),
            "f156": round(100 * x["f156"].dropna().mean(), 1) if x["f156"].notna().any() else None, "neg52_%": round(100 * (x["f52"] < 0).mean(), 0)}
def episodios(col):
    ep, prev = [], 99
    for w, a in C[col].items():
        if a and prev >= 13:
            x = C.loc[w]; ep.append({"fecha": str(w.date()), "f52": None if pd.isna(x["f52"]) else round(100 * x["f52"], 1)})
        prev = 0 if a else prev + 1
    return ep
out = {"desde": str(C.index[0].date()), "base": res(C), "base_desde_2009": res(C[C["vix_disp"]])}
for col in ("ma200", "credito", "vix", "rsi"):
    sub = C[C["vix_disp"]] if col == "vix" else C
    out[col] = {"activa": res(sub[sub[col]]), "inactiva": res(sub[~sub[col]]), "episodios": episodios(col)}
def tramo(p): return 3 if p >= 6 else 2 if p >= 4 else 1 if p >= 2 else 0
pesos = {"ma200": 2, "credito": 2, "vix": 1, "rsi": 1}
out["sistema_completo_abierta"] = res(C[C["puntos"].map(tramo) >= 1])
for quitar in pesos:
    p = sum(C[k].astype(int) * v for k, v in pesos.items() if k != quitar)
    out[f"sin_{quitar}_abierta"] = res(C[p.map(tramo) >= 1])
json.dump(out, open("sonda/retro18.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(out, indent=1, ensure_ascii=False, default=float))
