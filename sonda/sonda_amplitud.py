"""Sonda 17-12-2026 (2): Investing.com como segunda fuente del % de valores del S&P 500 sobre su media de 50 y 200 sesiones."""
import re, json, requests
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
for nombre, url in [("50", "https://www.investing.com/indices/s-p-500-stocks-above-50-day-average-historical-data"),
                    ("200", "https://www.investing.com/indices/s-p-500-stocks-above-200-day-average-historical-data")]:
    r = requests.get(url, headers=UA, timeout=30)
    t = r.text
    print("==", nombre, r.status_code, len(t))
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', t, re.S)
    print("NEXT_DATA:", bool(m))
    for k in ["32.4", "28.03", "45.32", "43.73", "historicalData", "rowDate", "last_close", "lastClose"]:
        p = t.find(k); print(k, p, t[max(0, p-150):p+150].replace("\n", " ") if p >= 0 else "")
