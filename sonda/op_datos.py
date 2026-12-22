"""Datos para revisar la operativa (0 consultas: repite lo grabado en la última actualización; los precios salen del archivo privado y NO se
publican ni se imprimen). Devuelve la tabla semanal con las mismas definiciones que las comprobaciones anteriores (retro_extra.py)."""
import os, sys, io, zipfile
os.environ.setdefault("RECORTE", "0.5")
sys.path.insert(0, ".")
import numpy as np, pandas as pd
import diagnosticador as dg

D = "sonda/cartera/"
RECORTE = float(os.environ["RECORTE"])


def csv1(n):
    return pd.read_csv(D + f"fred_{n}.csv", index_col=0, parse_dates=True).iloc[:, 0].dropna()


# ------------------------------------------------ precios (privado)
_p = pd.read_csv(dg.archivo.ruta("precios_tiingo.csv"), parse_dates=["fecha"])


def precio(t, col="adj"):
    return _p[_p.ticker == t].set_index("fecha").sort_index()[col].astype(float)


adj = precio("SPY").resample("W-FRI").last().dropna()
clo = precio("SPY", "close").resample("W-FRI").last().dropna()
FIN = pd.Timestamp("2026-12-04")
adj, clo = adj[adj.index <= FIN], clo[clo.index <= FIN]
W = adj.index
vix_d, vix3_d = dg.cboe_indice("VIX"), dg.cboe_indice("VIX3M")
vix_w = vix_d.resample("W-FRI").last().reindex(W).ffill()
ratio_w = (vix_d.resample("W-FRI").last() / vix3_d.resample("W-FRI").last()).dropna()
FR = {k: dg.fred(k) for k in ("BAA10Y", "WALCL", "WTREGEN", "RRPONTSYD", "NFCI", "SAHMREALTIME", "CPIAUCSL")}
Z = {k: dg.fred(k) for k in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q")}
SH = dg.shiller()
baa_w = FR["BAA10Y"].resample("W-FRI").last().dropna()
ecy = SH["ECY"].dropna().copy()
ecy.index = pd.to_datetime(ecy.index) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31)
ecy_w = ecy.resample("W-FRI").last().reindex(W).ffill()


def exp_pct(s):
    return s.expanding(min_periods=104).rank(pct=True) * 100


S = pd.DataFrame(index=W)
fq = Z["BOGZ1FA653064100Q"].add(Z["BOGZ1FA563064100Q"], fill_value=0) / 4 / 1000
fq.index = fq.index + pd.offsets.QuarterEnd(0)
ipc = FR["CPIAUCSL"].resample("QE").mean()
um = (20 * ipc / float(ipc[ipc.index <= "2018-12-31"].iloc[-1])).reindex(fq.index).ffill()
sal = pd.Series(np.nan, index=W)
for q in fq.index:
    sal[W >= q + pd.Timedelta(days=72)] = float(fq[q] <= -um[q]) if pd.notna(um[q]) else np.nan
S["salidas"] = sal.fillna(0).astype(bool)
dist200 = clo / clo.rolling(200).mean() - 1
S["cap_largo"] = (((100 - exp_pct(ecy_w)) + (100 - exp_pct(vix_w)) + exp_pct(dist200)) / 3 < 20).fillna(False)
comp = []
for w in W:
    rv = ratio_w.loc[:w]
    com = dg.puerta_comun(baa_w.loc[:w], rv if len(rv) > 40 else None)
    pu = dg.puerta_indice(clo.loc[:w], com)
    comp.append((bool(pu["ma200"]), bool(com["credito"]), bool(com["vix"])))
