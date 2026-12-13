# Sonda (13-12-2026): repaso de fuentes. (1) TreasuryDirect: ¿faltan las reaperturas de 10 y 30 años? (2) OFR FSI: último dato.
# (3) CNBC: fechas y precios de liquidación / último de los contratos de Brent. (4) FRED IORB y SOFR últimos.
import requests, io, json, os
import pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
def p(*a): print(*a, flush=True)
for tipo, plazo in (("Note", "10-Year"), ("Note", "9-Year 11-Month"), ("Note", "9-Year 10-Month"), ("Bond", "30-Year"), ("Bond", "29-Year 11-Month"),
                    ("Bond", "29-Year 10-Month"), ("Note", "2-Year")):
    try:
        d = requests.get("https://www.treasurydirect.gov/TA_WS/securities/search", params={"securityType": tipo, "securityTerm": plazo, "format": "json"},
                         headers=UA, timeout=60).json()
        fs = sorted([(x.get("auctionDate", "")[:10], x.get("bidToCoverRatio"), x.get("highYield"), x.get("reopening")) for x in d if x.get("bidToCoverRatio")])
        p("TD", plazo, len(d), "últimas:", fs[-3:])
    except Exception as ex:
        p("TD", plazo, "ERROR", repr(ex)[:200])
# también la consulta genérica de subastas recientes
try:
    d = requests.get("https://www.treasurydirect.gov/TA_WS/securities/auctioned", params={"format": "json", "days": 20}, headers=UA, timeout=60).json()
    p("TD recientes:", [(x.get("auctionDate", "")[:10], x.get("securityTerm"), x.get("reopening"), x.get("bidToCoverRatio")) for x in d if x.get("securityType") in ("Note", "Bond")])
except Exception as ex:
    p("TD recientes ERROR", repr(ex)[:200])
try:
    t = requests.get("https://www.financialresearch.gov/financial-stress-index/data/fsi.csv", headers=UA, timeout=60).text
    df = pd.read_csv(io.StringIO(t)); p("OFR últimas filas:", df.tail(3).iloc[:, :3].to_dict("records"))
except Exception as ex:
    p("OFR ERROR", repr(ex)[:200])
try:
    simb = "|".join(f"@LCO.{k}" for k in range(1, 14))
    r = requests.get("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol",
                     params={"symbols": simb, "requestMethod": "itv", "noform": "1", "partnerId": "2", "fund": "1", "exthrs": "1", "output": "json", "events": "1"},
                     headers=UA, timeout=60).json()
    for q in r["FormattedQuoteResult"]["FormattedQuote"]:
        p("CNBC", q.get("symbol"), q.get("name"), "last", q.get("last"), q.get("last_time"), "settle", q.get("settlePrice"), q.get("settleDate"), "vol", q.get("volume"))
except Exception as ex:
    p("CNBC ERROR", repr(ex)[:200])
k = os.environ.get("FRED_API_KEY") or os.environ.get("FRED_KEY")
p("FRED key presente:", bool(k))
if k:
    for s in ("IORB", "SOFR", "DGS10", "WRESBAL"):
        j = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": s, "api_key": k, "file_type": "json", "sort_order": "desc", "limit": 4}, timeout=60).json()
        p("FRED", s, [(o["date"], o["value"]) for o in j.get("observations", [])])
