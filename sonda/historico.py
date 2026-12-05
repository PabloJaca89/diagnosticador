"""Comprobación: amplitud por sectores (media de 50 sesiones) en el peor momento de cada corrección de la tabla de BTIG."""
import sys
import pandas as pd
sys.path.insert(0, ".")
import bloques  # noqa
df = pd.read_csv("datos/precios_tiingo.csv", parse_dates=["fecha"])
d = {t: g.set_index("fecha")["close"].sort_index() for t, g in df.groupby("ticker")}
spy = d["SPY"]
serie, est = bloques.amplitud_sectores_50({t: d[t] for t in bloques.SECTORES if t in d})
print("Serie desde", serie.index[0].date(), "hasta", serie.index[-1].date(), "| último", round(serie.iloc[-1], 1), est)
btig = {"sep-99": 17.1, "abr-00": 0.2, "nov-07": 0.4, "ago-15": 4.8, "feb-18": 13.8, "nov-18": 1.2, "feb-20": 1.0,
        "feb-22": 2.0, "mar-25": 5.6, "nov-26": 42.8}
mes = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
for k, b in btig.items():
    m, a = k.split("-")
    ini = pd.Timestamp(2000 + int(a) if int(a) < 50 else 1900 + int(a), mes[m], 1)
    fin = ini + pd.Timedelta(days=80)
    sp = spy[(spy.index >= ini) & (spy.index <= fin)]
    f_min = sp.idxmin()
    v = serie.asof(f_min) if f_min >= serie.index[0] else None
    vmin = serie[(serie.index >= ini) & (serie.index <= fin)]
    print(f"{k}: mínimo SPY {f_min.date()} | sectores {v if v is None else round(v, 1)} % | mín. en la ventana "
          f"{round(vmin.min(), 1) if len(vmin) else None} % | BTIG {b} %")
n = (serie <= 2 / 11 * 100 + 0.01).mean() * 100
print(f"Días con 2 o menos de 11 (o ≤ 18 %): {n:.1f} %")
