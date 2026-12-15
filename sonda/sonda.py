import os, io, re, json, zipfile, time, traceback
import requests, pandas as pd, numpy as np
RX = r"<td[^>]*>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})\s*</td>\s*<td[^>]*>(?:\s|&#x2002;|&#8226;|&[a-z]+;|<[^>]+>)*([\d.\-]+)"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
K = os.environ.get("FRED_API_KEY", "")
out = []
def P(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
def fred(sid):
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": sid, "api_key": K, "file_type": "json"}, timeout=40)
    o = r.json()["observations"]
    return pd.Series(pd.to_numeric([x["value"] for x in o], errors="coerce"), index=pd.to_datetime([x["date"] for x in o])).dropna()
def bloque(nombre, f):
    P(f"\n===== {nombre} =====")
    t = time.time()
    try: f()
    except Exception as e: P("ERROR", repr(e)[:300]); P(traceback.format_exc()[-600:])
    P(f"({time.time()-t:.0f}s)")

def vix():
    ref = pd.read_csv("https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
    ref = pd.Series(ref.iloc[:, -1].values, index=pd.to_datetime(ref.iloc[:, 0], format="%m/%d/%Y"))
    P("Cboe:", len(ref), ref.index[0].date(), ref.tail(3).to_dict())
    r = requests.get("https://ts-api.cnbc.com/harmony/app/bars/.VIX/1D/19900101000000/20261231235959/adjusted/EST5EDT.json", headers=UA, timeout=60)
    b = r.json()["barData"]["priceBars"]
    c = pd.Series({pd.to_datetime(x["tradeTime"][:8]): float(x["close"]) for x in b})
    P("CNBC:", len(c), c.index[0].date(), c.tail(3).to_dict())
    j = c.index.intersection(ref.index); d = (c[j] - ref[j]).abs()
    P("CNBC vs Cboe comunes", len(j), "dif max", d.max(), "n>0.02:", (d > 0.02).sum(), "ultimos 250 dif max", d[-250:].max())
    r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX", params={"range": "max", "interval": "1d"}, headers=UA, timeout=60)
    res = r.json()["chart"]["result"][0]
    y = pd.Series(res["indicators"]["quote"][0]["close"], index=pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()).dropna()
    P("Yahoo:", len(y), y.index[0].date(), y.tail(3).to_dict())
    j = y.index.intersection(ref.index); d = (y[j] - ref[j]).abs()
    P("Yahoo vs Cboe comunes", len(j), "dif max", d.max(), "n>0.02:", (d > 0.02).sum(), "ultimos 250 dif max", d[-250:].max())
    f = fred("VIXCLS"); j = f.index.intersection(ref.index); d = (f[j] - ref[j]).abs()
    P("FRED VIXCLS:", len(f), f.index[-1].date(), "dif max", d.max(), "n>0.02", (d > 0.02).sum())

def sahm():
    s = fred("SAHMREALTIME"); P("SAHMREALTIME ult 14:", {k.strftime('%Y-%m'): v for k, v in s.tail(14).items()})
    r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", json={"seriesid": ["LNS14000000"], "startyear": "2017", "endyear": "2026"}, timeout=40)
    j = r.json(); P("BLS status", j.get("status"), j.get("message"))
    d = j["Results"]["series"][0]["data"]
    u = pd.Series({pd.Timestamp(int(x["year"]), int(x["period"][1:]), 1): float(x["value"]) for x in d if x["period"].startswith("M") and x["period"] != "M13" and x["value"] not in ("-", "")}).sort_index()
    P("BLS paro ult 6:", {k.strftime('%Y-%m'): v for k, v in u.tail(6).items()}, "meses", len(u))
    u3 = u.rolling(3).mean(); sa = (u3 - u3.shift(1).rolling(12).min()).round(2)
    P("Sahm BLS ult 14:", {k.strftime('%Y-%m'): v for k, v in sa.tail(14).items()})
    j2 = s.index.intersection(sa.dropna().index); dd = (s[j2] - sa[j2])
    P("dif BLS-realtime 2018+: max abs", dd.abs().max(), "media abs", dd.abs().mean().round(3), "ult 24 max abs", dd[-24:].abs().max())
    un = fred("UNRATE"); u3f = un.rolling(3).mean(); saf = (u3f - u3f.shift(1).rolling(12).min()).round(2)
    j3 = s.index.intersection(saf.index); P("UNRATE calc vs realtime ult 24 max abs", (s[j3]-saf[j3])[-24:].abs().max())

def baa():
    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": "BAA10Y"}, headers=UA, timeout=60)
    P("fredgraph status", r.status_code, r.text[:80].replace("\n", " | "))
    g = pd.read_csv(io.StringIO(r.text)); g = pd.Series(pd.to_numeric(g.iloc[:, 1], errors="coerce").values, index=pd.to_datetime(g.iloc[:, 0])).dropna()
    a = fred("BAA10Y"); j = a.index.intersection(g.index)
    P("fredgraph", len(g), g.index[-1].date(), g.iloc[-1], "API", len(a), a.index[-1].date(), a.iloc[-1], "dif max", (a[j]-g[j]).abs().max())
    # Treasury oficial: 10 años
    r = requests.get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all", params={"type": "daily_treasury_yield_curve", "field_tdr_date_value": "2026", "page": "", "_format": "csv"}, headers=UA, timeout=60)
    P("Treasury csv", r.status_code, r.text[:200].replace("\n", " | "))
    dbaa = fred("DBAA"); dgs = fred("DGS10")
    P("DBAA ult", dbaa.index[-1].date(), dbaa.iloc[-1], "DGS10", dgs.iloc[-1], "BAA10Y", a.iloc[-1])
    for u in ["https://www.federalreserve.gov/datadownload/Choose.aspx?rel=H15", "https://www.moodys.com/research/Moodys-Bond-Indices"]:
        try:
            r = requests.get(u, headers=UA, timeout=30); P(u, r.status_code, "Baa" in r.text, "Moody" in r.text)
        except Exception as e: P(u, repr(e)[:100])

def z1():
    r = requests.get("https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip", headers=UA, timeout=120)
    P("zip status", r.status_code, len(r.content))
    z = zipfile.ZipFile(io.BytesIO(r.content)); nombres = z.namelist(); P("archivos", len(nombres), nombres[:8])
    for cod in ["FA653064100", "FA563064100", "LM653064100", "LM563064100"]:
        hall = []
        for n in nombres:
            if not n.endswith(".csv"): continue
            t = z.read(n).decode("utf-8", "ignore")
            if cod in t.split("\n", 1)[0]: hall.append(n)
        P(cod, hall[:4])
        if hall:
            df = pd.read_csv(io.BytesIO(z.read(hall[0])))
            col = [c for c in df.columns if cod in c][0]
            P("   ", df.columns[0], df.iloc[-3:, 0].tolist(), df[col].iloc[-3:].tolist(), col)
            f = fred("BOGZ1" + cod + "Q"); P("    FRED ult", f.index[-1].date(), f.iloc[-1])
    try:
        r = requests.get("https://www.federalreserve.gov/releases/z1/", headers=UA, timeout=30)
        P("z1 index", r.status_code, re.findall(r'href="([^"]*z1[^"]*\.zip)"', r.text)[:5], re.findall(r"Release Date[^<]*", r.text)[:3])
    except Exception as e: P(repr(e)[:100])

def ecy():
    r = requests.get("https://www.multpl.com/shiller-pe/table/by-month", headers=UA, timeout=40)
    P("multpl status", r.status_code, len(r.text))
    filas = re.findall(RX, r.text)
    P("filas", len(filas), filas[:4])
    m = pd.Series({pd.to_datetime(a): float(b) for a, b in filas}).sort_index()
    P("multpl ult 6", {k.strftime('%Y-%m-%d'): v for k, v in m.tail(6).items()})
    for u in ["https://www.multpl.com/10-year-treasury-rate/table/by-month", "https://www.multpl.com/inflation/table/by-month"]:
        r2 = requests.get(u, headers=UA, timeout=40); P(u, r2.status_code, re.findall(RX, r2.text)[:3])
    # Shiller
    pg = requests.get("https://shillerdata.com/", headers=UA, timeout=40).text
    url = re.findall(r'href="([^"]*ie_data\.xls[^"]*)"', pg)[0].replace("&amp;", "&"); url = "https:" + url if url.startswith("//") else url
    raw = pd.read_excel(io.BytesIO(requests.get(url, headers=UA, timeout=60).content), sheet_name="Data", header=None)
    c0 = pd.to_numeric(raw.iloc[:, 0], errors="coerce"); dat = raw[c0 > 1870]
    fecha = pd.to_numeric(dat.iloc[:, 0]); anio = np.floor(fecha).astype(int); mes = np.round((fecha - anio) * 100).astype(int)
    idx = pd.to_datetime(pd.DataFrame({"year": anio, "month": mes, "day": 1}))
    cab = raw[c0.isna()].iloc[:10]
    txt = [" ".join(str(v) for v in cab.iloc[:, k] if pd.notna(v)).upper() for k in range(raw.shape[1])]
    kc = [k for k, t in enumerate(txt) if "CAPE" in t and "TR" not in t and "YIELD" not in t and "EXCESS" not in t][0]
    ke = [k for k, t in enumerate(txt) if "YIELD" in t and ("CAPE" in t or "EXCESS" in t)]
    sh = pd.DataFrame({"CAPE": pd.to_numeric(dat.iloc[:, kc]).values, "P": pd.to_numeric(dat.iloc[:, 1]).values, "CPI": pd.to_numeric(dat.iloc[:, 4]).values, "GS10": pd.to_numeric(dat.iloc[:, 6], errors="coerce").values,
                       "ECY": pd.to_numeric(dat.iloc[:, ke[0]], errors="coerce").values * 100 if ke else np.nan}, index=idx.values)
    P("Shiller ult 6\n", sh.tail(6).round(4).to_string())
    j = m.index.intersection(sh.index); d = (m[j] - sh["CAPE"][j])
    P("multpl vs Shiller CAPE comunes", len(j), "ult 24 dif:", d[-24:].round(2).tolist())
    cpi = fred("CPIAUCNS"); gs = fred("GS10")
    P("FRED CPIAUCNS ult", cpi.index[-1].date(), cpi.iloc[-1], "GS10", gs.index[-1].date(), gs.iloc[-1])
    j2 = gs.index.intersection(sh.index); P("GS10 FRED vs Shiller ult 12 dif", (gs[j2]-sh["GS10"][j2])[-12:].round(3).tolist())
    j3 = cpi.index.intersection(sh.index); P("CPI FRED vs Shiller ult 12 dif", (cpi[j3]-sh["CPI"][j3])[-12:].round(3).tolist())
    infl = (cpi / cpi.shift(120)) ** 0.1 - 1
    e_alt = 100 / m - (gs.reindex(m.index) - 100 * infl.reindex(m.index))
    jj = e_alt.dropna().index.intersection(sh["ECY"].dropna().index)
    P("ECY alt vs Shiller ult 24 (alt, sh):", [(k.strftime('%Y-%m'), round(e_alt[k], 2), round(sh['ECY'][k], 2)) for k in jj[-24:]])

for n, f in [("VIX", vix), ("SAHM", sahm), ("BAA", baa), ("Z1", z1), ("ECY", ecy)]:
    bloque(n, f)
open("sonda_resultado.txt", "w").write("\n".join(out))
