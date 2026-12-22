# -*- coding: utf-8 -*-
"""Bloques ampliados del diagnosticador (ronda 13, 05-12-2026).

Crédito bancario (H.8), condiciones de crédito (SLOOS), solvencia de los hogares, inmobiliario comercial y
financiación no bancaria, beneficios empresariales, estrés y volatilidad, inflación y empleo, Tesoro y prima por
plazo, contexto europeo y Treasury para un inversor en euros. Además: estado de cada dato (fecha de observación,
fecha de publicación, próxima publicación; actualizado / pendiente / provisional / revisado) y resumen en texto.

Todo es información: ninguna de estas lecturas cambia las reglas validadas del diagnosticador.
Se usa desde diagnosticador.py: bloques.iniciar(globals()) y después las funciones de este módulo.
"""
import io
import os
import re
import json
import math
import time
import datetime as dt

import numpy as np
import pandas as pd


def iniciar(ctx):
    """Recibe las utilidades del programa principal (get, fmt, e, fd, pct, INFO, HOY...)."""
    for k in ("get", "seguro", "fmt", "e", "fd", "pct", "i", "INFO", "registrar", "ERRORES", "AVISOS", "leer_hist", "FOMC", "FOMC_SIN_DECISION",
              "guardar_hist", "HOY", "HOY_NY", "AHORA", "CARPETA_DATOS", "CARPETA_WEB", "_con_signo", "semanal",
              "mensual", "_num", "CNBC_Q", "NoEncontrado", "con_fechas", "COPIA_IDS", "COPIAS", "SEGUNDA_IDS", "SEGUNDAS_USADAS"):
        globals()[k] = ctx[k]
    ctx["INFO"].update(INFO_BLOQUES)
    f0, c0 = ctx["fmt"], ctx["_con_signo"]

    def fmt_(x, dec=2, suf=""):                 # el sufijo se añade tal cual (sin cambiar sus puntos por comas)
        r = f0(x, dec)
        return r if r == "—" else r + suf

    def signo_(x, dec=1, suf=" %"):
        r = c0(x, dec, "")
        return r if r == "—" else r + suf
    globals()["fmt"], globals()["_con_signo"] = fmt_, signo_


META = {}        # clave -> estado del dato
BLOQUES = []     # bloques calculados (para la web, el resumen en texto y datos.json)
FRED_DOC = "https://fred.stlouisfed.org/series/"
PALETA = ["#2f6fdb", "#c0392b", "#1f9d55", "#a0672a", "#7b3fa0", "#1b2a3a", "#e67e22"]

# ----------------------------------------------------------------------------
# SERIES NUEVAS DE FRED
# ----------------------------------------------------------------------------
FRED_NUEVAS = {
    # Crédito bancario H.8 (semanal, desestacionalizado, todos los bancos comerciales)
    "TOTLL": "Préstamos totales (H.8)",
    "TOTCI": "Préstamos a empresas C&I (H.8)",
    "CREACBW027SBOG": "Préstamos inmobiliarios comerciales (H.8)",
    "CLSACBW027SBOG": "Préstamos al consumo (H.8)",
    "CCLACBW027SBOG": "Tarjetas de crédito (H.8)",
    "RREACBW027SBOG": "Préstamos inmobiliarios residenciales (H.8)",
    "DPSACBW027SBOG": "Depósitos bancarios (H.8)",
    # SLOOS (trimestral)
    "DRTSCILM": "SLOOS: endurecimiento C&I grandes y medianas",
    "DRTSCIS": "SLOOS: endurecimiento C&I pequeñas",
    "SUBLPDRCSN": "SLOOS: endurecimiento CRE no residencial",
    "SUBLPDRCSC": "SLOOS: endurecimiento CRE construcción",
    "SUBLPDRCSM": "SLOOS: endurecimiento CRE multifamiliar",
    "SUBLPDHMSENQ": "SLOOS: endurecimiento hipotecas (GSE)",
    "DRTSCLCC": "SLOOS: endurecimiento tarjetas",
    "STDSAUTO": "SLOOS: endurecimiento préstamos de coche",
    "DRSDCILM": "SLOOS: demanda C&I grandes y medianas",
    "DRSDCIS": "SLOOS: demanda C&I pequeñas",
    "SUBLPDRCDN": "SLOOS: demanda CRE no residencial",
    "SUBLPDRCDC": "SLOOS: demanda CRE construcción",
    "SUBLPDHMDENQ": "SLOOS: demanda hipotecas (GSE)",
    "DRISCFS": "SLOOS: diferenciales a pequeñas empresas",
    # Hogares
    "DRCCLACBS": "Morosidad tarjetas (bancos)",
    "DRSFRMACBS": "Morosidad hipotecas (bancos)",
    "DRCLACBS": "Morosidad consumo (bancos)",
    "TDSP": "Servicio de la deuda de los hogares",
    "MDSP": "Servicio de la deuda hipotecaria",
    "CDSP": "Servicio de la deuda de consumo",
    # Inmobiliario comercial
    "DRCRELEXFACBS": "Morosidad CRE (bancos)",
    "CORCREXFACBS": "Fallidos CRE (bancos)",
    # Inflación y empleo
    "PCEPILFE": "PCE subyacente",
    "IA001260M": "PCE servicios sin energía ni vivienda",
    "CUSR0000SASL2RS": "IPC servicios sin alquileres",
    "AWHAETP": "Horas semanales (sector privado)",
    "TEMPHELPS": "Empleo temporal (ETT)",
    # Tipos, Tesoro y beneficios
    "THREEFYTP10": "Prima por plazo 10 años (Kim-Wright)",
    "GDP": "PIB nominal EE. UU.",
    "SOFR": "SOFR (tipo a un día en dólares)",
    "CP": "Beneficios empresariales (BEA)",
    # Liquidez efectiva (ronda 14)
    "WRESBAL": "Reservas de los bancos en la Fed (H.4.1)",
    "IORB": "Tipo de interés de las reservas (IORB)",
    "TLAACBW027SBOG": "Activos totales de los bancos (H.8)",
    # Transmisión y mapa de riesgo (ronda 14)
    "DEMCC": "SLOOS: demanda de tarjetas",
    "DEMAUTO": "SLOOS: demanda de préstamos de coche",
    "CARACBW027SBOG": "Préstamos de coche (H.8)",
    "DRBLACBS": "Morosidad préstamos a empresas (bancos)",
    "CORBLACBS": "Fallidos préstamos a empresas (bancos)",
    "CORCCACBS": "Fallidos tarjetas (bancos)",
}

_FRED_ULT = [0.0]


def _fred(ruta, **p):
    """Petición a la API de FRED con pausa (límite: 120 por minuto)."""
    clave = os.environ.get("FRED_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("falta la clave de FRED")
    espera = 0.6 - (time.time() - _FRED_ULT[0])
    if espera > 0:
        time.sleep(espera)
    _FRED_ULT[0] = time.time()
    p.update(api_key=clave, file_type="json")
    return get("https://api.stlouisfed.org/fred/" + ruta, params=p).json()


def serie_fred(sid):
    obs = _fred("series/observations", series_id=sid).get("observations", [])
    s = pd.Series(pd.to_numeric([o.get("value") for o in obs], errors="coerce"),
                  index=pd.to_datetime([o.get("date") for o in obs], errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    return s.rename(sid)


def descargar_fred_nuevas():
    out = {}
    for sid, nom in FRED_NUEVAS.items():
        s = seguro(nom, serie_fred, sid)
        if s is not None:
            out[sid] = s
            registrar(nom, s)
    return out


# ----------------------------------------------------------------------------
# ESTADO DE CADA DATO
# ----------------------------------------------------------------------------
COLOR_ESTADO = {"ACTUALIZADO": "#1f7a45", "AL DÍA": "#1f7a45", "PENDIENTE": "#c0392b", "PROVISIONAL": "#b7791f", "REVISADO": "#5a4fcf",
                "SIN METADATOS": "#7d8a9c", "COPIA GUARDADA": "#b7791f", "RESPALDO": "#b7791f", "SEGUNDA FUENTE": "#b7791f"}
TXT_ESTADO = {
    "ACTUALIZADO": "es el último dato publicado según el calendario de la fuente",
    "AL DÍA": "su antigüedad es la normal para su frecuencia; esta fuente no publica un calendario con el que comprobar si ya hay uno más nuevo",
    "PENDIENTE": "debería haber un dato más nuevo (según el calendario de la fuente o, si no lo publica, por la antigüedad normal) y aún no está",
    "COPIA GUARDADA": "hoy no se pudo descargar: se usa la copia guardada porque se ha comprobado que sigue siendo el dato vigente "
                      "(sin publicaciones nuevas desde la copia, o del mismo cierre o mes que lo descargado hoy). Si no se puede comprobar, "
                      "la copia no se usa y el dato queda como falta (ver el detector de fallos)",
    "RESPALDO": "la fuente habitual no dio servicio hoy y el dato viene de la fuente de respaldo (ver el detector de fallos)",
    "SEGUNDA FUENTE": "la fuente habitual no dio servicio hoy y el dato viene de su segunda fuente, con su fecha real (ver el detector de fallos); "
                      "si su cifra puede diferir de la habitual, el bloque sale «SIN CONFIRMAR»",
    "PROVISIONAL": "primera estimación: la fuente suele revisarlo en publicaciones posteriores",
    "REVISADO": "la fuente ha cambiado este valor desde su primera publicación",
    "SIN METADATOS": "no se pudo consultar el calendario de la fuente",
}


def metas_fred(series):
    """Fecha de publicación, próxima publicación y estado de cada serie de FRED (dict sid -> serie).
    Para no repetir consultas: el calendario de cada publicación se guarda 7 días (o hasta que pase su próxima fecha) y
    el archivo de versiones de cada serie solo se vuelve a pedir si FRED la ha actualizado o cambia su último dato."""
    ruta = os.path.join(CARPETA_DATOS, "fred_publicaciones.json")
    try:
        cache = json.load(open(ruta, encoding="utf-8"))
    except Exception:  # noqa
        cache = {}
    c_rel = cache.setdefault("_calendarios", {})     # release_id -> {"pedido": fecha, "fechas": [...]}
    c_ver = cache.setdefault("_versiones", {})       # sid -> {"act", "f0", "frec", "pub", "valor_estado"}
    fechas_rel = {}
    desde = (HOY - pd.Timedelta(days=420)).strftime("%Y-%m-%d")
    for sid, s in series.items():
        if s is None or len(s) == 0:
            continue
        m = {"fuente": "FRED", "id": sid, "obs": s.index[-1], "estado": "SIN METADATOS", "valor_estado": "",
             "frecuencia": "D", "url": FRED_DOC + sid}
        if sid in SEGUNDA_IDS:                     # hoy la serie viene de su segunda fuente: estado por antigüedad
            v0 = c_ver.get(sid) or {}
            m["frecuencia"] = v0.get("frec") or "D"
            m["publicacion"] = (cache.get(sid) or [None, ""])[1]
            m["fuente"] = f"{SEGUNDA_IDS[sid][0]} (segunda fuente; habitual: FRED)"
            m["valor_estado"] = "SEGUNDA FUENTE"
            if SEGUNDA_IDS[sid][1]:
                m["aprox"] = SEGUNDA_IDS[sid][1]
            tope = {"D": 7, "W": 14, "B": 21, "M": 105, "Q": 200, "S": 400, "A": 500}.get(m["frecuencia"][:1], 105)
            m["estado"] = "PENDIENTE" if (HOY - pd.Timestamp(s.index[-1])).days > tope else "AL DÍA"
            META["FRED:" + sid] = m
            continue
        if sid in COPIA_IDS:                       # hoy la serie viene de su copia guardada: no se da por actualizada
            v0 = c_ver.get(sid) or {}
            m["frecuencia"] = v0.get("frec") or "D"
            m["publicacion"] = (cache.get(sid) or [None, ""])[1]
            m["valor_estado"] = "COPIA GUARDADA"
            tope = {"D": 7, "W": 14, "B": 21, "M": 105, "Q": 200, "S": 400, "A": 500}.get(m["frecuencia"][:1], 105)
            m["estado"] = "PENDIENTE" if (HOY - pd.Timestamp(s.index[-1])).days > tope else "AL DÍA"
            META["FRED:" + sid] = m
            continue
        try:
            info = (_fred("series", series_id=sid).get("seriess") or [{}])[0]
            m["frecuencia"] = str(info.get("frequency_short") or "D")
            act = pd.Timestamp(str(info.get("last_updated", ""))[:10])
            m["actualizada"] = act
            if sid not in cache:
                try:
                    rel = (_fred("series/release", series_id=sid).get("releases") or [{}])[0]
                except Exception:  # noqa  serie sin publicación asociada en FRED
                    rel = {}
                cache[sid] = [rel.get("id"), rel.get("name", "")]
            rid, rnom = cache[sid]
            m["publicacion"] = rnom
            if rid is not None and rid not in fechas_rel:
                cr = c_rel.get(str(rid)) or {}
                fl = [pd.Timestamp(x) for x in cr.get("fechas", [])]
                vigente = (cr.get("pedido") and (HOY - pd.Timestamp(cr["pedido"])).days < 7
                           and any(f > HOY for f in fl) and not any(pd.Timestamp(cr["pedido"]) < f <= HOY for f in fl))
                if not vigente:
                    d = _fred("release/dates", release_id=rid, include_release_dates_with_no_data="true", realtime_start=desde,
                              realtime_end="9999-12-31", sort_order="asc", limit=1000)
                    fl = sorted(pd.Timestamp(x["date"]) for x in d.get("release_dates", []))
                    c_rel[str(rid)] = {"pedido": f"{HOY:%Y-%m-%d}", "fechas": [f"{f:%Y-%m-%d}" for f in fl]}
                fechas_rel[rid] = fl
            fr = fechas_rel.get(rid, [])
            pas = [f for f in fr if f <= HOY]
            fut = [f for f in fr if f > HOY]
            m["prox"] = fut[0] if fut else None
            prog = pas[-1] if pas else None
            f0 = s.index[-1]
            v0 = c_ver.get(sid) or {}
            if not m["frecuencia"].startswith("D") and v0.get("act") == f"{act:%Y-%m-%d}" and v0.get("f0") == f"{f0:%Y-%m-%d}":
                m["pub"] = pd.Timestamp(v0["pub"]) if v0.get("pub") else None      # sin cambios desde la última consulta
                m["valor_estado"] = v0.get("valor_estado", "")
            else:
                o = []
                if not m["frecuencia"].startswith("D"):
                    try:
                        o = _fred("series/observations", series_id=sid, output_type=4, realtime_start="1776-07-04",
                                  realtime_end="9999-12-31", sort_order="desc", limit=6).get("observations", [])
                    except Exception:  # noqa  serie sin archivo de versiones (p. ej. NFCI): sin fecha de primera publicación
                        o = []
                if o:
                    ini = {}
                    for x in o:
                        v = pd.to_numeric(x.get("value"), errors="coerce")
                        ini[pd.Timestamp(x["date"])] = (None if pd.isna(v) else float(v), pd.Timestamp(x["realtime_start"]))
                    m["pub"] = ini.get(f0, (None, None))[1]

                    def revisado(f):
                        v0_ = ini.get(f, (None, None))[0]
                        return v0_ is not None and f in s.index and abs(float(s.loc[f]) - v0_) > 1e-6 * max(1.0, abs(v0_))
                    rev_ult = revisado(f0)
                    rev_prev = any(revisado(f) for f in ini if f < f0)
                    m["valor_estado"] = "REVISADO" if rev_ult else ("PROVISIONAL" if rev_prev else "")
                else:
                    m["pub"] = act
            c_ver[sid] = {"act": f"{act:%Y-%m-%d}", "f0": f"{f0:%Y-%m-%d}", "frec": m["frecuencia"],
                          "pub": f"{m['pub']:%Y-%m-%d}" if m.get("pub") is not None and pd.notna(m.get("pub")) else None,
                          "valor_estado": m["valor_estado"]}
            tope = {"D": 7, "W": 14, "B": 21, "M": 105, "Q": 200, "S": 400, "A": 500}.get(m["frecuencia"][:1], 105)
            if prog is not None:
                pendiente = prog > act + pd.Timedelta(days=1) and (HOY - prog).days >= 1
            else:                                   # sin calendario: antigüedad normal según su frecuencia
                pendiente = (HOY - pd.Timestamp(s.index[-1])).days > tope
            # ACTUALIZADO solo si se ha comprobado con el calendario de publicaciones; sin calendario, AL DÍA (por antigüedad)
            m["estado"] = "PENDIENTE" if pendiente else ("ACTUALIZADO" if prog is not None else "AL DÍA")
        except Exception as ex:  # noqa
            m["error"] = str(ex)[:100]
        META["FRED:" + sid] = m
    try:
        json.dump(cache, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception:  # noqa
        pass


def meta_simple(clave, fuente, obs, frecuencia="D", pub=None, prox=None, valor_estado="", url="", publicacion="", origen=()):
    """Estado de un dato que no viene de FRED: actualizado si su antigüedad es la normal para su frecuencia."""
    obs = pd.Timestamp(obs)
    tope = {"D": 5, "W": 10, "M": 105, "Q": 200}.get(frecuencia[0], 30)
    ref = HOY_NY if frecuencia.startswith("D") else HOY
    m = {"fuente": fuente, "id": clave, "obs": obs, "frecuencia": frecuencia, "pub": pub, "prox": prox,
         "valor_estado": valor_estado, "url": url, "publicacion": publicacion,
         "estado": "AL DÍA" if (ref - obs).days <= tope else "PENDIENTE"}
    if any(o_ in COPIAS for o_ in origen):          # el dato viene hoy de su copia guardada (la descarga falló)
        m["valor_estado"] = "COPIA GUARDADA"
    seg = [SEGUNDAS_USADAS[o_] for o_ in origen if o_ in SEGUNDAS_USADAS]
    if seg:                                         # el dato viene hoy de su segunda fuente
        m["valor_estado"] = "SEGUNDA FUENTE"
        m["fuente"] = f"{seg[0][0]} (segunda fuente; habitual: {fuente})"
        if any(d_ for _, d_ in seg):
            m["aprox"] = "; ".join(d_ for _, d_ in seg if d_)
    META[clave] = m
    return m


def f_obs(m):
    f, fr = pd.Timestamp(m["obs"]), str(m.get("frecuencia", "D"))
    if fr.startswith("Q"):
        return f"T{(f.month - 1) // 3 + 1} {f.year}"
    if fr.startswith("M"):
        return f"{f:%m-%Y}"
    return f"{f:%d-%m-%Y}"


def f_pub(m):
    return m.get("pub_txt") or _f(m.get("pub"))


def _f(d):
    return "—" if d is None or (isinstance(d, float) and math.isnan(d)) else f"{pd.Timestamp(d):%d-%m-%Y}"


def chips(m):
    if not m:
        return ""
    o = []
    for est in (m.get("estado"), m.get("valor_estado")):
        if est:
            o.append(f'<span class="est" style="background:{COLOR_ESTADO.get(est, "#7d8a9c")}" '
                     f'data-tip="{e(est.capitalize() + ": " + TXT_ESTADO.get(est, ""))}">{e(est)}</span>')
    return "".join(o)


USADAS = []    # claves de estado usadas por las filas del bloque en construcción (para la comprobación de coherencia)
PRUEBAS = []   # (parte de la etiqueta, cifra de hoy, regla) del bloque en construcción: ninguna etiqueta sin su cifra
SIN_PRUEBA = []  # partes de etiquetas publicadas sin cifra que las respalde (salen en rojo y en el aviso de la comprobación final)


def prueba(parte, cifra, regla):
    """Apunta la cifra de hoy y la regla que justifican una parte de la etiqueta del bloque (se publican al lado)."""
    PRUEBAS.append((parte, cifra, regla))


def celdas_meta(clave):
    """Celdas: fecha del dato · publicado · próxima publicación · estado."""
    USADAS.append(clave)
    m = META.get(clave)
    if not m:
        return '<td>—</td><td>—</td><td>—</td><td></td>'
    return (f'<td>{fd(f_obs(m))}</td><td>{fd(f_pub(m))}</td>'
            f'<td>{fd(_f(m.get("prox"))) if m.get("prox") is not None else "—"}</td><td>{chips(m)}</td>')


def txt_meta(clave):
    m = META.get(clave)
    if not m:
        return ""
    t = f"dato principal ({m.get('publicacion') or m.get('nombre') or m.get('id', clave)}) {f_obs(m)}"
    if m.get("pub") is not None or m.get("pub_txt"):
        t += f", publicado {f_pub(m)}"
    t += f"; {m.get('estado', '')}"
    if m.get("valor_estado"):
        t += f", {m['valor_estado']}"
    if m.get("prox") is not None:
        t += f"; próximo {_f(m['prox'])}"
    return t


# ----------------------------------------------------------------------------
# UTILIDADES DE CÁLCULO Y DIBUJO
# ----------------------------------------------------------------------------
def _por_fechas(s):
    """Rejilla completa de fechas para comparar periodos por FECHA y no por fila: si falta un mes (p. ej. octubre de 2025 en el IPC,
    que la BLS no recogió), el cambio de los meses afectados queda vacío en vez de comparar con el periodo equivocado."""
    s = s.dropna()
    if len(s) < 3 or not isinstance(s.index, pd.DatetimeIndex):
        return s
    paso = s.index.to_series().diff().dt.days.median()
    if 27 <= paso <= 32 and (s.index.day == 1).all():
        return s.resample("MS").last()
    if 85 <= paso <= 95 and (s.index.day == 1).all():
        return s.resample("QS").last()
    return s


def interanual(s, periodos):
    s = _por_fechas(s)
    return ((s / s.shift(periodos) - 1) * 100).dropna()


def anualizado(s, periodos, por_anio):
    s = _por_fechas(s)
    return (((s / s.shift(periodos)) ** (por_anio / periodos) - 1) * 100).dropna()


def ultimo(s):
    s = s.dropna() if s is not None else None
    return float(s.iloc[-1]) if s is not None and len(s) else None


def hace(s, dias):
    """Valor de la serie hace `dias` días (el último disponible en esa fecha)."""
    s = s.dropna()
    if len(s) == 0:
        return None
    f = s.index[-1] - pd.Timedelta(days=dias)
    a = s[s.index <= f]
    return float(a.iloc[-1]) if len(a) else None


def minus(t):
    return t[:1].lower() + t[1:] if t and not t[:3].isupper() else t


def trim(q):
    return str(q or "").replace("Q", "T")


def sg(x, dec=1, suf=" %"):
    if x is not None and not (isinstance(x, float) and math.isnan(x)) and round(x, dec) == 0:
        x = 0.0
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else _con_signo(x, dec, suf)


def svg_multi(series, ref=None, unidad="", ancho=720, alto=250, desde=None, txt_ref=""):
    """Varias series con fechas en un gráfico. series: [(nombre, color, pd.Series)]."""
    ss = []
    for n, c, s in series:
        if s is None:
            continue
        s = s.dropna()
        if desde is not None:
            s = s[s.index >= pd.Timestamp(desde)]
        if len(s) > 1400:
            s = s.resample("W-FRI").last().dropna()
        if len(s) >= 3:
            ss.append((n, c, s))
    if not ss:
        return ""
    ml, mr, mt, mb = 50, 70, 26, 26
    t0 = min(s.index[0] for _, _, s in ss).value
    t1 = max(s.index[-1] for _, _, s in ss).value
    t1 = t1 if t1 > t0 else t0 + 1
    lo = min(float(s.min()) for _, _, s in ss)
    hi = max(float(s.max()) for _, _, s in ss)
    if ref is not None:
        lo, hi = min(lo, ref), max(hi, ref)
    pad = (hi - lo) * 0.07 or max(abs(hi) * 0.05, 0.1)
    lo, hi = lo - pad, hi + pad

    def X(d):
        return ml + (pd.Timestamp(d).value - t0) / (t1 - t0) * (ancho - ml - mr)

    def Y(v):
        return mt + (hi - v) / (hi - lo) * (alto - mt - mb)
    o = [f'<svg viewBox="0 0 {ancho} {alto}" class="grafico historico" role="img">']
    paso = next(p for p in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000)
                if (hi - lo) / p <= 6)
    v = math.ceil(lo / paso) * paso
    while v <= hi:
        o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#d5dde7"/>'
                 f'<text x="{ml - 6}" y="{Y(v) + 3.5:.1f}" text-anchor="end" class="ytk">{fmt(v, 2 if paso < 1 else 0)}{e(unidad)}</text>')
        v += paso
    a0, a1 = pd.Timestamp(t0).year, pd.Timestamp(t1).year
    n_a = a1 - a0 + 1
    salto = 1 if n_a <= 10 else 2 if n_a <= 20 else 5
    for a in range(a0, a1 + 1):
        d = pd.Timestamp(f"{a}-01-01")
        if d.value < t0 or a % salto:
            continue
        o.append(f'<line x1="{X(d):.1f}" x2="{X(d):.1f}" y1="{alto - mb}" y2="{alto - mb + 4}" stroke="#7d8a9c"/>'
                 f'<text x="{X(d):.1f}" y="{alto - mb + 16}" text-anchor="middle" class="fdt">{a}</text>')
    if ref is not None:
        o.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" stroke="#1b2a3a" '
                 f'stroke-dasharray="6 4" stroke-width="1.2"/>')
        if txt_ref:
            o.append(f'<text x="{ancho - mr + 4}" y="{Y(ref) + 3.5:.1f}" class="etq2" fill="#1b2a3a">{e(txt_ref)}</text>')
    xl = ml + 4
    ys = sorted(((Y(float(s.iloc[-1])), k) for k, (_, _, s) in enumerate(ss)))
    pos, ult_y = {}, -1e9
    for y_, k in ys:                       # separa las etiquetas finales al menos 11 px
        y_ = max(y_, ult_y + 11)
        pos[k], ult_y = y_, y_
    for k, (n, c, s) in enumerate(ss):
        pts = " ".join(f"{X(d):.1f},{Y(float(x)):.1f}" for d, x in s.items())
        o.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="1.6"/>')
        o.append(f'<circle cx="{X(s.index[-1]):.1f}" cy="{Y(float(s.iloc[-1])):.1f}" r="3" fill="{c}"/>'
                 f'<text x="{X(s.index[-1]) + 5:.1f}" y="{pos[k] + 3.5:.1f}" class="etq2" fill="{c}">'
                 f'{fmt(float(s.iloc[-1]), 2 if abs(float(s.iloc[-1])) < 100 else 0)}</text>')
        if len(ss) > 1:
            o.append(f'<line x1="{xl}" x2="{xl + 16}" y1="12" y2="12" stroke="{c}" stroke-width="2"/>'
                     f'<text x="{xl + 20}" y="15.5" class="etq2" fill="{c}">{e(n)}</text>')
            xl += 28 + 6.1 * len(n)
    o.append('</svg>')
    return "".join(o)


def fila(nombre, valor, cambio, percentil, clave_meta, info=None, nota=""):
    """Fila estándar de las tablas de los bloques."""
    return (f'<tr><td>{e(nombre)}{i(info) if info else ""}{f"<br><span class=nota>{e(nota)}</span>" if nota else ""}</td>'
            f'<td><b>{valor}</b></td><td>{cambio}</td><td>{percentil}</td>{celdas_meta(clave_meta)}</tr>')


CAB_TABLA = ('<table class="bloque-t"><tr><th>Indicador</th><th>Último</th><th>Cambio</th><th>Percentil histórico</th>'
             '<th>Fecha del dato</th><th>Publicado</th><th>Próxima publicación</th><th>Estado</th></tr>')


def p_txt(s, valor=None):
    s = s.dropna() if s is not None else None
    if s is None or len(s) < 20:
        return "—"
    return f'{fmt(pct(s, valor), 0)} <span class="nota">desde {fd(s.index[0].year)}</span>'


# ----------------------------------------------------------------------------
# OTRAS FUENTES
# ----------------------------------------------------------------------------
def ofr_fsi():
    df = pd.read_csv(io.StringIO(get("https://www.financialresearch.gov/financial-stress-index/data/fsi.csv",
                                     timeout=(10, 60)).text))
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"]).set_index("Date").sort_index()
    df = df.apply(pd.to_numeric, errors="coerce")
    if "OFR FSI" not in df or df["OFR FSI"].dropna().empty:
        raise RuntimeError("formato no reconocido")
    meta_simple("OFR:FSI", "OFR", df["OFR FSI"].dropna().index[-1], "D",
                url="https://www.financialresearch.gov/financial-stress-index/", publicacion="OFR Financial Stress Index")
    return df


def tesoro_deuda():
    """Deuda en manos del público (diaria, Debt to the Penny)."""
    r = get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny",
            params={"fields": "record_date,debt_held_public_amt", "filter": "record_date:gte:2001-01-01",
                    "sort": "record_date", "page[size]": "10000"}, timeout=(10, 60))
    d = r.json().get("data", [])
    s = pd.Series(pd.to_numeric([x["debt_held_public_amt"] for x in d], errors="coerce") / 1e9,
                  index=pd.to_datetime([x["record_date"] for x in d], errors="coerce")).dropna().sort_index()
    if len(s) < 500:
        raise RuntimeError("serie corta")
    meta_simple("TESORO:DEUDA", "Tesoro de EE. UU.", s.index[-1], "D",
                url="https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/", publicacion="Debt to the Penny")
    return s


