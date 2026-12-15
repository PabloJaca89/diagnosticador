import re, io, time, requests, pandas as pd, numpy as np
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
out = []
def P(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
def T(nombre, f):
    P(f"\n===== {nombre} =====")
    try: f()
    except Exception as e: P("ERROR", repr(e)[:300])
def wpr():
    t = requests.get("https://worldperatio.com/index/sp-500/", headers=UA, timeout=40).text
    for kw in ["CAPE", "Shiller", "shiller"]:
        for m in list(re.finditer(kw, t))[:6]:
            P(kw, "::", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t[max(0, m.start()-200): m.start()+300]))[:400])
    P("scripts con datos:", re.findall(r"(?:data|series)\s*[:=]\s*\[[^\]]{0,200}", t)[:3])
    for u in ["https://worldperatio.com/sp-500-shiller-cape-ratio/", "https://worldperatio.com/index/sp-500/cape/"]:
        r = requests.get(u, headers=UA, timeout=30); P(u, r.status_code, len(r.text), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:300])
def yale():
    raw = pd.read_excel(io.BytesIO(requests.get("http://www.econ.yale.edu/~shiller/data/ie_data.xls", headers=UA, timeout=60).content), sheet_name="Data", header=None)
    c0 = pd.to_numeric(raw.iloc[:, 0], errors="coerce"); P("Yale ultimas fechas", c0.dropna().tail(3).tolist())
def cnbc():
    for s in [".VIX", ".VIX3M", ".VXV", ".COR3M", ".DSPX", ".SKEW", ".VIX9D"]:
        try:
            r = requests.get(f"https://ts-api.cnbc.com/harmony/app/bars/{s}/1D/19900101000000/20261231235959/adjusted/EST5EDT.json", headers=UA, timeout=40)
            b = ((r.json() or {}).get("barData") or {}).get("priceBars") or []
            P(s, len(b), b[0]["tradeTime"][:8] if b else "", b[-1]["tradeTime"][:8] if b else "", b[-1]["close"] if b else "")
        except Exception as e: P(s, repr(e)[:120])
    for n in ["VIX3M", "SKEW", "COR3M", "DSPX"]:
        ref = pd.read_csv(f"https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{n}_History.csv"); P("Cboe", n, ref.iloc[-1].tolist())
def yahoo():
    for s in ["%5EVIX", "%5EVIX3M", "%5ESKEW"]:
        r = requests.get(f"https://query2.finance.yahoo.com/v8/finance/chart/{s}", params={"range": "max", "interval": "1d"}, headers=UA, timeout=40)
        try:
            res = r.json()["chart"]["result"][0]; ts = res["timestamp"]; cl = res["indicators"]["quote"][0]["close"]
            P(s, r.status_code, len(ts), pd.to_datetime(ts[0], unit="s").date(), pd.to_datetime(ts[-1], unit="s").date(), cl[-3:])
        except Exception as e: P(s, r.status_code, r.text[:120])
def bls_cpi():
    r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", json={"seriesid": ["CUSR0000SA0", "CUUR0000SA0"], "startyear": "2024", "endyear": "2026"}, timeout=40)
    j = r.json(); P(j.get("status"), j.get("message"))
    for s in j["Results"]["series"]: P(s["seriesID"], [(x["year"], x["period"], x["value"]) for x in s["data"][:3]])
def treasury():
    for u in ["https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv"]:
        r = requests.get(u, headers=UA, timeout=40); P(r.status_code, r.text[:300].replace("\n", " | "))
for n, f in [("worldperatio", wpr), ("Yale", yale), ("CNBC indices", cnbc), ("Yahoo", yahoo), ("BLS IPC", bls_cpi), ("Treasury", treasury)]:
    T(n, f)
open("sonda_resultado.txt", "w").write("\n".join(out))
