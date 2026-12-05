import os, sys, io, json, time, requests, numpy as np, pandas as pd
sys.path.insert(0, ".")
import diagnosticador as dg
FK = os.environ["FRED_API_KEY"]; H = {"User-Agent": "diagnosticador (github.com/PabloJaca89/diagnosticador)"}
def fred(sid):
    o = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": sid, "api_key": FK, "file_type": "json"}, timeout=60).json()["observations"]
    time.sleep(0.6)
    return pd.Series(pd.to_numeric([x["value"] for x in o], errors="coerce"), index=pd.to_datetime([x["date"] for x in o])).dropna()
def ecb(k):
    t = requests.get("https://data-api.ecb.europa.eu/service/data/" + k, params={"format": "csvdata"}, headers=H, timeout=60).text
    d = pd.read_csv(io.StringIO(t)); return pd.Series(pd.to_numeric(d.OBS_VALUE, errors="coerce").values, index=pd.to_datetime(d.TIME_PERIOD)).dropna().sort_index()
def est(ds, params):
    j = requests.get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/" + ds, params=params + [("format", "JSON")], timeout=60).json()
    tt = sorted(j["dimension"]["time"]["category"]["index"].items(), key=lambda x: x[1])
    return pd.Series({pd.Timestamp(t + "-01"): j["value"][str(i)] for t, i in tt if str(i) in j["value"]}).sort_index()
yoy = lambda s: (s / s.shift(12) - 1) * 100
cpi, ip, m1, cur, dem = fred("CPIAUCSL"), fred("INDPRO"), fred("M1SL"), fred("CURRSL"), fred("DEMDEPSL")
g = m1.pct_change(); f = pd.Timestamp("2020-05-01"); n = cur + dem
g.loc[f] = n.loc[f] / n.loc[pd.Timestamp("2020-04-01")] - 1
m1a = (1 + g.fillna(0)).cumprod()
el_us = (yoy(m1a / cpi) - yoy(ip)).dropna()
m1ea = ecb("BSI/M.U2.Y.V.M10.X.I.U2.2300.Z01.A"); ho = ecb("ICP/M.U2.N.000000.4.ANR")
hn = est("prc_hicp_minr", [("geo", "EA"), ("unit", "RCH_A"), ("coicop18", "TOTAL"), ("sinceTimePeriod", "2025-01")])
hicp = pd.concat([ho[ho.index < hn.index[0]], hn])
ipea = est("sts_inpr_m", [("geo", "EA20"), ("nace_r2", "B-D"), ("s_adj", "SCA"), ("unit", "I21"), ("sinceTimePeriod", "1997-01")])
el_ea = (m1ea - hicp.reindex(m1ea.index) - yoy(ipea).reindex(m1ea.index)).dropna()
gg = pd.concat([el_us, el_ea], axis=1, keys=["us", "ea"]).dropna(); el = 0.65 * gg.us + 0.35 * gg.ea
sh = dg.shiller(); P = sh["P"].dropna(); P.index = pd.to_datetime(P.index).to_period("M").to_timestamp()
spd = fred("SP500").resample("MS").mean(); P = pd.concat([P[P.index < spd.index[0]], spd])
spy = yoy(P).dropna()
out = {}
for nom, d0, d1 in (("todo", "1998", "2100"), ("1999-2012", "1999", "2012-12-31"), ("2013-hoy", "2013", "2100")):
    r = {}
    for k in range(-18, 19):           # k>0: liquidez por delante; k<0: liquidez por detrás (el S&P va primero)
        x = pd.concat([el, spy.shift(-k)], axis=1).dropna(); x = x[(x.index >= d0) & (x.index <= d1)]
        r[k] = round(float(x.iloc[:, 0].corr(x.iloc[:, 1])), 3)
    out[nom] = r
# Granger sencillo: ¿el S&P pasado mejora la previsión de la liquidez (y viceversa)?
def r2(y, X):
    X = np.column_stack([np.ones(len(X))] + [X[:, i] for i in range(X.shape[1])]); b = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ b; return 1 - e.var() / y.var()
d = pd.concat([el.rename("el"), spy.rename("sp")], axis=1).dropna()
dd = pd.DataFrame({"el": d.el, "el12": d.el.shift(12), "sp9": d.sp.shift(9), "sp": d.sp, "sp12": d.sp.shift(12), "el9": d.el.shift(9)}).dropna()
out["granger"] = {"liq_con_su_pasado": r2(dd.el.values, dd[["el12"]].values), "liq_con_su_pasado_y_sp_hace9": r2(dd.el.values, dd[["el12", "sp9"]].values),
                  "sp_con_su_pasado": r2(dd.sp.values, dd[["sp12"]].values), "sp_con_su_pasado_y_liq_hace9": r2(dd.sp.values, dd[["sp12", "el9"]].values), "n": len(dd)}
os.makedirs("sonda/s9", exist_ok=True); json.dump(out, open("sonda/s9/r.json", "w"), indent=1)