def tga_diaria():
    """Saldo de la cuenta del Tesoro en la Fed (TGA) al cierre de cada día, Daily Treasury Statement (millones de $)."""
    r = get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance",
            params={"filter": "record_date:gte:2022-01-01", "sort": "record_date", "page[size]": "10000"}, timeout=(10, 60))
    d = {}
    for x in r.json().get("data", []):
        tipo = str(x.get("account_type", ""))
        if "Closing Balance" in tipo and "TGA" in tipo:
            v = pd.to_numeric(x.get("close_today_bal"), errors="coerce")
            if pd.isna(v):
                v = pd.to_numeric(x.get("open_today_bal"), errors="coerce")
            if pd.notna(v):
                d[pd.Timestamp(x["record_date"])] = float(v)
    s = pd.Series(d, dtype=float).sort_index()
    if len(s) < 100:
        raise RuntimeError("serie corta")
    meta_simple("TESORO:TGA", "Tesoro de EE. UU.", s.index[-1], "D", url="https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/",
                publicacion="Daily Treasury Statement (saldo de la TGA)")
    return s


def _trimestre(t):
    m = re.match(r"^\s*(\d{2}):Q([1-4])\s*$", str(t))
    if not m:
        return None
    a = int(m.group(1))
    return pd.Timestamp(2000 + a if a < 90 else 1900 + a, 3 * int(m.group(2)) - 2, 1)


def hhdc():
    """Informe trimestral de deuda de los hogares (Fed de Nueva York): entradas en morosidad grave y saldo moroso."""
    pag = get("https://www.newyorkfed.org/householdcredit/hhdc-iframe").text
    pag = re.sub(r"<!--.*?-->", "", pag, flags=re.S)
    cods = sorted(set(re.findall(r"data/xls/HHD_C_Report_(\d{4}Q[1-4])", pag)))
    if not cods:
        raise RuntimeError("no se encuentra el archivo de datos")
    cod = cods[-1]
    cont = get(f"https://www.newyorkfed.org/medialibrary/interactives/householdcredit/data/xls/HHD_C_Report_{cod}",
               timeout=(10, 90)).content
    xl = pd.read_excel(io.BytesIO(cont), sheet_name=None, header=None, engine="openpyxl")
    out = {}
    for hoja, clave in (("Page 14 Data", "nuevos_graves"), ("Page 12 Data", "saldo_90")):
        df = xl.get(hoja)
        if df is None:
            continue
        cab = None
        for k in range(min(15, len(df))):
            fila_ = [str(x).strip().upper() for x in df.iloc[k].tolist()]
            if "AUTO" in fila_ and "CC" in fila_:
                cab = k
                break
        if cab is None:
            continue
        nombres = [str(x).strip().upper() for x in df.iloc[cab].tolist()]
        filas = []
        for k in range(cab + 1, len(df)):
            f = _trimestre(df.iloc[k, 0])
            if f is not None:
                filas.append((f, df.iloc[k].tolist()))
        if not filas:
            continue
        idx = [f for f, _ in filas]
        tabla = {}
        for col, nom in enumerate(nombres):
            if nom in ("AUTO", "CC", "MORTGAGE", "STUDENT LOAN", "ALL", "TOTAL", "HELOC"):
                tabla[nom] = pd.Series(pd.to_numeric([r[col] for _, r in filas], errors="coerce"), index=idx).dropna()
        out[clave] = tabla
    if "nuevos_graves" not in out:
        raise RuntimeError("formato no reconocido")
    toc = xl.get("TABLE OF CONTENTS")
    pub_txt = ""
    if toc is not None:
        for v in toc.iloc[:8, :4].values.flatten():
            mm = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})", str(v))
            if mm:
                pub_txt = mm.group(0)
                break
    meses = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
             "december"]
    pub = (pd.Timestamp(int(pub_txt.split()[1]), meses.index(pub_txt.split()[0].lower()) + 1, 1) if pub_txt else None)
    ult = max(s.index[-1] for s in out["nuevos_graves"].values())
    m = meta_simple("NYFED:HHDC", "Fed de Nueva York", ult, "Q", pub=pub, url="https://www.newyorkfed.org/microeconomics/hhdc",
                    publicacion=f"Household Debt and Credit Report ({cod})")
    if pub is not None:
        m["pub_txt"] = f"{pub:%m-%Y}"
    out["codigo"] = cod
    return out


# --- ECB, Eurostat y bonos europeos
ECB = "https://data-api.ecb.europa.eu/service/data/"


def ecb_serie(clave, desde=None):
    p = {"format": "csvdata"}
    if desde:
        p["startPeriod"] = desde
    df = pd.read_csv(io.StringIO(get(ECB + clave, params=p, timeout=(10, 60)).text))
    per = df["TIME_PERIOD"].astype(str)
    if per.str.contains("Q").any():
        idx = pd.PeriodIndex(per.str.replace("-", ""), freq="Q").to_timestamp()
    else:
        idx = pd.to_datetime(per, errors="coerce")
    s = pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values, index=idx).dropna().sort_index()
    estado = str(df["OBS_STATUS"].iloc[-1]) if "OBS_STATUS" in df and len(df) else ""
    if len(s) == 0:
        raise RuntimeError("serie vacía")
    s.attrs["estado_ultimo"] = estado
    return s


def eurostat_hicp():
    """IPCA de la zona euro (ECOICOP 2): general, subyacente y servicios; tasa interanual."""
    r = get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr",
            params=[("geo", "EA"), ("unit", "RCH_A"), ("coicop18", "TOTAL"), ("coicop18", "TOT_X_NRG_FOOD"),
                    ("coicop18", "SERV"), ("sinceTimePeriod", "2000-01"), ("format", "JSON"), ("lang", "EN")], timeout=(10, 60))
    j = r.json()
    dims = j["id"]
    tam = j["size"]
    cat = {d: j["dimension"][d]["category"]["index"] for d in dims}
    tiempos = sorted(cat["time"], key=lambda t: cat["time"][t])
    out = {}
    for cod in ("TOTAL", "TOT_X_NRG_FOOD", "SERV"):
        if cod not in cat.get("coicop18", {}):
            continue
        vals, idx, est = [], [], {}
        for t in tiempos:
            pos = 0
            for d, n in zip(dims, tam):
                k = {"time": cat["time"][t], "coicop18": cat["coicop18"][cod]}.get(d, 0)
                pos = pos * n + k
            v = j["value"].get(str(pos))
            if v is not None:
                vals.append(float(v))
                idx.append(pd.Timestamp(t + "-01"))
                est[idx[-1]] = (j.get("status") or {}).get(str(pos), "")
        if vals:
            s = pd.Series(vals, index=idx).sort_index()
            s.attrs["estado_ultimo"] = est.get(s.index[-1], "")
            out[cod] = s
    if "TOT_X_NRG_FOOD" not in out:
        raise RuntimeError("sin inflación subyacente")
    pub = pd.Timestamp(str(j.get("updated", ""))[:10]) if j.get("updated") else None
    s = out["TOT_X_NRG_FOOD"]
    meta_simple("EUROSTAT:HICP", "Eurostat", s.index[-1], "M", pub=pub,
                valor_estado="PROVISIONAL" if s.attrs.get("estado_ultimo") in ("p", "e", "f") else "",
                url="https://ec.europa.eu/eurostat/web/hicp", publicacion="IPCA (HICP), Eurostat")
    return out


def cnbc_bonos():
    """Rentabilidad a 10 años (cierre diario) de EE. UU., Alemania, Italia, España y Francia, desde 2010."""
    out = {}
    for sim in ("US10Y", "DE10Y-DE", "IT10Y-IT", "ES10Y-ES", "FR10Y-FR"):
        r = get(f"https://ts-api.cnbc.com/harmony/app/bars/{sim}/1D/20100101000000/{HOY_NY:%Y%m%d}235959/adjusted/EST5EDT.json",
                intentos=2, timeout=(10, 40))
        barras = ((r.json() or {}).get("barData") or {}).get("priceBars") or []
        d = {}
        for b in barras:
            f = pd.to_datetime(str(b.get("tradeTime", ""))[:8], format="%Y%m%d", errors="coerce")
            v = pd.to_numeric(b.get("close"), errors="coerce")
            if pd.notna(f) and pd.notna(v):
                d[f] = float(v)
        out[sim] = pd.Series(d, dtype=float).sort_index()
    try:
        q = get(CNBC_Q, params={"symbols": "|".join(out), "requestMethod": "itv", "noform": "1", "partnerId": "2", "fund": "1",
                                "exthrs": "1", "output": "json", "events": "1"}, intentos=1, timeout=(10, 20))
        for x in ((q.json() or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote") or []:
            sim = x.get("symbol")
            f = pd.to_datetime(str(x.get("last_time", ""))[:10], errors="coerce")
            v = pd.to_numeric(str(x.get("last", "")).replace("%", ""), errors="coerce")
            if sim in out and pd.notna(f) and pd.notna(v) and f.weekday() < 5:
                out[sim].loc[f.normalize()] = float(v)
                out[sim] = out[sim].sort_index()
    except Exception:  # noqa  sin cotización del día: bastan los cierres
        pass
    if any(len(s) < 500 for s in out.values()):
        raise RuntimeError("series incompletas")
    meta_simple("CNBC:BONOS", "CNBC", min(s.index[-1] for s in out.values()), "D", url="https://www.cnbc.com/bonds/",
                publicacion="Rentabilidades de referencia a 10 años")
    return out


BLS_CLAVES = {
    "empresas_criterios": ["BLS/Q.U2.ALL.O.E.Z.B3.ST.S.WFNET"],
    "empresas_demanda": ["BLS/Q.U2.ALL.O.E.Z.B3.ZZ.D.WFNET"],
    "vivienda_criterios": ["BLS/Q.U2.ALL.O.H.H.B3.ST.S.WFNET", "BLS/Q.U2.ALL.O.H.Z.B3.ST.S.WFNET", "BLS/Q.U2.ALL.O.H.HP.B3.ST.S.WFNET"],
    "vivienda_demanda": ["BLS/Q.U2.ALL.O.H.H.B3.ZZ.D.WFNET", "BLS/Q.U2.ALL.O.H.Z.B3.ZZ.D.WFNET", "BLS/Q.U2.ALL.O.H.HP.B3.ZZ.D.WFNET"],
}


def ecb_europa():
    """EUR/USD y JPY (BCE), €STR, expectativa de inflación a largo (SPF) y encuesta de préstamos bancarios (BLS)."""
    out = {"usd": ecb_serie("EXR/D.USD.EUR.SP00.A", "1999-01"), "jpy": ecb_serie("EXR/D.JPY.EUR.SP00.A", "1999-01"),
           "estr": ecb_serie("EST/B.EU000A2X2A25.WT"), "spf": ecb_serie("SPF/Q.U2.HICP.POINT.LT.Q.AVG")}
    meta_simple("BCE:EXR", "BCE", out["usd"].index[-1], "D", url="https://data.ecb.europa.eu/data/datasets/EXR",
                publicacion="Tipos de cambio de referencia del BCE")
    meta_simple("BCE:ESTR", "BCE", out["estr"].index[-1], "D", publicacion="€STR",
                url="https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_short-term_rate/html/index.en.html")
    meta_simple("BCE:SPF", "BCE", out["spf"].index[-1], "Q", publicacion="Encuesta a expertos en previsión (SPF)",
                url="https://www.ecb.europa.eu/stats/ecb_surveys/survey_of_professional_forecasters/html/index.en.html")
    for k, clave in (("eonia", "EON/D.EONIA_TO.RATE"), ("dfr", "FM/D.U2.EUR.4F.KR.DFR.LEV")):
        try:
            out[k] = ecb_serie(clave, "1999-01")
        except Exception:  # noqa
            pass
    for k, claves in BLS_CLAVES.items():
        for c in claves:
            try:
                out["bls_" + k] = ecb_serie(c)
                break
            except Exception:  # noqa
                continue
    if "bls_empresas_criterios" in out:
        meta_simple("BCE:BLS", "BCE", out["bls_empresas_criterios"].index[-1], "Q", publicacion="Encuesta de préstamos bancarios (BLS)",
                    url="https://www.ecb.europa.eu/stats/ecb_surveys/bank_lending_survey/html/index.en.html")
    return out


# --- Expectativas de la Fed (Kalshi, mercado regulado por la CFTC; API pública sin clave)
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/"
KALSHI_PB = {"C26": -50, "C25": -25, "H0": 0, "H25": 25, "H26": 50}


def kalshi_fed():
    evs = get(KALSHI + "events", params={"series_ticker": "KXFEDDECISION", "status": "open", "limit": 30}, timeout=(10, 30)).json()
    filas = []
    def _fecha_ev(x):            # «KXFEDDECISION-27JAN» → enero de 2027 (orden por fecha, no por texto)
        try:
            return dt.datetime.strptime(x.get("event_ticker", "").rsplit("-", 1)[-1].title(), "%y%b")
        except Exception:  # noqa
            return dt.datetime(2100, 1, 1)
    for ev in sorted(evs.get("events", []), key=_fecha_ev)[:12]:
        ms = get(KALSHI + "markets", params={"event_ticker": ev["event_ticker"]}, timeout=(10, 30)).json().get("markets", [])
        pr = {}
        for m in ms:
            cod = m.get("ticker", "").rsplit("-", 1)[-1]
            if cod not in KALSHI_PB:
                continue
            b, a, u = (_num(m.get(k)) for k in ("yes_bid_dollars", "yes_ask_dollars", "last_price_dollars"))
            v = (b + a) / 2 if b is not None and a is not None and a > 0 and a - b <= 0.10 else u
            pr[cod] = max(v or 0.0, 0.0)
        tot = sum(pr.values())
        if tot <= 0:
            continue
        pr = {k: v / tot for k, v in pr.items()}
        cierre = pd.Timestamp(ms[0]["close_time"]).tz_convert(None).normalize() if ms and ms[0].get("close_time") else None
        filas.append({"evento": ev["event_ticker"], "fecha": cierre, **{k: pr.get(k, 0.0) for k in KALSHI_PB},
                      "esperado": sum(KALSHI_PB[k] * v for k, v in pr.items())})
    if not filas:
        raise RuntimeError("sin reuniones con precio")
    df = pd.DataFrame(filas).sort_values("fecha")
    df["acumulado"] = df["esperado"].cumsum()
    # histórico propio: cambio esperado acumulado hasta cada reunión, por día de consulta
    h = leer_hist("kalshi_fed.csv", clave="evento")
    nuevo = pd.DataFrame({"evento": df["evento"].values, "acumulado": df["acumulado"].round(1).values,
                          "esperado": df["esperado"].round(1).values}, index=[HOY] * len(df))
    if len(h):
        h = h[h.index != HOY]
    h = pd.concat([h, nuevo]) if len(h) else nuevo
    guardar_hist("kalshi_fed.csv", h, clave="evento")
    meta_simple("KALSHI:FED", "Kalshi", HOY_NY, "D", publicacion="Mercados de la decisión de la Fed (KXFEDDECISION)",
                url="https://kalshi.com/markets/kxfeddecision")
    return {"tabla": df, "hist": h}


# --- Valoración por regiones (fichas mensuales de MSCI; solo el último dato: histórico propio)
# Fuentes alternativas de cada ficha (si la primera falla se prueba la siguiente; se usa la de fecha más reciente que se lea)
MSCI_ALTERNATIVAS = {"EE. UU.": ["https://support.msci.com/documents/10199/67a768a1-71d0-4bd0-8d7e-f7b53e8d0d9f",
                                 "https://www.msci.com/documents/10199/255599/msci-usa-index-gross.pdf"]}
MSCI_FICHAS = {"EE. UU.": "https://www.msci.com/documents/10199/67a768a1-71d0-4bd0-8d7e-f7b53e8d0d9f",
               "Mundo desarrollado": "https://www.msci.com/documents/10199/255599/msci-world-index.pdf",
               "Europa": "https://www.msci.com/documents/10199/255599/msci-europe-index.pdf",
               "Emergentes": "https://www.msci.com/documents/10199/255599/msci-emerging-markets-index-usd-net.pdf"}


def _texto_pdf(url, intentos=3):
    """Descarga un PDF y devuelve su texto. Comprueba que es un PDF (no una página web) y que llega entero (tamaño anunciado);
    si llega cortado o no se puede leer, lo repite."""
    from pypdf import PdfReader
    ult = ""
    for k_ in range(intentos):
        r = get(url, timeout=(10, 90))
        b_ = r.content
        largo = r.headers.get("Content-Length")
        if not b_.lstrip().startswith(b"%PDF"):
            raise RuntimeError(f"no es un PDF ({len(b_)} bytes, {r.headers.get('Content-Type', '?')})")
        if largo and largo.isdigit() and int(largo) != len(b_):
            ult = f"PDF cortado ({len(b_)} de {largo} bytes)"
        else:
            try:
                return "\n".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(b_)).pages)
            except Exception as ex:  # noqa
                ult = f"PDF ilegible ({str(ex)[:50]})"
        time.sleep(3 * (k_ + 1))
    raise RuntimeError(ult)


def msci_valoracion():
    filas, fallidas = {}, {}
    for reg, url in MSCI_FICHAS.items():
        motivos = []
        for u_ in [url] + MSCI_ALTERNATIVAS.get(reg, []):
            try:
                t = _texto_pdf(u_)
                m = re.search(r"FUNDAMENTALS\s*\(([A-Z]{3} \d{1,2}, \d{4})\)\s*Div Yld \(%\) P/E P/E Fwd P/BV\s*([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)", t)
                if not m:
                    motivos.append("formato de la ficha no reconocido")
                    continue
                d_ = {"fecha": pd.Timestamp(m.group(1)), "div": float(m.group(2)), "per": float(m.group(3)),
                      "per_fwd": float(m.group(4)), "pvc": float(m.group(5))}
                if reg not in filas or d_["fecha"] > filas[reg]["fecha"]:
                    filas[reg] = d_
                if u_ != url:
                    print(f"   MSCI {reg}: leída de la fuente alternativa {u_} ({d_['fecha']:%d-%m-%Y})", flush=True)
                break
            except Exception as ex:  # noqa
                motivos.append(str(ex)[:80])
        if reg not in filas:
            fallidas[reg] = "; ".join(motivos)[:160]
    # Una ficha leída pero de un mes anterior al de las demás está desfasada: no se usa
    if filas:
        mes_max = max(d["fecha"] for d in filas.values()).to_period("M")
        for reg_ in [r_ for r_, d in filas.items() if d["fecha"].to_period("M") < mes_max]:
            fallidas[reg_] = f"ficha desfasada (datos del {filas[reg_]['fecha']:%d-%m-%Y}; las demás, de {mes_max.strftime('%m-%Y')})"
            del filas[reg_]
    for reg_, mot_ in fallidas.items():
        print(f"   MSCI {reg_}: ficha no leída ({mot_})", flush=True)
    h = leer_hist("msci_valoracion.csv", clave="region")
    if filas:
        nuevo = pd.DataFrame([{"region": r, **{k: v for k, v in d.items() if k != "fecha"}} for r, d in filas.items()],
                             index=[d["fecha"] for d in filas.values()])
        if len(h):
            h = h[~(h.index.isin(nuevo.index) & h["region"].isin(nuevo["region"]))]
        h = pd.concat([h, nuevo]).sort_index() if len(h) else nuevo
        guardar_hist("msci_valoracion.csv", h, clave="region")
    # Fichas que no se han podido leer hoy: su copia guardada SOLO si es del mismo mes que las fichas leídas hoy (el dato vigente);
    # si no, la región queda fuera (nunca un dato desfasado)
    mes_hoy = max((d["fecha"] for d in filas.values()), default=None)
    for reg, motivo in fallidas.items():
        hr = h[h["region"] == reg].sort_index() if len(h) else h
        if len(hr) and mes_hoy is not None and hr.index[-1].to_period("M") == pd.Timestamp(mes_hoy).to_period("M"):
            x = hr.iloc[-1]
            filas[reg] = {"fecha": hr.index[-1], "div": float(x["div"]), "per": float(x["per"]), "per_fwd": float(x["per_fwd"]),
                          "pvc": float(x["pvc"]), "copia": True}
            AVISOS.append((f"Valoración MSCI {reg}", f"ficha no leída hoy ({motivo}); se usa la copia guardada, dato de {hr.index[-1]:%m-%Y}, "
                                                     f"el mismo mes que las fichas leídas hoy", "copia"))
        else:
            AVISOS.append((f"Valoración MSCI {reg}", f"ficha no leída hoy ({motivo}) y sin copia del mismo mes que las leídas hoy: "
                                                     f"{reg} queda fuera", "SIN DATO (fuera de la comparación)"))
    if not filas:
        raise RuntimeError("no se pudo leer ninguna ficha ni hay copia guardada")
    leidas = [d["fecha"] for d in filas.values() if not d.get("copia")]
    meta_simple("MSCI:VAL", "MSCI", max(d["fecha"] for d in filas.values()), "M", publicacion="Fichas mensuales de los índices MSCI",
                url="https://www.msci.com/indexes",
                valor_estado="COPIA GUARDADA" if len(leidas) < len(filas) else "")
    return {"ultimo": filas, "hist": h}


# --- Sentimiento económico de la Comisión Europea (Eurostat ei_bssi_m_r2, mensual)
ESI_INDIC = {"BS-ESI-I": "Sentimiento económico (ESI; 100 = media histórica)", "BS-ICI-BAL": "Confianza de la industria",
             "BS-SCI-BAL": "Confianza de los servicios", "BS-CSMCI-BAL": "Confianza del consumidor"}


