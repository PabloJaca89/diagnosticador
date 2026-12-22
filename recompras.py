"""Blackout de recompras estimado empresa por empresa (petición del autor, 13-12-2026).

Cada empresa del S&P 500 deja de recomprar acciones por iniciativa propia desde unas 5 semanas (35 días) antes de publicar resultados
hasta unas 48 horas (2 días) después (Goldman Sachs). Con la fecha de resultados de cada empresa y su capitalización se calcula qué
parte del S&P 500 (por capitalización) está en blackout cada día.

Fecha de resultados de cada empresa:
- próximas 3 semanas: la del calendario de resultados de Nasdaq (anunciada por la empresa o, si aún no, estimada por Zacks);
- más adelante: la del mismo trimestre del año anterior + 364 días (mismo día de la semana). No se usan las fechas lejanas del
  calendario de Nasdaq porque Zacks agrupa muchas empresas en un mismo día (p. ej. 312 el 04-02-2027).
Comprobación (13-12-2026): con este método, el 01-12-2026 estaba en blackout el 7 % del S&P 500 por capitalización; Citadel
Securities estimó que el 93 % estaba fuera.

Fuentes: lista del S&P 500 de https://github.com/datasets/s-and-p-500-companies (a partir de Wikipedia); fechas y capitalización del
calendario de Nasdaq (https://www.nasdaq.com/market-activity/earnings). Histórico propio: datos/resultados_historico.csv (se amplía
cada día con las fechas reales de los días pasados). Copia de la lista: datos/sp500_lista.csv."""
import os
import io
import time
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import requests

ANTES, DESPUES = 35, 2          # días antes y después de publicar resultados
ANUNCIADAS = 21                 # días hacia delante en los que se usa la fecha del calendario de Nasdaq
ATRAS = 7                       # días hacia atrás que se vuelven a consultar (fechas reales recientes)
HORIZONTE = 120                 # días de la curva hacia delante
GUARDAR_DIAS = 430              # días de histórico que se conservan
URL_LISTA = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
URL_CAL = "https://api.nasdaq.com/api/calendar/earnings"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
      "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
F_LISTA = "datos/sp500_lista.csv"
F_HIST = "datos/resultados_historico.csv"


def _norm(s):
    return str(s).upper().replace(".", "").replace("/", "").replace("-", "").replace(" ", "")


def _cap(x):
    try:
        return float(str(x).replace("$", "").replace(",", ""))
    except Exception:  # noqa
        return float("nan")


def lista_sp500(avisos):
    try:
        r = requests.get(URL_LISTA, headers={"User-Agent": UA["User-Agent"]}, timeout=(10, 30))
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        if len(df) < 450 or "Symbol" not in df:
            raise RuntimeError(f"lista incompleta ({len(df)} empresas)")
        os.makedirs("datos", exist_ok=True)
        df[["Symbol", "Security"]].to_csv(F_LISTA, index=False)
        return df[["Symbol", "Security"]]
    except Exception as ex:  # noqa
        if os.path.exists(F_LISTA):
            avisos.append(("Lista de empresas del S&P 500", f"no se pudo descargar ({str(ex)[:60]}); se usa la copia guardada"))
            return pd.read_csv(F_LISTA)
        raise


def _dia(d):
    for _ in range(3):
        try:
            r = requests.get(URL_CAL, params={"date": d.isoformat()}, headers=UA, timeout=(10, 30))
            if r.status_code == 200:
                return d, ((r.json() or {}).get("data") or {}).get("rows") or []
        except Exception:  # noqa
            pass
        time.sleep(2)
    return d, None


def calendario_nasdaq(dias):
    """{día: filas} del calendario de resultados de Nasdaq (8 peticiones a la vez: cada una tarda unos 9 s)."""
    with ThreadPoolExecutor(8) as ex:
        return dict(ex.map(_dia, dias))


