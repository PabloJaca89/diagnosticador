# Sonda (13-12-2026): diagnóstico del calendario de Nasdaq día a día (tiempo, estado, filas, empresas del S&P 500).
import sys, datetime as dt, time, requests
sys.path.insert(0, "sonda")
import recompras as rc
lista = rc.lista_sp500([]); sp = set(rc._norm(s) for s in lista.Symbol)
d = dt.date(2026, 12, 9); fin = dt.date(2027, 3, 23); vistos = set()
ses = requests.Session()
while d <= fin:
    if d.weekday() < 5:
        t0 = time.time()
        try:
            r = ses.get(rc.URL_CAL, params={"date": d.isoformat()}, headers=rc.UA, timeout=(10, 20))
            rows = ((r.json() or {}).get("data") or {}).get("rows") or []
            s = {rc._norm(x.get("symbol")) for x in rows} & sp; vistos |= s
            print(d, r.status_code, len(rows), "sp", len(s), "acum", len(vistos), f"{time.time() - t0:.1f}s", flush=True)
        except Exception as ex:
            print(d, "ERROR", repr(ex)[:120], f"{time.time() - t0:.1f}s", flush=True)
    d += dt.timedelta(days=1)
falt = sorted(sp - vistos); print("faltan", len(falt), falt[:80])
