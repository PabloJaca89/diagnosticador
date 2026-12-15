import time, requests, pandas as pd
UA = {"User-Agent": "Mozilla/5.0"}
out = []
def P(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
for n in ["VIX", "VIX3M", "COR3M", "DSPX", "SKEW"]:
    ref = pd.read_csv(f"https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{n}_History.csv")
    ref = pd.Series(pd.to_numeric(ref.iloc[:, -1], errors="coerce").values, index=pd.to_datetime(ref.iloc[:, 0], format="%m/%d/%Y")).dropna()
    if n != "SKEW":
        b = requests.get(f"https://ts-api.cnbc.com/harmony/app/bars/.{n}/1D/19900101000000/20261231235959/adjusted/EST5EDT.json", headers=UA, timeout=60).json()["barData"]["priceBars"]
        c = pd.Series({pd.to_datetime(x["tradeTime"][:8]): float(x["close"]) for x in b})
        src = "CNBC"
    else:
        r = requests.get("https://query2.finance.yahoo.com/v8/finance/chart/%5ESKEW", params={"period1": "631152000", "period2": str(int(time.time())), "interval": "1d"}, headers=UA, timeout=60)
        res = r.json()["chart"]["result"][0]
        c = pd.Series(res["indicators"]["quote"][0]["close"], index=pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize()).dropna()
        src = "Yahoo"
    j = c.index.intersection(ref.index); d = (c[j] - ref[j]).abs()
    P(n, src, "Cboe", len(ref), ref.index[0].date(), "|", src, len(c), c.index[0].date(), c.index[-1].date(), "| comunes", len(j),
      "dif max", round(d.max(), 4), "n>0.01", int((d > 0.01).sum()), "ult 500 dif max", round(d[-500:].max(), 4),
      "solo Cboe", len(ref.index.difference(c.index)), "solo fuente", len(c.index.difference(ref.index)))
open("sonda_resultado.txt", "w").write("\n".join(out))
