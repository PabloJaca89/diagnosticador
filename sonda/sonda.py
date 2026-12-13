# Sonda (13-12-2026): (a) ¿el calendario de Nasdaq admite peticiones en paralelo? (b) el 04-02-2027, ¿fechas reales o de relleno?
# (c) histórico de fechas de resultados de los últimos 12 meses (para estimar las que aún no hay: misma fecha del año pasado + 364 días).
import sys, datetime as dt, time, requests, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "sonda")
import recompras as rc
import pandas as pd
lista = rc.lista_sp500([]); sp = set(rc._norm(s) for s in lista.Symbol)
def uno(d):
    t0 = time.time()
    for k in range(3):
        try:
            r = requests.get(rc.URL_CAL, params={"date": d.isoformat()}, headers=rc.UA, timeout=(10, 30))
            if r.status_code == 200:
                return d, ((r.json() or {}).get("data") or {}).get("rows") or [], time.time() - t0, r.status_code
        except Exception:
            pass
        time.sleep(2)
    return d, None, time.time() - t0, None
dias = [dt.date(2027, 1, 19) + dt.timedelta(days=k) for k in range(14)]
dias = [d for d in dias if d.weekday() < 5]
for hilos in (4, 8):
    t0 = time.time()
    with ThreadPoolExecutor(hilos) as ex:
        res = list(ex.map(uno, dias))
    print("paralelo", hilos, "hilos:", len(dias), "días en", round(time.time() - t0, 1), "s; por petición", [round(x[2], 1) for x in res], "filas", [len(x[1] or []) for x in res], flush=True)
_, rows, _, _ = uno(dt.date(2027, 2, 4))
ly = collections.Counter((x.get("lastYearRptDt") or "")[:5] for x in rows)
print("04-02-2027: filas", len(rows), "lastYearRptDt más frecuentes", ly.most_common(15), flush=True)
spr = [x for x in rows if rc._norm(x.get("symbol")) in sp]
print("   S&P:", [(x["symbol"], x.get("lastYearRptDt"), x.get("fiscalQuarterEnding")) for x in spr[:40]], flush=True)
# (c) histórico
ini, fin = dt.date(2025, 12, 1), dt.date(2026, 12, 12)
todos = [ini + dt.timedelta(days=k) for k in range((fin - ini).days + 1)]
todos = [d for d in todos if d.weekday() < 5]
t0 = time.time(); filas = []; malos = []
with ThreadPoolExecutor(8) as ex:
    for d, rows, s, st in ex.map(uno, todos):
        if rows is None:
            malos.append(d.isoformat()); continue
        for x in rows:
            sy = rc._norm(x.get("symbol"))
            if sy in sp:
                filas.append((d.isoformat(), sy, rc._cap(x.get("marketCap")), x.get("fiscalQuarterEnding")))
h = pd.DataFrame(filas, columns=["fecha_resultados", "simbolo", "cap", "trimestre_fiscal"]).drop_duplicates()
h.to_csv("sonda/resultados_historico.csv", index=False)
print("historico:", len(todos), "días en", round(time.time() - t0), "s; fallidos", malos, "| empresas S&P", h.simbolo.nunique(), "de", len(sp),
      "| fechas por empresa", h.groupby("simbolo").size().value_counts().sort_index().to_dict(), flush=True)
print("sin ninguna fecha:", sorted(sp - set(h.simbolo)), flush=True)
