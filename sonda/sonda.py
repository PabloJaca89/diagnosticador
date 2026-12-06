"""Sonda 2 (06-12-2026)."""
import io, json
import requests, pandas as pd
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
R = {}


def p(n, f):
    try:
        R[n] = f()
    except Exception as e:  # noqa
        R[n] = "ERROR " + str(e)[:300]
    print("=====", n, "\n", json.dumps(R[n], ensure_ascii=False, default=str)[:4000], flush=True)


def kalshi():
    r = requests.get("https://api.elections.kalshi.com/trade-api/v2/markets", headers=H, timeout=30,
                     params={"event_ticker": "KXFEDDECISION-26DEC"})
    d = r.json()
    ms = d.get("markets", [])
    out = {"status": r.status_code, "n": len(ms), "claves": sorted(ms[0].keys()) if ms else None}
    out["mercados"] = [{k: m.get(k) for k in m if any(s in k for s in ("price", "bid", "ask", "sub_title", "volume", "ticker", "status", "interest"))}
                       for m in ms]
    r2 = requests.get("https://api.elections.kalshi.com/trade-api/v2/markets", headers=H, timeout=30,
                      params={"event_ticker": "KXFED-27JUN"})
    out["kxfed"] = [{k: m.get(k) for k in m if any(s in k for s in ("price", "sub_title", "ticker", "strike", "floor", "cap"))}
                    for m in r2.json().get("markets", [])][:8]
    return out


def td():
    r = requests.get("https://www.treasurydirect.gov/TA_WS/securities/auctioned", headers=H, timeout=60, params={"format": "json", "days": 45})
    d = r.json()
    x = [y for y in d if y.get("securityType") == "Note" and y.get("securityTerm") == "10-Year"]
    return {"claves": sorted(d[0].keys()), "ejemplo10": x[:2]}


def ecb():
    out = {}
    for k in ("EON/D.EONIA_TO.RATE", "FM/D.U2.EUR.4F.MM.EONIA.HSTA", "FM/D.U2.EUR.4F.KR.MRR_FR.LEV"):
        r = requests.get("https://data-api.ecb.europa.eu/service/data/" + k, headers=H, timeout=60,
                         params={"format": "csvdata", "startPeriod": "1999-01"})
        if r.status_code != 200:
            out[k] = r.status_code
            continue
        df = pd.read_csv(io.StringIO(r.text))
        out[k] = {"n": len(df), "primero": df[["TIME_PERIOD", "OBS_VALUE"]].iloc[0].tolist(), "ultimo": df[["TIME_PERIOD", "OBS_VALUE"]].iloc[-1].tolist()}
    return out


def eurostat():
    out = {}
    for geo in ("EA21", "EA", "EA20"):
        r = requests.get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ei_bssi_m_r2", headers=H, timeout=60,
                         params={"geo": geo, "indic": "BS-ESI-I", "s_adj": "SA", "format": "JSON", "lang": "EN", "sinceTimePeriod": "2025-06"})
        d = r.json()
        if "value" not in d:
            out[geo] = {"status": r.status_code}
            continue
        t = {v: k for k, v in d["dimension"]["time"]["category"]["index"].items()}
        out[geo] = sorted((t[int(i)], v) for i, v in d["value"].items())[-4:]
    return out


for n, f in (("kalshi", kalshi), ("td", td), ("ecb", ecb), ("eurostat", eurostat)):
    p(n, f)
json.dump(R, open("sonda/r2.json", "w"), ensure_ascii=False, indent=1, default=str)
