"""Comprobación 5: crédito con high yield (HYG/IEF) frente a Baa, misma regla (media de 40 semanas)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
ADJ = {t: g.set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna() for t, g in df.groupby("ticker")}
FIN = ADJ["SPY"].index[-1] - pd.Timedelta(days=7)
spy = ADJ["SPY"][ADJ["SPY"].index <= FIN]
baa = dg.fred("BAA10Y").resample("W-FRI").last().dropna()
ratio = (ADJ["HYG"] / ADJ["IEF"]).dropna()
A = (baa > baa.rolling(40).mean())
B = (ratio < ratio.rolling(40).mean())
ini = ratio.index[40]
idx = spy.index[spy.index >= ini]
A, B = A.reindex(idx).ffill().astype(bool), B.reindex(idx).ffill().astype(bool)
fwd = {h: (spy.shift(-h) / spy - 1).reindex(idx) for h in (13, 26, 52)}
def t(m):
    out = {"semanas": int(m.sum())}
    for h in fwd:
        x = fwd[h][m].dropna(); out[f"f{h}"] = round(100 * x.mean(), 1); out[f"neg{h}_%"] = round(100 * (x < 0).mean(), 0)
    return out
OUT = {"desde": str(idx[0].date()), "todas": t(pd.Series(True, index=idx))}
for nom, m in (("Baa empeorando", A), ("Baa tranquilo", ~A), ("HY empeorando (HYG/IEF bajo su media)", B), ("HY tranquilo", ~B),
               ("Cualquiera empeorando", A | B), ("Los dos tranquilos", ~(A | B)), ("Los dos empeorando", A & B),
               ("Solo HY empeorando (Baa tranquilo)", B & ~A), ("Solo Baa empeorando", A & ~B)):
    OUT[nom] = t(m)
# filtro práctico: S&P 500 en liquidez cuando el crédito empeora
r = spy.pct_change().reindex(idx); tb = dg.fred("DTB3").resample("W-FRI").last().ffill().reindex(idx).fillna(0) / 100 * 7 / 360
def est(m):
    rr = np.where(m.shift(1).fillna(False), tb, r); rr = pd.Series(rr, index=idx).dropna(); v = (1 + rr).cumprod(); a = len(rr) / 52.18
    return {"cagr": round(100 * (v.iloc[-1] ** (1 / a) - 1), 2), "max_caida": round(100 * (v / v.cummax() - 1).min(), 1)}
OUT["filtro_SP500"] = {"comprar y mantener": est(pd.Series(False, index=idx)), "fuera si Baa empeora": est(A),
                       "fuera si HY empeora": est(B), "fuera si cualquiera empeora": est(A | B)}
# primeras señales antes de las caídas
for nom, m in (("Baa", A), ("HY", B)):
    on = m & ~m.shift(1).fillna(False)
    OUT[f"avisos_{nom}"] = [str(d.date()) for d in on[on].index]
OUT["hoy"] = {"Baa empeorando": bool(A.iloc[-1]), "HY empeorando": bool(B.iloc[-1])}
json.dump(OUT, open("sonda/retro5.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