def eurostat_esi():
    out = {}
    for geo in ("EA21", "EA20", "EU27_2020"):
        d = get("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ei_bssi_m_r2",
                params={"geo": geo, "s_adj": "SA", "format": "JSON", "lang": "EN"}, timeout=(10, 60)).json()
        if "value" not in d:
            continue
        dim = d["dimension"]
        t = {v: k for k, v in dim["time"]["category"]["index"].items()}
        ind = {v: k for k, v in dim["indic"]["category"]["index"].items()}
        n_t = len(t)
        orden = d.get("id", [])
        tam = d.get("size", [])
        # posición = suma de índices × pasos (formato JSON-stat)
        pasos, acum = {}, 1
        for nombre, n in reversed(list(zip(orden, tam))):
            pasos[nombre] = acum
            acum *= n
        series = {}
        for pos, v in d["value"].items():
            pos = int(pos)
            i_ind = (pos // pasos["indic"]) % tam[orden.index("indic")]
            i_t = (pos // pasos["time"]) % n_t
            series.setdefault(ind[i_ind], {})[t[i_t]] = v
        for k in ESI_INDIC:
            if k in series:
                sr = pd.Series(series[k])
                sr.index = pd.to_datetime(sr.index)
                out[k] = sr.sort_index()
        if "BS-ESI-I" in out and (HOY - out["BS-ESI-I"].index[-1]).days < 120:
            out["geo"] = geo
            break
    if "BS-ESI-I" not in out:
        raise RuntimeError("sin datos del ESI")
    meta_simple("EUROSTAT:ESI", "Eurostat", out["BS-ESI-I"].index[-1], "M", publicacion="Encuestas de coyuntura de la Comisión Europea",
                url="https://ec.europa.eu/eurostat/databrowser/view/ei_bssi_m_r2/default/table")
    return out


# --- Subastas del Tesoro (TreasuryDirect): cobertura y reparto por tipo de comprador
# Corregido 13-12-2026: antes solo se buscaban las emisiones nuevas («10-Year», «30-Year») y se perdían las reaperturas
# («9-Year 11-Month», «29-Year 11-Month»…), que son la mayoría de las subastas de 10 y 30 años. Ahora se descargan todas las notas
# y bonos y se agrupan por su plazo ORIGINAL (originalSecurityTerm). Además se comprueba con la lista oficial de las subastas de los
# últimos 45 días que no falte ninguna: si falta alguna, sale en el detector de fallos.
SUBASTAS_PLAZOS = [("Note", "2-Year", "2 años"), ("Note", "10-Year", "10 años"), ("Bond", "30-Year", "30 años")]
TD = "https://www.treasurydirect.gov/TA_WS/securities/"


def _fecha_subasta(x):
    return pd.to_datetime(x.get("auctionDate") or x.get("competitiveAuctionCloseDate") or x.get("issueDate"), errors="coerce")


def _no_nominal(x):
    """TIPS (protegidos contra la inflación) y FRN (tipo variable) comparten plazo con los bonos normales: se excluyen."""
    return (str(x.get("inflationIndexSecurity", "")).lower() == "yes" or str(x.get("floatingRate", "")).lower() == "yes"
            or "TIPS" in str(x.get("securityType", "")) + str(x.get("type", "")) or "FRN" in str(x.get("type", "")))


def subastas_tesoro():
    filas = []
    for tipo in sorted({t for t, _, _ in SUBASTAS_PLAZOS}):
        d = get(TD + "search", params={"securityType": tipo, "format": "json"}, timeout=(10, 90)).json()
        for x in d:
            orig = x.get("originalSecurityTerm") or x.get("securityTerm")
            nom = next((n for t, pl, n in SUBASTAS_PLAZOS if t == tipo and pl == orig), None)
            if nom is None or _no_nominal(x):
                continue
            ind, dir_, pd_ = (_num(x.get(k)) for k in ("indirectBiddersCompetitiveParAwarded", "directBiddersCompetitiveParAwarded",
                                                       "primaryDealersCompetitiveParAwarded"))
            tot = sum(v for v in (ind, dir_, pd_) if v)
            filas.append({"plazo": nom, "fecha": _fecha_subasta(x), "cobertura": _num(x.get("bidToCoverRatio")), "rent": _num(x.get("highYield")),
                          "reapertura": str(x.get("reopening", "")).lower() == "yes",
                          "ind": 100 * ind / tot if tot and ind is not None else None,
                          "pd": 100 * pd_ / tot if tot and pd_ is not None else None})
    df = pd.DataFrame(filas).dropna(subset=["fecha", "cobertura"])
    df = df[df["cobertura"] > 0].drop_duplicates(["plazo", "fecha"]).sort_values("fecha")
    if not len(df):
        raise RuntimeError("sin subastas")
    # Comprobación: ninguna subasta oficial de los últimos 45 días puede faltar
    try:
        rec = get(TD + "auctioned", params={"format": "json", "days": 45}, timeout=(10, 60)).json()
        faltan = []
        for x in rec:
            orig = x.get("originalSecurityTerm") or x.get("securityTerm")
            nom = next((n for t, pl, n in SUBASTAS_PLAZOS if t == x.get("securityType") and pl == orig), None)
            if _no_nominal(x):
                continue
            f = _fecha_subasta(x)
            if nom and pd.notna(f) and _num(x.get("bidToCoverRatio")) and not ((df["plazo"] == nom) & (df["fecha"] == f)).any():
                faltan.append(f"{nom} del {f:%d-%m-%Y}")
        if faltan:
            ERRORES.append(("Subastas del Tesoro (TreasuryDirect)", "faltan subastas ya celebradas: " + ", ".join(faltan)))
    except Exception as ex:  # noqa
        AVISOS.append(("Subastas del Tesoro: comprobación de subastas recientes", str(ex)[:80], "COMPROBACIÓN NO HECHA"))
    meta_simple("TESORO:SUBASTAS", "Tesoro de EE. UU.", df["fecha"].max(), "M", publicacion="Resultados de las subastas (TreasuryDirect)",
                url="https://www.treasurydirect.gov/auctions/auction-query/")
    return df


# --- FactSet Earnings Insight (informe semanal gratuito, viernes)
FACTSET_URL = ("https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/"
               "EarningsInsight_{:%m%d%y}.pdf")
FACTSET_COLS = ["trimestre", "crec", "rev_pct", "eps_q", "eps_q_ini", "rev_desde", "rev_media5", "fwd_eps_pct", "precio_pct",
                "fwd_desde", "margen", "margen_ant", "margen_5a", "guia_pos", "guia_tot", "guia_pct", "guia_5a", "per_fwd",
                "per_5a", "per_10a", "cy1", "cy1_crec", "cy2", "cy2_crec"]


def _factset_texto(contenido):
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(contenido))
    return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in rd.pages[:16]))


MESES_EN = {"January": "enero", "February": "febrero", "March": "marzo", "April": "abril", "May": "mayo", "June": "junio",
            "July": "julio", "August": "agosto", "September": "septiembre", "October": "octubre", "November": "noviembre",
            "December": "diciembre"}


def fecha_es(t):
    m = re.match(r"([A-Z][a-z]+) (\d{1,2})", str(t or ""))
    return f"el {m.group(2)} de {MESES_EN.get(m.group(1), m.group(1))}" if m else str(t or "")


def factset_parse(t):
    """Extrae del texto del informe las cifras que se usan. Cada campo es opcional (el texto cambia según la semana)."""
    t = t.replace("’", "'").replace("–", "-")
    d = {}

    def num(x):
        return float(x.replace(",", ""))

    m = re.search(r"For (Q[1-4] \d{4}),? the (?:estimated|blended) \(year-over-year\) earnings growth rate for the S&P 500 is (-?[\d.]+)%", t)
    if m:
        d["trimestre"], d["crec"] = m.group(1), num(m.group(2))
    m = re.search(r"The (Q[1-4]) bottom-up EPS estimate \(which is an aggregation.*?\) has (increased|decreased) by ([\d.]+)% "
                  r"\(to \$([\d.,]+) from \$([\d.,]+)\) since ([A-Z][a-z]+ \d{1,2})", t)
    if m:
        d["rev_pct"] = num(m.group(3)) * (1 if m.group(2) == "increased" else -1)
        d["eps_q"], d["eps_q_ini"], d["rev_desde"] = num(m.group(4)), num(m.group(5)), m.group(6)
    m = re.search(r"Over the past five years \(20 quarters\), earnings expectations have (fallen|risen|increased|decreased) by "
                  r"([\d.]+)% on average", t)
    if m:
        d["rev_media5"] = num(m.group(2)) * (-1 if m.group(1) in ("fallen", "decreased") else 1)
    m = re.search(r"Since the (?:end|start) of the \w+ quarter \(([A-Z][a-z]+ \d{1,2})\), the price of the index has "
                  r"(increased|decreased) by ([\d.]+)% while the forward 12-month EPS estimate has (increased|decreased) by ([\d.]+)%", t)
    if m:
        d["fwd_desde"] = m.group(1)
        d["precio_pct"] = num(m.group(3)) * (1 if m.group(2) == "increased" else -1)
        d["fwd_eps_pct"] = num(m.group(5)) * (1 if m.group(4) == "increased" else -1)
    m = re.search(r"net profit margin for the S&P 500 for (Q[1-4] \d{4}) is ([\d.]+)%(.{0,260})", t)
    if m:
        d["margen"] = num(m.group(2))
        resto = m.group(3)
        m2 = re.search(r"previous quarter's net profit margin of ([\d.]+)%", resto)
        m3 = re.search(r"5-year average of ([\d.]+)%", resto)
        d["margen_ant"] = num(m2.group(1)) if m2 else None
        d["margen_5a"] = num(m3.group(1)) if m3 else None
    m = re.search(r"(\d+) companies in the index have issued EPS guidance for Q[1-4] \d{4},? Of these companies, (\d+) have issued "
                  r"positive EPS guidance", t)
    if m:
        d["guia_tot"], d["guia_pos"] = int(m.group(1)), int(m.group(2))
        d["guia_pct"] = 100 * d["guia_pos"] / d["guia_tot"] if d["guia_tot"] else None
    m = re.search(r"percentage of S&P 500 companies issuing positive EPS guidance for Q[1-4] \d{4} is (\d+)%.{0,80}?5-year average of (\d+)%", t)
    if m:
        d["guia_pct"], d["guia_5a"] = num(m.group(1)), num(m.group(2))
    m = re.search(r"forward 12-month P/E ratio for the S&P 500 is ([\d.]+)\..{0,60}?5-year average(?: of)? \(?([\d.]+)\)?.{0,40}?"
                  r"10-year average(?: of)? \(?([\d.]+)\)?", t)
    if m:
        d["per_fwd"], d["per_5a"], d["per_10a"] = num(m.group(1)), num(m.group(2)), num(m.group(3))
    cy = re.findall(r"For CY (\d{4}), analysts are predicting \(year-over-year\) earnings growth of (-?[\d.]+)%", t)
    if cy:
        d["cy1"], d["cy1_crec"] = int(cy[0][0]), num(cy[0][1])
        if len(cy) > 1:
            d["cy2"], d["cy2_crec"] = int(cy[1][0]), num(cy[1][1])
    return d


def factset():
    """Último informe y relleno gradual del histórico semanal (hasta 70 semanas atrás, 12 informes por ejecución)."""
    h = leer_hist("factset.csv")
    ruta_sin = os.path.join(CARPETA_DATOS, "factset_sin_informe.txt")
    try:
        sin = set(open(ruta_sin).read().split())
    except Exception:  # noqa
        sin = set()
    hechas = set(h.index.normalize()) if len(h) else set()
    vie = HOY - pd.Timedelta(days=(HOY.weekday() - 4) % 7)            # último viernes (hoy si es viernes)
    filas, exitos, peticiones = {}, 0, 0
    for w in range(0, 70):
        f_v = vie - pd.Timedelta(weeks=w)
        dias = [f_v + pd.Timedelta(days=k) for k in (0, -1, -2)]
        if w == 0:
            dias = [d for d in [HOY - pd.Timedelta(days=k) for k in range(0, (HOY - f_v).days)]] + dias
        if any(d in hechas for d in dias + [f_v + pd.Timedelta(days=k) for k in (1, 2, 3)]):
            continue
        if exitos >= 12 or peticiones >= 60:
            break
        for d in dias:
            cl = d.strftime("%Y-%m-%d")
            if d > HOY or cl in sin:
                continue
            peticiones += 1
            try:
                r = get(FACTSET_URL.format(d), intentos=1, timeout=(10, 40))
            except NoEncontrado:
                if (HOY - d).days > 3:
                    sin.add(cl)
                continue
            except Exception:  # noqa
                continue
            if r.content[:4] != b"%PDF":
                continue
            datos = factset_parse(_factset_texto(r.content))
            if datos:
                filas[d] = datos
                exitos += 1
                break
    if filas:
        nuevo = pd.DataFrame.from_dict(filas, orient="index").reindex(columns=FACTSET_COLS)
        h = pd.concat([h, nuevo]) if len(h) else nuevo
        h = h[~h.index.duplicated(keep="last")].sort_index()
        guardar_hist("factset.csv", h)
    try:
        open(ruta_sin, "w").write("\n".join(sorted(sin)))
    except Exception:  # noqa
        pass
    if len(h) == 0:
        raise RuntimeError("sin informes")
    f_ult = h.index[-1]
    meta_simple("FACTSET", "FactSet", f_ult, "W", pub=f_ult, url="https://insight.factset.com/topic/earnings",
                publicacion=f"Earnings Insight del {f_ult:%d-%m-%Y}")
    return h


# ----------------------------------------------------------------------------
# BLOQUES
# ----------------------------------------------------------------------------
def _bloque(id_, titulo, etiqueta, linea, html_, meta, txt=None, info=None, color="#1b2a3a"):
    # Comprobación automática: si algún dato del bloque viene de una copia guardada o va con retraso (PENDIENTE),
    # la etiqueta no se da por confirmada y se dice cuál
    # Cada parte de la etiqueta (separadas por « · ») tiene que tener su cifra y su regla; si no, se marca y se avisa
    etiqueta0 = etiqueta
    por_que = list(dict.fromkeys(PRUEBAS))
    PRUEBAS.clear()
    sin = [p_ for p_ in (x.strip() for x in etiqueta.split(" · "))
           if p_ and p_ != "SIN DATO" and not any(q[0] and q[0] in p_ for q in por_que)]
    if sin:
        SIN_PRUEBA.extend(f"{titulo}: «{p_}»" for p_ in sin)
        etiqueta = f"{etiqueta} · SIN COMPROBAR"
    pq_txt = "; ".join(f"{q[0]}: {q[1]} (regla: {q[2]})" for q in por_que)
    if pq_txt:
        html_ = f'<p class="nota"><b>Por qué esta etiqueta:</b> {e(pq_txt)}</p>' + html_
    if sin:
        html_ = f'<p class="nota" style="color:#c0392b"><b>Sin comprobar:</b> {e(", ".join(sin))} no tiene cifra que la respalde.</p>' + html_
    txt = list(txt or []) + ([f"  (Por qué esta etiqueta: {pq_txt})"] if pq_txt else []) + \
        ([f"  (SIN COMPROBAR: {', '.join(sin)} no tiene cifra que la respalde)"] if sin else [])
    dudosos = []
    for c in dict.fromkeys([meta] + USADAS):
        m = META.get(c) or {}
        if m.get("valor_estado") == "COPIA GUARDADA":
            dudosos.append(f"{m.get('publicacion') or c}: copia guardada")
        elif m.get("valor_estado") == "SEGUNDA FUENTE" and m.get("aprox"):
            dudosos.append(f"{m.get('publicacion') or c}: segunda fuente, {m['aprox']}")
        elif m.get("estado") == "PENDIENTE":
            dudosos.append(f"{m.get('publicacion') or c}: dato pendiente de actualizar")
    USADAS.clear()
    if dudosos:
        etiqueta = f"{etiqueta} · SIN CONFIRMAR"
        linea = f"{linea} [sin confirmar: {'; '.join(dudosos)}]"
        txt = list(txt or []) + [f"  (Etiqueta sin confirmar: {'; '.join(dudosos)})"]
    if etiqueta != etiqueta0:                      # la línea del resumen lleva la etiqueta final (con SIN COMPROBAR / SIN CONFIRMAR)
        txt = [t_.replace(f"[{etiqueta0}]", f"[{etiqueta}]", 1) for t_ in (txt or [])]
    b = {"id": id_, "titulo": titulo, "etiqueta": etiqueta, "linea": linea, "html": html_, "meta": meta,
         "txt": txt or [], "info": info, "color": color}
    BLOQUES.append(b)
    return b


def b_credito(nv, fr):
    filas, txt, yo = [], [], {}
    defs = [("TOTLL", "Préstamos totales"), ("TOTCI", "Empresas (C&I)"), ("CREACBW027SBOG", "Inmobiliario comercial (CRE)"),
            ("CLSACBW027SBOG", "Consumo"), ("CCLACBW027SBOG", "· de ellos, tarjetas"), ("RREACBW027SBOG", "Residencial (hipotecas)"),
            ("DPSACBW027SBOG", "Depósitos")]
    for sid, nom in defs:
        s = nv.get(sid)
        if s is None or len(s) < 120:
            continue
        y, a13 = interanual(s, 52), anualizado(s, 13, 52)
        yo[sid] = (ultimo(y), ultimo(a13), y)
        filas.append(fila(nom, sg(ultimo(y)) + ' <span class="nota">interanual</span>',
                          f'{sg(ultimo(a13))} <span class="nota">anualizado 13 sem.</span>', p_txt(y), "FRED:" + sid,
                          info="h8"))
    if "TOTLL" not in yo:
        return None
    ld = None
    if "TOTLL" in nv and "DPSACBW027SBOG" in nv:
        ld = (nv["TOTLL"] / nv["DPSACBW027SBOG"] * 100).dropna()
        filas.append(fila("Préstamos / depósitos", fmt(ultimo(ld), 1, " %"),
                          f'{sg(ultimo(ld) - hace(ld, 364), 1, " p.p.")} <span class="nota">en un año</span>', p_txt(ld),
                          "FRED:DPSACBW027SBOG", info="h8_ld"))
    m2 = cpi = None
    if "M2SL" in fr:
        m2 = ultimo(interanual(mensual(fr["M2SL"]), 12))
    if "CPIAUCSL" in fr:
        cpi = ultimo(interanual(mensual(fr["CPIAUCSL"]), 12))
    y_t, a_t, serie_t = yo["TOTLL"]
    if y_t < 0 and a_t < 0:
        et = "CONTRACCIÓN"
    elif a_t < 0:
        et = "CONTRACCIÓN RECIENTE"
    elif a_t < y_t - 1.5:
        et = "FRENANDO"
    elif a_t > y_t + 1.5:
        et = "ACELERANDO"
    else:
        et = "CRECIMIENTO ESTABLE"
    prueba(et, f"préstamos {sg(y_t)} interanual y {sg(a_t)} anualizado en 13 semanas",
           "contracción si los dos son negativos; reciente si solo el de 13 semanas; frenando o acelerando si el de 13 semanas "
           "se aleja más de 1,5 p. del interanual; si no, estable")
    real = y_t - cpi if cpi is not None else None
    comp = ""
    if m2 is not None:
        comp = ("el dinero (M2) crece más que el crédito: la expansión monetaria no se está traduciendo del todo en financiación"
                if m2 > y_t + 1 else "el crédito crece más que el dinero (M2)" if y_t > m2 + 1
                else "crédito y dinero (M2) crecen a un ritmo parecido")
    partes = [f"{n} {sg(yo[s][0])}" for s, n in (("TOTCI", "empresas"), ("CREACBW027SBOG", "CRE"), ("CLSACBW027SBOG", "consumo"),
                                                 ("RREACBW027SBOG", "residencial")) if s in yo]
    linea = f"Préstamos {sg(y_t)} interanual ({sg(a_t)} anualizado 13 sem.)" + (f"; real {sg(real)}" if real is not None else "")
    texto = (linea + ". " + ("; ".join(partes)[:1].upper() + "; ".join(partes)[1:]) + "."
             + (f" Depósitos {sg(yo['DPSACBW027SBOG'][0])}." if "DPSACBW027SBOG" in yo else "")
             + (f" Préstamos/depósitos {fmt(ultimo(ld), 1, ' %')}." if ld is not None else "")
             + (f" M2 {sg(m2)}: {comp}." if m2 is not None else ""))
    graf = svg_multi([("Total", PALETA[0], yo["TOTLL"][2]), ("Empresas C&I", PALETA[1], yo.get("TOTCI", (0, 0, None))[2]),
                      ("CRE", PALETA[3], yo.get("CREACBW027SBOG", (0, 0, None))[2]),
                      ("Consumo", PALETA[2], yo.get("CLSACBW027SBOG", (0, 0, None))[2])],
                     ref=0, unidad=" %", desde="2008-01-01")
    h = (f'<p>{e(texto)}</p>' + CAB_TABLA + "".join(filas) + '</table>'
         + '<p class="nota">Crecimiento interanual de los préstamos desde 2008 (bancos comerciales de EE. UU., semanal, desestacionalizado). '
           'Los saltos de 2010 (cambio contable de las tarjetas titulizadas) y 2020 (préstamos PPP) son de la serie, no de la economía.</p>'
         + graf)
    txt.append(f"Crédito bancario H.8 [{et}]: {texto} ({txt_meta('FRED:TOTLL')})")
    return _bloque("b-credito", "Crédito bancario (H.8)", et, linea, h, "FRED:TOTLL", txt, info="h8")


def b_sloos(nv):
    crit = [("DRTSCILM", "Empresas grandes y medianas (C&I)"), ("DRTSCIS", "Pequeñas empresas (C&I)"),
            ("SUBLPDRCSN", "Inmobiliario comercial no residencial"), ("SUBLPDRCSC", "Inmobiliario comercial: construcción y suelo"),
            ("SUBLPDRCSM", "Inmobiliario comercial: residencial multifamiliar"), ("SUBLPDHMSENQ", "Hipotecas (aptas para agencias)"),
            ("DRTSCLCC", "Tarjetas de crédito"), ("STDSAUTO", "Préstamos para coches")]
    dem = [("DRSDCILM", "Empresas grandes y medianas (C&I)"), ("DRSDCIS", "Pequeñas empresas (C&I)"),
           ("SUBLPDRCDN", "Inmobiliario comercial no residencial"), ("SUBLPDRCDC", "Inmobiliario comercial: construcción y suelo"),
           ("SUBLPDHMDENQ", "Hipotecas (aptas para agencias)")]
    if "DRTSCILM" not in nv:
        return None

    def filas_de(lista, tipo):
        o = []
        for sid, nom in lista:
            s = nv.get(sid)
            if s is None or len(s) < 4:
                continue
            v, ant, a1 = ultimo(s), float(s.iloc[-2]), hace(s, 360)
            o.append(fila(nom, sg(v),
                          f'{sg(v - ant, 1, " p.p.")} <span class="nota">vs. encuesta anterior</span>'
                          + (f'<br>{sg(v - a1, 1, " p.p.")} <span class="nota">en un año</span>' if a1 is not None else ""),
                          p_txt(s), "FRED:" + sid, info="sloos_" + tipo))
        return o
    g, p = ultimo(nv["DRTSCILM"]), ultimo(nv.get("DRTSCIS"))
    med = (g + p) / 2 if p is not None else g
    # Nivel (neto que endurece) y, aparte, cambios fuertes frente a la encuesta anterior (la etiqueta no puede ocultarlos)
    et = ("ENDURECIMIENTO FUERTE" if med >= 20 else "ENDURECIMIENTO MODERADO" if med > 5 else "ENDURECIMIENTO NETO CERCA DE 0" if med >= -5
          else "RELAJANDO")
    fuertes = []
    for sid, nom in crit + dem:
        s_ = nv.get(sid)
        if s_ is not None and len(s_) >= 2 and abs(float(s_.iloc[-1]) - float(s_.iloc[-2])) >= 15:
            fuertes.append(f"{'demanda' if (sid, nom) in dem else 'criterios'} {nom.lower()} {sg(float(s_.iloc[-1]) - float(s_.iloc[-2]), 1, ' p.p.')}")
    prueba(et, f"neto que endurece {sg(med)} (media de grandes {sg(g)} y pequeñas {sg(p)})",
           "fuerte con 20 o más; moderado con más de 5; cerca de 0 entre −5 y 5; relajando por debajo de −5")
    if fuertes:
        et += " · CAMBIOS FUERTES FRENTE A LA ENCUESTA ANTERIOR"
        prueba("CAMBIOS FUERTES", ", ".join(fuertes), "15 p.p. o más frente a la encuesta anterior")
    d_g = ultimo(nv.get("DRSDCILM"))
    dem_txt = ("demanda de crédito de empresas débil" if d_g is not None and d_g < -10 else
               "demanda de crédito de empresas fuerte" if d_g is not None and d_g > 10 else "demanda de crédito de empresas estable")
    picos = []
    s_g = nv["DRTSCILM"]
    for a0, a1 in ((1990, 1991), (2000, 2001), (2008, 2009), (2020, 2020)):
        tramo = s_g[(s_g.index.year >= a0) & (s_g.index.year <= a1)]
        if len(tramo):
            picos.append(f"{a0}{'–' + str(a1)[2:] if a1 != a0 else ''}: {fmt(float(tramo.max()), 0)} %")
    m = META.get("FRED:DRTSCILM", {})
    enc = f"encuesta de {['enero', 'abril', 'julio', 'octubre'][(pd.Timestamp(m.get('obs', s_g.index[-1])).month - 1) // 3]} de {pd.Timestamp(s_g.index[-1]).year}"
    linea = (f"Neto que endurece: {sg(g)} grandes, {sg(p)} pequeñas; {dem_txt} ({sg(d_g)})"
             + (f"; frente a la encuesta anterior (15 p.p. o más): {', '.join(fuertes)}" if fuertes else ""))
    partes = []
    for sid, nom in (("SUBLPDRCSN", "CRE no residencial"), ("SUBLPDHMSENQ", "hipotecas"), ("DRTSCLCC", "tarjetas"),
                     ("STDSAUTO", "coches")):
        if sid in nv:
            partes.append(f"{nom} {sg(ultimo(nv[sid]))}")
    texto = (f"{enc.capitalize()}: {linea[0].lower() + linea[1:]}. Endurecimiento en " + "; ".join(partes) + ". "
             + (f"Picos de endurecimiento para grandes empresas en recesiones anteriores: {', '.join(picos)}." if picos else ""))
    graf = svg_multi([("Endurecen C&I grandes", PALETA[1], nv.get("DRTSCILM")), ("Endurecen C&I pequeñas", PALETA[3], nv.get("DRTSCIS")),
                      ("Demanda C&I grandes", PALETA[0], nv.get("DRSDCILM"))], ref=0, unidad=" %", desde="1990-01-01")
    h = (f'<p>{e(texto)}</p><h3>Criterios de concesión (porcentaje neto de bancos que endurecen)</h3>' + CAB_TABLA
         + "".join(filas_de(crit, "criterios")) + '</table><h3>Demanda de préstamos (porcentaje neto que ve más demanda)</h3>'
         + CAB_TABLA + "".join(filas_de(dem, "demanda")) + '</table>'
         + ('<p class="nota">Pequeñas empresas: además de criterios y demanda, '
            f'{fmt(ultimo(nv["DRISCFS"]), 1, " %")} neto de bancos sube el diferencial de tipos que les cobra ({fd(f_obs(META.get("FRED:DRISCFS", {"obs": nv["DRISCFS"].index[-1], "frecuencia": "Q"})))}).</p>'
            if "DRISCFS" in nv else "")
         + '<p class="nota">Desde 1990. Por encima de 0 (línea discontinua), más bancos endurecen que relajan.</p>' + graf)
    txt = [f"Condiciones de crédito SLOOS [{et}]: {texto} ({txt_meta('FRED:DRTSCILM')})"]
    return _bloque("b-sloos", "Condiciones de crédito (SLOOS)", et, linea, h, "FRED:DRTSCILM", txt, info="sloos")