S["media200"], S["credito_giro"], S["vix_contango"] = [x[0] for x in comp], [x[1] for x in comp], [x[2] for x in comp]
m40 = clo.rolling(40).mean()
S["confirmacion"] = (clo > m40).values
a, b, c = FR["WALCL"].resample("W-FRI").last(), FR["WTREGEN"].resample("W-FRI").last(), FR["RRPONTSYD"].resample("W-FRI").last() * 1000
liq = pd.concat([a, b, c], axis=1).ffill().dropna()
liq = liq.iloc[:, 0] - liq.iloc[:, 1] - liq.iloc[:, 2]
nf = FR["NFCI"].resample("W-FRI").last().reindex(liq.index).ffill()
S["liquidez"] = ((liq > liq.shift(13)) & (nf < nf.shift(13))).reindex(W).fillna(False).astype(bool)
S["estres_extremo"] = ((baa_w > baa_w.shift(13)) & (ratio_w.reindex(baa_w.index) > 1)).reindex(W).fillna(False).astype(bool)
PESOS = {"salidas": 29, "estres_extremo": 14, "media200": 14, "credito_giro": 12, "liquidez": 12, "cap_largo": 10, "vix_contango": 5, "confirmacion": 4}
S["compra"] = sum(S[k].astype(float) * p for k, p in PESOS.items())
sahm = FR["SAHMREALTIME"].dropna().copy()
sahm.index = pd.to_datetime(sahm.index) + pd.Timedelta(days=38)
S["sahm"] = sahm.resample("W-FRI").last().ffill().reindex(W, method="ffill")
S["bajo40"] = (clo < m40).values
S["aviso"] = ((S["sahm"] >= 0.5) & S["bajo40"]).fillna(False)
S["ecy"] = ecy_w
eur, dem = csv1("DEXUSEU"), csv1("EXGEUS")
eur_all = pd.concat([1.95583 / dem[dem.index < eur.index[0]], eur]).sort_index()
S["eurusd"] = eur_all.resample("W-FRI").last().ffill().reindex(W).ffill()
let = csv1("IR3TIB01DEM156N").resample("W-FRI").last().ffill().reindex(W).ffill()
S["letras"] = (let / 100 * 7 / 365).fillna(0)
S["px"] = adj / S["eurusd"]                                   # S&P 500 con dividendos, en euros
S = S[S.index >= "1998-01-02"]
semw = S.index

# ------------------------------------------------ piezas (mensual, como retro_cartera.py; sin QSPIX, QMNIX ni AQMIX: factores)
idx = pd.date_range("1996-01-31", "2026-12-31", freq="ME")
mfin = lambda s: s.resample("ME").last()
rusd = mfin(csv1("DTB3")).reindex(idx).ffill() / 1200
reur = mfin(csv1("IR3TIB01DEM156N")).reindex(idx).ffill() / 1200
eurm = mfin(eur_all).reindex(idx).ffill()
fx = eurm.pct_change()
a_eur = lambda r: (1 + r) / (1 + fx) - 1
cubierto = lambda r: r - rusd + reur


def french(z, col):
    txt = zipfile.ZipFile(D + z).read(zipfile.ZipFile(D + z).namelist()[0]).decode("latin-1").splitlines()
    i0 = next(i for i, l in enumerate(txt) if "Average Value Weighted Returns -- Monthly" in l)
    cab = [x.strip() for x in txt[i0 + 1].split(",")]
    filas = []
    for l in txt[i0 + 2:]:
        q = [x.strip() for x in l.split(",")]
        if len(q) < 2 or not q[0].isdigit() or len(q[0]) != 6:
            break
        filas.append(q)
    df = pd.DataFrame(filas, columns=cab).set_index(cab[0])
    s = pd.to_numeric(df[col]) / 100
    s.index = pd.to_datetime(s.index, format="%Y%m") + pd.offsets.MonthEnd(0)
    return s.where(s > -0.99)


def aqr(f, cab, col):
    d = pd.read_excel(D + f, header=cab).dropna(how="all")
    i = pd.to_datetime(d.iloc[:, 0], errors="coerce")
    s = pd.Series(pd.to_numeric(d[col], errors="coerce").values, index=i)
    s = s[s.index.notna()]
    s.index = s.index + pd.offsets.MonthEnd(0)
    return s.dropna()


