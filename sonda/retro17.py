"""Comprobación 17: apalancamiento (préstamos en margen, Fed Z.1 trimestral) y techos de mercado.
Reglas fijadas antes de mirar (percentiles con la historia hasta esa fecha; se mide desde la publicación, ~72 días tras el trimestre):
 A) EXTREMO: crecimiento interanual en el 10 % más alto de su historia.
 B) GIRO: hubo EXTREMO en los últimos 4 trimestres y el saldo cae un 10 % o más desde su máximo de 4 trimestres (desapalancamiento).
 C) GIRO SUAVE: hubo EXTREMO en los últimos 4 trimestres y el crecimiento interanual pasa a negativo.
Precio: S&P 500 mensual de Shiller (sin dividendos) desde 1953."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
deb = dg.fred("BOGZ1FL663067003Q").dropna(); deb = deb[deb.index >= "1952-01-01"]
deb.index = deb.index + pd.offsets.QuarterEnd(0)
y = (deb / deb.shift(4) - 1) * 100
sh = dg.shiller(); P = sh["P"].dropna() if "P" in sh else sh.iloc[:, 0].dropna()
P.index = pd.to_datetime(P.index) + pd.offsets.MonthEnd(0)
def tras(fe):
    fut = P[P.index > fe]; p0 = P[P.index <= fe]
    if len(p0) == 0 or len(fut) < 12: return None
    p0 = float(p0.iloc[-1])
    return {"r6m": round((fut.iloc[5] / p0 - 1) * 100, 1), "r12m": round((fut.iloc[11] / p0 - 1) * 100, 1),
            "caida_max_12m": round((fut.iloc[:12].min() / p0 - 1) * 100, 1),
            "r24m": round((fut.iloc[23] / p0 - 1) * 100, 1) if len(fut) >= 24 else None}
ext = pd.Series(False, index=y.index)
for i in range(40, len(y)):
    h = y.iloc[:i + 1].dropna()
    if len(h) > 20 and y.iloc[i] >= np.percentile(h, 90): ext.iloc[i] = True
mx4 = deb.rolling(4).max(); ext4 = ext.rolling(4, min_periods=1).max().astype(bool)
reglas = {"A_extremo": ext, "B_giro_10": ext4 & (deb / mx4 - 1 <= -0.10), "C_giro_negativo": ext4 & (y < 0)}
out = {"desde": str(deb.index[0].date()), "hasta": str(deb.index[-1].date()), "ultimo_yoy": round(float(y.iloc[-1]), 1)}
base = [tras(f + pd.Timedelta(days=72)) for f in y.index[44:]]; base = [b for b in base if b]
out["base"] = {"n": len(base), "r12m": round(np.mean([b["r12m"] for b in base]), 1), "neg12": round(100 * np.mean([b["r12m"] < 0 for b in base]), 1),
               "caida15_pct": round(100 * np.mean([b["caida_max_12m"] <= -15 for b in base]), 1)}
for nom, r in reglas.items():
    fechas = [f for f in r.index[r.values]]
    ep = []
    for f in fechas:
        if not ep or (f - ep[-1][-1]).days > 200: ep.append([f])
        else: ep[-1].append(f)
    filas = [{"inicio": f"{e[0]:%m-%Y}", "trimestres": len(e), "yoy": round(float(y[e[0]]), 1), **(tras(e[0] + pd.Timedelta(days=72)) or {})} for e in ep]
    todos = [tras(f + pd.Timedelta(days=72)) for f in fechas]; todos = [t for t in todos if t]
    out[nom] = {"episodios": filas, "trimestres_con_senal": len(todos),
                "r12m": round(np.mean([t["r12m"] for t in todos]), 1) if todos else None,
                "neg12_pct": round(100 * np.mean([t["r12m"] < 0 for t in todos]), 1) if todos else None,
                "caida15_pct": round(100 * np.mean([t["caida_max_12m"] <= -15 for t in todos]), 1) if todos else None}
json.dump(out, open("sonda/retro17.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(out, indent=1, ensure_ascii=False, default=float))