def b_cre_nobancaria(nv, precios):
    filas, alertas, partes = [], [], []
    for sid, nom, info in (("DRCRELEXFACBS", "Morosidad de préstamos CRE (bancos)", "cre_moros"),
                           ("CORCREXFACBS", "Fallidos de préstamos CRE (bancos, anualizado)", "cre_moros")):
        s = nv.get(sid)
        if s is not None and len(s) > 8:
            v, a1 = ultimo(s), hace(s, 360)
            filas.append(fila(nom, fmt(v, 2, " %"), f'{sg(v - a1, 2, " p.p.")} <span class="nota">en un año</span>' if a1 is not None else "—",
                              p_txt(s), "FRED:" + sid, info=info))
            partes.append(f"{minus(nom)} {fmt(v, 2, ' %')}" + (f" ({sg(v - a1, 2, ' p.p.')} en un año)" if a1 is not None else ""))
            if sid == "DRCRELEXFACBS" and a1 is not None and v - a1 > 0.2:
                alertas.append("morosidad CRE al alza")
    if "SUBLPDRCSN" in nv:
        v = ultimo(nv["SUBLPDRCSN"])
        partes.append(f"bancos que endurecen para CRE no residencial {fmt(v, 1, ' %')}")

    def rel(a, b, sem):
        if a not in precios or b not in precios:
            return None, None
        x = (precios[a] / precios[b]).dropna()
        if len(x) <= sem:
            return None, x
        return (float(x.iloc[-1] / x.iloc[-1 - sem]) - 1) * 100, x
    filas_px = []
    for a, b, nom, umbral in (("BIZD", "HYG", "BDC (BIZD) frente a high yield (HYG)", -5), ("JBBB", "JAAA", "CLO BBB (JBBB) frente a CLO AAA (JAAA)", -2)):
        r26, serie = rel(a, b, 26)
        r52, _ = rel(a, b, 52)
        if r26 is None:
            continue
        caida = None
        if a in precios:
            pa = precios[a].dropna()
            caida = (float(pa.iloc[-1] / pa.iloc[-52:].max()) - 1) * 100 if len(pa) >= 52 else None
        filas_px.append(f'<tr><td>{e(nom)}{i("nobancaria_px")}</td><td><b>{sg(r26)}</b> <span class="nota">26 sem.</span></td>'
                        f'<td>{sg(r52)} <span class="nota">52 sem.</span></td>'
                        f'<td>{sg(caida)} <span class="nota">{a} desde su máximo de 52 sem.</span></td>'
                        f'<td>{fd(format(serie.index[-1], "%d-%m-%Y"))}</td><td>—</td><td>semanal</td><td></td></tr>')
        partes.append(f"{nom} {sg(r26)} en 26 semanas" + (f" y {sg(r52)} en 52" if r52 is not None else ""))
        if r26 < umbral or (caida is not None and caida < -15):
            alertas.append(f"{a} se queda atrás")
    if not filas and not filas_px:
        return None
    et = "2 ALERTAS: TENSIÓN" if len(alertas) >= 2 else "1 ALERTA: VIGILAR" if alertas else "SIN ALERTAS SEGÚN SU CRITERIO"
    prueba(et.split(":")[0] if alertas else et, "; ".join(partes) if partes else "sin datos",
           "alertas: morosidad CRE +0,2 p.p. o más en un año; BIZD 5 % peor que HYG en 26 semanas o −15 % desde su máximo de 52; "
           "JBBB 2 % peor que JAAA en 26 semanas")
    linea = ("; ".join(alertas) if alertas else
             "sin alertas según su criterio (morosidad CRE en un año; deuda privada a 26 semanas)")
    cuerpo = "; ".join(partes)
    texto = linea[0].upper() + linea[1:] + ". " + cuerpo[:1].upper() + cuerpo[1:] + "."
    h = (f'<p>{e(texto)}</p>' + CAB_TABLA + "".join(filas)
         + ('<tr><th colspan="8">Aproximaciones con fondos cotizados (no hay datos gratuitos de descuentos de BDC, impagos de CMBS '
            'ni diferenciales de deuda privada y CLO)</th></tr>' + "".join(filas_px) if filas_px else "") + '</table>'
         + '<p class="nota">Criterio (solo descriptivo): «vigilar» con una alerta y «tensión» con dos. Alertas: morosidad CRE +0,2 p.p. '
           'en un año; BDC 5 % peor que el high yield en 26 semanas o 15 % bajo su máximo; CLO BBB 2 % peor que CLO AAA.</p>')
    txt = [f"Inmobiliario comercial y financiación no bancaria [{et}]: {texto} ({txt_meta('FRED:DRCRELEXFACBS')})"]
    return _bloque("b-cre", "Inmobiliario comercial y no bancaria", et, linea, h, "FRED:DRCRELEXFACBS", txt, info="cre")


def b_beneficios(fs, nv, sh, fr):
    if fs is None or len(fs) == 0:
        return None
    u = fs.iloc[-1]
    f_u = fs.index[-1]

    def g(k):
        v = u.get(k) if k in u else None
        return None if v is None or (isinstance(v, float) and math.isnan(v)) else v
    filas, partes = [], []
    et_rev = "SIN DATO"
    if g("rev_pct") is not None:
        r, med = g("rev_pct"), g("rev_media5")
        et_rev = ("REVISIONES AL ALZA" if r > 0 else "REVISIONES MEJOR QUE LA MEDIA" if med is not None and r > med
                  else "REVISIONES A LA BAJA")
        partes.append(f"BPA de {trim(g('trimestre')) or 'este trimestre'} revisado {sg(r)} desde {fecha_es(g('rev_desde'))} "
                      f"(media de 5 años {sg(med)}): de {fmt(g('eps_q_ini'), 2)} a {fmt(g('eps_q'), 2)} $")
        hist = fs["rev_pct"].dropna()
        filas.append(f'<tr><td>Revisión del BPA del trimestre en curso{i("ben_rev")}</td><td><b>{sg(r)}</b></td>'
                     f'<td>media de 5 años {sg(med)}</td><td>{len(hist)} informes guardados</td>'
                     f'<td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>semanal (viernes)</td>'
                     f'<td>{chips(META.get("FACTSET"))}</td></tr>')
    mult = ""
    if g("fwd_eps_pct") is not None and g("precio_pct") is not None:
        fe, pr = g("fwd_eps_pct"), g("precio_pct")
        mult = ("la cotización sube más que los beneficios esperados (el PER se expande)" if pr > fe + 1 else
                "los beneficios esperados suben más que la cotización (el PER se comprime)" if fe > pr + 1 else
                "cotización y beneficios esperados avanzan a la par")
        partes.append(f"desde {fecha_es(g('fwd_desde'))}: BPA a 12 meses {sg(fe)}, precio {sg(pr)}, {mult}")
        filas.append(f'<tr><td>BPA esperado a 12 meses frente al precio ({e(fecha_es(g("fwd_desde")))} y hoy){i("ben_mult")}</td>'
                     f'<td><b>BPA {sg(fe)}</b></td><td>precio {sg(pr)}</td><td>{e(mult)}</td>'
                     f'<td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>semanal</td>'
                     f'<td>{chips(META.get("FACTSET"))}</td></tr>')
    if g("margen") is not None:
        partes.append(f"margen neto estimado {fmt(g('margen'), 1, ' %')} (media de 5 años {fmt(g('margen_5a'), 1, ' %')})")
        filas.append(f'<tr><td>Margen neto del S&amp;P 500 ({e(trim(g("trimestre")))}, estimado){i("ben_margen")}</td>'
                     f'<td><b>{fmt(g("margen"), 1, " %")}</b></td><td>trimestre anterior {fmt(g("margen_ant"), 1, " %")}</td>'
                     f'<td>media de 5 años {fmt(g("margen_5a"), 1, " %")}</td><td>{fd(format(f_u, "%d-%m-%Y"))}</td>'
                     f'<td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>semanal</td><td>{chips(META.get("FACTSET"))}</td></tr>')
    if g("guia_pct") is not None:
        partes.append(f"{fmt(g('guia_pct'), 0, ' %')} de las empresas que dan previsiones las dan positivas (media de 5 años "
                      f"{fmt(g('guia_5a'), 0, ' %')})")
        filas.append(f'<tr><td>Empresas con previsión de BPA positiva{i("ben_guia")}</td><td><b>{fmt(g("guia_pct"), 0, " %")}</b></td>'
                     f'<td>{fmt(g("guia_pos"), 0)} de {fmt(g("guia_tot"), 0)}</td><td>media de 5 años {fmt(g("guia_5a"), 0, " %")}</td>'
                     f'<td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>semanal</td>'
                     f'<td>{chips(META.get("FACTSET"))}</td></tr>')
    if g("per_fwd") is not None:
        partes.append(f"PER a 12 meses {fmt(g('per_fwd'), 1)} (medias de 5 y 10 años {fmt(g('per_5a'), 1)} y {fmt(g('per_10a'), 1)})")
        filas.append(f'<tr><td>PER sobre beneficios esperados a 12 meses{i("ben_per")}</td><td><b>{fmt(g("per_fwd"), 1)}</b></td>'
                     f'<td>media de 5 años {fmt(g("per_5a"), 1)}</td><td>media de 10 años {fmt(g("per_10a"), 1)}</td>'
                     f'<td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>{fd(format(f_u, "%d-%m-%Y"))}</td><td>semanal</td>'
                     f'<td>{chips(META.get("FACTSET"))}</td></tr>')
    if g("crec") is not None:
        partes.append(f"crecimiento del BPA esperado {trim(g('trimestre'))}: {sg(g('crec'))}"
                      + (f"; año {int(g('cy1'))} {sg(g('cy1_crec'))}, {int(g('cy2'))} {sg(g('cy2_crec'))}" if g("cy2") else ""))
    # Beneficios de la contabilidad nacional (BEA) y márgenes sobre el PIB
    if "CP" in nv and "GDP" in nv:
        cp = nv["CP"]
        y = interanual(cp, 4)
        marg = (cp / nv["GDP"] * 100).dropna()
        filas.append(fila("Beneficios después de impuestos (contabilidad nacional, BEA)", sg(ultimo(y)) + ' <span class="nota">interanual</span>',
                          f'beneficios / PIB {fmt(ultimo(marg), 1, " %")}', p_txt(marg), "FRED:CP", info="ben_bea"))
    # Crecimiento de beneficios frente a cotizaciones a 12 meses (Shiller, beneficios publicados)
    if sh is not None and "E" in sh and "P" in sh:
        x = sh[["P", "E"]].dropna()
        if len(x) > 24:
            pe, ee = (float(x["P"].iloc[-1] / x["P"].iloc[-13]) - 1) * 100, (float(x["E"].iloc[-1] / x["E"].iloc[-13]) - 1) * 100
            filas.append(f'<tr><td>S&amp;P 500 a 12 meses: precio frente a beneficios publicados{i("ben_shiller")}</td>'
                         f'<td><b>precio {sg(pe)}</b></td><td>beneficios {sg(ee)}</td>'
                         f'<td>{"expansión del PER" if pe > ee + 2 else "compresión del PER" if ee > pe + 2 else "en línea"}</td>'
                         f'<td>{fd(format(x.index[-1], "%m-%Y"))}</td><td>—</td><td>mensual</td><td></td></tr>')
    et = et_rev
    if g("rev_pct") is not None:
        prueba(et, f"BPA del trimestre revisado {sg(g('rev_pct'))} (media de 5 años {sg(g('rev_media5'))})",
               "al alza si la revisión es positiva; mejor que la media si es negativa pero mejor que la de 5 años; si no, a la baja")
    linea = (partes[0] if partes else "sin datos")
    texto = "; ".join(partes) + "."
    graf = ""
    if len(fs) >= 8:
        graf = ('<p class="nota">Histórico propio de los informes semanales: revisión del BPA del trimestre en curso desde su inicio (%) '
                'y PER a 12 meses.</p>'
                + svg_multi([("Revisión trimestral (%)", PALETA[1], fs["rev_pct"]), ("PER a 12 meses", PALETA[0], fs["per_fwd"])], ref=0))
    h = (f'<p>{e(texto[0].upper() + texto[1:])}</p><table class="bloque-t"><tr><th>Indicador</th><th>Último</th><th>Referencia</th>'
         '<th>Contexto</th><th>Fecha del dato</th><th>Publicado</th><th>Frecuencia</th><th>Estado</th></tr>' + "".join(filas) + '</table>'
         + '<p class="nota">El porcentaje de empresas con revisiones positivas para todo el índice no se publica gratis (FactSet solo lo da '
           'por sectores): se usa el de empresas con previsiones positivas.</p>' + graf)
    txt = [f"Beneficios empresariales [{et}]: {texto} (FactSet Earnings Insight del {f_u:%d-%m-%Y})"]
    return _bloque("b-beneficios", "Beneficios empresariales", et, linea, h, "FACTSET", txt, info="beneficios")


SECTORES = {"XLK": "Tecnología", "XLF": "Financiero", "XLV": "Salud", "XLY": "Consumo discrecional", "XLP": "Consumo básico",
            "XLE": "Energía", "XLI": "Industria", "XLB": "Materiales", "XLU": "Servicios públicos", "XLRE": "Inmobiliario",
            "XLC": "Comunicaciones"}


def amplitud_sectores(precios):
    """% de los 11 sectores del S&P 500 por encima de su media de 40 semanas (≈ 200 sesiones), semanal."""
    cols = {t: precios[t] for t in SECTORES if t in precios and precios[t] is not None}
    if len(cols) < 8:
        return None, {}
    df = pd.DataFrame(cols).dropna(how="all")
    media = df.rolling(40).mean()
    encima = (df > media).where(media.notna())
    n = encima.notna().sum(axis=1)
    serie = (encima.sum(axis=1) / n.replace(0, np.nan) * 100)[n >= 8].dropna()
    estado = {t: (bool(encima[t].iloc[-1]) if pd.notna(encima[t].iloc[-1]) else None,
                  (float(df[t].iloc[-1] / media[t].iloc[-1]) - 1) * 100 if pd.notna(media[t].iloc[-1]) else None) for t in df}
    return serie, estado


FASE_LIQ_PRUEBA = None  # cifra que respalda FASE_LIQ (la pone el programa principal)
FASE_LIQ = None         # etiqueta literal de la liquidez neta: nivel y cambio en 13 semanas (la pone el programa principal)
SECTORES_DIARIO = {}   # ticker -> cierres diarios sin ajustar (lo rellena el programa principal)
SUELO_50 = 2           # suelo posible: 2 o menos de los 11 sectores sobre su media de 50 sesiones (≈ 17 %, techo histórico BTIG)


def amplitud_sectores_50(diarios):
    """% de los 11 sectores del S&P 500 por encima de su media de 50 sesiones (cierres diarios)."""
    cols = {t: diarios[t] for t in SECTORES if t in diarios and diarios[t] is not None and len(diarios[t]) > 60}
    if len(cols) < 8:
        return None, {}
    df = pd.DataFrame(cols).sort_index()
    df = df[df.notna().sum(axis=1) >= 8].ffill(limit=3)
    media = df.rolling(50, min_periods=50).mean()
    encima = (df > media).where(media.notna() & df.notna())
    n = encima.notna().sum(axis=1)
    serie = (encima.sum(axis=1) / n.replace(0, np.nan) * 100)[n >= 8].dropna()
    estado = {t: (bool(encima[t].iloc[-1]) if pd.notna(encima[t].iloc[-1]) else None,
                  (float(df[t].iloc[-1] / media[t].iloc[-1]) - 1) * 100 if pd.notna(media[t].iloc[-1]) else None) for t in df}
    return serie, estado


def vol_realizada(s, n=21):
    r = np.log(s).diff().dropna()
    return (r.rolling(n).std() * math.sqrt(252) * 100).dropna()


def serie_hy(fr):
    """Diferencial high yield (FRED solo da 3 años): se guarda un histórico propio que crece cada día (privado/hy.csv)."""
    s = fr.get("BAMLH0A0HYM2")
    h = leer_hist("hy.csv")
    viejo = h["hy"].dropna() if "hy" in h else pd.Series(dtype=float)
    if s is not None and len(s):
        s = s.dropna()
        viejo = pd.concat([viejo[viejo.index < s.index[0]], s]) if len(viejo) else s
        guardar_hist("hy.csv", pd.DataFrame({"hy": viejo}))
    return viejo if len(viejo) else None


def b_estres(ofr, move, eur, cb, precios, fr=None):
    filas, partes, alertas, sube = [], [], [], []
    hy = serie_hy(fr or {})
    if hy is not None and len(hy) > 70:
        v, a13 = ultimo(hy), hace(hy, 91)
        if a13 is not None and (v - a13) * 100 >= 100:
            sube.append(f"high yield {sg((v - a13) * 100, 0, ' p.b.')} en 13 semanas")
        anos = (hy.index[-1] - hy.index[0]).days / 365.25
        pc = p_txt(hy) if anos >= 10 else f'— <span class="nota">historia desde {fd(format(hy.index[0], "%m-%Y"))}: sin percentil hasta tener 10 años</span>'
        filas.append(fila("Diferencial high yield (bonos de alto rendimiento frente al Tesoro)", fmt(v, 2, " puntos"),
                          f'{sg((v - a13) * 100, 0, " p.b.") if a13 is not None else "—"} <span class="nota">en 13 sem.</span>', pc,
                          "FRED:BAMLH0A0HYM2", info="hy"))
        partes.append(f"diferencial high yield {fmt(v, 2)} puntos ({sg((v - a13) * 100, 0, ' p.b.')} en 13 semanas; mínimo de su historia disponible "
                      f"{fmt(float(hy.min()), 2)}, máximo {fmt(float(hy.max()), 2)})" if a13 is not None else f"diferencial high yield {fmt(v, 2)} puntos")
    if ofr is not None:
        f = ofr["OFR FSI"].dropna()
        v, a13 = ultimo(f), hace(f, 91)
        filas.append(fila("Índice de estrés financiero OFR (0 = normal)", fmt(v, 2), f'{sg(v - a13, 2, "")} <span class="nota">en 13 sem.</span>'
                          if a13 is not None else "—", p_txt(f), "OFR:FSI", info="ofr"))
        comp = [(c, ultimo(ofr[c])) for c in ("Credit", "Equity valuation", "Safe assets", "Funding", "Volatility") if c in ofr]
        nombres = {"Credit": "crédito", "Equity valuation": "valoración bursátil", "Safe assets": "activos refugio",
                   "Funding": "financiación", "Volatility": "volatilidad"}
        partes.append(f"estrés OFR {fmt(v, 2)} ({'por encima' if v > 0 else 'por debajo'} de 0, su media histórica; percentil {fmt(pct(f), 0)} "
                      f"de su historia)")
        partes.append("aportaciones al índice OFR: " + ", ".join(f"{nombres[c]} {fmt(x, 2)}" for c, x in comp if x is not None))
        if v > 0:
            alertas.append("estrés OFR por encima de su media (0)")
        if a13 is not None and v - a13 >= 0.75:
            sube.append(f"OFR {sg(v - a13, 2, '')} en 13 semanas")
    if move is not None and len(move) > 100:
        v = ultimo(move)
        filas.append(fila("MOVE (volatilidad de los tipos del Tesoro)", fmt(v, 1), f'{"por encima" if v > 98 else "por debajo"} de 98',
                          p_txt(move), "CNBC:MOVE", info="Volatilidad de los tipos (MOVE)"))
        partes.append(f"MOVE {fmt(v, 1)}")
        if v > 98:
            alertas.append("MOVE por encima de 98")
    if eur is not None and "usd" in eur and "jpy" in eur:
        eurusd = eur["usd"]
        usdjpy = (eur["jpy"] / eur["usd"]).dropna()
        for nom, s in (("Volatilidad real EUR/USD (21 sesiones, anualizada)", eurusd), ("Volatilidad real USD/JPY (21 sesiones, anualizada)", usdjpy)):
            vr = vol_realizada(s)
            if len(vr) > 250:
                v = ultimo(vr)
                filas.append(fila(nom, fmt(v, 1, " %"), f'media {fmt(float(vr.mean()), 1, " %")}', p_txt(vr), "BCE:EXR", info="fxvol"))
                partes.append(f"{minus(nom.split(' (')[0])} {fmt(v, 1, ' %')} (percentil {fmt(pct(vr), 0)})")
                if pct(vr) > 90:
                    alertas.append("volatilidad de divisas alta")
    am, est = amplitud_sectores(precios)
    if am is not None and len(am) > 10:
        v = ultimo(am)
        n_enc = sum(1 for x, _ in est.values() if x)
        n_tot = sum(1 for x, _ in est.values() if x is not None)
        filas.append(f'<tr><td>Amplitud: sectores del S&amp;P 500 sobre su media de 40 semanas{i("amplitud")}</td>'
                     f'<td><b>{n_enc} de {n_tot}</b></td><td>{fmt(v, 0, " %")}</td><td>{p_txt(am)}</td>'
                     f'<td>{fd(format(am.index[-1], "%d-%m-%Y"))}</td><td>—</td><td>semanal</td><td></td></tr>')
        bajo = [SECTORES[t] for t, (x, _) in est.items() if x is False]
        partes.append(f"amplitud: {n_enc} de {n_tot} sectores sobre su media de 40 semanas"
                      + (f" (por debajo: {', '.join(bajo)})" if bajo else ""))
        if n_tot and n_enc / n_tot < 0.5:
            alertas.append("subidas poco generalizadas")
    if not filas:
        return None
    et = ("2 O MÁS ALERTAS DE ESTRÉS" if len(alertas) >= 2 else "1 ALERTA DE ESTRÉS" if alertas else "SIN ALERTAS DE ESTRÉS")
    prueba(et.split(",")[0], (("alertas: " + ", ".join(alertas)) if alertas else "ninguna alerta") + ". Cifras: " + "; ".join(partes),
           "alertas: OFR por encima de 0, MOVE por encima de 98, volatilidad de divisas en su 10 % más alto, menos de la mitad de los sectores "
           "sobre su media de 40 semanas")
    if sube:                                # sin alertas de nivel, pero subiendo deprisa: se dice
        et += ", PERO SUBIENDO"
        prueba("PERO SUBIENDO", ", ".join(sube), "high yield +100 p.b. o más, u OFR +0,75 o más, en 13 semanas")
    linea = "; ".join(partes[:1] + partes[2:4]) + (f" · subiendo: {', '.join(sube)}" if sube else "")
    texto = "; ".join(partes) + "."
    graf = ""
    if ofr is not None:
        graf = ('<p class="nota">Índice de estrés financiero OFR desde 2000 (0 = nivel medio; positivo = más estrés de lo normal).</p>'
                + svg_multi([("OFR FSI", PALETA[1], ofr["OFR FSI"])], ref=0))
    if am is not None:
        graf += ('<p class="nota">Amplitud: % de sectores del S&amp;P 500 por encima de su media de 40 semanas.</p>'
                 + svg_multi([("Sectores sobre su media", PALETA[0], am)], ref=50, unidad=" %"))
    h = f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>' + graf
    txt = [f"Estrés y volatilidad [{et}]: {texto} ({txt_meta('OFR:FSI')})"]
    return _bloque("b-estres", "Estrés y volatilidad", et, linea, h, "OFR:FSI", txt, info="estres")


def b_inflacion(nv, fr):
    filas, partes = [], []
    res = {}
    for sid, nom, src in (("PCEPILFE", "PCE subyacente", nv), ("IA001260M", "PCE servicios sin energía ni vivienda («supercore»)", nv),
                          ("CPIAUCSL", "IPC general", fr), ("CUSR0000SASL2RS", "IPC servicios sin alquileres", nv)):
        s = src.get(sid)
        if s is None or len(s) < 30:
            continue
        s = mensual(s)
        y, a3, a6 = interanual(s, 12), anualizado(s, 3, 12), anualizado(s, 6, 12)
        res[sid] = (ultimo(y), ultimo(a3), ultimo(a6), y)
        filas.append(fila(nom, fmt(ultimo(y), 1, " %") + ' <span class="nota">interanual</span>',
                          f'{fmt(ultimo(a3), 1, " %")} <span class="nota">anualizado 3 m.</span><br>{fmt(ultimo(a6), 1, " %")} '
                          f'<span class="nota">anualizado 6 m.</span>', p_txt(y), "FRED:" + sid, info="inflacion"))
        partes.append(f"{nom.split(' («')[0]} {fmt(ultimo(y), 1, ' %')} interanual, {fmt(ultimo(a3), 1, ' %')} anualizado a 3 meses")
    if "PCEPILFE" not in res:
        return None
    y, a3, a6, serie = res["PCEPILFE"]
    et = "REACELERA" if a3 > y + 0.3 else "SE MODERA" if a3 < y - 0.3 else "ESTABLE"
    et += " · POR ENCIMA DEL 2 %" if y > 2.5 else " · CERCA DEL 2 %" if y >= 1.5 else " · POR DEBAJO DEL 2 %"
    prueba(et.split(" · ")[0], f"PCE subyacente {fmt(a3, 1, ' %')} anualizado a 3 meses frente a {fmt(y, 1, ' %')} interanual",
           "reacelera o se modera si el de 3 meses se aleja más de 0,3 p. del interanual; si no, estable")
    prueba(et.split(" · ")[1], f"PCE subyacente {fmt(y, 1, ' %')} interanual", "por encima de 2,5 %; cerca entre 1,5 y 2,5 %; por debajo de 1,5 %")
    linea = partes[0] + (f"; supercore {fmt(res['IA001260M'][0], 1, ' %')}" if "IA001260M" in res else "")
    texto = "; ".join(partes) + "."
    graf = svg_multi([("PCE subyacente", PALETA[0], serie), ("Supercore", PALETA[1], res.get("IA001260M", (0, 0, 0, None))[3])],
                     ref=2, unidad=" %", desde="2000-01-01", txt_ref="objetivo 2 %")
    h = (f'<p>{e(texto)}</p>' + CAB_TABLA + "".join(filas) + '</table><p class="nota">Interanual desde 2000. La Fed se fija en el PCE '
         'subyacente; el «supercore» (servicios sin energía ni vivienda) mide la parte más ligada a los salarios.</p>' + graf)
    txt = [f"Inflación subyacente EE. UU. [{et}]: {texto} ({txt_meta('FRED:PCEPILFE')})"]
    return _bloque("b-inflacion", "Inflación subyacente (EE. UU.)", et, linea, h, "FRED:PCEPILFE", txt, info="inflacion")


