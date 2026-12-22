"""Tabla «Qué habría pasado» con la simulación de referencia y las señales tal como las da la web. 0 consultas. Solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_datos as o
import pandas as pd, numpy as np, simulacion as Z, verificacion as V, reglas
S, R = o.S, o.R; sem = list(S.index)
g = 0.00363 / 52
RD = {"index": (R["SP"] - 0.002 / 52).values, "tercio": R["TS"].values, "gamma": R["L"].values, "tendencia": (R["D"] - g).values, "neutral": (R["A"] - g).values, "ga": (R["G"] - g).values, "oro": (R["O"] - g).values}
# sentimiento con percentiles desde 1993 (la definición con la que se comprobaron los puntos), dicho de forma sencilla: % de semanas (o meses, el ECY) con un valor igual o menor
spy = o.precio("SPY", "close"); W = o.W
vix = o.vix_d.resample("W-FRI").last().dropna(); vix = vix[(vix.index >= W[0]) & (vix.index <= W[-1])]
d200 = (o.clo / o.clo.rolling(200).mean() - 1).dropna()
em = o.SH["ECY"].dropna().copy(); em = em[em.index >= "1993-01-01"]; em.index = pd.to_datetime(em.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
def pc(s, w):
    x = s[s.index <= w]; return 100 * float((x <= x.iloc[-1]).mean())
def cap(w, e=em):
    return (100 - pc(e, w) + 100 - pc(vix, w) + pc(d200, w)) / 3 < 20
CAP = np.array([cap(w) for w in sem])
print("capitulación: simulación", int(S["cap_largo"].sum()), "· nueva de la web", int(CAP.sum()), "· distintas", int((CAP != S["cap_largo"].values).sum()))
otras = S["compra"].values - 10 * S["cap_largo"].astype(int).values
punt_n = otras + 10 * CAP
FRESCO = {}
def corre(ini, punt, ecy=None, aviso=None, capital=10000.0):
    i = next(k for k, w in enumerate(sem) if w >= pd.Timestamp(ini)); v = [w.date() for w in sem[i:]]
    rend = [{k: RD[k][t] for k in RD} for t in range(i, len(sem))]
    r = Z.simular(v, (S["ecy"].values if ecy is None else ecy)[i:], punt[i:], ((S["sahm"] >= 0.5) & S["bajo40"]).values[i:] if aviso is None else aviso[i:], rend, capital)
    return Z.resultado(v, r), r, v
INI = ["1998-01-02", "2003-01-03", "2009-01-02", "2012-01-06", "2015-01-02"]
def linea(nom, *a, **k):
    x = [corre(i, *a, **k)[0] for i in INI]
    print(f"{nom:<58}", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in x), flush=True)
linea("señales de la simulación anterior", S["compra"].values)
linea("señales con el sentimiento de la web nueva", punt_n)
antes = np.array([V.calcular.__name__ and 0 for _ in sem])
T = pd.read_pickle("/tmp/x.pkl") if False else None
# --- con los datos tan al día como los tiene la web (ECY del mes anterior desde el día 1; NFCI, una semana después; Sahm, el primer viernes)
e1 = o.SH["ECY"].dropna().copy(); e1.index = pd.to_datetime(e1.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1); e1 = e1.resample("D").last().ffill().reindex(S.index, method="ffill").values
e0 = o.SH["ECY"].dropna().copy(); e0 = e0.resample("D").last().ffill().reindex(S.index, method="ffill").values
linea("ECY del mes anterior (sin el retraso de 31 días)", punt_n, e1)
linea("ECY del propio mes (el más fresco posible)", punt_n, e0)
sa = o.FR["SAHMREALTIME"].dropna().copy()
for dias in (33, 38, 66):
    s2 = sa.copy(); s2.index = pd.to_datetime(s2.index) + pd.Timedelta(days=dias); s2 = s2.resample("D").last().ffill().reindex(S.index, method="ffill")
    linea(f"regla de Sahm conocida {dias} días después de empezar el mes", punt_n, None, ((s2 >= 0.5) & S["bajo40"].values).values)
liq_v = o.liq; nf1 = o.FR["NFCI"].resample("W-FRI").last().shift(1).reindex(liq_v.index).ffill()
L2 = ((liq_v > liq_v.shift(13)) & (nf1 < nf1.shift(13))).reindex(o.W).fillna(False).astype(bool).reindex(S.index).values
linea("NFCI con una semana más de retraso", punt_n - 12 * S["liquidez"].astype(int).values + 12 * L2)
linea("todo a la vez: ECY del mes anterior y NFCI con retraso", punt_n - 12 * S["liquidez"].astype(int).values + 12 * L2, e1)
linea("100.000 € al empezar", punt_n, capital=100000.0)
for i in INI:
    z, r, v = corre(i, punt_n); print("TABLA", i[:4], f"{z['anual']:.3f} {z['caida']:.3f} final {z['final']:.0f} aportado {z['aportado']:.0f} mov {z['mov']}")
z, r, v = corre("1998-01-02", punt_n)
print("ÓRDENES 1998:", [(f"{d:%d-%m-%Y}", q) for d, h in zip(v, r["hechos"]) for q, _ in h if not q.startswith("aportación")])
