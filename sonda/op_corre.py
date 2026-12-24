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
SO = ~S["bajo40"].values.astype(bool); _ip = o.FR["CPIAUCSL"].dropna().copy(); _ip.index = pd.to_datetime(_ip.index); _ip = _ip.asfreq("MS").interpolate(limit_area="inside"); _y = (_ip / _ip.shift(12) - 1) * 100; SUB = (_y - _y.shift(6)).dropna()
_p = SUB.copy(); _p.index = _p.index + pd.Timedelta(days=48); INF6 = _p.resample("D").last().ffill().reindex(S.index, method="ffill").values
AVP = ((S["sahm"] >= 0.5) & S["bajo40"]).values; AV0 = (((S["sahm"] >= 0.5) | (INF6 >= 2.5)) & S["bajo40"]).values
_c = pd.read_csv("pruebas/senales.csv"); print("senales.csv frente a esto: subida de la inflación, máxima diferencia", float(np.abs(_c["infla6"].values - INF6).max()), "avisos distintos", int(((((_c["sahm"] >= .5) | (_c["infla6"] >= 2.5)) & (_c["bajo40"] == 1)).values != AV0).sum())); EC = S["ecy"].values
# --- el ACWI (fondo real desde 03-2008; antes, mitad S&P 500 y mitad desarrollados sin EE. UU.: MSCI desde 2001, French antes) y la regla del dólar
_sp = S["px"].pct_change(); _w = lambda t: (o.precio(t).resample("W-FRI").last().dropna().reindex(S.index, method="ffill", limit=2) / S["eurusd"]).pct_change(fill_method=None)
_fr = o.sw(o.a_eur(sum(o.french("french_Developed_ex_US_6_Portfolios_ME_BE-ME_CSV.zip", c).reindex(o.idx) for c in ("BIG LoBM", "ME2 BM2", "BIG HiBM")) / 3))
RD["acwi"] = _w("ACWI").fillna(.5 * _sp + .5 * _w("WXUS").fillna(_fr)).fillna(0).values
_dx = pd.read_csv("datos/dxy.csv"); _dx = _dx[_dx.dxy.notna()]; _es = Z.dolar({tuple(int(q) for q in f.split("-")[:2]): x for f, x in zip(_dx.fecha, _dx.dxy)}, reglas.DOLAR)
FO = [next((b for a, b in reversed(_es) if a < (w.year, w.month)), "caro") for w in sem]
def corre(ini, punt=punt_n, ecy=EC, aviso=AV0, capital=10000.0, k=0, indexacion=0.0, fondo="dólar"):
    i = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); n = len(sem) - k; v = [w.date() for w in sem[i:n]]
    rend = [{q: RD[q][t + k] for q in RD} for t in range(i, n)]
    r = Z.simular(v, ecy[i:n], punt[i:n], aviso[i:n], rend, capital, indexacion, sobre=SO[i:n], fondo=FO[i:n] if fondo == "dólar" else [fondo] * (n - i) if fondo else None); return Z.resultado(v, r), r, v
INI = ["1998-01-02", "2003-01-03", "2009-01-02", "2012-01-06", "2015-01-02"]