def b_empleo(nv, fr):
    filas, partes, malas = [], [], 0
    s = nv.get("AWHAETP")
    if s is not None and len(s) > 24:
        v, a1 = ultimo(s), hace(s, 365)
        d = v - a1 if a1 is not None else None
        filas.append(fila("Horas semanales medias (sector privado)", fmt(v, 1, " h"), f'{sg(d, 1, " h")} <span class="nota">en un año</span>',
                          p_txt(s), "FRED:AWHAETP", info="empleo"))
        partes.append(f"horas semanales {fmt(v, 1)} ({sg(d, 1, ' h')} en un año)")
        malas += 1 if d is not None and d <= -0.3 else 0
    s = nv.get("TEMPHELPS")
    if s is not None and len(s) > 24:
        y = interanual(s, 12)
        v6 = (float(s.iloc[-1] / s.iloc[-7]) - 1) * 100
        filas.append(fila("Empleo en empresas de trabajo temporal", sg(ultimo(y)) + ' <span class="nota">interanual</span>',
                          f'{sg(v6)} <span class="nota">en 6 meses</span>', p_txt(y), "FRED:TEMPHELPS", info="empleo"))
        partes.append(f"empleo temporal {sg(ultimo(y))} interanual")
        malas += 1 if ultimo(y) < -3 else 0
    if "SAHMREALTIME" in fr:
        v = ultimo(fr["SAHMREALTIME"])
        partes.append(f"regla de Sahm {fmt(v, 2)}" + (" (calculada con el paro del BLS, no la de FRED: puede diferir hasta 0,13)" if "SAHMREALTIME" in SEGUNDA_IDS else ""))
        malas += 1 if v >= 0.5 else 0
    if not filas:
        return None
    et = "SE DEBILITA" if malas >= 2 else "PRIMERAS GRIETAS" if malas == 1 else "SIN SEÑALES DE DEBILIDAD"
    prueba(et, "; ".join(partes) + f" ({malas} señal{'es' if malas != 1 else ''} de debilidad)",
           "señales: horas −0,3 h o más en un año; empleo temporal −3 % o más interanual; regla de Sahm 0,5 o más. "
           "Ninguna: sin señales; una: primeras grietas; dos o más: se debilita")
    texto = "; ".join(partes) + "."
    graf = svg_multi([("Empleo temporal, interanual", PALETA[3], interanual(nv["TEMPHELPS"], 12) if "TEMPHELPS" in nv else None)],
                     ref=0, unidad=" %", desde="2000-01-01")
    h = (f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table><p class="nota">Las empresas recortan '
         'horas y trabajo temporal antes de despedir plantilla fija: suelen girar antes que el paro. Criterio (descriptivo): horas '
         '−0,3 h en un año, empleo temporal −3 % interanual o Sahm ≥ 0,5 cuentan como señal de debilidad.</p>' + graf)
    txt = [f"Mercado laboral adelantado [{et}]: {texto} ({txt_meta('FRED:TEMPHELPS')})"]
    return _bloque("b-empleo", "Empleo (señales adelantadas)", et, "; ".join(partes[:2]), h, "FRED:TEMPHELPS", txt, info="empleo")


def b_tesoro(nv, deuda):
    filas, partes = [], []
    tp = nv.get("THREEFYTP10")
    if tp is not None and len(tp) > 500:
        v, a13 = ultimo(tp), hace(tp, 91)
        filas.append(fila("Prima por plazo a 10 años (Kim-Wright)", fmt(v, 2, " %"), f'{sg(v - a13, 2, " p.p.")} <span class="nota">en 13 sem.</span>',
                          p_txt(tp), "FRED:THREEFYTP10", info="prima_plazo"))
        partes.append(f"prima por plazo {fmt(v, 2, ' %')} (percentil {fmt(pct(tp), 0)}; {sg(v - a13, 2, ' p.p.')} en 13 semanas)")
    emi12 = None
    if deuda is not None and len(deuda) > 400:
        pib = ultimo(nv["GDP"]) if "GDP" in nv else None
        e3 = float(deuda.iloc[-1] - deuda[deuda.index <= deuda.index[-1] - pd.Timedelta(days=91)].iloc[-1])
        e12 = float(deuda.iloc[-1] - deuda[deuda.index <= deuda.index[-1] - pd.Timedelta(days=365)].iloc[-1])
        e12_ant = float(deuda[deuda.index <= deuda.index[-1] - pd.Timedelta(days=365)].iloc[-1]
                        - deuda[deuda.index <= deuda.index[-1] - pd.Timedelta(days=730)].iloc[-1])
        emi12 = e12
        pct_pib = 100 * e12 / pib if pib else None
        filas.append(fila("Emisión neta de deuda del Tesoro (deuda en manos del público)",
                          f'{fmt(e12, 0)} mil M$ <span class="nota">12 meses</span>'
                          + (f'<br>{fmt(pct_pib, 1, " % del PIB")}' if pct_pib is not None else ""),
                          f'{fmt(e3, 0)} mil M$ <span class="nota">3 meses ({fmt(e3 * 4, 0)} anualizado)</span><br>'
                          f'{fmt(e12_ant, 0)} mil M$ <span class="nota">12 meses anteriores</span>', "—", "TESORO:DEUDA", info="emision"))
        partes.append(f"emisión neta del Tesoro {fmt(e12, 0)} mil M$ en 12 meses" + (f" ({fmt(pct_pib, 1)} % del PIB)" if pct_pib else "")
                      + f", {fmt(e3, 0)} mil M$ en los últimos 3 meses")
    if not filas:
        return None
    v = ultimo(tp) if tp is not None else None
    et = ("PRIMA ALTA Y SUBIENDO" if v is not None and pct(tp) > 80 and v - hace(tp, 91) > 0.25 else
          "PRIMA ALTA" if v is not None and pct(tp) > 80 else "PRIMA SUBIENDO" if v is not None and v - hace(tp, 91) > 0.25 else
          "PRIMA NORMAL" if v is not None else "SIN DATO")
    if v is not None:
        prueba(et, f"prima por plazo {fmt(v, 2, ' %')}, percentil {fmt(pct(tp), 0)} desde {tp.index[0]:%m-%Y}, {sg(v - hace(tp, 91), 2, ' p.')} en 13 semanas",
               "alta por encima del percentil 80; subiendo con más de +0,25 p. en 13 semanas")
    texto = "; ".join(partes) + "."
    graf = ""
    if tp is not None:
        graf = '<p class="nota">Prima por plazo a 10 años desde 1990 (Kim-Wright, Reserva Federal).</p>' + svg_multi(
            [("Prima por plazo", PALETA[1], tp)], ref=0, unidad=" %")
    if deuda is not None:
        s12 = deuda.resample("ME").last().diff(12).dropna()
        graf += ('<p class="nota">Emisión neta en 12 meses (mil millones de $), desde 2002, con el último dato de cada mes (por eso el '
                 'último punto puede diferir de la cifra diaria del texto).</p>') + svg_multi(
            [("Emisión neta 12 meses", PALETA[0], s12)], ref=0)
    h = f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>' + graf
    txt = [f"Tesoro y prima por plazo [{et}]: {texto} (prima: {txt_meta('FRED:THREEFYTP10')}; deuda: {txt_meta('TESORO:DEUDA')})"]
    return _bloque("b-tesoro", "Tesoro: prima por plazo y emisión", et, "; ".join(partes[:2]), h, "FRED:THREEFYTP10", txt,
                   info="prima_plazo")


def b_europa(bonos, eur, hicp, fr, esi=None):
    paises_t = []
    filas, partes, alertas = [], [], []
    spreads = {}
    act = None
    if esi and "BS-ESI-I" in esi:
        geo_txt = {"EA21": "zona euro", "EA20": "zona euro", "EU27_2020": "UE"}.get(esi.get("geo"), "zona euro")
        for k, nom in ESI_INDIC.items():
            if k not in esi or len(esi[k]) < 24:
                continue
            x = esi[k]
            v, a3 = ultimo(x), float(x.iloc[-4]) if len(x) > 4 else None
            filas.append(fila(f"{nom} ({geo_txt})", fmt(v, 1), f'{sg(v - a3, 1, "")} <span class="nota">en 3 meses</span>' if a3 is not None else "—",
                              p_txt(x), "EUROSTAT:ESI", info="eur_esi"))
            if k == "BS-ESI-I":
                act = v
                partes.insert(0, f"sentimiento económico {fmt(v, 1)} ({'por debajo' if v < 100 else 'por encima'} de su media histórica de 100; "
                                 f"{sg(v - a3, 1, '')} en 3 meses; percentil {fmt(pct(x), 0)})")
    if bonos:
        de = bonos["DE10Y-DE"]
        for sim, nom in (("IT10Y-IT", "Italia"), ("ES10Y-ES", "España"), ("FR10Y-FR", "Francia")):
            if sim in bonos:
                x = ((bonos[sim] - de) * 100).dropna()
                spreads[nom] = x
                v, a3 = ultimo(x), hace(x, 91)
                filas.append(fila(f"Diferencial {nom} − Alemania a 10 años", fmt(v, 0, " p.b."),
                                  f'{sg(v - a3, 0, " p.b.")} <span class="nota">en 3 meses</span>', p_txt(x), "CNBC:BONOS", info="eur_spread"))
                partes.append(f"prima de riesgo de {nom} {fmt(v, 0)} p.b. ({sg(v - a3, 0, '')} en 3 meses; percentil {fmt(pct(x), 0)} desde {x.index[0]:%m-%Y})")
                if pct(x) > 90 or v - a3 > 30:
                    alertas.append(f"prima de riesgo de {nom} " + ("en su 10 % más alto desde 2010" if pct(x) > 90 else "+30 p.b. o más en 3 meses"))
                    paises_t.append(nom)
        if "US10Y" in bonos:
            x = (bonos["DE10Y-DE"] - bonos["US10Y"]).dropna()
            v = ultimo(x)
            filas.append(fila("Bund alemán − Treasury a 10 años", fmt(v * 100, 0, " p.b."),
                              f'{sg((v - hace(x, 91)) * 100, 0, " p.b.")} <span class="nota">en 3 meses</span>', p_txt(x), "CNBC:BONOS",
                              info="eur_spread"))
            partes.append(f"Bund {fmt(ultimo(de), 2, ' %')} frente a Treasury {fmt(ultimo(bonos['US10Y']), 2, ' %')}")
    if eur is not None and "usd" in eur:
        u = eur["usd"]
        v, a1 = ultimo(u), hace(u, 365)
        filas.append(fila("EUR/USD (referencia del BCE)", fmt(v, 4), f'{sg((v / a1 - 1) * 100)} <span class="nota">en un año</span>',
                          p_txt(u), "BCE:EXR", info="eurusd"))
        partes.append(f"EUR/USD {fmt(v, 4)} ({sg((v / a1 - 1) * 100)} en un año)")
    real_eu = None
    if bonos and eur is not None and "spf" in eur:
        spf = ultimo(eur["spf"])
        real_eu = ultimo(bonos["DE10Y-DE"]) - spf
        real_us = ultimo(fr["DFII10"]) if "DFII10" in fr else None
        filas.append(fila("Tipo real europeo a 10 años (Bund − inflación esperada a largo, SPF)", fmt(real_eu, 2, " %"),
                          f'inflación esperada {fmt(spf, 2, " %")}' + (f'<br>EE. UU. (TIPS) {fmt(real_us, 2, " %")}' if real_us is not None else ""),
                          "—", "BCE:SPF", info="eur_real"))
        partes.append(f"tipo real europeo ≈ {fmt(real_eu, 2, ' %')}" + (f" frente a {fmt(real_us, 2, ' %')} en EE. UU." if real_us is not None else ""))
    if hicp and "TOT_X_NRG_FOOD" in hicp:
        s = hicp["TOT_X_NRG_FOOD"]
        v, a3 = ultimo(s), hace(s, 92)
        filas.append(fila("Inflación subyacente de la zona euro (sin energía, alimentos, alcohol ni tabaco)", fmt(v, 1, " %"),
                          f'{sg(v - a3, 1, " p.p.")} <span class="nota">en 3 meses</span>'
                          + (f'<br>general {fmt(ultimo(hicp["TOTAL"]), 1, " %")}' if "TOTAL" in hicp else "")
                          + (f'<br>servicios {fmt(ultimo(hicp["SERV"]), 1, " %")}' if "SERV" in hicp else ""),
                          p_txt(s), "EUROSTAT:HICP", info="eur_hicp"))
        partes.append(f"inflación subyacente {fmt(v, 1, ' %')}" + (f" (general {fmt(ultimo(hicp['TOTAL']), 1, ' %')})" if "TOTAL" in hicp else ""))
    for k, nom in (("bls_empresas_criterios", "BCE: bancos que endurecen el crédito a empresas (neto)"),
                   ("bls_empresas_demanda", "BCE: demanda de crédito de empresas (neto)"),
                   ("bls_vivienda_criterios", "BCE: bancos que endurecen el crédito para vivienda (neto)"),
                   ("bls_vivienda_demanda", "BCE: demanda de crédito para vivienda (neto)")):
        if eur is not None and k in eur and len(eur[k]) > 4:
            s = eur[k]
            v, ant = ultimo(s), float(s.iloc[-2])
            filas.append(fila(nom, fmt(v, 1, " %"), f'{sg(v - ant, 1, " p.p.")} <span class="nota">vs. trimestre anterior</span>',
                              p_txt(s), "BCE:BLS", info="eur_bls"))
            partes.append(f"{nom.replace('BCE: ', '').replace(' (neto)', '')} {fmt(v, 1, ' %')}")
    if not filas:
        return None
    # literal: en qué país está la tensión (una sola prima no es tensión de toda la zona euro)
    et = (("TENSIÓN EN LA PRIMA DE RIESGO DE " + " Y ".join(paises_t).upper()) if paises_t else
          "TENSIÓN DE FRAGMENTACIÓN" if alertas else "PRIMAS DE RIESGO SIN TENSIÓN")
    prueba(et.split(" · ")[0], "; ".join(p_ for p_ in partes if p_.startswith("prima de riesgo de"))
           or "sin datos de primas de riesgo", "tensión si la prima de un país está en su 10 % más alto desde 2010 o sube 30 p.b. o más en 3 meses")
    if act is not None:
        et += " · ACTIVIDAD BAJO SU MEDIA" if act < 100 else " · ACTIVIDAD SOBRE SU MEDIA"
        prueba("ACTIVIDAD", f"sentimiento económico (ESI) {fmt(act, 1)}", "100 = media histórica")
    cuerpo = "; ".join(partes)
    texto = (("Alerta: " + "; ".join(alertas) + ". ") if alertas else "") + cuerpo[:1].upper() + cuerpo[1:] + "."
    graf = ""
    if spreads:
        graf = ('<p class="nota">Diferenciales a 10 años frente a Alemania (puntos básicos), desde 2010.</p>'
                + svg_multi([(n, c, s) for (n, s), c in zip(spreads.items(), (PALETA[2], PALETA[1], PALETA[0]))], unidad=""))
    if esi and "BS-ESI-I" in esi:
        graf += ('<p class="nota">Sentimiento económico de la Comisión Europea desde 2000 (línea: 100 = media histórica).</p>'
                 + svg_multi([("ESI", PALETA[0], esi["BS-ESI-I"])], ref=100, desde="2000-01-01"))
    h = f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>' + graf
    txt = [f"Contexto europeo [{et}]: {texto} (bonos: {txt_meta('CNBC:BONOS')}; IPCA: {txt_meta('EUROSTAT:HICP')})"]
    return _bloque("b-europa", "Contexto europeo", et, ("; ".join(alertas) if alertas else "; ".join(partes[:2])), h, "CNBC:BONOS", txt,
                   info="europa")


NOM_PB = {"H26": "Subida > 25 p.b.", "H25": "Subida 25 p.b.", "H0": "Mantener", "C25": "Bajada 25 p.b.", "C26": "Bajada > 25 p.b."}


def b_fed(k):
    if not k:
        return None
    df, h = k["tabla"], k["hist"]
    filas = []
    oficiales = [pd.Timestamp(b_) for _, b_ in FOMC if b_ not in FOMC_SIN_DECISION]   # decisiones del calendario oficial de la Fed
    for _, r in df.iterrows():
        f = r["fecha"]
        aviso_f = ""
        if pd.notna(f) and pd.Timestamp(f) <= max(oficiales) and not any(abs((pd.Timestamp(f) - o).days) <= 2 for o in oficiales):
            aviso_f = ' <span class="nota">(fecha del contrato de Kalshi: no coincide con ninguna decisión del calendario oficial de la Fed)</span>'
        filas.append(f'<tr><td>{fd(format(f, "%d-%m-%Y")) if pd.notna(f) else "—"}{aviso_f}</td>'
                     + "".join(f'<td>{fmt(100 * r[c], 0, " %")}</td>' for c in NOM_PB)
                     + f'<td><b>{sg(r["esperado"], 0, " p.b.")}</b></td><td>{sg(r["acumulado"], 0, " p.b.")}</td></tr>')
    f_k = [pd.Timestamp(x) for x in df["fecha"] if pd.notna(x)]
    sin_k = [o for o in oficiales if f_k and min(f_k) <= o <= max(f_k) and not any(abs((x - o).days) <= 2 for x in f_k)]
    r0 = df.iloc[0]
    prob = {c: r0[c] for c in NOM_PB}
    top = max(prob, key=prob.get)
    seis = df[df["fecha"] <= df["fecha"].iloc[0] + pd.Timedelta(days=190)]
    acum6 = float(seis["acumulado"].iloc[-1])
    f6 = seis["fecha"].iloc[-1]
    # cambio frente a hace una semana (histórico propio)
    cambio = None
    if len(h):
        ev6 = seis["evento"].iloc[-1]
        hh = h[(h["evento"] == ev6) & (h.index <= HOY - pd.Timedelta(days=6))]
        if len(hh):
            cambio = acum6 - float(hh["acumulado"].iloc[-1])
    sube = sum(r0[c] for c in ("H25", "H26"))
    baja = sum(r0[c] for c in ("C25", "C26"))
    et = (f"SUBIDA DESCONTADA EN LA PRÓXIMA REUNIÓN ({fmt(100 * sube, 0)} % de subida, de 25 p.b. o más)" if sube >= 0.6 else
          f"BAJADA DESCONTADA EN LA PRÓXIMA REUNIÓN ({fmt(100 * baja, 0)} % de bajada, de 25 p.b. o más)" if baja >= 0.6 else
          "DECISIÓN INCIERTA" if max(sube, baja) >= 0.3 else "SIN CAMBIOS DESCONTADOS")
    prueba(et.split(" (")[0], f"probabilidad de subida {fmt(100 * sube, 0)} % y de bajada {fmt(100 * baja, 0)} % (Kalshi)",
           "descontada con 60 % o más; incierta si una de las dos llega al 30 %")
    linea = (f"próxima reunión ({format(r0['fecha'], '%d-%m-%Y')}): {NOM_PB[top].lower()} {fmt(100 * prob[top], 0)} %; "
             f"hasta {format(f6, '%m-%Y')}: {sg(acum6, 0, ' p.b.')}")
    texto = (linea + (f" ({sg(cambio, 0, ' p.b.')} frente a hace una semana)" if cambio is not None else "")
             + f"; reuniones con precio: {len(df)}.")
    graf = ""
    if len(h) and h.index.nunique() >= 5:
        ev6 = seis["evento"].iloc[-1]
        ser = h[h["evento"] == ev6]["acumulado"]
        graf = (f'<p class="nota">Cambio de tipos descontado hasta {format(f6, "%m-%Y")} (p.b.), histórico propio.</p>'
                + svg_multi([("Descontado", PALETA[1], ser)], ref=0, unidad=" p.b."))
    h_ = (f'<p>{e(texto[0].upper() + texto[1:])}</p><table class="bloque-t"><tr><th>Reunión</th>'
          + "".join(f"<th>{e(v)}</th>" for v in NOM_PB.values())
          + '<th>Cambio esperado</th><th>Acumulado</th></tr>' + "".join(filas) + '</table>'
          + '<p class="nota">Probabilidades de los contratos de Kalshi (mercado regulado por la CFTC), punto medio entre compra y venta '
            '(último precio si la horquilla es amplia), normalizadas a 100 %. «Más de 25 p.b.» se cuenta como 50. '
            f'Consulta: {fd(format(HOY, "%d-%m-%Y"))}.</p>'
          + (f'<p class="nota">Decisiones del calendario oficial de la Fed sin contrato en Kalshi: {", ".join(format(o, "%d-%m-%Y") for o in sin_k)}.</p>'
             if sin_k else '') + graf)
    txt = [f"Expectativas de la Fed [{et}]: {texto}"
           + (f" (sin contrato en Kalshi para la decisión oficial del {', '.join(format(o, '%d-%m-%Y') for o in sin_k)})" if sin_k else "")]
    return _bloque("b-fed", "Expectativas de tipos de la Fed", et, linea, h_, "KALSHI:FED", txt, info="fed_exp")


def b_valoracion(msci):
    if not msci:
        return None
    u = msci["ultimo"]
    usa = u.get("EE. UU.")
    filas, partes = [], []
    for reg in ("EE. UU.", "Mundo desarrollado", "Europa", "Emergentes"):
        d = u.get(reg)
        if not d:
            continue
        desc = (d["per_fwd"] / usa["per_fwd"] - 1) * 100 if usa and reg != "EE. UU." else None
        filas.append(f'<tr><td><b>{e(reg)}</b></td><td>{fmt(d["per"], 1)}</td><td><b>{fmt(d["per_fwd"], 1)}</b></td>'
                     f'<td>{fmt(100 / d["per_fwd"], 1, " %")}</td><td>{fmt(d["pvc"], 2)}</td><td>{fmt(d["div"], 2, " %")}</td>'
                     f'<td>{sg(desc, 0) if desc is not None else "—"}</td><td>{fd(format(d["fecha"], "%m-%Y"))}'
                     + (' <span class="nota">(copia guardada: hoy no se pudo leer la ficha)</span>' if d.get("copia") else "") + '</td></tr>')
        partes.append(f"{reg}: PER {fmt(d['per'], 1)}, PER esperado {fmt(d['per_fwd'], 1)}" + (f" ({fmt(abs(desc), 0)} % más {'barata' if desc < 0 else 'cara'} que EE. UU.)" if desc is not None else "")
                      + (f" [copia guardada de {d['fecha']:%m-%Y}: hoy no se pudo leer la ficha]" if d.get("copia") else ""))
    if not filas:
        return None
    desc_eu = (u["Europa"]["per_fwd"] / usa["per_fwd"] - 1) * 100 if usa and "Europa" in u else None
    desc_em = (u["Emergentes"]["per_fwd"] / usa["per_fwd"] - 1) * 100 if usa and "Emergentes" in u else None
    et = ("EUROPA Y EMERGENTES MÁS BARATOS" if desc_eu is not None and desc_em is not None and desc_eu < -10 and desc_em < -10 else
          "SIN COMPARACIÓN (FALTA EE. UU.)" if not usa else
          "DIFERENCIA PEQUEÑA FRENTE A EE. UU." if desc_eu is not None or desc_em is not None else "SIN COMPARACIÓN")
    prueba(et, f"PER esperado de Europa {sg(desc_eu, 0)} y de emergentes {sg(desc_em, 0)} frente a EE. UU." if usa else "falta la ficha de EE. UU.",
           "más baratos si los dos están más de un 10 % por debajo de EE. UU.")
    def _bc(n, d):
        return f"{n} un {fmt(abs(d), 0)} % más {'barata' if d < 0 else 'cara'}"
    comp = [x for x in (_bc("Europa", desc_eu) if desc_eu is not None else "", _bc("emergentes", desc_em) if desc_em is not None else "") if x]
    linea = ("Según el PER esperado, bolsa de " + " y ".join(comp) + " que la de EE. UU." if comp else
             "Sin comparación con EE. UU.: hoy no se pudo leer su ficha y no hay copia guardada" if not usa else "Sin comparación con EE. UU.")
    if usa and usa.get("copia"):
        linea += f" (EE. UU.: copia guardada de {usa['fecha']:%m-%Y})"
    h = msci["hist"]
    n_meses = h.index.nunique() if len(h) else 0
    texto = "; ".join(partes) + "."
    h_ = (f'<p>{e(texto)}</p><table class="bloque-t"><tr><th>Región (MSCI)</th><th>PER (12 meses pasados)</th><th>PER esperado (12 meses)</th>'
          '<th>Rentabilidad por beneficios esperada</th><th>Precio / valor contable</th><th>Rentabilidad por dividendo</th>'
          '<th>Más barata (−) o cara (+) que EE. UU.</th><th>Fecha</th></tr>' + "".join(filas) + '</table>'
          f'<p class="nota">Fichas mensuales de MSCI (en dólares). Sin histórico gratuito: la web guarda el suyo desde 11-2026 '
          f'({n_meses} {"mes" if n_meses == 1 else "meses"}); el percentil llegará con el tiempo. Rentabilidad por beneficios esperada = 1 / PER esperado.</p>')
    txt = [f"Valoración por regiones [{et}]: {texto} ({txt_meta('MSCI:VAL')})"]
    return _bloque("b-valoracion", "Valoración por regiones (MSCI)", et, linea, h_, "MSCI:VAL", txt, info="valoracion_reg")


