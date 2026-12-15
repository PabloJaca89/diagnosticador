import re, io, time, requests, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
out = []
def P(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
def prueba(u, pat=None, timeout=40, **k):
    t = time.time()
    try:
        r = requests.get(u, headers=UA, timeout=timeout, **k)
        tx = r.text
        P(f"\n{u}\n  status {r.status_code} bytes {len(tx)} ({time.time()-t:.0f}s) tipo {r.headers.get('content-type')}")
        if pat:
            P("  ", [m if isinstance(m, str) else m for m in re.findall(pat, tx, flags=re.S)[:6]])
        else:
            P("  ", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", tx))[:300])
        return r
    except Exception as e:
        P(f"\n{u}\n  ERROR {repr(e)[:160]} ({time.time()-t:.0f}s)")
CAPE = r"(?i)(?:shiller|cape)[^<]{0,80}?(\d{2}\.\d{1,2})"
for u in ["https://www.multpl.com/shiller-pe", "http://www.multpl.com/shiller-pe/table/by-month", "https://multpl.com/shiller-pe/table/by-month",
          "https://www.gurufocus.com/shiller-PE.php", "https://www.gurufocus.com/economic_indicators/56/sp-500-shiller-pe-ratio",
          "https://www.longtermtrends.net/data-cape-ratio/", "https://www.longtermtrends.net/sp500-cape-ratio/",
          "https://worldperatio.com/index/sp-500/", "https://www.currentmarketvaluation.com/models/s&p500-cape-ratio.php",
          "http://www.econ.yale.edu/~shiller/data/ie_data.xls", "https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/ie_data.xls",
          "https://ycharts.com/indicators/cyclically_adjusted_pe_ratio", "https://www.barclays.com/", "https://data.nasdaq.com/api/v3/datasets/MULTPL/SHILLER_PE_RATIO_MONTH.csv?rows=3"]:
    prueba(u, CAPE)
pg = requests.get("https://shillerdata.com/", headers=UA, timeout=40).text
P("\nshillerdata enlaces:", re.findall(r'href="([^"]*\.xls[^"]*)"', pg)[:5])
for u, kw in [("https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAA10Y&cosd=2026-10-01", {}), ("https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAA10Y", {"timeout": 150}),
              ("https://fred.stlouisfed.org/series/BAA10Y", {}), ("https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=BAA10Y", {})]:
    to = kw.pop("timeout", 60); prueba(u, None, timeout=to)
for u in ["https://www.federalreserve.gov/releases/h15/", "https://www.moodys.com/web/en/us/insights/data-stories.html"]:
    prueba(u, r"(?i)(moody[^<]{0,60}|baa[^<]{0,60})")
prueba("https://query2.finance.yahoo.com/v8/finance/chart/%5EVIX?range=1mo&interval=1d", None)
open("sonda_resultado.txt", "w").write("\n".join(out))
