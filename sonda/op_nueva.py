import pandas as pd, numpy as np, op_datos as o, os
C = pd.read_csv("pruebas/senales.csv", parse_dates=["viernes"]).set_index("viernes")
AV0 = (((C.sahm >= .5) | ((C.infla6 >= 2.5) & (C.infla > 3))) & (C.bajo40 == 1)).values
A = pd.read_csv("sonda/amplitud_1996.csv", parse_dates=["fecha"]).set_index("fecha").m50
d = o.precio("SPY", "close").dropna(); d = d[d.index <= "2026-12-04"]
c = d / d.rolling(252, min_periods=252).max() - 1
h = pd.read_csv("datos/amplitud.csv", parse_dates=["fecha"]).set_index("fecha").m50; A = pd.concat([A, h[h.index > A.index[-1]]]).reindex(d.index)
W = lambda s, f: getattr(s.resample("W-FRI"), f)().reindex(C.index)
DIA = W(((A <= 20) & (c <= -.10)).astype(float), "max") > 0          # el mismo día
SEM = (W(A, "min") <= 20) & (W(c, "min") <= -.10)                     # en la misma semana
Q = {"salidas": 27, "estres_extremo": 13, "media200": 13, "credito_giro": 11, "liquidez": 11, "cap_largo": 9, "vix_contango": 4, "confirmacion": 4}
def puntos(s): return (sum(C[k] * p for k, p in Q.items()) + 8 * s.astype(int)).values
VERSION = DIA if os.environ.get("V", "dia") == "dia" else SEM
def nuevos(idx):
    assert list(idx) == list(C.index); return puntos(VERSION)
