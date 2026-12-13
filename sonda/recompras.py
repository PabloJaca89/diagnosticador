"""Blackout de recompras estimado empresa por empresa (petición de Pablo, 13-12-2026).

Cada empresa del S&P 500 deja de recomprar acciones por iniciativa propia desde unas 5 semanas (35 días) antes de publicar resultados
hasta unas 48 horas (2 días) después (Goldman Sachs). Con la fecha de resultados de cada empresa (calendario de Nasdaq; si la empresa
aún no la ha anunciado, la estima Zacks a partir de sus fechas de años anteriores) y su capitalización, se calcula qué parte del S&P 500
(por capitalización) está en blackout cada día.

Fuentes:
- Lista de empresas del S&P 500: https://github.com/datasets/s-and-p-500-companies (actualizada a partir de Wikipedia).
- Fechas de resultados y capitalización: calendario de resultados de Nasdaq (https://www.nasdaq.com/market-activity/earnings).
Copias guardadas: datos/sp500_lista.csv y datos/resultados_empresas.csv (se usan si la descarga falla, con aviso)."""
import os
import io
import time
import datetime as dt
import pandas as pd
import requests

ANTES, DESPUES = 35, 2          # días antes y después de publicar resultados
VENTANA = 100                   # días hacia delante que se consultan en el calendario
HORIZONTE = VENTANA - ANTES     # días hacia delante para los que el cálculo es completo
URL_LISTA = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
URL_CAL = "https://api.nasdaq.com/api/calendar/earnings"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
      "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
F_LISTA = "datos/sp500_lista.csv"
F_RES = "datos/resultados_empresas.csv"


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
            avisos.append(("Lista de empresas del S&P 500", f"no se pudo descargar ({str(ex)[:60]}); copia guardada"))
            return pd.read_csv(F_LISTA)
        raise


def calendario_nasdaq(desde, hasta, pausa=0.25):
    """Filas del calendario de resultados de Nasdaq para cada día laborable entre desde y hasta (incluidos)."""
    filas, fallos_seguidos, dias_ok = [], 0, 0
    ses = requests.Session()
    d = desde
    while d <= hasta:
        if d.weekday() < 5:
            ok = False
            for intento in range(2):
                try:
                    r = ses.get(URL_CAL, params={"date": d.isoformat()}, headers=UA, timeout=(10, 20))
                    if r.status_code == 200:
                        rows = ((r.json() or {}).get("data") or {}).get("rows") or []
                        for x in rows:
                            filas.append((d, _norm(x.get("symbol")), _cap(x.get("marketCap"))))
                        ok = True
                        break
                except Exception:  # noqa
                    pass
                time.sleep(1.5)
            if ok:
                dias_ok += 1; fallos_seguidos = 0
            else:
                fallos_seguidos += 1
                if fallos_seguidos >= 4:
                    raise RuntimeError(f"Nasdaq no responde (4 días seguidos sin datos, último {d:%d-%m-%Y})")
            time.sleep(pausa)
        d += dt.timedelta(days=1)
    return pd.DataFrame(filas, columns=["fecha_resultados", "simbolo", "cap"]), dias_ok


def calcular(hoy, avisos, desde_dias=ANTES + DESPUES, guardar=True):
    """Devuelve dict con: hoy_pct, curva (fecha -> % en blackout), cruces del 50 %, cobertura y fecha de consulta.
    desde_dias: días hacia atrás que se consultan (para ver blackouts que empezaron antes de hoy no hace falta, pero sí para comprobar el pasado)."""
    lista = lista_sp500(avisos)
    sp = {_norm(s): n for s, n in zip(lista["Symbol"], lista["Security"])}
    desde = hoy - dt.timedelta(days=DESPUES + 2)
    hasta = hoy + dt.timedelta(days=VENTANA)
    consulta = hoy
    try:
        cal, dias_ok = calendario_nasdaq(desde, hasta)
        if dias_ok < 0.8 * sum(1 for k in range((hasta - desde).days + 1) if (desde + dt.timedelta(days=k)).weekday() < 5):
            raise RuntimeError(f"calendario incompleto ({dias_ok} días con datos)")
        cal = cal[cal.simbolo.isin(sp)]
        if cal.simbolo.nunique() < 350:
            raise RuntimeError(f"solo {cal.simbolo.nunique()} empresas del S&P 500 en el calendario")
        if guardar:
            c2 = cal.copy(); c2["consulta"] = hoy.isoformat()
            c2.to_csv(F_RES, index=False)
    except Exception as ex:  # noqa
        if not os.path.exists(F_RES):
            raise
        c2 = pd.read_csv(F_RES, parse_dates=["fecha_resultados", "consulta"])
        consulta = c2["consulta"].iloc[0].date()
        if (hoy - consulta).days > 7:
            raise RuntimeError(f"Nasdaq: {str(ex)[:80]}; la copia guardada es del {consulta:%d-%m-%Y} (demasiado antigua)")
        avisos.append(("Fechas de resultados (Nasdaq)", f"{str(ex)[:80]}; copia guardada del {consulta:%d-%m-%Y}"))
        cal = c2[["fecha_resultados", "simbolo", "cap"]].copy()
        cal["fecha_resultados"] = pd.to_datetime(cal["fecha_resultados"]).dt.date
    caps = cal.groupby("simbolo")["cap"].max().dropna()
    caps = caps[caps > 0]
    fechas = cal[cal.simbolo.isin(caps.index)].groupby("simbolo")["fecha_resultados"].apply(lambda s: sorted(set(s)))
    total = float(caps.sum())
    fin_valido = consulta + dt.timedelta(days=HORIZONTE)
    curva = {}
    t = hoy
    while t <= fin_valido:
        en = sum(caps[s] for s, fs in fechas.items() if any(f - dt.timedelta(days=ANTES) <= t <= f + dt.timedelta(days=DESPUES) for f in fs))
        curva[t] = 100 * en / total
        t += dt.timedelta(days=1)
    cruces = []
    dias = sorted(curva)
    for a, b in zip(dias, dias[1:]):
        if curva[a] < 50 <= curva[b]:
            cruces.append((b, "sube"))
        elif curva[a] >= 50 > curva[b]:
            cruces.append((b, "baja"))
    return {"hoy_pct": curva.get(hoy), "curva": curva, "cruces": cruces, "empresas": int(len(caps)), "en_lista": len(sp),
            "consulta": consulta, "fin_valido": fin_valido}