def calcular(hoy, avisos, sp_lista=None):
    lista = sp_lista if sp_lista is not None else lista_sp500(avisos)
    sp = set(_norm(s) for s in lista["Symbol"])
    hist = pd.read_csv(F_HIST, parse_dates=["fecha_resultados"]) if os.path.exists(F_HIST) else \
        pd.DataFrame(columns=["fecha_resultados", "simbolo", "cap", "trimestre_fiscal"])
    hist["fecha_resultados"] = pd.to_datetime(hist["fecha_resultados"]).dt.date
    dias = [hoy + dt.timedelta(days=k) for k in range(-ATRAS, ANUNCIADAS + 1)]
    dias = [d for d in dias if d.weekday() < 5]
    cal = calendario_nasdaq(dias)
    malos = [d for d, f in cal.items() if f is None]
    if len(malos) > len(dias) / 2:
        avisos.append(("Fechas de resultados (Nasdaq)", f"el calendario no respondió ({len(malos)} de {len(dias)} días); "
                       "se estiman todas con el histórico guardado"))
    anunciadas = {}
    nuevas = []
    for d, filas in cal.items():
        if filas is None:
            continue
        for x in filas:
            s = _norm(x.get("symbol"))
            if s not in sp:
                continue
            if d < hoy:
                nuevas.append((d, s, _cap(x.get("marketCap")), x.get("fiscalQuarterEnding")))
            else:
                anunciadas.setdefault(s, []).append((d, _cap(x.get("marketCap"))))
    ok_pasados = {d for d, f in cal.items() if f is not None and d < hoy}
    ok_futuros = {d for d, f in cal.items() if f is not None and d >= hoy}
    if ok_pasados:
        hist = hist[~hist["fecha_resultados"].isin(ok_pasados)]
        hist = pd.concat([hist, pd.DataFrame(nuevas, columns=hist.columns)], ignore_index=True)
    hist = hist[hist["fecha_resultados"] >= hoy - dt.timedelta(days=GUARDAR_DIAS)].drop_duplicates()
    hist = hist.sort_values(["fecha_resultados", "simbolo"])
    hist.to_csv(F_HIST, index=False)
    # Capitalización: la más reciente de cada empresa (calendario de hoy si aparece; si no, la del histórico)
    cap = hist.sort_values("fecha_resultados").groupby("simbolo")["cap"].last().to_dict()
    for s, v in anunciadas.items():
        c = max((c_ for _, c_ in v if c_ == c_), default=None)
        if c:
            cap[s] = c
    cap = {s: c for s, c in cap.items() if s in sp and c == c and c > 0}
    fechas = {}
    lim_anun = hoy + dt.timedelta(days=ANUNCIADAS)
    for s in cap:
        h = sorted(hist.loc[hist.simbolo == s, "fecha_resultados"])
        reales = [f for f in h if f >= hoy - dt.timedelta(days=DESPUES + 1)]
        est = [f + dt.timedelta(days=364) for f in h if f + dt.timedelta(days=364) >= hoy - dt.timedelta(days=DESPUES + 1)]
        an = sorted({d for d, _ in anunciadas.get(s, [])})
        # dentro de las 3 semanas manda el calendario: se quitan las estimaciones de ese tramo y las de ±35 días de una fecha anunciada
        # (si el calendario no respondió un día, se mantiene la estimación de ese día)
        est = [f for f in est if not (f <= lim_anun and f in ok_futuros) and not any(abs((f - a).days) <= ANTES for a in an)]
        fechas[s] = sorted(set(reales + an + est))
    total = sum(cap.values())
    curva = {}
    for k in range(HORIZONTE + 1):
        t = hoy + dt.timedelta(days=k)
        en = sum(cap[s] for s, fs in fechas.items() if any(f - dt.timedelta(days=ANTES) <= t <= f + dt.timedelta(days=DESPUES) for f in fs))
        curva[t] = 100 * en / total
    cruces = []
    ds = sorted(curva)
    for a, b in zip(ds, ds[1:]):
        if curva[a] < 50 <= curva[b]:
            cruces.append((b, "sube"))
        elif curva[a] >= 50 > curva[b]:
            cruces.append((b, "baja"))
    return {"hoy_pct": curva[hoy], "curva": curva, "cruces": cruces, "empresas": len(cap), "en_lista": len(sp),
            "con_fecha_anunciada": len(anunciadas), "dias_sin_respuesta": len(malos)}