def b_subastas(df):
    if df is None or not len(df):
        return None
    filas, partes, debil, fuerte = [], [], [], []
    graf_s = []
    for _, _, nom in SUBASTAS_PLAZOS:
        x = df[df["plazo"] == nom].sort_values("fecha")
        if len(x) < 6:
            continue
        u, ant = x.iloc[-1], x.iloc[-13:-1]
        m_c, m_i, m_p = ant["cobertura"].mean(), ant["ind"].mean(), ant["pd"].mean()
        dc = u["cobertura"] - m_c
        dp = (u["pd"] - m_p) if pd.notna(u["pd"]) and pd.notna(m_p) else 0
        lect = ("DÉBIL" if dc <= -0.10 and dp >= 3 else "FUERTE" if dc >= 0.10 and dp <= -3 else "NORMAL")
        (debil if lect == "DÉBIL" else fuerte if lect == "FUERTE" else []).append(nom)
        filas.append(f'<tr><td><b>{e(nom)}</b></td><td>{fd(format(u["fecha"], "%d-%m-%Y"))}{"<br><span class=nota>reapertura</span>" if u.get("reapertura") else ""}</td><td>{fmt(u["rent"], 3, " %")}</td>'
                     f'<td><b>{fmt(u["cobertura"], 2)}</b><br><span class="nota">media 12 anteriores {fmt(m_c, 2)}</span></td>'
                     f'<td>{fmt(u["ind"], 1, " %")}<br><span class="nota">media {fmt(m_i, 1, " %")}</span></td>'
                     f'<td>{fmt(u["pd"], 1, " %")}<br><span class="nota">media {fmt(m_p, 1, " %")}</span></td><td><b>{lect}</b></td></tr>')
        partes.append(f"{nom}: cobertura {fmt(u['cobertura'], 2)} (media {fmt(m_c, 2)}), extranjeros y fondos {fmt(u['ind'], 0, ' %')}, "
                      f"creadores de mercado {fmt(u['pd'], 1, ' %')} (media {fmt(m_p, 1, ' %')}) → {lect.lower()}")
        graf_s.append((f"Cobertura {nom}", PALETA[len(graf_s)], x.set_index("fecha")["cobertura"]))
    if not filas:
        return None
    n_plazos = len(filas)
    trozos = []                                   # literal: qué plazos están débiles o fuertes (no se generaliza uno a todos)
    if debil:
        trozos.append("DÉBIL EN " + ", ".join(debil).upper())
    if fuerte:
        trozos.append("FUERTE EN " + ", ".join(fuerte).upper())
    resto = n_plazos - len(debil) - len(fuerte)
    if trozos and resto:
        trozos.append("NORMAL EN EL RESTO")
    et = "DEMANDA " + "; ".join(trozos) if trozos else "DEMANDA NORMAL"
    prueba("DEMANDA", "; ".join(partes), "débil: cobertura 0,10 o más por debajo de su media y creadores de mercado 3 p. o más por encima; "
           "fuerte: al revés; si no, normal")
    linea = "; ".join(p.split(":")[0] + ": " + p.split("→")[-1].strip() for p in partes)
    texto = "; ".join(partes) + "."
    graf = ('<p class="nota">Cobertura de cada subasta (pujas recibidas / adjudicado), desde 2015.</p>'
            + svg_multi(graf_s, desde="2015-01-01"))
    h_ = (f'<p>{e(texto[0].upper() + texto[1:])}</p><table class="bloque-t"><tr><th>Plazo</th><th>Última subasta</th><th>Rentabilidad adjudicada</th>'
          '<th>Cobertura</th><th>Inversores indirectos (extranjeros y fondos)</th><th>Creadores de mercado</th><th>Lectura</th></tr>'
          + "".join(filas) + '</table><p class="nota">Criterio (descriptivo): débil si la cobertura queda 0,10 o más por debajo de la media de '
          'las 12 subastas anteriores del mismo plazo y los creadores de mercado se quedan 3 puntos o más por encima de su media (tienen que '
          'absorber lo que no quieren otros); fuerte al revés. Reparto sobre lo adjudicado en pujas competitivas.</p>' + graf)
    txt = [f"Subastas del Tesoro [{et}]: {texto} ({txt_meta('TESORO:SUBASTAS')})"]
    return _bloque("b-subastas", "Demanda en las subastas del Tesoro", et, linea, h_, "TESORO:SUBASTAS", txt, info="subastas")


def b_cobertura(bonos, eur, nv):
    """Treasury para un inversor en euros: rentabilidad con y sin cobertura de divisa frente al Bund."""
    if not bonos or eur is None or "estr" not in eur or "SOFR" not in nv:
        return None
    us, de = bonos["US10Y"], bonos["DE10Y-DE"]
    sofr, estr = nv["SOFR"], eur["estr"]
    coste = (sofr - estr.reindex(sofr.index, method="ffill")).dropna()
    idx = us.index.intersection(de.index)
    cub = (us.reindex(idx) - coste.reindex(idx, method="ffill")).dropna()
    ventaja = (cub - de.reindex(cub.index)).dropna()
    v_us, v_de, v_c = ultimo(us), ultimo(de), ultimo(coste)
    v_cub = v_us - v_c
    filas = [
        ("Treasury 10 años, en dólares (sin cubrir)", fmt(v_us, 2, " %"), "CNBC:BONOS"),
        ("Coste anual de cubrir el dólar ≈ SOFR − €STR", fmt(v_c, 2, " p.p."), "FRED:SOFR"),
        ("Treasury 10 años cubierto a euros", fmt(v_cub, 2, " %"), "CNBC:BONOS"),
        ("Bund alemán 10 años", fmt(v_de, 2, " %"), "CNBC:BONOS"),
        ("Ventaja del Treasury cubierto sobre el Bund", sg(v_cub - v_de, 2, " p.p."), "CNBC:BONOS"),
        ("Ventaja del Treasury sin cubrir sobre el Bund (= caída anual del dólar que la anula)", sg(v_us - v_de, 2, " p.p."), "CNBC:BONOS"),
    ]
    otros = []
    for sim, nom in (("ES10Y-ES", "España"), ("IT10Y-IT", "Italia")):
        if sim in bonos:
            otros.append(f"{nom} {fmt(ultimo(bonos[sim]), 2, ' %')} ({sg(v_cub - ultimo(bonos[sim]), 2, ' p.p.')} el Treasury cubierto)")
    d = v_cub - v_de
    et = ("TREASURY CUBIERTO MEJOR QUE EL BUND" if d > 0.25 else "BUND MEJOR QUE EL TREASURY CUBIERTO" if d < -0.25
          else "SIN VENTAJA CLARA CON COBERTURA")
    prueba(et, f"Treasury cubierto {fmt(v_cub, 2, ' %')} frente a Bund {fmt(v_de, 2, ' %')} ({sg(d, 2, ' p.p.')})",
           "ventaja clara con más de 0,25 p.p. de diferencia")
    linea = f"Treasury cubierto {fmt(v_cub, 2, ' %')} frente a Bund {fmt(v_de, 2, ' %')} ({sg(d, 2, ' p.p.')}); sin cubrir {fmt(v_us, 2, ' %')}"
    texto = (f"{linea}. Cubrir el dólar cuesta ≈ {fmt(v_c, 2)} p.p. al año. Sin cubrir, el Treasury rinde {sg(v_us - v_de, 2, ' p.p.')} más "
             f"que el Bund: si el dólar cae más que eso al año frente al euro, el inversor en euros pierde la ventaja."
             + (" Frente a la deuda periférica: " + "; ".join(otros) + "." if otros else ""))
    h = (f'<p>{e(texto)}</p><table class="bloque-t"><tr><th>Concepto</th><th>Último</th><th>Fecha del dato</th><th>Publicado</th>'
         '<th>Próxima publicación</th><th>Estado</th></tr>'
         + "".join(f'<tr><td>{e(n)}{i("cobertura")}</td><td><b>{v}</b></td>{celdas_meta(c)}</tr>' for n, v, c in filas) + '</table>'
         + '<p class="nota">Aproximación: coste de cobertura por la diferencia de tipos a un día (SOFR y €STR, oficiales). La cobertura real '
           'con contratos a plazo de 3 meses usa tipos a plazo y una prima de base de divisas que no se publica gratis; suele encarecer '
           'algo la cobertura para el inversor en euros.</p>'
         + '<p class="nota">Ventaja del Treasury cubierto sobre el Bund (p.p.) desde 2019.</p>'
         + svg_multi([("Treasury cubierto − Bund", PALETA[0], ventaja), ("Coste de cobertura", PALETA[3], coste)], ref=0, desde="2019-10-01"))
    txt = [f"Treasury para un inversor en euros [{et}]: {texto} (SOFR: {txt_meta('FRED:SOFR')}; €STR: {txt_meta('BCE:ESTR')})"]
    return _bloque("b-cobertura", "Treasury para un inversor en euros", et, linea, h, "CNBC:BONOS", txt, info="cobertura")


