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
# --- S&P 500 sin vender, en euros, con los mismos gastos
for i in INI:
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); x = pd.Series(1 + np.r_[0.0, RD["index"][k + 1:]], index=S.index[k:]).cumprod()
    an = (x.index[-1] - x.index[0]).days / 365.25
    print("SP500", i[:4], f"{100 * (x.iloc[-1] ** (1 / an) - 1):.3f} {100 * (x / x.cummax() - 1).min():.3f}")
# --- cada orden, cumplida k semanas después
def tarde(k, ini):
    i = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = len(sem) - k; v = [w.date() for w in sem[i:n]]
    rend = [{q: RD[q][t + k] for q in RD} for t in range(i, n)]
    return Z.resultado(v, Z.simular(v, S["ecy"].values[i:n], punt_n[i:n], ((S["sahm"] >= 0.5) & S["bajo40"]).values[i:n], rend))
for k in (0, 1, 2, 3, 4):
    x = [tarde(k, i) for i in INI]; print(f"órdenes {k} semanas después", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f}" for z in x))
# --- lo mismo, siguiendo al pie de la letra las órdenes de la web
import prueba_ordenes as P, seguidor
for i in INI:
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); v = [w.date() for w in sem[k:]]
    fin = {}
    for cap in (10000.0, 100000.0):
        n, mal, hecho = P.seguir(reglas, v, [float(q) for q in S["ecy"].values[k:]], [int(q) for q in punt_n[k:]], [bool(q) for q in ((S["sahm"] >= 0.5) & S["bajo40"]).values[k:]], cap, 1, r=[{q: RD[q][t] for q in RD} for t in range(k, len(sem))])
        print("WEB", i[:4], f"{cap:.0f} €: órdenes {n}, distintas de la simulación {len(mal)}")
# --- lo que dice la fila «Aviso de venta»: todo en el S&P 500 (dólares, con dividendos), vender con el aviso y recomprar con 40 puntos
us = o.adj.reindex(S.index).ffill().pct_change().fillna(0).values; av = (((S["sahm"] >= 0.5) & S["bajo40"]).values) & (punt_n < 40)
let = (o.csv1("DTB3").resample("W-FRI").last().ffill().reindex(S.index).ffill() / 5200).values
def solo(ini, partes_v, partes_r, r, liquido, coste=0.001):
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); x, y, venta, compra, modo, ser = 1.0, 0.0, [], [], "dentro", []
    for t in range(k, len(sem)):
        if t > k: x *= 1 + r[t]; y *= 1 + liquido[t]
        if modo != "fuera" and av[t]: modo, venta, compra = "fuera", [(t + 4 * q, partes_v - q) for q in range(partes_v)], []
        if modo == "fuera" and punt_n[t] >= 40: modo, venta, compra = "dentro", [], [(t + 4 * q, partes_r - q) for q in range(partes_r)]
        if venta and t >= venta[0][0]:
            m = x / venta.pop(0)[1]
            if av[t] or len(venta) == partes_v - 1: x -= m; y += m * (1 - coste)
        if compra and t >= compra[0][0]: m = y / compra.pop(0)[1]; y -= m; x += m * (1 - coste)
        ser.append(x + y)
    z = pd.Series(ser); an = (sem[-1] - sem[k]).days / 365.25; return f"{100 * (z.iloc[-1] / z.iloc[0]) ** (1 / an) - 100:.2f} {100 * (z / z.cummax() - 1).min():.1f}"
cero = np.zeros(len(sem)); eur, le = RD["index"], RD["gamma"]
for ini in ("1998-01-02", "2012-01-06"):
    nunca = lambda r: (lambda z: f"{100 * z.iloc[-1] ** (365.25 / (z.index[-1] - z.index[0]).days) - 100:.2f} {100 * (z / z.cummax() - 1).min():.1f}")(pd.Series(1 + r, index=S.index)[ini:].cumprod().pipe(lambda q: q / q.iloc[0]))
    print("AVISO", ini[:4], "dólares: sin vender", nunca(us), "· de golpe, 0 %", solo(ini, 1, 1, us, cero), "· de golpe, letras", solo(ini, 1, 1, us, let), "· mitades y tercios, letras", solo(ini, 2, 3, us, let),
          "| euros: sin vender", nunca(eur), "· de golpe, letras", solo(ini, 1, 1, eur, le), "· mitades y tercios", solo(ini, 2, 3, eur, le))
z, r, v = corre("1998-01-02", punt_n)
print("ÓRDENES 1998:", [(f"{d:%d-%m-%Y}", q) for d, h in zip(v, r["hechos"]) for q, _ in h if not q.startswith("aportación")])
