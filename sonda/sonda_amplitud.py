"""Sonda 17-12-2026: fuentes gratuitas del % de valores del S&P 500 sobre su media de 50 y 200 sesiones."""
import re, requests, pandas as pd, io
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
def prueba(nombre, url):
    try:
        r = requests.get(url, headers=UA, timeout=30)
        print(f"== {nombre} {url} -> HTTP {r.status_code}, {len(r.text)} bytes")
        return r.text if r.ok else ""
    except Exception as ex:
        print(f"== {nombre} ERROR {ex}"); return ""
for s in ["S5FI", "S5TH", "S5TW"]:
    t = prueba(f"EODData {s}", f"https://www.eoddata.com/stockquote/INDEX/{s}.htm")
    if t:
        try:
            for df in pd.read_html(io.StringIO(t)):
                if any("Close" in str(c) for c in df.columns):
                    print(df.head(12).to_string())
        except Exception as ex:
            print("read_html:", ex)
        m = re.search(r"\d{1,2} \w{3} \d{2} \d{2}:\d{2}", t); print("sello:", m.group(0) if m else None)
for s in ["%24S5FI", "%24S5TH"]:
    t = prueba(f"Barchart {s}", f"https://www.barchart.com/stocks/quotes/{s}/overview")
    for k in ['"lastPrice"', '"tradeTime"', '"previousPrice"']:
        m = re.search(k + r'\s*:\s*"?([^",}]+)', t); print(k, m.group(1) if m else None)
t = prueba("Investing", "https://www.investing.com/indices/s-p-500-stocks-above-50-day-average-historical-data")
print("investing tabla:", "data-test=\"historical-data-table\"" in t)
t = prueba("Stooq ^s5fi", "https://stooq.com/q/d/l/?s=%5Es5fi&i=d"); print(t[:200])