# ----------------------------------------------------------------------------
# EXPLICACIONES (ⓘ)
# ----------------------------------------------------------------------------
_NI = "<p>Solo información: no cambia ninguna regla del diagnosticador.</p>"
INFO_BLOQUES = {
    "panorama": ("Panorama por bloques", """
<p>Una línea por bloque con su lectura y la fecha del dato principal. Pulsa un bloque para ver su tabla y sus gráficas.</p>
<p>Las etiquetas son <b>descriptivas</b> y siguen criterios fijados de antemano (explicados en cada ⓘ): dicen qué está pasando, no qué hacer.
No cambian ninguna regla: solo la liquidez y el crédito alimentan la puntuación de compra, con sus propias reglas.</p>
<p><b>«SIN CONFIRMAR».</b> Si algún dato del bloque viene hoy de una copia guardada o va con retraso (pendiente de actualizar), la etiqueta
lleva «SIN CONFIRMAR» y se dice qué dato es: puede no describir la situación de hoy.</p>""", []),
    "estado_datos": ("Estado de cada dato", """
<ul><li><b>Fecha del dato:</b> periodo al que se refiere (semana, mes o trimestre).</li>
<li><b>Publicado:</b> día en que la fuente lo publicó por primera vez.</li>
<li><b>ACTUALIZADO:</b> es el último dato que la fuente ha publicado según su calendario (que el IPC sea de octubre a primeros de diciembre es normal). Solo en las fuentes con calendario (FRED).</li>
<li><b>AL DÍA:</b> fuentes sin calendario: su antigüedad es la normal para su frecuencia (diarias hasta 5 días, o 7 en FRED; semanales 10, o 14 en FRED; mensuales 105; trimestrales 200). No se puede comprobar si ya hay uno más nuevo.</li>
<li><b>PENDIENTE:</b> debería haber un dato más nuevo (por calendario o, sin calendario, por antigüedad) y aún no está.</li>
<li><b>COPIA GUARDADA:</b> hoy no se pudo descargar de la fuente, pero la copia guardada sigue siendo el dato vigente (comprobado: sin publicaciones nuevas desde la copia, o del mismo cierre o mes que lo descargado hoy). Nunca se usa una copia desfasada: si no se puede comprobar, el dato queda como falta.</li>
<li><b>RESPALDO:</b> el dato viene de otra fuente (Yahoo Finance en lugar de Tiingo), con su fecha real.</li>
<li><b>SEGUNDA FUENTE:</b> la fuente habitual falló y el dato viene de otra: VIX, VIX3M, COR3M y DSPX de CNBC (mismas cifras de Cboe); IPC del BLS; ECY y CAPE de la copia pública del archivo de Shiller en GitHub o, si Shiller deja de publicar, calculados por esta web; flujos Z.1 del archivo de la propia Fed; regla de Sahm calculada con el paro del BLS (puede diferir hasta 0,13 de la de tiempo real: a esa distancia de 0,5, el aviso de venta sale «NO SE PUEDE COMPROBAR»). Sin segunda fuente: ECY de Shiller y diferencial Baa (no hay otra fuente pública accesible) y SKEW (Yahoo da otras cifras).</li>
<li><b>PROVISIONAL:</b> primera estimación de una serie que la fuente suele revisar.</li>
<li><b>REVISADO:</b> la fuente ha cambiado el valor desde su primera publicación.</li></ul>
<p>Para las series de la Reserva Federal de San Luis (FRED) se usan su calendario de publicaciones y su archivo de versiones (ALFRED).
Para el resto, la fecha del propio dato y, si existe, la de publicación que da la fuente.</p>""",
        [("FRED: calendario de publicaciones", "https://fred.stlouisfed.org/releases/calendar"),
         ("ALFRED: versiones históricas de cada serie", "https://alfred.stlouisfed.org/")]),
    "h8": ("Crédito bancario (H.8)", """
<p><b>Qué es.</b> Balance semanal agregado de los bancos comerciales de EE. UU. (Reserva Federal, publicación H.8, cada viernes con datos
del miércoles de la semana anterior). Se muestran los préstamos a empresas (C&amp;I), inmobiliario comercial (CRE), consumo (y tarjetas),
residencial y los depósitos.</p>
<p><b>Cómo se mide.</b> Crecimiento interanual (52 semanas) y anualizado de las últimas 13 semanas: si el segundo está por encima del primero,
el crédito acelera. «Real» = crecimiento de los préstamos menos la inflación (IPC). Se compara con el crecimiento de la masa monetaria M2
para ver si la creación de dinero se traduce en financiación a la economía.</p>
<p><b>Etiqueta (criterio).</b> Contracción: préstamos totales cayendo en las dos medidas · contracción reciente: cayendo a 13 semanas ·
frenando / acelerando: el ritmo a 13 semanas difiere en más de 1,5 puntos del interanual · si no, crecimiento estable.</p>
<p><b>Cuidado.</b> Las series en niveles tienen saltos contables (2010: tarjetas titulizadas que vuelven al balance; 2020: préstamos PPP).
Los percentiles son orientativos.</p>""" + _NI,
        [("Reserva Federal: H.8", "https://www.federalreserve.gov/releases/h8/"),
         ("FRED: préstamos y arrendamientos (TOTLL)", FRED_DOC + "TOTLL")]),
    "h8_ld": ("Préstamos / depósitos", """
<p>Préstamos totales divididos por depósitos de los bancos comerciales. Bajando: los bancos prestan menos de lo que captan (prudencia o
falta de demanda); subiendo: el crédito crece más que los depósitos.</p>""" + _NI,
        [("Reserva Federal: H.8", "https://www.federalreserve.gov/releases/h8/")]),
    "sloos": ("Condiciones de concesión de crédito (SLOOS)", """
<p><b>Qué es.</b> Encuesta trimestral de la Reserva Federal a los responsables de crédito de unos 80 bancos grandes de EE. UU.
(Senior Loan Officer Opinion Survey). Se publica unas semanas después de cada reunión de enero, abril/mayo, julio y octubre/noviembre.</p>
<p><b>Cómo se lee.</b> Porcentaje neto = % de bancos que endurecen sus criterios menos % que los relajan (en demanda: % que ve más demanda
menos % que ve menos). Por encima de 0, endurecimiento; por debajo, relajación.</p>
<p><b>Por qué importa.</b> El endurecimiento del crédito anticipa la caída de los préstamos y de la actividad, y los impagos llegan después
(Lown y Morgan, 2006; Bassett, Chosak, Driscoll y Zakrajšek, 2014).</p>
<p><b>Etiqueta (criterio).</b> Nivel (media de grandes y pequeñas empresas): 20 % o más, endurecimiento fuerte; más de 5 %,
endurecimiento moderado; entre −5 % y 5 %, endurecimiento neto cerca de 0; por debajo, relajando. Aparte, «cambios fuertes» si alguna serie de
criterios o de demanda se mueve 15 p.p. o más frente a la encuesta anterior (se dice cuál).</p>""" + _NI,
        [("Reserva Federal: SLOOS", "https://www.federalreserve.gov/data/sloos.htm"),
         ("Lown y Morgan (2006), Journal of Money, Credit and Banking", "https://doi.org/10.1353/mcb.2006.0086"),
         ("Bassett et al. (2014), Journal of Monetary Economics", "https://doi.org/10.1016/j.jmoneco.2013.12.005")]),
    "sloos_criterios": ("SLOOS: criterios de concesión", """
<p>Porcentaje neto de bancos que endurecen los criterios para cada tipo de préstamo en los últimos tres meses. Positivo = más bancos
endurecen que relajan.</p>""", [("Reserva Federal: SLOOS", "https://www.federalreserve.gov/data/sloos.htm")]),
    "sloos_demanda": ("SLOOS: demanda de préstamos", """
<p>Porcentaje neto de bancos que ven más demanda de cada tipo de préstamo en los últimos tres meses. Negativo = más bancos ven menos demanda.</p>""",
        [("Reserva Federal: SLOOS", "https://www.federalreserve.gov/data/sloos.htm")]),
    "hogares": ("Solvencia de los hogares", """
<p><b>Qué es.</b> Morosidad de los préstamos de los bancos comerciales (Reserva Federal, trimestral; % del saldo con 30 días o más de retraso),
nuevas entradas en morosidad grave (90 días o más) por tipo de préstamo de toda la deuda de los hogares (Fed de Nueva York, con datos de
Equifax, trimestral) y el servicio de la deuda (intereses y principal) sobre la renta disponible (Reserva Federal, trimestral).</p>
<p><b>Por qué importa.</b> El paro puede seguir bajo mientras los hogares más endeudados empiezan a no pagar: tarjetas y coches suelen
empeorar primero.</p>
<p><b>Etiqueta (criterio).</b> Deterioro: dos o más indicadores empeoran frente a hace un año (tarjetas y consumo +0,15 p.p., hipotecas
+0,10 p.p., entradas en morosidad grave +0,25 p.p., hipotecas +0,10 p.p.) · mejora: dos o más mejoran y ninguno empeora · si no, estable.</p>""" + _NI,
        [("Reserva Federal: morosidad y fallidos de los bancos", "https://www.federalreserve.gov/releases/chargeoff/"),
         ("Fed de Nueva York: Household Debt and Credit Report", "https://www.newyorkfed.org/microeconomics/hhdc"),
         ("Reserva Federal: servicio de la deuda de los hogares", "https://www.federalreserve.gov/releases/housedebt/")]),
    "hog_moros": ("Morosidad de los bancos", """
<p>Préstamos con 30 días o más de retraso (o en suspenso de intereses), en % del saldo, de todos los bancos comerciales de EE. UU.
Trimestral, desestacionalizado. Se publica unos dos meses después del trimestre.</p>""",
        [("Reserva Federal: morosidad y fallidos", "https://www.federalreserve.gov/releases/chargeoff/")]),
    "hog_hhdc": ("Nuevas entradas en morosidad grave", """
<p>Porcentaje del saldo de cada tipo de deuda que pasa en el trimestre a tener 90 días o más de retraso, anualizado. Incluye toda la deuda de
los hogares (no solo la de los bancos). Fed de Nueva York con datos de Equifax; trimestral (febrero, mayo, agosto y noviembre).</p>""",
        [("Fed de Nueva York: Household Debt and Credit Report", "https://www.newyorkfed.org/microeconomics/hhdc")]),
    "hog_dsr": ("Servicio de la deuda de los hogares", """
<p>Pagos de intereses y principal de hipotecas y crédito al consumo en % de la renta disponible. Trimestral, Reserva Federal, con unos seis
meses de retraso. Alto o subiendo: menos margen de los hogares ante una subida de tipos o del paro.</p>""",
        [("Reserva Federal: servicio de la deuda", "https://www.federalreserve.gov/releases/housedebt/")]),
    "cre": ("Inmobiliario comercial y financiación no bancaria", """
<p><b>Qué es.</b> Morosidad y fallidos de los préstamos inmobiliarios comerciales de los bancos (Reserva Federal) y aproximaciones con
fondos cotizados al crédito privado: las BDC (sociedades que prestan a empresas medianas) frente al high yield, y los tramos BBB de los CLO
(titulizaciones de préstamos apalancados) frente a los AAA.</p>
<p><b>Por qué importa.</b> Parte del riesgo de crédito ha pasado de los bancos a fondos privados que no publican datos a diario: los
problemas pueden no verse en los indicadores bancarios.</p>
<p><b>No factible gratis.</b> Impagos de CMBS (Trepp, de pago), descuentos de las BDC sobre su valor liquidativo (requiere el valor
liquidativo trimestral de cada BDC) y diferenciales de deuda privada y CLO (índices de pago). Por eso se usan precios de fondos cotizados.</p>
<p><b>Etiqueta (criterio).</b> Una alerta: vigilar; dos: tensión. Alertas en la tabla.</p>""" + _NI,
        [("Reserva Federal: morosidad y fallidos", "https://www.federalreserve.gov/releases/chargeoff/"),
         ("VanEck BDC Income ETF (BIZD)", "https://www.vaneck.com/us/en/investments/bdc-income-etf-bizd/"),
         ("Janus Henderson B-BBB CLO ETF (JBBB)", "https://www.janushenderson.com/en-us/advisor/product/jbbb-b-bbb-clo-etf/")]),
    "cre_moros": ("Morosidad del inmobiliario comercial", """
<p>Préstamos inmobiliarios comerciales (sin tierras agrícolas) de los bancos comerciales con 30 días o más de retraso, en % del saldo,
y fallidos (préstamos dados por perdidos, anualizado). Trimestral, Reserva Federal.</p>""",
        [("Reserva Federal: morosidad y fallidos", "https://www.federalreserve.gov/releases/chargeoff/")]),
    "nobancaria_px": ("Aproximaciones al crédito privado", """
<p>Rentabilidad relativa (con dividendos) de dos fondos cotizados frente a una referencia: si las BDC lo hacen peor que el high yield o los
tramos BBB de CLO peor que los AAA, el mercado está cobrando más por el riesgo de crédito privado. Es una aproximación: el precio de un fondo
no es un diferencial ni un dato de impagos.</p>""", []),
    "beneficios": ("Beneficios empresariales", """
<p><b>Qué es.</b> Cifras del informe semanal gratuito «Earnings Insight» de FactSet sobre el S&amp;P 500: revisión del beneficio por acción
(BPA) del trimestre en curso desde su inicio, BPA esperado a 12 meses frente al precio, margen neto, empresas que dan previsiones positivas y
PER sobre beneficios esperados. Además, beneficios de la contabilidad nacional (BEA) y beneficios publicados frente al precio (Shiller).</p>
<p><b>Por qué importa.</b> Distingue si la bolsa sube porque mejoran los beneficios o porque se paga más por ellos (expansión del PER).</p>
<p><b>Etiqueta (criterio).</b> Revisiones al alza: el BPA del trimestre ha subido desde su inicio · mejor que la media: ha bajado menos que
la media de 5 años (lo normal es que baje) · a la baja: peor que esa media.</p>
<p><b>Cuidado.</b> Son estimaciones de analistas; el histórico propio se construye con los informes semanales guardados.</p>""" + _NI,
        [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings"),
         ("BEA: beneficios empresariales", "https://www.bea.gov/data/income-saving/corporate-profits")]),
    "ben_rev": ("Revisión del BPA del trimestre", """
<p>Cambio del BPA agregado esperado para el trimestre en curso desde el inicio del trimestre (suma de las estimaciones medianas de las 500
empresas). Lo habitual es que baje durante el trimestre; que suba es inusual y señal de fortaleza.</p>""",
        [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings")]),
    "ben_mult": ("Beneficios esperados frente al precio", """
<p>Desde el inicio del trimestre: cambio del BPA esperado a 12 meses y del precio del S&amp;P 500. Si el precio sube más que el beneficio
esperado, el PER se expande (se paga más por cada dólar de beneficio); si sube menos, se comprime.</p>""",
        [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings")]),
    "ben_margen": ("Margen neto", """<p>Beneficio neto sobre ventas del S&amp;P 500 estimado para el trimestre, frente al anterior y a su media
de 5 años.</p>""", [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings")]),
    "ben_guia": ("Empresas con previsiones positivas", """<p>De las empresas que han publicado una previsión de BPA para el trimestre, % cuya
previsión supera la estimación media de los analistas del día anterior.</p>""",
        [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings")]),
    "ben_per": ("PER a 12 meses", """<p>Precio del S&amp;P 500 dividido por el BPA esperado para los próximos 12 meses, frente a sus medias de
5 y 10 años.</p>""", [("FactSet: Earnings Insight", "https://insight.factset.com/topic/earnings")]),
    "ben_bea": ("Beneficios de la contabilidad nacional", """<p>Beneficios después de impuestos de todas las empresas de EE. UU. (BEA,
trimestral) y su peso sobre el PIB, una medida amplia de márgenes que no depende de los analistas.</p>""",
        [("BEA: beneficios empresariales", "https://www.bea.gov/data/income-saving/corporate-profits"), ("FRED: CP", FRED_DOC + "CP")]),
    "ben_shiller": ("Precio frente a beneficios publicados", """<p>Cambio en 12 meses del S&amp;P 500 y de los beneficios publicados por acción
(últimos 12 meses), según los datos mensuales de Robert Shiller. Los últimos meses de beneficios pueden ser estimaciones.</p>""",
        [("Datos de Shiller", "https://shillerdata.com/")]),
    "estres": ("Estrés y volatilidad", """
<p>Índice de estrés financiero de la OFR (Tesoro de EE. UU.), volatilidad de los tipos (MOVE), volatilidad de las divisas y amplitud de las
subidas por sectores.</p>
<p><b>Etiqueta (criterio).</b> Alertas: OFR por encima de 0, MOVE por encima de 98, volatilidad de divisas en su 10 % más alto, menos de la
mitad de los sectores sobre su media de 40 semanas. La etiqueta dice cuántas alertas hay (no mide el VIX, que se ve aparte). Además, <b>pero subiendo</b> si el diferencial high yield sube 100 p.b. o más en 13 semanas o el OFR sube 0,75 o más en 13 semanas.</p>""" + _NI,
        [("OFR: Financial Stress Index", "https://www.financialresearch.gov/financial-stress-index/")]),
    "ofr": ("Índice de estrés financiero de la OFR", """
<p>Índice diario de la Oficina de Investigación Financiera del Tesoro de EE. UU., construido con 33 variables de mercado (diferenciales de
crédito, valoraciones bursátiles, activos refugio, financiación y volatilidad) de EE. UU., otras economías avanzadas y emergentes.
0 = nivel medio; positivo = más estrés de lo normal. Se muestra la aportación de cada componente.</p>""",
        [("OFR: Financial Stress Index", "https://www.financialresearch.gov/financial-stress-index/"),
         ("Monin (2019), The OFR Financial Stress Index, Risks", "https://doi.org/10.3390/risks7010025")]),
    "fxvol": ("Volatilidad de las divisas", """
<p>Volatilidad realizada (desviación típica de las variaciones diarias de las últimas 21 sesiones, anualizada) de EUR/USD y USD/JPY con los
tipos de referencia diarios del BCE. Complementa al MOVE: el estrés de financiación suele verse en el yen y en el dólar.</p>
<p><b>No factible.</b> El índice de volatilidad implícita del euro de Cboe (EVZ) ya no se publica; los de los bancos son de pago.</p>""",
        [("BCE: tipos de cambio de referencia", "https://data.ecb.europa.eu/data/datasets/EXR")]),
    "amplitud": ("Amplitud de las subidas", """
<p>Cuántos de los 11 sectores del S&amp;P 500 (fondos Select Sector SPDR) cotizan por encima de su media de 40 semanas (≈ 200 sesiones).
Muchos sectores por encima: subidas generalizadas; pocos: subidas concentradas.</p>
<p><b>No factible gratis.</b> El % de las 500 acciones sobre su media de 200 sesiones requiere los precios de todas las acciones (de pago o
fuera del límite de Tiingo). Esta medida por sectores es una aproximación.</p>""", []),
    "hy": ("Diferencial high yield", """
<p>Rentabilidad extra que pagan los bonos corporativos de alto rendimiento (peor calificación) frente a la deuda del Tesoro (ICE BofA US High Yield,
diferencial ajustado por opciones). Sube cuando el mercado teme impagos; suele adelantarse a la bolsa en las crisis de crédito.</p>
<p><b>Sin percentil.</b> FRED solo da los últimos 3 años por la licencia de ICE: un percentil sobre 3 años no es representativo. La web guarda su
propio histórico desde el 06-12-2026 y mostrará el percentil cuando tenga 10 años. Para la historia larga, ver el diferencial Baa − Tesoro (desde 1986),
que es el que usan las reglas. Solo información.</p>""", [("FRED: BAMLH0A0HYM2", FRED_DOC + "BAMLH0A0HYM2")]),
    "fed_exp": ("Expectativas de tipos de la Fed", """
<p>Probabilidad de cada decisión en las próximas reuniones de la Reserva Federal según los contratos de Kalshi, un mercado de predicción regulado
por la CFTC: el precio de cada contrato (de 0 a 1 $) equivale a la probabilidad que le da el mercado. Con ellas se calcula el cambio de tipos
esperado en cada reunión y el acumulado.</p>
<p><b>Para qué.</b> Los bonos y el dólar se mueven con lo que el mercado descuenta de la Fed: lo que importa es cómo cambia esa expectativa.
Por eso se guarda un histórico propio diario.</p>
<p><b>Cuidado.</b> Es un mercado de apuestas con menos volumen que los futuros de fondos federales (CME), que son la referencia profesional pero
no tienen datos gratuitos fiables. Solo información.</p>""", [("Kalshi: decisión de la Fed", "https://kalshi.com/markets/kxfeddecision")]),
    "valoracion_reg": ("Valoración por regiones", """
<p>PER (precio entre beneficios de los últimos 12 meses), PER esperado (entre los beneficios previstos para los próximos 12 meses), precio sobre
valor contable y rentabilidad por dividendo de los índices MSCI de EE. UU., mundo desarrollado, Europa y emergentes, según sus fichas mensuales.</p>
<p><b>Para qué.</b> Ver si Europa y emergentes están caras o baratas frente a EE. UU. La rentabilidad por beneficios esperada (1 / PER esperado)
se puede comparar con la de los bonos.</p>
<p><b>Cuidado.</b> Los PER de regiones distintas no son del todo comparables (sectores muy diferentes: en EE. UU. pesa mucho la tecnología,
en Europa la banca y la industria, en emergentes China y los bancos). Sin histórico gratuito: no hay percentil hasta acumular datos. Solo información.</p>""",
        [("MSCI: índices", "https://www.msci.com/indexes")]),
    "eur_esi": ("Sentimiento económico europeo", """
<p>Encuestas mensuales de la Comisión Europea a empresas y consumidores. El indicador de sentimiento económico (ESI) combina industria,
servicios, consumidores, comercio y construcción, y está construido para que su media histórica sea 100: por debajo, la actividad va peor de lo
normal. Las confianzas por sector son saldos (porcentaje que mejora menos porcentaje que empeora).</p>
<p>Es lo más parecido gratuito a los PMI europeos (de pago) y sale a final de cada mes.</p>""",
        [("Comisión Europea: encuestas de coyuntura", "https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys_en"),
         ("Eurostat: ei_bssi_m_r2", "https://ec.europa.eu/eurostat/databrowser/view/ei_bssi_m_r2/default/table")]),
    "subastas": ("Demanda en las subastas del Tesoro", """
<p>Resultado de las últimas subastas de deuda de EE. UU. a 2, 10 y 30 años: cobertura (cuántas veces se pidió lo que se adjudicó), qué parte se
llevaron los inversores indirectos (bancos centrales y fondos, a menudo extranjeros) y qué parte tuvieron que quedarse los creadores de mercado.</p>
<p><b>Para qué.</b> Con mucha emisión y el bono a 10 años por encima del 5 %, una demanda floja en las subastas presiona las rentabilidades al alza
(los bonos bajan). Útil para decidir el ritmo de compra de bonos.</p>""",
        [("TreasuryDirect: resultados de subastas", "https://www.treasurydirect.gov/auctions/auction-query/")]),
    "amplitud50": ("Amplitud a corto (media de 50 sesiones)", """
<p>Cuántos de los 11 sectores del S&amp;P 500 (fondos Select Sector SPDR) cierran por encima de su media de 50 sesiones (cierres diarios
sin ajustar). Mide si la caída alcanza a casi todo el mercado o solo a una parte.</p>
<p><b>Suelo posible: 2 o menos de 11 (≈ 18 %).</b> Referencia: BTIG (J. Krinsky, «Squeeze or Something More?», 1-12-2026, con datos de
Bloomberg): en el peor momento de cada corrección de más del 10 % desde 1997, entre el 0,2 % y el 17,1 % de las acciones del S&amp;P 500
seguían sobre su media de 50 sesiones. Son 11 casos: umbral de criterio, no calibrado.</p>
<p><b>No factible gratis</b> el dato exacto (las 500 acciones). Con 11 sectores es una aproximación tosca: cada sector pesa un 9 %.
Solo información; no entra en ninguna regla.</p>
<p><b>Comprobación (cierres diarios desde 1999, correcciones de la tabla de BTIG).</b> En 8 de los 9 peores momentos medibles la aproximación
marcó suelo (0–10 %; 2022, 18 %). Falla en abril de 2000: la caída se concentró en tecnología y la mínima fue del 33 %. En la corrección de
noviembre de 2026 la mínima fue del 27 % (3 de 11). El 15 % de los días desde 1999 están en zona de suelo: confirma el suelo, no lo anticipa
por sí sola.</p>""", []),
    "inflacion": ("Inflación subyacente de EE. UU.", """
<p>PCE subyacente (sin alimentos ni energía; la medida que vigila la Reserva Federal), «supercore» (servicios sin energía ni vivienda, la parte
más ligada a los salarios), IPC general e IPC de servicios sin alquileres. Interanual y anualizado a 3 y 6 meses: si el ritmo de 3 meses
supera al interanual, la inflación reacelera.</p>
<p><b>Etiqueta (criterio).</b> Reacelera / se modera: PCE subyacente anualizado a 3 meses 0,3 puntos por encima / por debajo del interanual.</p>""" + _NI,
        [("BEA: índice de precios PCE", "https://www.bea.gov/data/personal-consumption-expenditures-price-index"),
         ("BLS: IPC", "https://www.bls.gov/cpi/")]),
    "empleo": ("Señales adelantadas del empleo", """
<p>Horas semanales medias del sector privado y empleo en empresas de trabajo temporal (encuesta de establecimientos del BLS, mensual).
Las empresas suelen recortar horas y temporales antes de despedir plantilla fija.</p>""" + _NI,
        [("BLS: Employment Situation", "https://www.bls.gov/ces/")]),
    "prima_plazo": ("Prima por plazo", """
<p><b>Qué es.</b> Rentabilidad extra que exige el inversor por tener un bono a 10 años en lugar de ir renovando letras a corto plazo.
Estimación diaria del modelo de Kim y Wright (Reserva Federal). Alta o subiendo: más miedo a la inflación, a la oferta de deuda o a la
política fiscal.</p>
<p><b>Etiqueta (criterio).</b> Prima alta: por encima de su percentil 80 desde 1990 · subiendo: +0,25 puntos o más en 13 semanas.</p>""" + _NI,
        [("Kim y Wright (2005), FEDS 2005-33", "https://www.federalreserve.gov/pubs/feds/2005/200533/200533abs.html"),
         ("FRED: THREEFYTP10", FRED_DOC + "THREEFYTP10")]),
    "emision": ("Emisión neta de deuda del Tesoro", """
<p>Variación de la deuda del Tesoro de EE. UU. en manos del público (diaria, «Debt to the Penny»): cuánta deuda nueva tiene que absorber el
mercado. En % del último PIB nominal anual disponible.</p>""",
        [("Tesoro de EE. UU.: Debt to the Penny", "https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/")]),
    "europa": ("Contexto europeo", """
<p>Primas de riesgo de Italia, España y Francia frente a Alemania, Bund frente a Treasury, EUR/USD, tipo real europeo, inflación subyacente de
la zona euro y encuesta de préstamos bancarios del BCE.</p>
<p><b>Etiqueta (criterio).</b> Tensión en la prima de riesgo de un país (se nombra cuál): la de Italia, España o Francia en su 10 % más alto desde
2010 o con una subida de 30 p.b. o más en 3 meses. Si no, «primas de riesgo sin tensión».</p>""" + _NI,
        [("BCE: encuesta de préstamos bancarios", "https://www.ecb.europa.eu/stats/ecb_surveys/bank_lending_survey/html/index.en.html"),
         ("Eurostat: IPCA", "https://ec.europa.eu/eurostat/web/hicp")]),
    "eur_spread": ("Diferenciales soberanos", """
<p>Diferencia de rentabilidad de los bonos a 10 años de referencia frente al Bund alemán, en puntos básicos (cierre diario, CNBC). Subidas
rápidas = riesgo de fragmentación de la zona euro.</p>""", [("BCE: tipos de convergencia (mensual, oficial)", "https://data.ecb.europa.eu/data/datasets/IRS")]),
    "eurusd": ("EUR/USD", """<p>Tipo de cambio de referencia diario del BCE (dólares por euro). Subiendo, el euro se aprecia: resta
rentabilidad a las inversiones en dólares sin cubrir.</p>""", [("BCE: tipos de cambio", "https://data.ecb.europa.eu/data/datasets/EXR")]),
    "eur_real": ("Tipo real europeo", """<p>Aproximación: rentabilidad del Bund a 10 años menos la inflación esperada a largo plazo de la
encuesta del BCE a expertos (SPF). No hay un bono ligado a la inflación de la zona euro gratuito y diario; se compara con el tipo real de
EE. UU. (bonos TIPS a 10 años).</p>""", [("BCE: SPF", "https://www.ecb.europa.eu/stats/ecb_surveys/survey_of_professional_forecasters/html/index.en.html")]),
    "eur_hicp": ("Inflación de la zona euro", """<p>IPCA de Eurostat (clasificación ECOICOP 2 desde 2026), tasa interanual. Subyacente: sin
energía, alimentos, alcohol ni tabaco. El último mes puede ser la estimación preliminar (provisional).</p>""",
        [("Eurostat: IPCA", "https://ec.europa.eu/eurostat/web/hicp")]),
    "eur_bls": ("Encuesta de préstamos bancarios del BCE", """<p>Porcentaje neto (ponderado) de bancos de la zona euro que endurecen sus
criterios o ven más demanda en el trimestre. Equivalente europeo de la SLOOS; trimestral (enero, abril, julio y octubre).</p>""",
        [("BCE: Bank Lending Survey", "https://www.ecb.europa.eu/stats/ecb_surveys/bank_lending_survey/html/index.en.html")]),
    "cobertura": ("Treasury para un inversor en euros", """
<p><b>Con cobertura.</b> Un inversor en euros que compra un Treasury y cubre el dólar renovando contratos a plazo gana aproximadamente la
rentabilidad del Treasury menos la diferencia de tipos a corto plazo entre dólar y euro (paridad cubierta de intereses). Si ese Treasury
cubierto rinde más que el Bund, la oportunidad se mantiene sin riesgo de divisa.</p>
<p><b>Sin cobertura.</b> Gana la rentabilidad del Treasury más (o menos) la variación del dólar frente al euro. La ventaja sobre el Bund es
la caída anual del dólar que la anularía.</p>
<p><b>Aproximación.</b> Diferencia de tipos a un día SOFR − €STR (oficiales). La cobertura real a 3 meses usa tipos a plazo y una prima de
base que no se publica gratis (Du, Tepper y Verdelhan, 2018).</p>""" + _NI,
        [("Nueva York Fed: SOFR", "https://www.newyorkfed.org/markets/reference-rates/sofr"),
         ("BCE: €STR", "https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_short-term_rate/html/index.en.html"),
         ("Du, Tepper y Verdelhan (2018), Journal of Finance", "https://doi.org/10.1111/jofi.12620")]),
}


# ----------------------------------------------------------------------------
# PRESENTACIÓN
# ----------------------------------------------------------------------------
CSS = """
.est{display:inline-block;color:#fff;border-radius:5px;padding:1px 6px;font-size:.7em;font-weight:700;margin:1px 3px 1px 0;letter-spacing:.02em;cursor:help}
.panorama{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:10px}
.pan{background:var(--panel);border:1px solid var(--b);border-left:4px solid var(--acento);border-radius:10px;padding:9px 12px;cursor:pointer}
.pan:hover{box-shadow:0 2px 10px rgba(0,0,0,.08)}
.pan .t{font-size:.8em;color:var(--s);font-weight:600}.pan .v{font-weight:700;font-size:.95em;margin:2px 0}
.pan .s{font-size:.82em;line-height:1.35}.pan .f{font-size:.72em;color:var(--s);margin-top:5px}
details.bloque{background:var(--panel);border:1px solid var(--b);border-radius:10px;padding:4px 12px;margin:8px 0}
details.bloque>summary{cursor:pointer;padding:6px 0;font-weight:600}
details.bloque>summary .v{font-weight:700;color:var(--acento);margin-left:6px}
details.bloque>summary .s{display:block;font-weight:400;font-size:.85em;color:var(--s)}
details.bloque h3{font-size:.95em;margin:12px 0 4px}
table.bloque-t td{vertical-align:top}table.bloque-t td:first-child{white-space:normal;min-width:200px;max-width:330px}
details.resumen-txt{margin:4px 0 10px;font-size:.85em}details.resumen-txt>summary{cursor:pointer;color:var(--s)}
details.resumen-txt pre{white-space:pre-wrap;font-size:.86em;background:var(--panel);padding:8px 10px;border-radius:8px;max-height:480px;overflow:auto}
"""


def panorama_html():
    o = [f'<h2>Panorama por bloques{i("panorama")}</h2><p class="nota">Lecturas descriptivas (no cambian ninguna regla). '
         f'Pulsa una tarjeta para ver el detalle; en cada dato, su fecha y su estado{i("estado_datos")}.</p><div class="panorama">']
    for b in BLOQUES:
        m = META.get(b["meta"], {})
        fecha = f'dato {fd(f_obs(m))}' + (f' · publicado {fd(f_pub(m))}' if m.get("pub") is not None or m.get("pub_txt") else "") if m else ""
        o.append(f'<div class="pan" data-ir="{b["id"]}"><div class="t">{e(b["titulo"])}</div><div class="v">{e(b["etiqueta"])}</div>'
                 f'<div class="s">{e(b["linea"][:1].upper() + b["linea"][1:])}</div><div class="f">{fecha} {chips(m)}</div></div>')
    o.append('</div>')
    return "".join(o)


def detalle_html():
    o = [f'<h2 class="primero">Bloques de crédito, beneficios, estrés, inflación y Europa{i("panorama")}</h2>'
         '<p class="nota">Cada bloque se abre para ver su tabla y sus gráficas. En las tablas: fecha del dato, fecha de publicación, '
         f'próxima publicación y estado{i("estado_datos")}.</p>']
    for b in BLOQUES:
        o.append(f'<details class="bloque" id="{b["id"]}"><summary>{e(b["titulo"])}{i(b["info"]) if b.get("info") else ""}'
                 f'<span class="v">{e(b["etiqueta"])}</span><span class="s">{e(b["linea"][:1].upper() + b["linea"][1:])}</span></summary>{b["html"]}</details>')
    return "".join(o)


def estado_html():
    filas = []
    for k, m in sorted(META.items(), key=lambda x: (x[1].get("fuente", ""), x[0])):
        nombre = m.get("publicacion") or ""
        filas.append(f'<tr><td>{e(m.get("fuente", ""))}</td><td>{e(m.get("id", k))}</td><td>{e(nombre)}</td><td>{fd(f_obs(m))}</td>'
                     f'<td>{fd(f_pub(m))}</td><td>{fd(_f(m.get("prox"))) if m.get("prox") is not None else "—"}</td>'
                     f'<td>{chips(m)}</td></tr>')
    return (f'<details><summary>Fecha, publicación y estado de cada serie{i("estado_datos")}</summary><table class="ord"><tr><th>Fuente</th>'
            '<th>Serie</th><th>Publicación</th><th>Fecha del dato</th><th>Publicado</th><th>Próxima publicación</th><th>Estado</th></tr>'
            + "".join(filas) + '</table></details>')


def texto_resumen():
    o = ["PANORAMA POR BLOQUES (lecturas descriptivas; no cambian ninguna regla)"]
    for b in BLOQUES:
        o.extend(b["txt"])
    pend = [k for k, m in META.items() if m.get("estado") == "PENDIENTE"]
    prov = [k for k, m in META.items() if m.get("valor_estado") == "PROVISIONAL"]
    rev = [k for k, m in META.items() if m.get("valor_estado") == "REVISADO"]
    o.append("ESTADO DE LOS DATOS: " + f"{len(META)} series; pendientes: {', '.join(pend) if pend else 'ninguna'}; "
             f"provisionales: {', '.join(prov) if prov else 'ninguna'}; revisadas: {', '.join(rev) if rev else 'ninguna'}.")
    return o


def datos_json(extra=None):
    def ser(m):
        return {k: (f"{v:%Y-%m-%d}" if isinstance(v, pd.Timestamp) else v) for k, v in m.items()}
    d = {"actualizado": f"{AHORA:%Y-%m-%d %H:%M} UTC",
         "bloques": [{k: b[k] for k in ("id", "titulo", "etiqueta", "linea", "meta")} | {"texto": b["txt"]} for b in BLOQUES],
         "estado_datos": {k: ser(m) for k, m in META.items()}}
    if extra:
        d.update(extra)
    return json.dumps(d, ensure_ascii=False, indent=1, default=str)


# ----------------------------------------------------------------------------
# ORQUESTACIÓN
# ----------------------------------------------------------------------------
def descargar(fr):
    D = {"nv": descargar_fred_nuevas()}
    D["ofr"] = seguro("Estrés financiero (OFR)", ofr_fsi)
    D["deuda"] = seguro("Deuda del Tesoro (Debt to the Penny)", tesoro_deuda)
    D["hhdc"] = seguro("Deuda de los hogares (Fed de Nueva York)", hhdc)
    D["hicp"] = seguro("IPCA de la zona euro (Eurostat)", eurostat_hicp)
    D["bonos"] = seguro("Bonos a 10 años de EE. UU. y Europa (CNBC)", cnbc_bonos)
    D["eur"] = seguro("Tipos de cambio, €STR, SPF y BLS (BCE)", ecb_europa)
    D["fs"] = seguro("Beneficios (FactSet Earnings Insight)", factset)
    D["tga"] = seguro("Cuenta del Tesoro diaria (Daily Treasury Statement)", tga_diaria)
    D["kalshi"] = seguro("Expectativas de la Fed (Kalshi)", kalshi_fed)
    D["msci"] = seguro("Valoración por regiones (MSCI)", msci_valoracion)
    D["esi"] = seguro("Sentimiento económico europeo (Eurostat)", eurostat_esi)
    D["subastas"] = seguro("Subastas del Tesoro (TreasuryDirect)", subastas_tesoro)
    for clave, nombre in (("ofr", "Estrés financiero (OFR)"), ("deuda", "Deuda del Tesoro (Debt to the Penny)")):
        x = D.get(clave)
        if x is not None:
            registrar(nombre, x if isinstance(x, pd.Series) else x.iloc[:, 0].dropna())
    if D.get("fs") is not None:
        registrar("Beneficios (FactSet Earnings Insight)", pd.Series([1.0], index=[D["fs"].index[-1]]))
    seguro("Calendario y versiones de FRED", metas_fred, {**fr, **D["nv"]})
    return D


class _Rastreo(dict):
    """Series de FRED que, al leerlas un bloque, quedan apuntadas en USADAS: así la comprobación «SIN CONFIRMAR» ve también
    los datos que solo entran en la etiqueta o el texto (no solo los que tienen fila en la tabla)."""
    def __getitem__(self, k):
        USADAS.append("FRED:" + str(k))
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        if dict.__contains__(self, k):
            USADAS.append("FRED:" + str(k))
        return dict.get(self, k, d)


def calcular(D, fr, precios, sh, move):
    BLOQUES.clear()
    nv = _Rastreo(D.get("nv") or {})
    fr = _Rastreo(fr or {})
    # datos de otras fuentes que entra en cada bloque (su estado cuenta para «SIN CONFIRMAR» aunque no tengan fila propia)
    OTRAS = {"Liquidez efectiva": ["TESORO:TGA"], "Mapa de riesgo de crédito": ["NYFED:HHDC"], "Expectativas de la Fed": ["KALSHI:FED"],
             "Beneficios": ["FACTSET", "SHILLER"], "Valoración por regiones": ["MSCI:VAL"],
             "Estrés y volatilidad": ["OFR:FSI", "CNBC:MOVE", "BCE:EXR"], "Tesoro": ["TESORO:DEUDA"], "Subastas del Tesoro": ["TESORO:SUBASTAS"],
             "Europa": ["CNBC:BONOS", "BCE:EXR", "BCE:ESTR", "EUROSTAT:HICP", "EUROSTAT:ESI"],
             "Treasury en euros": ["CNBC:BONOS", "BCE:EXR", "BCE:ESTR"]}
    pasos = [("Liquidez efectiva", b_liquidez, (fr, nv, D.get("tga"))), ("Transmisión del crédito", b_transmision, (nv,)),
             ("Mapa de riesgo de crédito", b_riesgo, (nv, D.get("hhdc"))), ("Expectativas de la Fed", b_fed, (D.get("kalshi"),)),
             ("Crédito bancario", b_credito, (nv, fr)), ("SLOOS", b_sloos, (nv,)),
             ("Inmobiliario comercial y no bancaria", b_cre_nobancaria, (nv, precios)),
             ("Beneficios", b_beneficios, (D.get("fs"), nv, sh, fr)), ("Valoración por regiones", b_valoracion, (D.get("msci"),)),
             ("Estrés y volatilidad", b_estres, (D.get("ofr"), move, D.get("eur"), None, precios, fr)),
             ("Inflación", b_inflacion, (nv, fr)), ("Empleo", b_empleo, (nv, fr)), ("Tesoro", b_tesoro, (nv, D.get("deuda"))), ("Subastas del Tesoro", b_subastas, (D.get("subastas"),)),
             ("Europa", b_europa, (D.get("bonos"), D.get("eur"), D.get("hicp"), fr, D.get("esi"))),
             ("Treasury en euros", b_cobertura, (D.get("bonos"), D.get("eur"), nv))]
    SIN_PRUEBA.clear()
    for nom, fn, args in pasos:
        USADAS.clear()
        PRUEBAS.clear()
        USADAS.extend(OTRAS.get(nom, []))
        try:
            fn(*args)
        except Exception as ex:  # noqa  un bloque que falla no tumba la web
            import traceback
            traceback.print_exc()
            ERRORES.append((f"Bloque {nom}", f"{type(ex).__name__}: {str(ex)[:150]}"))


# ----------------------------------------------------------------------------
# RONDA 14: LIQUIDEZ EFECTIVA, TRANSMISIÓN DEL CRÉDITO Y MAPA DE RIESGO
# ----------------------------------------------------------------------------
def b_liquidez(fr, nv, tga_d):
    """Balance de la Fed − TGA − repo inverso, reservas bancarias y tensión en el mercado monetario (SOFR − IORB)."""
    if not all(k in fr for k in ("WALCL", "WTREGEN", "RRPONTSYD")):
        return None
    bal, tga = fr["WALCL"] / 1000, fr["WTREGEN"] / 1000                  # miles de millones de $
    rrp = fr["RRPONTSYD"]
    df = pd.DataFrame({"bal": bal, "tga": tga}).dropna()
    df["rrp"] = rrp.reindex(df.index, method="ffill")
    df = df.dropna()
    df["liq"] = df["bal"] - df["tga"] - df["rrp"]
    u = df.iloc[-1]

    def cambio(col, sem):
        return float(df[col].iloc[-1] - df[col].iloc[-1 - sem]) if len(df) > sem else None
    d13 = {c: cambio(c, 13) for c in ("liq", "bal", "tga", "rrp")}
    filas, partes = [], []
    filas.append(fila("Liquidez neta = balance de la Fed − TGA − repo inverso", fmt(u["liq"], 0, " mil M$"),
                      f'{sg(cambio("liq", 4), 0, " mil M$")} <span class="nota">4 sem.</span><br>{sg(d13["liq"], 0, " mil M$")} '
                      f'<span class="nota">13 sem.</span><br>{sg(cambio("liq", 52), 0, " mil M$")} <span class="nota">52 sem.</span>',
                      p_txt(df["liq"][df.index >= "2008-01-01"]), "FRED:WALCL", info="liquidez"))
    filas.append(fila("· Balance de la Fed", fmt(u["bal"], 0, " mil M$"), f'{sg(d13["bal"], 0, " mil M$")} <span class="nota">13 sem.</span>',
                      "—", "FRED:WALCL", info="liquidez"))
    filas.append(fila("· Cuenta del Tesoro en la Fed (TGA, semanal)", fmt(u["tga"], 0, " mil M$"),
                      f'{sg(d13["tga"], 0, " mil M$")} <span class="nota">13 sem. (sube = drena liquidez)</span>', "—", "FRED:WTREGEN", info="liquidez"))
    filas.append(fila("· Repo inverso a un día (ON RRP)", fmt(ultimo(rrp), 1, " mil M$"),
                      f'{sg(d13["rrp"], 0, " mil M$")} <span class="nota">13 sem.</span>', "—", "FRED:RRPONTSYD", info="liquidez"))
    est_diaria = None
    if tga_d is not None and len(tga_d):
        t_d = float(tga_d.iloc[-1]) / 1000
        est_diaria = float(bal.iloc[-1]) - t_d - float(rrp.iloc[-1])
        filas.append(fila("TGA diaria (Daily Treasury Statement)", fmt(t_d, 0, " mil M$"),
                          f'liquidez neta estimada con ella: {fmt(est_diaria, 0, " mil M$")}', "—", "TESORO:TGA", info="liquidez"))
    partes.append(f"liquidez neta {fmt(u['liq'], 0)} mil M$ ({sg(d13['liq'], 0, ' mil M$')} en 13 semanas: balance {sg(d13['bal'], 0, '')}, "
                  f"TGA {sg(d13['tga'], 0, '')}, repo inverso {sg(d13['rrp'], 0, '')})")
    # Reservas
    ratio_txt, justas = "", False
    if "WRESBAL" in nv:
        res = nv["WRESBAL"] / 1000
        r13 = hace(res, 91)
        celda_pct = p_txt(res[res.index >= "2010-01-01"])
        nota = ""
        if "TLAACBW027SBOG" in nv:
            act = nv["TLAACBW027SBOG"].reindex(res.index, method="ffill")
            ratio = (res / act * 100).dropna()
            ratio = ratio[ratio.index >= "2010-01-01"]
            ref = ratio[ratio.index <= "2019-09-18"]
            ref19 = float(ref.iloc[-1]) if len(ref) else None
            v_r = ultimo(ratio)
            justas = ref19 is not None and v_r <= ref19 + 1
            nota = (f"reservas / activos de los bancos {fmt(v_r, 1, ' %')}"
                    + (f" (septiembre de 2019, tensión en los repos: {fmt(ref19, 1, ' %')}; mínimo desde 2010: {fmt(float(ratio.min()), 1, ' %')})" if ref19 else ""))
            celda_pct = p_txt(ratio) + ' <span class="nota">(sobre activos)</span>'
            ratio_txt = nota
        filas.append(fila("Reservas de los bancos en la Fed", fmt(ultimo(res), 0, " mil M$"),
                          f'{sg(ultimo(res) - r13, 0, " mil M$")} <span class="nota">13 sem.</span>' + (f'<br><span class="nota">{e(nota)}</span>' if nota else ""),
                          celda_pct, "FRED:WRESBAL", info="reservas"))
        partes.append(f"reservas {fmt(ultimo(res), 0)} mil M$" + (f"; {nota}" if nota else ""))
    # SOFR − IORB
    tension = None
    if "SOFR" in nv and "IORB" in nv:
        dif = ((nv["SOFR"] - nv["IORB"].reindex(nv["SOFR"].index, method="ffill")) * 100).dropna()
        dif = dif[dif.index >= "2021-07-29"]
        m20, n_pos = float(dif.iloc[-20:].mean()), int((dif.iloc[-20:] > 0).sum())
        tension = m20 > 0 and n_pos >= 10       # tenso solo si la media es positiva Y la mayoría de las sesiones están por encima
        filas.append(fila("SOFR − tipo de las reservas (IORB)", fmt(ultimo(dif), 0, " p.b."),
                          f'media de 20 sesiones {fmt(m20, 1, " p.b.")}<br>{n_pos} de 20 sesiones por encima de 0', p_txt(dif), "FRED:SOFR",
                          info="sofr_iorb"))
        partes.append(f"SOFR − IORB {fmt(ultimo(dif), 0)} p.b. (media de 20 sesiones {fmt(m20, 1)}; {n_pos} de 20 por encima de 0)")
    dl = d13["liq"]
    # Cambio en 13 semanas: solo «subiendo» o «bajando» si pasa de 100.000 millones de $; si no, estable (no se exagera un cambio pequeño)
    cambio_txt = "SUBIENDO" if dl > 100 else "BAJANDO" if dl < -100 else "ESTABLE"
    et = f"LIQUIDEZ: {FASE_LIQ} Y {cambio_txt}" if FASE_LIQ else f"LIQUIDEZ {cambio_txt}"
    if FASE_LIQ and FASE_LIQ_PRUEBA:
        prueba(FASE_LIQ, FASE_LIQ_PRUEBA, "por encima de la mediana con percentil 50 o más")
    prueba(cambio_txt, f"{sg(dl, 0, ' mil M$')} en 13 semanas", "subiendo o bajando con más de 100 mil M$ en 13 semanas; si no, estable")
    if justas:
        et += " · RESERVAS JUSTAS"                       # nivel de reservas cerca del de septiembre de 2019
        prueba("RESERVAS JUSTAS", ratio_txt, "reservas / activos a 1 punto o menos del nivel de septiembre de 2019")
    elif tension:
        et += " · DINERO A UN DÍA TENSO (SOFR SOBRE IORB)"  # señal de mercado, no de nivel: se dice tal cual
        prueba("DINERO A UN DÍA TENSO", f"SOFR − IORB: media de 20 sesiones {fmt(m20, 1, ' p.b.')}, {n_pos} de 20 por encima de 0",
               "media positiva y 10 de 20 sesiones o más por encima de 0")
    colchon = ultimo(rrp) < 50
    if colchon:
        partes.append("el repo inverso está casi a cero: ya no amortigua, así que las subidas de la TGA o la reducción del balance "
                      "salen directamente de las reservas de los bancos")
    linea = f"Liquidez neta {sg(dl, 0, ' mil M$')} en 13 semanas" + (f"; {ratio_txt.split(' (')[0]}" if ratio_txt else "")
    texto = "; ".join(partes) + "."
    graf = svg_multi([("Liquidez neta", PALETA[0], df["liq"]), ("Reservas", PALETA[2], nv["WRESBAL"] / 1000 if "WRESBAL" in nv else None),
                      ("TGA", PALETA[1], df["tga"]), ("Repo inverso", PALETA[3], rrp)], unidad="", desde="2019-01-01")
    graf2 = ""
    if "SOFR" in nv and "IORB" in nv:
        graf2 = ('<p class="nota">SOFR − IORB (puntos básicos) desde 2021: por encima de 0, el dinero a un día cuesta más que lo que la Fed paga '
                 'por las reservas, señal de que las reservas empiezan a escasear.</p>'
                 + svg_multi([("SOFR − IORB", PALETA[1], dif)], ref=0))
    h = (f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>'
         + '<p class="nota">Miles de millones de dólares desde 2019 (balance de la Fed y TGA del miércoles; repo inverso diario).</p>' + graf + graf2)
    txt = [f"Liquidez efectiva [{et}]: {texto} ({txt_meta('FRED:WALCL')}; TGA diaria: {txt_meta('TESORO:TGA')})"]
    return _bloque("b-liquidez", "Liquidez efectiva (TGA, reservas y repo inverso)", et, linea, h, "FRED:WALCL", txt, info="liquidez")


TRAMOS_CREDITO = [
    # (nombre, endurecimiento, demanda, préstamos H.8)
    ("Empresas (C&I)", ["DRTSCILM", "DRTSCIS"], ["DRSDCILM", "DRSDCIS"], "TOTCI"),
    ("Inmobiliario comercial (media de no residencial, construcción y multifamiliar)", ["SUBLPDRCSN", "SUBLPDRCSC", "SUBLPDRCSM"],
     ["SUBLPDRCDN", "SUBLPDRCDC"], "CREACBW027SBOG"),
    ("Hipotecas", ["SUBLPDHMSENQ"], ["SUBLPDHMDENQ"], "RREACBW027SBOG"),
    ("Tarjetas", ["DRTSCLCC"], ["DEMCC"], "CCLACBW027SBOG"),
    ("Coches", ["STDSAUTO"], ["DEMAUTO"], "CARACBW027SBOG"),
]


def _media_ult(nv, sids):
    v = [ultimo(nv[s]) for s in sids if s in nv]
    return sum(v) / len(v) if v else None


def b_transmision(nv):
    """Cruce SLOOS (oferta y demanda) con el crecimiento real de los préstamos (H.8) por tipo de crédito."""
    filas, partes, restr, freno, endu = [], [], [], [], []
    ev_t = {}
    for nom, s_of, s_de, s_h8 in TRAMOS_CREDITO:
        of, de = _media_ult(nv, s_of), _media_ult(nv, s_de)
        if s_h8 not in nv or of is None:
            continue
        s = nv[s_h8]
        y, a13 = ultimo(interanual(s, 52)), ultimo(anualizado(s, 13, 52))
        tend = a13 - y
        if of >= 10 and tend < 0:          # los bancos endurecen y el crédito se frena: restricción de oferta
            lect = "RESTRICCIÓN DE OFERTA"
            restr.append(nom)
        elif of >= 10:                     # endurecen, pero el crédito acelera: no se puede llamar restricción
            lect = "ENDURECEN, PERO EL CRÉDITO ACELERA"
            endu.append(nom)
        elif de is not None and de <= -10 and tend < 0:
            lect = "SE DESACELERA CON MENOS DEMANDA"
            freno.append(nom)
        elif of <= 0 and (de is None or de >= 0):
            lect = "TRANSMISIÓN FLUIDA"
        elif de is not None and de <= -10:
            lect = "DEMANDA DÉBIL"
        else:
            lect = "NEUTRAL"
        filas.append(f'<tr><td>{e(nom)}</td><td>{sg(of)}</td><td>{sg(de)}</td><td>{sg(y)}</td><td>{sg(a13)}</td>'
                     f'<td><b>{lect}</b></td><td>{fd(f_obs(META.get("FRED:" + s_of[0], {"obs": nv[s_of[0]].index[-1], "frecuencia": "Q"})))}'
                     f' · {fd(format(s.index[-1], "%d-%m-%Y"))}</td></tr>')
        partes.append(f"{nom}: {lect.lower()} (endurecen {sg(of)}, demanda {sg(de)}, préstamos {sg(y)} interanual)")
        ev_t[nom] = f"{nom}: endurecen {sg(of)}, demanda {sg(de)}, préstamos {sg(a13)} anualizado en 13 semanas frente a {sg(y)} interanual"
    if not filas:
        return None
    # ¿Cuánto adelanta el endurecimiento al crédito? (empresas grandes y medianas, desde 1990)
    adel = ""
    if "DRTSCILM" in nv and "TOTCI" in nv:
        st = nv["DRTSCILM"]
        g = interanual(nv["TOTCI"], 52).resample("QS").last().reindex(st.index)
        mejor = None
        for k in range(0, 7):
            x = pd.concat([st, g.shift(-k)], axis=1).dropna()
            x = x[x.index >= "1990-01-01"]
            if len(x) > 40:
                c = float(x.iloc[:, 0].corr(x.iloc[:, 1]))
                if mejor is None or c < mejor[1]:
                    mejor = (k, c, len(x))
        if mejor:
            adel = (f"Desde 1990, el endurecimiento para grandes empresas se relaciona sobre todo con el crecimiento de los préstamos a empresas "
                    f"{mejor[0]} trimestres después (correlación {fmt(mejor[1], 2)}, {mejor[2]} trimestres).")
    def _n(x):
        return x.split(" (")[0]
    et = ("RESTRICCIÓN DE OFERTA EN " + ", ".join(_n(x) for x in restr).upper() if restr else
          "SE DESACELERA CON MENOS DEMANDA EN " + ", ".join(_n(x) for x in freno).upper() if freno else
          "SIN RESTRICCIÓN DE OFERTA")
    prueba(et.split(" EN ")[0] if (restr or freno) else et, "; ".join(ev_t[x] for x in (restr or freno)) if (restr or freno) else
           "ningún tipo con 10 % o más de bancos que endurecen y crédito frenándose, ni demanda de −10 o menos con crédito frenándose",
           "restricción de oferta: 10 % o más endurecen y el crédito se frena; menos demanda: demanda −10 o menos y el crédito se frena")
    linea = "; ".join(t_ for t_ in (
        f"restricción de oferta en: {', '.join(restr)}" if restr else "",
        f"se desacelera con menos demanda en: {', '.join(freno)}" if freno else "",
        f"los bancos endurecen pero el crédito acelera en: {', '.join(endu)}" if endu else "") if t_) or "Ningún tipo de crédito con restricción de oferta"
    linea = linea[0].upper() + linea[1:]
    texto = "; ".join(partes) + "." + (" " + adel if adel else "")
    graf = ""
    if "DRTSCILM" in nv and "TOTCI" in nv:
        graf = ('<p class="nota">Empresas: % neto de bancos que endurecen (grandes y medianas) y crecimiento interanual de los préstamos C&amp;I, '
                'desde 1990. El crédito suele frenarse unos trimestres después de que los bancos endurezcan.</p>'
                + svg_multi([("Endurecen (C&I grandes)", PALETA[1], nv["DRTSCILM"]),
                             ("Préstamos C&I, interanual", PALETA[0], interanual(nv["TOTCI"], 52).resample("QS").last())],
                            ref=0, unidad=" %", desde="1990-01-01"))
    h = (f'<p>{e(texto)}</p><table class="bloque-t"><tr><th>Tipo de crédito</th><th>Bancos que endurecen (neto, SLOOS)</th>'
         '<th>Demanda (neto, SLOOS)</th><th>Préstamos, interanual (H.8)</th><th>Préstamos, anualizado 13 sem.</th><th>Lectura</th>'
         '<th>Fecha (encuesta · préstamos)</th></tr>' + "".join(filas) + '</table>'
         + '<p class="nota">Criterio (descriptivo): restricción de oferta si el neto que endurece es del 10 % o más y el crédito se frena (13 semanas '
           'por debajo del interanual); si endurecen un 10 % o más pero el crédito acelera, se dice tal cual; se desacelera con menos demanda si la '
           'demanda neta es −10 % o menos y el crédito se frena; transmisión fluida si no se endurece y la demanda no cae; demanda débil si cae pero '
           'el crédito no se frena; si no, neutral. Con varias series SLOOS se usa su media.</p>' + graf)
    txt = [f"Transmisión del crédito (H.8 + SLOOS) [{et}]: {texto} (encuesta: {txt_meta('FRED:DRTSCILM')}; préstamos: {txt_meta('FRED:TOTCI')})"]
    return _bloque("b-transmision", "Transmisión del crédito (H.8 + SLOOS)", et, linea, h, "FRED:DRTSCILM", txt, info="transmision")


TRAMOS_RIESGO = [
    # (nombre, morosidad, umbral p.p., fallidos, préstamos H.8, endurecimiento SLOOS, columna Fed NY)
    ("Tarjetas", "DRCCLACBS", 0.15, "CORCCACBS", "CCLACBW027SBOG", "DRTSCLCC", "CC"),
    ("Coches", None, 0.25, None, "CARACBW027SBOG", "STDSAUTO", "AUTO"),
    ("Hipotecas", "DRSFRMACBS", 0.10, None, "RREACBW027SBOG", "SUBLPDHMSENQ", "MORTGAGE"),
    ("Inmobiliario comercial", "DRCRELEXFACBS", 0.20, "CORCREXFACBS", "CREACBW027SBOG", "SUBLPDRCSN", None),
    ("Empresas (C&I)", "DRBLACBS", 0.10, "CORBLACBS", "TOTCI", "DRTSCILM", None),
    ("Préstamos de estudios", None, 0.25, None, None, None, "STUDENT LOAN"),
]


def b_riesgo(nv, hh):
    """Dónde se acumula el riesgo: morosidad, fallidos, crecimiento del crédito y endurecimiento por tipo de préstamo."""
    ng = (hh or {}).get("nuevos_graves", {})
    filas, partes, acumula, empeora, alto = [], [], [], [], []
    for nom, s_m, umb, s_f, s_h8, s_of, col in TRAMOS_RIESGO:
        if s_m and s_m in nv:
            mor, fuente_m, clave = nv[s_m], "bancos, 30+ días", "FRED:" + s_m
        elif col and col in ng:
            mor, fuente_m, clave = ng[col], "Fed NY, entradas en 90+ días", "NYFED:HHDC"
        else:
            continue
        v, a1 = ultimo(mor), hace(mor, 360)
        d = v - a1 if a1 is not None else 0.0
        pc = pct(mor)
        flujo = ng.get(col) if col and s_m else None
        f_v = ultimo(flujo) if flujo is not None and len(flujo) else None
        f_d = (f_v - hace(flujo, 360)) if f_v is not None and hace(flujo, 360) is not None else None
        crec = ultimo(interanual(nv[s_h8], 52)) if s_h8 and s_h8 in nv else None
        of = ultimo(nv[s_of]) if s_of and s_of in nv else None
        fal = ultimo(nv[s_f]) if s_f and s_f in nv else None
        sube = d > umb or (f_d is not None and f_d > 0.25)
        if sube and crec is not None and crec > 5:
            lect = "RIESGO ACUMULÁNDOSE"
            acumula.append(nom)
        elif sube:
            lect = "EMPEORA"
            empeora.append(nom)
        elif pc >= 80:
            lect = "NIVEL ALTO"
            alto.append(nom)
        elif d < -umb:
            lect = "MEJORA"
        else:
            lect = "CONTENIDO"
        filas.append(f'<tr><td>{e(nom)}</td><td><b>{fmt(v, 2, " %")}</b> <span class="nota">{e(fuente_m)}</span><br>'
                     f'{sg(d, 2, " p.p.")} <span class="nota">en un año; percentil {fmt(pc, 0)}</span></td>'
                     f'<td>{fmt(f_v, 2, " %") + "<br>" + sg(f_d, 2, " p.p.") if f_v is not None else "—"}</td>'
                     f'<td>{fmt(fal, 2, " %") if fal is not None else "—"}</td><td>{sg(crec)}</td><td>{sg(of)}</td><td><b>{lect}</b></td>'
                     f'<td>{fd(f_obs(META.get(clave, {"obs": mor.index[-1], "frecuencia": "Q"})))}</td></tr>')
        etq_m = "morosidad" if fuente_m.startswith("bancos") else "entradas en morosidad grave (Fed de Nueva York)"
        partes.append(f"{nom}: {lect.lower()} ({etq_m} {fmt(v, 2, ' %')}, {sg(d, 2, ' p.p.')} en un año"
                      + (f"; entradas en morosidad grave {fmt(f_v, 2, ' %')}, {sg(f_d, 2, ' p.p.')} en un año" if f_v is not None and f_d is not None else "")
                      + (f"; crédito {sg(crec)}" if crec is not None else "") + ")")
    if not filas:
        return None
    if acumula:
        et, linea = "RIESGO ACUMULÁNDOSE", "Se acumula en: " + ", ".join(acumula)
    elif empeora:
        et, linea = "DETERIORO LOCALIZADO", "Empeora en: " + ", ".join(empeora)
    elif alto:
        et, linea = "NIVELES ALTOS SIN DETERIORO", "Nivel alto en: " + ", ".join(alto)
    else:
        et, linea = "RIESGO CONTENIDO", "Ningún tipo de préstamo con morosidad al alza"
    _cl = acumula or empeora or alto
    prueba(et, "; ".join(p_ for p_ in partes if any(p_.startswith(n_ + ":") for n_ in _cl)) if _cl else "ningún tipo empeora ni está en nivel alto",
           "empeora: en un año, la morosidad sube más de 0,15 p.p. (tarjetas), 0,10 (hipotecas y empresas), 0,20 (inmobiliario comercial) "
           "o 0,25 (coches y estudios), o las entradas en morosidad grave suben más de 0,25 p.p.; se acumula si además el crédito crece "
           "más del 5 %; nivel alto: percentil 80 o más")
    dsr = ultimo(nv.get("TDSP"))
    extra = ""
    if dsr:
        md, cd = ultimo(nv.get("MDSP")), ultimo(nv.get("CDSP"))
        extra += (f" Servicio de la deuda de los hogares: {fmt(dsr, 1, ' %')} de la renta disponible"
                  + (f" (hipotecaria {fmt(md, 1, ' %')}, de consumo {fmt(cd, 1, ' %')})" if md is not None and cd is not None else "") + ".")
    cons = nv.get("DRCLACBS")
    if cons is not None and len(cons) > 6:
        vc, ac = ultimo(cons), hace(cons, 360)
        extra += f" Morosidad del crédito al consumo (bancos): {fmt(vc, 2, ' %')}" + (f" ({sg(vc - ac, 2, ' p.p.')} en un año)." if ac is not None else ".")
    texto = linea + ". " + "; ".join(partes) + "." + extra
    graf = ""
    if ng:
        graf = ('<p class="nota">Nuevas entradas en morosidad grave (90 días o más), % del saldo, anualizado. Fed de Nueva York, desde 2003.</p>'
                + svg_multi([("Coches", PALETA[3], ng.get("AUTO")), ("Tarjetas", PALETA[1], ng.get("CC")),
                             ("Hipotecas", PALETA[0], ng.get("MORTGAGE"))], unidad=" %"))
    h = (f'<p>{e(texto)}</p><table class="bloque-t"><tr><th>Tipo de préstamo</th><th>Morosidad</th><th>Entradas en morosidad grave (Fed NY)</th>'
         '<th>Fallidos (anualizado)</th><th>Crédito, interanual (H.8)</th><th>Bancos que endurecen (SLOOS)</th><th>Lectura</th><th>Fecha del dato</th></tr>'
         + "".join(filas) + '</table>'
         + '<p class="nota">Criterio (descriptivo): riesgo acumulándose si la morosidad sube más del umbral en un año (tarjetas 0,15 p.p., hipotecas 0,10, '
           'inmobiliario comercial 0,20, empresas 0,10; entradas en morosidad grave de la Fed de Nueva York 0,25) y a la vez el crédito de ese tipo crece más '
           'de un 5 % interanual; empeora si sube sin crecer tanto el crédito; nivel alto si está en su 20 % más alto sin empeorar.</p>' + graf)
    txt = [f"Mapa de riesgo de crédito [{et}]: {texto}"]
    return _bloque("b-riesgo", "Mapa de riesgo de crédito (morosidad y solvencia)", et, linea, h, "FRED:DRCCLACBS", txt, info="riesgo_mapa")


INFO_BLOQUES.update({
    "liquidez": ("Liquidez efectiva", """
<p><b>Qué es.</b> Balance de la Reserva Federal menos el dinero que el Tesoro guarda en la Fed (TGA) y menos el repo inverso a un día (ON RRP).
La TGA y el repo inverso son dinero aparcado en la Fed que no circula: cuando suben, retiran liquidez del sistema; cuando bajan, la devuelven.</p>
<p><b>Datos.</b> Balance y TGA: miércoles de cada semana (H.4.1, publicado el jueves). Repo inverso: diario (Fed de Nueva York). TGA diaria: Daily
Treasury Statement del Tesoro (más reciente; con ella se estima la liquidez neta de hoy).</p>
<p><b>Etiqueta (criterio).</b> Liquidez neta <b>por encima</b> o <b>por debajo de su mediana desde 2003</b> (percentil 50);
<b>subiendo</b> o <b>bajando</b> solo si ha cambiado más de 100.000 millones de $ en 13 semanas; si no, <b>estable</b>. «Reservas justas»: reservas sobre activos de los
bancos a menos de 1 punto del nivel de septiembre de 2019. «Dinero a un día tenso»: SOFR por encima del IORB (media de 20 sesiones positiva y al menos 10 de 20 sesiones por encima), aunque el nivel de reservas no esté cerca del de 2019.</p>
<p><b>Cuidado.</b> La relación entre esta liquidez y la bolsa es una heurística popular desde 2020 con poca evidencia académica.</p>""" + _NI,
        [("Reserva Federal: H.4.1", "https://www.federalreserve.gov/releases/h41/"),
         ("Fed de Nueva York: repo inverso", "https://www.newyorkfed.org/markets/desk-operations/reverse-repo"),
         ("Tesoro: Daily Treasury Statement", "https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/")]),
    "reservas": ("Reservas bancarias", """
<p>Saldo que los bancos tienen en la Reserva Federal (media semanal, H.4.1). Se compara con los activos totales de los bancos comerciales (H.8): en
septiembre de 2019 las reservas cayeron hasta un nivel que tensionó el mercado de repos y obligó a la Fed a intervenir. La Fed quiere mantener reservas
«amplias»; no publica una cifra mínima.</p>""",
        [("FRED: WRESBAL", FRED_DOC + "WRESBAL"), ("FRED: TLAACBW027SBOG", FRED_DOC + "TLAACBW027SBOG"),
         ("Reserva Federal: tensión en el mercado de repos de septiembre de 2019", "https://www.federalreserve.gov/econres/notes/feds-notes/what-happened-in-money-markets-in-september-2019-20200227.html")]),
    "sofr_iorb": ("SOFR − IORB", """
<p>Diferencia entre el tipo de los repos a un día con garantía de deuda pública (SOFR) y el tipo que la Fed paga a los bancos por sus reservas (IORB).
Con reservas abundantes, el SOFR queda por debajo; cuando se acerca o supera al IORB, el efectivo escasea en el mercado monetario.</p>""",
        [("Fed de Nueva York: SOFR", "https://www.newyorkfed.org/markets/reference-rates/sofr"), ("FRED: IORB", FRED_DOC + "IORB")]),
    "transmision": ("Transmisión del crédito (H.8 + SLOOS)", """
<p><b>Qué es.</b> Cruza, para cada tipo de préstamo, lo que dicen los bancos en la encuesta SLOOS (si endurecen la oferta y cómo ven la demanda) con lo
que de verdad prestan según su balance semanal (H.8).</p>
<p><b>Para qué.</b> Distinguir si el crédito se frena porque los bancos cierran el grifo (restricción de oferta, más peligrosa: precede a los impagos) o
porque familias y empresas piden menos (freno por demanda). El endurecimiento suele adelantarse varios trimestres a la caída de los préstamos
(Lown y Morgan, 2006); la tabla calcula ese adelanto con los datos desde 1990.</p>""" + _NI,
        [("Reserva Federal: SLOOS", "https://www.federalreserve.gov/data/sloos.htm"), ("Reserva Federal: H.8", "https://www.federalreserve.gov/releases/h8/"),
         ("Lown y Morgan (2006)", "https://doi.org/10.1353/mcb.2006.0086")]),
    "riesgo_mapa": ("Mapa de riesgo de crédito", """
<p><b>Qué es.</b> Una fila por tipo de préstamo con su morosidad (y su cambio en un año), fallidos, entradas en morosidad grave (Fed de Nueva York),
crecimiento del crédito y endurecimiento de los bancos.</p>
<p><b>Para qué.</b> Ver dónde se está acumulando el riesgo: el peor caso es morosidad subiendo mientras el crédito de ese tipo sigue creciendo deprisa
(más exposición a préstamos que empiezan a fallar).</p>
<p><b>Datos.</b> Morosidad y fallidos de todos los bancos comerciales (Reserva Federal, trimestral). Coches y préstamos de estudios no tienen serie
bancaria: se usan las entradas en morosidad grave del informe de la Fed de Nueva York (toda la deuda de los hogares).</p>""" + _NI,
        [("Reserva Federal: morosidad y fallidos", "https://www.federalreserve.gov/releases/chargeoff/"),
         ("Fed de Nueva York: Household Debt and Credit", "https://www.newyorkfed.org/microeconomics/hhdc")]),
})
