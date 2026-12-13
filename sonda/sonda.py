# Sonda (13-12-2026): fuentes para el blackout de recompras por empresa (fechas de resultados del S&P 500).
import requests, json, io, datetime as dt
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
def p(*a): print(*a, flush=True)
for d in ("2026-01-29", "2026-02-05", "2026-12-15", "2027-01-14", "2027-01-28", "2027-02-04"):
    try:
        r = requests.get(f"https://api.nasdaq.com/api/calendar/earnings?date={d}", headers=H, timeout=30)
        j = r.json(); rows = (j.get("data") or {}).get("rows") or []
        p("NASDAQ", d, r.status_code, len(rows), json.dumps(rows[:2])[:600])
    except Exception as e:
        p("NASDAQ", d, "ERROR", repr(e)[:300])
for u in ("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv",
          "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"):
    try:
        r = requests.get(u, headers={"User-Agent": H["User-Agent"]}, timeout=30)
        p("LISTA", u, r.status_code, len(r.text), r.text[:300].replace("\n", " | "))
    except Exception as e:
        p("LISTA", u, "ERROR", repr(e)[:300])
# Nasdaq: datos de una empresa (fecha de resultados prevista)
for s in ("AAPL", "JPM"):
    try:
        r = requests.get(f"https://api.nasdaq.com/api/analyst/{s}/earnings-date", headers=H, timeout=30)
        p("NASDAQ_EMPRESA", s, r.status_code, r.text[:500])
    except Exception as e:
        p("NASDAQ_EMPRESA", s, "ERROR", repr(e)[:300])