CFP, TSM = "aqr_Century-of-Factor-Premia-Monthly.xlsx", "aqr_Time-Series-Momentum-Factors-Monthly.xlsx"
vtv, vgk = mfin(precio("VTV")).pct_change().reindex(idx), mfin(precio("VGK")).pct_change().reindex(idx)
us_v = french("french_6_Portfolios_2x3_CSV.zip", "BIG HiBM").reindex(idx).fillna(vtv)
eu_v = french("french_Europe_6_Portfolios_ME_BE-ME_CSV.zip", "BIG HiBM").reindex(idx).fillna(vgk)
r_tercio = 0.5 * a_eur(eu_v) + 0.5 * a_eur(us_v) - 0.015 / 12
us_s = french("french_6_Portfolios_2x3_CSV.zip", "SMALL HiBM").reindex(idx).fillna(vtv)
ex_s = french("french_Developed_ex_US_6_Portfolios_ME_BE-ME_CSV.zip", "SMALL HiBM").reindex(idx).fillna(vgk)
r_tercio_sv = 0.5 * a_eur(ex_s) + 0.5 * a_eur(us_s) - 0.004 / 12
ms = aqr(CFP, 18, "All asset classes Multi-style").reindex(idx)
ms = ms * (0.10 / (ms["1996":"2013"].std() * 12 ** 0.5))
ss = aqr(CFP, 18, "All Stock Selection Multi-style").reindex(idx)
ss = ss * (0.06 / (ss["1996":"2014"].std() * 12 ** 0.5))
style = cubierto(rusd + RECORTE * ms.fillna(0) - 0.015 / 12)
gear = cubierto(rusd + RECORTE * ss.fillna(0) - 0.015 / 12)
ts = aqr(TSM, 17, "TSMOM").reindex(idx).fillna(0)
tr = rusd + 0.8 * ts - 0.01 / 12
dbmf = mfin(precio("DBMF")).pct_change().reindex(idx)
tr[idx >= "2019-07-31"] = dbmf[idx >= "2019-07-31"]
trend = cubierto(tr)


def anuales(s, d, ult=11):
    s = s.copy()
    for y, x in d.items():
        ms_ = [m for m in s.index if m.year == y][:ult if y == 2026 else 12]
        s[ms_] = (1 + x / 100) ** (1 / len(ms_)) - 1
    return s


gear = anuales(gear, {2018: -4.60, 2019: -14.93, 2020: -4.02, 2021: 17.02, 2022: 7.61, 2023: 7.69, 2024: 8.75, 2025: 13.67, 2026: 2.75})
style = anuales(style, {2021: 16.71, 2022: 23.08, 2023: 7.79, 2024: 23.00, 2025: 15.58, 2026: 14.54})


def sw(r_m):
    out = pd.Series(0.0, index=semw)
    for m, g in pd.Series(semw, index=semw).groupby(semw.to_period("M")):
        x = r_m.get(m.to_timestamp("M"), 0.0)
        out[g.index] = (1 + (0.0 if pd.isna(x) else x)) ** (1 / len(g)) - 1
    return out


gm = pd.read_csv(D + "oro_mensual.csv", index_col=0)
gm.index = pd.to_datetime(gm.index) + pd.offsets.MonthEnd(0)
gm = gm.iloc[:, 0].astype(float)
r_oro = (gm / gm.shift(1)).reindex(idx) / (1 + fx) - 1
RO = sw((1 + r_oro) * (1 - 0.0025) ** (1 / 12) - 1)
gld = precio("GLD").resample("W-FRI").last().reindex(semw, method="ffill") / S["eurusd"]
g2 = gld.pct_change()
RO[semw > "2004-12-03"] = g2[semw > "2004-12-03"]
GA = {2018: 0.74, 2019: -0.63, 2020: -3.10, 2021: 32.41, 2022: 74.91, 2023: -1.13, 2024: -6.81, 2025: 1.84, 2026: -11.06}
RG = S["letras"].copy()
for y, r in GA.items():
    m = (semw.year == y)
    RG[m] = (1 + r / 100) ** (1 / m.sum()) - 1
R = pd.DataFrame({"SP": S["px"].pct_change().fillna(0), "T": sw(r_tercio), "TS": sw(r_tercio_sv), "A": sw(0.5 * style + 0.5 * gear),
                  "D": sw(trend), "O": RO.fillna(0), "G": RG, "L": S["letras"]})
