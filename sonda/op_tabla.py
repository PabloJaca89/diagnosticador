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
_c = pd.read_csv("pruebas/senales.csv"); print("senales.csv frente a esto: subida de la inflación, máxima diferencia", float(np.abs(_c["infla6"].values - INF6).max()), "avisos distintos", int(((((_c["sahm"] >= .5) | (_c["infla6"] >= 2.5)) & (_c["bajo40"] == 1)).values != AV0).sum())); _d = [V.subida_inflacion([(d.date(), x) for d, x in o.FR["CPIAUCSL"].dropna().items() if d <= q]) for q in SUB["1998":].index]; print("segundo cálculo, máxima diferencia", max(abs(a - b) for a, b in zip(_d, SUB["1998":]) if a is not None), "sin poder calcular", sum(a is None for a in _d), "IPC creíble siempre", all(V.dudoso("IPC", [float(x) for x in o.FR["CPIAUCSL"].dropna()[:q]]) is None for q in range(24, 958))); EC = S["ecy"].values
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
def linea(nom, **k): print(f"{nom:<58}", " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in (corre(i, **k)[0] for i in INI)), flush=True)
for i in INI:
    z, r, v = corre(i); print("TABLA", i[:4], f"{z['anual']:.3f} {z['caida']:.3f} final {z['final']:.0f} aportado {z['aportado']:.0f} mov {z['mov']}")
linea("tabla"); linea("solo el aviso del paro (reglas de antes)", aviso=AVP); linea("todo al S&P 500", fondo="barato"); linea("todo al ACWI", fondo="caro"); linea("sin fondos (control del S&P 500)", fondo=None); linea("100.000 € al empezar", capital=100000.0); linea("ya indexado al 80 %", indexacion=.80)
for k in (1, 2, 3, 4): linea(f"órdenes {k} semanas después", k=k)
e1 = o.SH["ECY"].dropna().copy(); e1.index = pd.to_datetime(e1.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1); e1 = e1.resample("D").last().ffill().reindex(S.index, method="ffill").values
linea("ECY del mes anterior (sin el retraso de 31 días)", ecy=e1)
for i in INI:
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); x = pd.Series(1 + np.r_[0.0, RD["index"][k + 1:]], index=S.index[k:]).cumprod()
    an = (x.index[-1] - x.index[0]).days / 365.25; print("SP500", i[:4], f"{100 * (x.iloc[-1] ** (1 / an) - 1):.3f} {100 * (x / x.cummax() - 1).min():.3f}")
import prueba_ordenes as P
for i in INI:
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(i)); v = [w.date() for w in sem[k:]]
    for cap in (10000.0, 100000.0):
        n, mal, hecho = P.seguir(reglas, v, [float(q) for q in EC[k:]], [int(q) for q in punt_n[k:]], [bool(q) for q in AV0[k:]], [bool(q) for q in SO[k:]], cap, 1, r=[{q: RD[q][t] for q in RD} for t in range(k, len(sem))])
        print("WEB", i[:4], f"{cap:.0f} €: órdenes {n}, distintas de la simulación {len(mal)}")
z, r, v = corre("1998-01-02"); print("ÓRDENES 1998:", [(f"{d:%d-%m-%Y}", q) for d, h in zip(v, r["hechos"]) for q, _ in h if not q.startswith("aportación")])
# --- la fila «Aviso de venta»: solo S&P 500 y letras (dólares, con dividendos), el primer viernes de mes: mitad y resto; vuelta en 3 meses con la media o 40 puntos
us = o.adj.reindex(S.index).ffill().pct_change().fillna(0).values; let = (o.csv1("DTB3").resample("W-FRI").last().ffill().reindex(S.index).ffill() / 5200).values
def solo(ini, r, liq):
    k = next(j for j, w in enumerate(sem) if w >= pd.Timestamp(ini)); x, y, p, h, ser, ven = 1.0, 0.0, 0, 0, [], []
    for t in range(k, len(sem)):
        if t > k: x *= 1 + r[t]; y *= 1 + liq[t]
        if Z.primer_viernes(sem[t].date()):
            c = punt_n[t] >= 40
            if AV0[t] and not c:
                if h: p = h = 0
                if p < 2: m = x / (2 - p); x -= m; y += m * .999; p += 1; ven.append(f"{sem[t]:%m-%Y}")
            elif p and (SO[t] or c):
                m = y / (3 - h); y -= m; x += m * .999; h += 1
                if h == 3: p = h = 0
        ser.append(x + y)
    s = pd.Series(ser); an = (sem[-1] - sem[k]).days / 365.25; return f"{100 * (s.iloc[-1] / s.iloc[0]) ** (1 / an) - 100:.2f} {100 * (s / s.cummax() - 1).min():.1f}", ven
