# Sonda (13-12-2026): prueba de recompras.py (blackout de recompras empresa por empresa) con varias fechas de referencia.
import sys, datetime as dt, time
sys.path.insert(0, "sonda")
import recompras as rc
for h in ("2026-12-13", "2026-12-01", "2026-01-23", "2026-02-06"):
    t0 = time.time(); av = []
    try:
        r = rc.calcular(dt.date.fromisoformat(h), av, guardar=False)
        c = r["curva"]
        sem = {d.isoformat(): round(v, 1) for d, v in c.items() if (d - r["consulta"]).days % 7 == 0}
        print(h, "hoy", round(r["hoy_pct"], 1), "% | empresas", r["empresas"], "de", r["en_lista"], "| cruces", [(d.isoformat(), x) for d, x in r["cruces"]],
              "| valido hasta", r["fin_valido"], "| avisos", av, "|", round(time.time() - t0), "s", flush=True)
        print("   semanal", sem, flush=True)
    except Exception as ex:
        print(h, "ERROR", repr(ex)[:300], flush=True)
