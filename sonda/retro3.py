"""Comprobación 3: término medio en la tendencia (Faber + momentum 12 m: 2 señales = 100 %, 1 = 50 %, 0 = liquidez)."""
import importlib.util, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
ADJ = {t: g.set_index("fecha").sort_index()["adj"].astype(float).resample("W-FRI").last().dropna() for t, g in df.groupby("ticker")}
FIN = ADJ["SPY"].index[-1] - pd.Timedelta(days=7)
tb = dg.fred("DTB3").resample("W-FRI").last().ffill(); caja_tb = (1 + tb / 100 * 7 / 360).cumprod()
bil = ADJ["BIL"][ADJ["BIL"].index <= FIN]
caja = pd.concat([caja_tb[caja_tb.index < bil.index[0]] / caja_tb.asof(bil.index[0]) * bil.iloc[0], bil]).sort_index()
caja = caja[~caja.index.duplicated()]
M = {t: s[s.index <= FIN].resample("ME").last() for t, s in ADJ.items()}
cm = caja.resample("ME").last(); rcm = cm.pct_change()
mot = [t for t, _ in dg.MOTORES if t in M and dg.GRUPO.get(t) not in dg.EXCLUIR_TOP]
meses = [m for m in cm.index if m >= pd.Timestamp("2003-12-31")]
def faber(s, m): x = s.loc[:m]; return x.iloc[-1] > x.iloc[-10:].mean()
def mom(s, m): x = s.loc[:m]; c = cm.loc[:m]; return (x.iloc[-1] / x.iloc[-13]) > (c.iloc[-1] / c.iloc[-13])
reglas = {"Sin filtro": lambda s, m: 1.0, "Faber (sí/no)": lambda s, m: float(faber(s, m)),
          "Momentum 12 m (sí/no)": lambda s, m: float(mom(s, m)),
          "Término medio: 2 señales 100 %, 1 señal 50 %, 0 liquidez": lambda s, m: (int(faber(s, m)) + int(mom(s, m))) / 2,
          "Exigente: las 2 señales a la vez": lambda s, m: float(faber(s, m) and mom(s, m))}
PER = {"2008": ("2007-10-31", "2009-02-28"), "2020": ("2020-01-31", "2020-03-31"), "2022": ("2021-12-31", "2022-12-31"), "2009-2019": ("2009-02-28", "2020-01-31")}
OUT = {}
for nom, f in reglas.items():
    out, prev, giro = {}, {}, []
    for i, m in enumerate(meses[:-1]):
        sig = meses[i + 1]
        disp = [t for t in mot if len(M[t].loc[:m]) >= 13 and sig in M[t].index]
        w = {t: f(M[t], m) / len(disp) for t in disp}
        giro.append(sum(abs(w.get(t, 0) - prev.get(t, 0)) for t in set(w) | set(prev)))
        r = sum(w[t] * (M[t][sig] / M[t].loc[:m].iloc[-1] - 1) for t in disp) + (1 - sum(w.values())) * rcm.get(sig, 0)
        out[sig] = r - 0.001 * giro[-1]; prev = w
    s = pd.Series(out); v = (1 + s).cumprod(); a = len(s) / 12; ex = s - rcm.reindex(s.index).fillna(0)
    OUT[nom] = {"cagr": round(100 * (v.iloc[-1] ** (1 / a) - 1), 2), "vol": round(100 * s.std() * np.sqrt(12), 2),
                "sharpe": round(float(ex.mean() / ex.std() * np.sqrt(12)), 2), "max_caida": round(100 * (v / v.cummax() - 1).min(), 1),
                "rotacion_anual_%": round(100 * np.mean(giro) * 12, 0),
                **{k: round(100 * ((1 + s[(s.index > pd.Timestamp(x)) & (s.index <= pd.Timestamp(y))]).prod() - 1), 1) for k, (x, y) in PER.items()}}
json.dump(OUT, open("sonda/retro3.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
