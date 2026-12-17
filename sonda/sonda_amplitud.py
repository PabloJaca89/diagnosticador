"""Sonda 17-12-2026 (3): lectura de EODData y respaldo con Yahoo (spark) para el % de valores del S&P 500 sobre su media de 50 y 200 sesiones."""
import re, time, requests, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
def eod(sim):
    t = requests.get(f"https://www.eoddata.com/stockquote/INDEX/{sim}.htm", headers=UA, timeout=30).text
    p = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", t))
    filas = re.findall(r"(\d{2} [A-Z][a-z]{2} \d{2})[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+([\d.,]+)[ |]+", p)
    return pd.Series({pd.to_datetime(f, format="%d %b %y"): float(c.replace(",", "")) for f, _, _, _, c in filas}).sort_index()
for s in ("S5FI", "S5TH"):
    print(s, eod(s).to_dict())
lista = pd.read_csv("datos/sp500_lista.csv")["Symbol"].astype(str).str.replace(".", "-", regex=False).tolist()
print("valores en la lista:", len(lista))
for ver in ("v7", "v8"):
    r = requests.get(f"https://query1.finance.yahoo.com/{ver}/finance/spark", params={"symbols": ",".join(lista[:20]), "range": "1y", "interval": "1d"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    print(ver, r.status_code, r.text[:600])
# cálculo completo con v8 en lotes de 20
cierres, n_pet, t0 = {}, 0, time.time()
for k in range(0, len(lista), 20):
    r = requests.get("https://query1.finance.yahoo.com/v8/finance/spark", params={"symbols": ",".join(lista[k:k + 20]), "range": "1y", "interval": "1d"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30); n_pet += 1
    if r.status_code != 200:
        print("lote", k, r.status_code, r.text[:200]); continue
    for sym, v in r.json().items():
        try:
            idx = pd.to_datetime(v["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
            cierres[sym] = pd.Series(v["close"], index=idx, dtype=float)
        except Exception as ex:
            print("sin datos", sym, str(ex)[:60])
    time.sleep(0.3)
df = pd.DataFrame(cierres)
df = df[~df.index.duplicated(keep="last")].sort_index()
print("peticiones", n_pet, "valores con datos", df.shape, f"{time.time() - t0:.0f}s")
for n in (50, 200):
    m = df.rolling(n, min_periods=n).mean()
    ok = df.notna() & m.notna()
    pct = ((df > m) & ok).sum(axis=1) / ok.sum(axis=1) * 100
    print(n, pct.tail(10).round(2).to_dict(), "valores válidos último día:", int(ok.sum(axis=1).iloc[-1]))