for ini in ("1998-01-02", "2012-01-06"):
    q = pd.Series(1 + us, index=S.index)[ini:].cumprod(); q = q / q.iloc[0]
    print("AVISO", ini[:4], "sin vender", f"{100 * q.iloc[-1] ** (365.25 / (q.index[-1] - q.index[0]).days) - 100:.2f} {100 * (q / q.cummax() - 1).min():.1f}", "· con la regla", solo(ini, us, let))
# --- 1960-1997: años no usados para elegir. Bolsa o letras de EE. UU., mensual, dólares; sin puntuación (no existe antes de 1998)
import zipfile
zf = zipfile.ZipFile(o.D + "french_F-F_Research_Data_Factors_CSV.zip"); L = zf.read(zf.namelist()[0]).decode("latin-1").splitlines(); i0 = next(i for i, l in enumerate(L) if "Mkt-RF" in l); fr = {}
for l in L[i0 + 1:]:
    q = [x.strip() for x in l.split(",")]
    if len(q) < 5 or not q[0].isdigit() or len(q[0]) != 6: break
    fr[pd.Timestamp(q[0][:4] + "-" + q[0][4:] + "-01")] = ((float(q[1]) + float(q[4])) / 100, float(q[4]) / 100)
fr = pd.DataFrame(fr, index=["m", "rf"]).T; me = lambda s: s.set_axis(pd.to_datetime(s.index).to_period("M").to_timestamp())
ecm = me(o.SH["ECY"].dropna()); Pm = me(o.SH["P"].dropna()); m10 = Pm.rolling(10).mean(); sh = me(o.FR["SAHMREALTIME"].dropna()); _u = sh.index.union(me(SUB).index); sh = sh.reindex(_u).fillna(0); sh[me(SUB).reindex(_u) >= 2.5] = 1.0
def larga(a, b, regla):
    c = Z.Cartera(1.0, .80); c.x = {q: 0.0 for q in c.x}; x, y, p, h, vend, paso, ser = 1.0, 0.0, 0, 0, 0.0, None, []
    for w in fr[a:b].index:
        p1, p2 = w - pd.DateOffset(months=1), w - pd.DateOffset(months=2); e = ecm.get(p1, np.nan); so = Pm.get(p1, np.nan) > m10.get(p1, np.nan); av = sh.get(p2, 0) >= .5 and not so; vol = False
        if regla:
            if av:
                if h: p, h, vend = 0, 0, 0.0
                if p < 2 and x > 1e-9: m = x / (2 - p); x -= m; y += m * .999; p += 1; vend += m; paso = None
            elif p:
                if e < 1.5: p, h, vend = 0, 0, 0.0
                elif so:
                    vol = True; m = (y if e > 2.5 else min(vend, y)) / (3 - h); y -= m; x += m * .999; vend = max(0, vend - m); h += 1
                    if h == 3: p, h, vend, paso = 0, 0, 0.0, None
            d = "sube" if e > 2.5 else "baja" if e < 1.5 else None
            if not av and not p and not vol and d:
                hay = y if d == "sube" else x
                if paso is None or paso[0] != d: paso = [d, hay, 0]
                paso[2] += 1; m = hay if paso[2] >= 6 else min(paso[1] / 6, hay)
                if d == "sube": y -= m; x += m * .999
                else: x -= m; y += m * .999
        x *= 1 + fr.at[w, "m"]; y *= 1 + fr.at[w, "rf"]; ser.append(x + y)
    s = pd.Series(ser); return f"{100 * (s.iloc[-1] ** (12 / len(s)) - 1):.2f} caída {100 * (s / s.cummax() - 1).min():.1f}"
for a, b in (("1960", "1997"), ("1998", "2026"), ("1960", "2026")): print("LARGA", a, b, "sin vender", larga(a, b, False), "· con las reglas", larga(a, b, True))
