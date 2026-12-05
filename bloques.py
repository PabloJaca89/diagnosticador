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

import numpy as np
import pandas as pd


def iniciar(ctx):
    """Recibe las utilidades del programa principal (get, fmt, e, fd, pct, INFO, HOY...)."""
    for k in ("get", "seguro", "fmt", "e", "fd", "pct", "i", "INFO", "registrar", "ERRORES", "AVISOS", "leer_hist",
              "guardar_hist", "HOY", "HOY_NY", "AHORA", "CARPETA_DATOS", "CARPETA_WEB", "_con_signo", "semanal",
              "mensual", "_num", "CNBC_Q", "NoEncontrado", "con_fechas"):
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
    "DGS10": "Bono del Tesoro 10 años",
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
    # Liquidez excedente (ronda 15)
    "INDPRO": "Producción industrial EE. UU.",
    "M1SL": "Masa monetaria M1 EE. UU.",
    "CURRSL": "Efectivo en circulación (M1)",
    "DEMDEPSL": "Depósitos a la vista (M1)",
    "SP500": "S&P 500 (cierre diario)",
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
COLOR_ESTADO = {"ACTUALIZADO": "#1f7a45", "PENDIENTE": "#c0392b", "PROVISIONAL": "#b7791f", "REVISADO": "#5a4fcf",
                "SIN METADATOS": "#7d8a9c"}
TXT_ESTADO = {
    "ACTUALIZADO": "es el último dato publicado según el calendario de la fuente",
    "PENDIENTE": "la fuente debía haber publicado un dato más nuevo y aún no está",
    "PROVISIONAL": "primera estimación: la fuente suele revisarlo en publicaciones posteriores",
    "REVISADO": "la fuente ha cambiado este valor desde su primera publicación",
    "SIN METADATOS": "no se pudo consultar el calendario de la fuente",
}


def metas_fred(series):
    """Fecha de publicación, próxima publicación y estado de cada serie de FRED (dict sid -> serie)."""
    ruta = os.path.join(CARPETA_DATOS, "fred_publicaciones.json")
    try:
        cache = json.load(open(ruta, encoding="utf-8"))
    except Exception:  # noqa
        cache = {}
    fechas_rel = {}
    desde = (HOY - pd.Timedelta(days=420)).strftime("%Y-%m-%d")
    for sid, s in series.items():
        if s is None or len(s) == 0:
            continue
        m = {"fuente": "FRED", "id": sid, "obs": s.index[-1], "estado": "SIN METADATOS", "valor_estado": "",
             "frecuencia": "D", "url": FRED_DOC + sid}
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
                d = _fred("release/dates", release_id=rid, include_release_dates_with_no_data="true", realtime_start=desde,
                          realtime_end="9999-12-31", sort_order="asc", limit=1000)
                fechas_rel[rid] = sorted(pd.Timestamp(x["date"]) for x in d.get("release_dates", []))
            fr = fechas_rel.get(rid, [])
            pas = [f for f in fr if f <= HOY]
            fut = [f for f in fr if f > HOY]
            m["prox"] = fut[0] if fut else None
            prog = pas[-1] if pas else None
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
                f0 = s.index[-1]
                m["pub"] = ini.get(f0, (None, None))[1]

                def revisado(f):
                    v0 = ini.get(f, (None, None))[0]
                    return v0 is not None and f in s.index and abs(float(s.loc[f]) - v0) > 1e-6 * max(1.0, abs(v0))
                rev_ult = revisado(f0)
                rev_prev = any(revisado(f) for f in ini if f < f0)
                m["valor_estado"] = "REVISADO" if rev_ult else ("PROVISIONAL" if rev_prev else "")
            else:
                m["pub"] = act
            tope = {"D": 7, "W": 14, "B": 21, "M": 75, "Q": 200, "S": 400, "A": 500}.get(m["frecuencia"][:1], 75)
            if prog is not None:
                pendiente = prog > act + pd.Timedelta(days=1) and (HOY - prog).days >= 1
            else:                                   # sin calendario: antigüedad normal según su frecuencia
                pendiente = (HOY - pd.Timestamp(s.index[-1])).days > tope
            m["estado"] = "PENDIENTE" if pendiente else "ACTUALIZADO"
        except Exception as ex:  # noqa
            m["error"] = str(ex)[:100]
        META["FRED:" + sid] = m
    try:
        json.dump(cache, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception:  # noqa
        pass


def meta_simple(clave, fuente, obs, frecuencia="D", pub=None, prox=None, valor_estado="", url="", publicacion=""):
    """Estado de un dato que no viene de FRED: actualizado si su antigüedad es la normal para su frecuencia."""
    obs = pd.Timestamp(obs)
    tope = {"D": 5, "W": 12, "M": 105, "Q": 200}.get(frecuencia[0], 30)
    ref = HOY_NY if frecuencia.startswith("D") else HOY
    m = {"fuente": fuente, "id": clave, "obs": obs, "frecuencia": frecuencia, "pub": pub, "prox": prox,
         "valor_estado": valor_estado, "url": url, "publicacion": publicacion,
         "estado": "ACTUALIZADO" if (ref - obs).days <= tope else "PENDIENTE"}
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


def celdas_meta(clave):
    """Celdas: fecha del dato · publicado · próxima publicación · estado."""
    m = META.get(clave)
    if not m:
        return '<td>—</td><td>—</td><td>—</td><td></td>'
    return (f'<td>{fd(f_obs(m))}</td><td>{fd(f_pub(m))}</td>'
            f'<td>{fd(_f(m.get("prox"))) if m.get("prox") is not None else "—"}</td><td>{chips(m)}</td>')


def txt_meta(clave):
    m = META.get(clave)
    if not m:
        return ""
    t = f"dato {f_obs(m)}"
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
def interanual(s, periodos):
    return ((s / s.shift(periodos) - 1) * 100).dropna()


def anualizado(s, periodos, por_anio):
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
    et = ("ENDURECIMIENTO FUERTE" if med >= 20 else "ENDURECIENDO" if med > 5 else "SIN CAMBIOS RELEVANTES" if med >= -5
          else "RELAJANDO")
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
    linea = (f"Neto que endurece: {sg(g)} grandes, {sg(p)} pequeñas; {dem_txt} ({sg(d_g)})")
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


def b_hogares(nv, hh):
    filas, empeoran, mejoran, partes = [], [], [], []

    def anade(nombre, s, clave, umbral, info, nota="", dec=2):
        if s is None or len(s) < 6:
            return
        v, a1 = ultimo(s), hace(s, 360)
        d = v - a1 if a1 is not None else None
        filas.append(fila(nombre, fmt(v, dec, " %"), f'{sg(d, 2, " p.p.")} <span class="nota">en un año</span>' if d is not None else "—",
                          p_txt(s), clave, info=info, nota=nota))
        if d is not None:
            (empeoran if d > umbral else mejoran if d < -umbral else []).append(minus(nombre))
        partes.append(f"{minus(nombre)} {fmt(v, dec, ' %')} ({sg(d, 2, ' p.p.')} en un año)")
    anade("Morosidad de tarjetas (bancos)", nv.get("DRCCLACBS"), "FRED:DRCCLACBS", 0.15, "hog_moros")
    anade("Morosidad de hipotecas (bancos)", nv.get("DRSFRMACBS"), "FRED:DRSFRMACBS", 0.10, "hog_moros")
    anade("Morosidad del crédito al consumo (bancos)", nv.get("DRCLACBS"), "FRED:DRCLACBS", 0.15, "hog_moros")
    if hh and "nuevos_graves" in hh:
        ng = hh["nuevos_graves"]
        for col, nom in (("AUTO", "Coches"), ("CC", "Tarjetas"), ("MORTGAGE", "Hipotecas"), ("STUDENT LOAN", "Préstamos de estudios")):
            if col in ng:
                anade(f"Nuevas entradas en morosidad grave: {nom.lower()}", ng[col], "NYFED:HHDC", 0.25 if col != "MORTGAGE" else 0.10,
                      "hog_hhdc", nota="% del saldo que pasa a 90 días o más de retraso (anualizado)")
    for sid, nom in (("TDSP", "Servicio de la deuda / renta disponible"), ("MDSP", "· hipotecaria"), ("CDSP", "· de consumo")):
        s = nv.get(sid)
        if s is not None and len(s) > 20:
            v, a1 = ultimo(s), hace(s, 360)
            filas.append(fila(nom, fmt(v, 2, " %"), f'{sg(v - a1, 2, " p.p.")} <span class="nota">en un año</span>' if a1 else "—",
                              p_txt(s) + f'<br><span class="nota">media {fmt(float(s.mean()), 1)} %</span>', "FRED:" + sid, info="hog_dsr"))
    if not filas:
        return None
    et = "DETERIORO" if len(empeoran) >= 2 else ("MEJORA" if len(mejoran) >= 2 and not empeoran else "ESTABLE")
    dsr = ultimo(nv.get("TDSP"))
    linea = (f"{len(empeoran)} {'indicador empeora' if len(empeoran) == 1 else 'indicadores empeoran'} y {len(mejoran)} "
             f"{'mejora' if len(mejoran) == 1 else 'mejoran'} frente a hace un año"
             + (f"; servicio de la deuda {fmt(dsr, 1, ' %')} de la renta" if dsr is not None else ""))
    cuerpo = "; ".join(partes[:7])
    texto = linea + ". " + cuerpo[:1].upper() + cuerpo[1:] + "."
    graf = ""
    if hh and "nuevos_graves" in hh:
        ng = hh["nuevos_graves"]
        graf = svg_multi([("Coches", PALETA[3], ng.get("AUTO")), ("Tarjetas", PALETA[1], ng.get("CC")),
                          ("Hipotecas", PALETA[0], ng.get("MORTGAGE"))], unidad=" %")
    h = (f'<p>{e(texto)}</p>' + CAB_TABLA + "".join(filas) + '</table>'
         + ('<p class="nota">Nuevas entradas en morosidad grave (90 días o más), % del saldo, anualizado. Fed de Nueva York, desde 2003.</p>' + graf
            if graf else ""))
    txt = [f"Solvencia de los hogares [{et}]: {texto} (morosidad bancaria: {txt_meta('FRED:DRCCLACBS')}; Fed NY: {txt_meta('NYFED:HHDC')})"]
    return _bloque("b-hogares", "Solvencia de los hogares", et, linea, h, "FRED:DRCCLACBS", txt, info="hogares")


def b_cre_nobancaria(nv, precios):
    filas, alertas, partes = [], [], []
    for sid, nom, info in (("DRCRELEXFACBS", "Morosidad de préstamos CRE (bancos)", "cre_moros"),
                           ("CORCREXFACBS", "Fallidos de préstamos CRE (bancos, anualizado)", "cre_moros")):
        s = nv.get(sid)
        if s is not None and len(s) > 8:
            v, a1 = ultimo(s), hace(s, 360)
            filas.append(fila(nom, fmt(v, 2, " %"), f'{sg(v - a1, 2, " p.p.")} <span class="nota">en un año</span>' if a1 is not None else "—",
                              p_txt(s), "FRED:" + sid, info=info))
            partes.append(f"{minus(nom)} {fmt(v, 2, ' %')}")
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
        partes.append(f"{nom} {sg(r26)} en 26 semanas")
        if r26 < umbral or (caida is not None and caida < -15):
            alertas.append(f"{a} se queda atrás")
    if not filas and not filas_px:
        return None
    et = "TENSIÓN" if len(alertas) >= 2 else "VIGILAR" if alertas else "SIN SEÑALES DE TENSIÓN"
    linea = ("; ".join(alertas) if alertas else "sin señales en morosidad CRE ni en las aproximaciones de deuda privada")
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


def vol_realizada(s, n=21):
    r = np.log(s).diff().dropna()
    return (r.rolling(n).std() * math.sqrt(252) * 100).dropna()


def b_estres(ofr, move, eur, cb, precios):
    filas, partes, alertas = [], [], []
    if ofr is not None:
        f = ofr["OFR FSI"].dropna()
        v, a13 = ultimo(f), hace(f, 91)
        filas.append(fila("Índice de estrés financiero OFR (0 = normal)", fmt(v, 2), f'{sg(v - a13, 2, "")} <span class="nota">en 13 sem.</span>'
                          if a13 is not None else "—", p_txt(f), "OFR:FSI", info="ofr"))
        comp = [(c, ultimo(ofr[c])) for c in ("Credit", "Equity valuation", "Safe assets", "Funding", "Volatility") if c in ofr]
        nombres = {"Credit": "crédito", "Equity valuation": "valoración bursátil", "Safe assets": "activos refugio",
                   "Funding": "financiación", "Volatility": "volatilidad"}
        partes.append(f"estrés OFR {fmt(v, 2)} ({'por encima' if v > 0 else 'por debajo'} de lo normal; percentil {fmt(pct(f), 0)})")
        partes.append("aportaciones: " + ", ".join(f"{nombres[c]} {fmt(x, 2)}" for c, x in comp if x is not None))
        if v > 0:
            alertas.append("estrés OFR por encima de lo normal")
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
    et = "ESTRÉS ELEVADO" if len(alertas) >= 2 else "ALGUNA TENSIÓN" if alertas else "ESTRÉS BAJO"
    linea = "; ".join(partes[:1] + partes[2:4])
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
        partes.append(f"regla de Sahm {fmt(v, 2)}")
        malas += 1 if v >= 0.5 else 0
    if not filas:
        return None
    et = "SE DEBILITA" if malas >= 2 else "PRIMERAS GRIETAS" if malas == 1 else "SÓLIDO"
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
    if "DGS10" in nv:
        v, a13 = ultimo(nv["DGS10"]), hace(nv["DGS10"], 91)
        filas.append(fila("Bono del Tesoro a 10 años", fmt(v, 2, " %"), f'{sg(v - a13, 2, " p.p.")} <span class="nota">en 13 sem.</span>',
                          p_txt(nv["DGS10"]), "FRED:DGS10", info="prima_plazo"))
        partes.append(f"bono a 10 años {fmt(v, 2, ' %')}")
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
    et = ("PRIMA ALTA Y SUBIENDO" if v is not None and pct(tp) > 80 and v - hace(tp, 91) > 0 else
          "PRIMA ALTA" if v is not None and pct(tp) > 80 else "PRIMA SUBIENDO" if v is not None and v - hace(tp, 91) > 0.25 else
          "PRIMA NORMAL" if v is not None else "SIN DATO")
    texto = "; ".join(partes) + "."
    graf = ""
    if tp is not None:
        graf = '<p class="nota">Prima por plazo a 10 años desde 1990 (Kim-Wright, Reserva Federal).</p>' + svg_multi(
            [("Prima por plazo", PALETA[1], tp)], ref=0, unidad=" %")
    if deuda is not None:
        s12 = deuda.resample("ME").last().diff(12).dropna()
        graf += '<p class="nota">Emisión neta en 12 meses (mil millones de $), desde 2002.</p>' + svg_multi(
            [("Emisión neta 12 meses", PALETA[0], s12)], ref=0)
    h = f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>' + graf
    txt = [f"Tesoro y prima por plazo [{et}]: {texto} (prima: {txt_meta('FRED:THREEFYTP10')}; deuda: {txt_meta('TESORO:DEUDA')})"]
    return _bloque("b-tesoro", "Tesoro: prima por plazo y emisión", et, "; ".join(partes[:1] + partes[2:3]), h, "FRED:THREEFYTP10", txt,
                   info="prima_plazo")


def b_europa(bonos, eur, hicp, fr):
    filas, partes, alertas = [], [], []
    spreads = {}
    if bonos:
        de = bonos["DE10Y-DE"]
        for sim, nom in (("IT10Y-IT", "Italia"), ("ES10Y-ES", "España"), ("FR10Y-FR", "Francia")):
            if sim in bonos:
                x = ((bonos[sim] - de) * 100).dropna()
                spreads[nom] = x
                v, a3 = ultimo(x), hace(x, 91)
                filas.append(fila(f"Diferencial {nom} − Alemania a 10 años", fmt(v, 0, " p.b."),
                                  f'{sg(v - a3, 0, " p.b.")} <span class="nota">en 3 meses</span>', p_txt(x), "CNBC:BONOS", info="eur_spread"))
                partes.append(f"prima de riesgo de {nom} {fmt(v, 0)} p.b. ({sg(v - a3, 0, '')} en 3 meses; percentil {fmt(pct(x), 0)} desde 2010)")
                if pct(x) > 90 or v - a3 > 30:
                    alertas.append(f"prima de riesgo de {nom} " + ("en su 10 % más alto desde 2010" if pct(x) > 90 else "+30 p.b. o más en 3 meses"))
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
    et = "TENSIÓN DE FRAGMENTACIÓN" if alertas else "SIN FRAGMENTACIÓN"
    cuerpo = "; ".join(partes)
    texto = (("Alerta: " + "; ".join(alertas) + ". ") if alertas else "") + cuerpo[:1].upper() + cuerpo[1:] + "."
    graf = ""
    if spreads:
        graf = ('<p class="nota">Diferenciales a 10 años frente a Alemania (puntos básicos), desde 2010.</p>'
                + svg_multi([(n, c, s) for (n, s), c in zip(spreads.items(), (PALETA[2], PALETA[1], PALETA[0]))], unidad=""))
    h = f'<p>{e(texto[0].upper() + texto[1:])}</p>' + CAB_TABLA + "".join(filas) + '</table>' + graf
    txt = [f"Contexto europeo [{et}]: {texto} (bonos: {txt_meta('CNBC:BONOS')}; IPCA: {txt_meta('EUROSTAT:HICP')})"]
    return _bloque("b-europa", "Contexto europeo", et, ("; ".join(alertas) if alertas else "; ".join(partes[:2])), h, "CNBC:BONOS", txt,
                   info="europa")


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
<p>Una línea por bloque con su lectura y la fecha del dato principal. Pulsa una tarjeta para ver el detalle (pestaña «Macro y crédito»).</p>
<p>Las etiquetas son <b>descriptivas</b> y siguen criterios fijados de antemano (explicados en cada ⓘ): dicen qué está pasando, no qué hacer.
No alimentan la puerta, la convicción ni las agujas.</p>""", []),
    "estado_datos": ("Estado de cada dato", """
<ul><li><b>Fecha del dato:</b> periodo al que se refiere (semana, mes o trimestre).</li>
<li><b>Publicado:</b> día en que la fuente lo publicó por primera vez.</li>
<li><b>ACTUALIZADO:</b> es el último dato que la fuente ha publicado según su calendario (que el IPC sea de octubre a primeros de diciembre es normal).</li>
<li><b>PENDIENTE:</b> la fuente debía haber publicado un dato más nuevo y aún no está.</li>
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
<p><b>Etiqueta (criterio).</b> Media de grandes y pequeñas empresas: 20 % o más, endurecimiento fuerte; más de 5 %, endureciendo;
entre −5 % y 5 %, sin cambios relevantes; por debajo, relajando.</p>""" + _NI,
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
mitad de los sectores sobre su media de 40 semanas. Una alerta: alguna tensión; dos o más: estrés elevado.</p>""" + _NI,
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
<p><b>Etiqueta (criterio).</b> Tensión de fragmentación: la prima de riesgo de Italia, España o Francia en su 10 % más alto desde
2010 o con una subida de 30 p.b. o más en 3 meses.</p>""" + _NI,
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
    D["ea_liq"] = seguro("M1, IPCA y producción industrial de la zona euro (BCE y Eurostat)", datos_liquidez_ea)
    for clave, nombre in (("ofr", "Estrés financiero (OFR)"), ("deuda", "Deuda del Tesoro (Debt to the Penny)")):
        x = D.get(clave)
        if x is not None:
            registrar(nombre, x if isinstance(x, pd.Series) else x.iloc[:, 0].dropna())
    if D.get("fs") is not None:
        registrar("Beneficios (FactSet Earnings Insight)", pd.Series([1.0], index=[D["fs"].index[-1]]))
    seguro("Calendario y versiones de FRED", metas_fred, {**fr, **D["nv"]})
    return D


def calcular(D, fr, precios, sh, move):
    BLOQUES.clear()
    nv = D.get("nv") or {}
    pasos = [("Liquidez excedente", b_liquidez_excedente, (nv, fr, D.get("ea_liq"), sh)),
             ("Liquidez efectiva", b_liquidez, (fr, nv, D.get("tga"))), ("Transmisión del crédito", b_transmision, (nv,)),
             ("Mapa de riesgo de crédito", b_riesgo, (nv, D.get("hhdc"))),
             ("Crédito bancario", b_credito, (nv, fr)), ("SLOOS", b_sloos, (nv,)), ("Hogares", b_hogares, (nv, D.get("hhdc"))),
             ("Inmobiliario comercial y no bancaria", b_cre_nobancaria, (nv, precios)),
             ("Beneficios", b_beneficios, (D.get("fs"), nv, sh, fr)),
             ("Estrés y volatilidad", b_estres, (D.get("ofr"), move, D.get("eur"), None, precios)),
             ("Inflación", b_inflacion, (nv, fr)), ("Empleo", b_empleo, (nv, fr)), ("Tesoro", b_tesoro, (nv, D.get("deuda"))),
             ("Europa", b_europa, (D.get("bonos"), D.get("eur"), D.get("hicp"), fr)),
             ("Treasury en euros", b_cobertura, (D.get("bonos"), D.get("eur"), nv))]
    for nom, fn, args in pasos:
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
        tension = m20 > 0 or n_pos >= 5
        filas.append(fila("SOFR − tipo de las reservas (IORB)", fmt(ultimo(dif), 0, " p.b."),
                          f'media de 20 sesiones {fmt(m20, 1, " p.b.")}<br>{n_pos} de 20 sesiones por encima de 0', p_txt(dif), "FRED:SOFR",
                          info="sofr_iorb"))
        partes.append(f"SOFR − IORB {fmt(ultimo(dif), 0)} p.b. (media de 20 sesiones {fmt(m20, 1)}; {n_pos} de 20 por encima de 0)")
    dl = d13["liq"]
    et = "LIQUIDEZ AL ALZA" if dl > 100 else "LIQUIDEZ A LA BAJA" if dl < -100 else "LIQUIDEZ ESTABLE"
    if justas or tension:
        et += " · RESERVAS JUSTAS"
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
    ("Inmobiliario comercial", ["SUBLPDRCSN", "SUBLPDRCSC", "SUBLPDRCSM"], ["SUBLPDRCDN", "SUBLPDRCDC"], "CREACBW027SBOG"),
    ("Hipotecas", ["SUBLPDHMSENQ"], ["SUBLPDHMDENQ"], "RREACBW027SBOG"),
    ("Tarjetas", ["DRTSCLCC"], ["DEMCC"], "CCLACBW027SBOG"),
    ("Coches", ["STDSAUTO"], ["DEMAUTO"], "CARACBW027SBOG"),
]


def _media_ult(nv, sids):
    v = [ultimo(nv[s]) for s in sids if s in nv]
    return sum(v) / len(v) if v else None


def b_transmision(nv):
    """Cruce SLOOS (oferta y demanda) con el crecimiento real de los préstamos (H.8) por tipo de crédito."""
    filas, partes, restr, freno = [], [], [], []
    for nom, s_of, s_de, s_h8 in TRAMOS_CREDITO:
        of, de = _media_ult(nv, s_of), _media_ult(nv, s_de)
        if s_h8 not in nv or of is None:
            continue
        s = nv[s_h8]
        y, a13 = ultimo(interanual(s, 52)), ultimo(anualizado(s, 13, 52))
        tend = a13 - y
        if of >= 10:
            lect = "RESTRICCIÓN DE OFERTA"
            restr.append(nom)
        elif de is not None and de <= -10 and tend < 0:
            lect = "FRENO POR DEMANDA"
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
    et = ("RESTRICCIÓN DEL CRÉDITO" if len(restr) >= 2 else f"RESTRICCIÓN EN {restr[0].upper()}" if restr else
          "CRÉDITO FRENADO POR LA DEMANDA" if len(freno) >= 2 else "TRANSMISIÓN SIN RESTRICCIONES")
    linea = (f"Restricción de oferta en: {', '.join(restr)}" if restr else
             f"Freno por demanda en: {', '.join(freno)}" if freno else "Ningún tipo de crédito con restricción de oferta")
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
         + '<p class="nota">Criterio (descriptivo): restricción de oferta si el neto que endurece es del 10 % o más; freno por demanda si la '
           'demanda neta es −10 % o menos y el crédito se frena (13 semanas por debajo del interanual); transmisión fluida si no se endurece '
           'y la demanda no cae; demanda débil si cae pero el crédito no se frena; si no, neutral. Con varias series SLOOS se usa su media.</p>' + graf)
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
        partes.append(f"{nom}: {lect.lower()} (morosidad {fmt(v, 2, ' %')}, {sg(d, 2, ' p.p.')} en un año"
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
    dsr = ultimo(nv.get("TDSP"))
    texto = linea + ". " + "; ".join(partes) + "." + (f" Servicio de la deuda de los hogares: {fmt(dsr, 1, ' %')} de la renta disponible." if dsr else "")
    h = (f'<p>{e(texto)}</p><table class="bloque-t"><tr><th>Tipo de préstamo</th><th>Morosidad</th><th>Entradas en morosidad grave (Fed NY)</th>'
         '<th>Fallidos (anualizado)</th><th>Crédito, interanual (H.8)</th><th>Bancos que endurecen (SLOOS)</th><th>Lectura</th><th>Fecha del dato</th></tr>'
         + "".join(filas) + '</table>'
         + '<p class="nota">Criterio (descriptivo): riesgo acumulándose si la morosidad sube más del umbral en un año (tarjetas 0,15 p.p., hipotecas 0,10, '
           'inmobiliario comercial 0,20, empresas 0,10; entradas en morosidad grave de la Fed de Nueva York 0,25) y a la vez el crédito de ese tipo crece más '
           'de un 5 % interanual; empeora si sube sin crecer tanto el crédito; nivel alto si está en su 20 % más alto sin empeorar.</p>')
    txt = [f"Mapa de riesgo de crédito [{et}]: {texto}"]
    return _bloque("b-riesgo", "Mapa de riesgo de crédito (morosidad y solvencia)", et, linea, h, "FRED:DRCCLACBS", txt, info="riesgo_mapa")


INFO_BLOQUES.update({
    "liquidez": ("Liquidez efectiva", """
<p><b>Qué es.</b> Balance de la Reserva Federal menos el dinero que el Tesoro guarda en la Fed (TGA) y menos el repo inverso a un día (ON RRP).
La TGA y el repo inverso son dinero aparcado en la Fed que no circula: cuando suben, retiran liquidez del sistema; cuando bajan, la devuelven.</p>
<p><b>Datos.</b> Balance y TGA: miércoles de cada semana (H.4.1, publicado el jueves). Repo inverso: diario (Fed de Nueva York). TGA diaria: Daily
Treasury Statement del Tesoro (más reciente; con ella se estima la liquidez neta de hoy).</p>
<p><b>Etiqueta (criterio).</b> Al alza / a la baja: más de 100.000 millones de $ de cambio en 13 semanas. «Reservas justas»: reservas sobre activos de los
bancos a menos de 1 punto del nivel de septiembre de 2019, o SOFR por encima del IORB (media de 20 sesiones positiva o 5 sesiones de 20).</p>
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


# ----------------------------------------------------------------------------
# RONDA 15: LIQUIDEZ EXCEDENTE (APROXIMACIÓN A LA DE SIMON WHITE CON EE. UU. Y ZONA EURO)
# ----------------------------------------------------------------------------
PESOS_LIQ = {"us": 0.65, "ea": 0.35}      # PIB nominal en dólares, 2025 (aprox.): EE. UU. ≈ 30,5 billones; zona euro ≈ 16,5


def _eurostat_mensual(dataset, params):
    p = [("format", "JSON"), ("lang", "EN")] + list(params)
    j = get(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}", params=p, timeout=(10, 60)).json()
    tt = sorted(j["dimension"]["time"]["category"]["index"].items(), key=lambda x: x[1])
    s = pd.Series({pd.Timestamp(t + "-01"): float(j["value"][str(k)]) for t, k in tt if str(k) in j["value"]}).sort_index()
    if len(s) == 0:
        raise RuntimeError(f"{dataset} vacío")
    return s


def datos_liquidez_ea():
    """Zona euro: crecimiento interanual de M1 (BCE), IPCA general (BCE hasta 2025 y Eurostat ECOICOP 2 desde 2026) y producción industrial (Eurostat)."""
    m1 = ecb_serie("BSI/M.U2.Y.V.M10.X.I.U2.2300.Z01.A", "1998-01")
    h_ant = ecb_serie("ICP/M.U2.N.000000.4.ANR", "1998-01")
    h_nue = _eurostat_mensual("prc_hicp_minr", [("geo", "EA"), ("unit", "RCH_A"), ("coicop18", "TOTAL"), ("sinceTimePeriod", "2025-01")])
    hicp = pd.concat([h_ant[h_ant.index < h_nue.index[0]], h_nue]).sort_index()
    ip = _eurostat_mensual("sts_inpr_m", [("geo", "EA20"), ("nace_r2", "B-D"), ("s_adj", "SCA"), ("unit", "I21"), ("sinceTimePeriod", "1997-01")])
    meta_simple("EA:LIQ", "BCE y Eurostat", min(m1.index[-1], hicp.index[-1], ip.index[-1]), "M",
                publicacion="M1 (BCE), IPCA y producción industrial (Eurostat) de la zona euro",
                url="https://data.ecb.europa.eu/data/datasets/BSI")
    return {"m1": m1, "hicp": hicp, "ip": ip}


def _m1_eeuu(nv):
    """M1 de EE. UU. con la ruptura de mayo de 2020 (entrada de los depósitos de ahorro) neutralizada:
    ese mes se usa el crecimiento del efectivo y los depósitos a la vista."""
    m1 = nv["M1SL"].copy()
    g = m1.pct_change()
    f = pd.Timestamp("2020-05-01")
    if f in g.index and "CURRSL" in nv and "DEMDEPSL" in nv:
        nucleo = nv["CURRSL"] + nv["DEMDEPSL"]
        g.loc[f] = float(nucleo.loc[f] / nucleo.loc[pd.Timestamp("2020-04-01")] - 1)
    idx = (1 + g.fillna(0)).cumprod() * float(m1.iloc[0])
    return idx


def serie_sp500_mensual(sh, nv):
    """S&P 500, media mensual de cierres: Shiller (histórico) empalmado con FRED SP500 (últimos 10 años)."""
    partes = []
    if sh is not None and "P" in sh:
        p = sh["P"].dropna()
        p.index = pd.to_datetime(p.index).to_period("M").to_timestamp()
        partes.append(p)
    if "SP500" in nv:
        d = nv["SP500"].resample("MS").mean().dropna()
        if partes:
            partes[0] = partes[0][partes[0].index < d.index[0]]
        partes.append(d)
    if not partes:
        return None
    return pd.concat(partes).sort_index()


def b_liquidez_excedente(nv, fr, ea, sh):
    if ea is None or not all(k in nv for k in ("M1SL", "INDPRO")) or "CPIAUCSL" not in fr:
        return None
    yoy = lambda s: (s / s.shift(12) - 1) * 100
    cpi = mensual(fr["CPIAUCSL"])
    el_us = (yoy(_m1_eeuu(nv) / cpi) - yoy(nv["INDPRO"])).dropna()
    el_ea = (ea["m1"] - ea["hicp"].reindex(ea["m1"].index) - yoy(ea["ip"]).reindex(ea["m1"].index)).dropna()
    g = pd.concat([el_us, el_ea], axis=1, keys=["us", "ea"]).dropna()
    el = (PESOS_LIQ["us"] * g["us"] + PESOS_LIQ["ea"] * g["ea"]).rename("el")
    if len(el) < 120:
        return None
    sp = serie_sp500_mensual(sh, nv)
    spy = yoy(sp).dropna() if sp is not None else None
    v, f = float(el.iloc[-1]), el.index[-1]
    v3 = float(el.iloc[-4]) if len(el) > 4 else None
    tend = v - v3 if v3 is not None else 0.0
    # Comprobación con los datos: ¿cuánto anticipa al S&P 500?
    corr, reg, signo = {}, None, None
    if spy is not None:
        for k in range(0, 19):
            x = pd.concat([el, spy.shift(-k)], axis=1).dropna()
            if len(x) > 60:
                corr[k] = float(x.iloc[:, 0].corr(x.iloc[:, 1]))
        x = pd.concat([el, spy.shift(-9)], axis=1, keys=["el", "sp"]).dropna()
        if len(x) > 60:
            b, a = np.polyfit(x["el"], x["sp"], 1)
            res = x["sp"] - (a + b * x["el"])
            reg = {"a": a, "b": b, "r2": float(x["el"].corr(x["sp"]) ** 2), "sd": float(res.std()), "n": len(x),
                   "desde": x.index[0], "hasta": x.index[-1]}
            neg, pos = x[x["el"] < 0], x[x["el"] > 0]
            signo = {"n_neg": len(neg), "neg_cae": int((neg["sp"] < 0).sum()), "media_neg": float(neg["sp"].mean()) if len(neg) else None,
                     "n_pos": len(pos), "pos_sube": int((pos["sp"] > 0).sum()), "media_pos": float(pos["sp"].mean()) if len(pos) else None,
                     "media": float(x["sp"].mean())}
        sub = {}
        for nom, d0, d1 in (("1999–2012", "1999-01-01", "2012-12-31"), ("2013–hoy", "2013-01-01", "2100-01-01")):
            sub[nom] = {}
            for k in (3, 9):
                x = pd.concat([el, spy.shift(-k)], axis=1).dropna()
                x = x[(x.index >= d0) & (x.index <= d1)]
                sub[nom][k] = float(x.iloc[:, 0].corr(x.iloc[:, 1])) if len(x) > 30 else None
    k_max = max(corr, key=lambda k: corr[k]) if corr else None
    pred = reg["a"] + reg["b"] * v if reg else None
    et = ("NEGATIVA Y CAYENDO" if v < 0 and tend < 0 else "NEGATIVA" if v < 0 else "POSITIVA PERO CAYENDO" if tend < 0
          else "POSITIVA Y SUBIENDO")
    f_obj = f + pd.DateOffset(months=9)
    linea = (f"{fmt(v, 1, ' p.p.')} ({sg(tend, 1, ' p.p.')} en 3 meses); con ella, el S&P 500 a {f_obj:%m-%Y} se estima en "
             f"{sg(pred, 0)} interanual ± {fmt(reg['sd'], 0)} p.p." if reg else f"{fmt(v, 1, ' p.p.')}")
    fiab = ""
    if reg:
        fiab = (f"Fiabilidad comprobada con los datos ({reg['desde']:%m-%Y} a {reg['hasta']:%m-%Y}, {reg['n']} meses): a 9 meses explica el "
                f"{fmt(reg['r2'] * 100, 0)} % de las variaciones del S&P 500 (correlación {fmt(corr.get(9), 2)}); la mejor anticipación es a "
                f"{k_max} meses (correlación {fmt(corr[k_max], 2)}). Correlación a 9 meses: {fmt(sub['1999–2012'][9], 2)} en 1999–2012 y "
                f"{fmt(sub['2013–hoy'][9], 2)} desde 2013 (a 3 meses: {fmt(sub['1999–2012'][3], 2)} y {fmt(sub['2013–hoy'][3], 2)}).")
        if signo and signo["n_neg"]:
            fiab += (f" Con liquidez excedente negativa, el S&P 500 estaba en negativo 9 meses después en {signo['neg_cae']} de {signo['n_neg']} meses "
                     f"(subida media {sg(signo['media_neg'])} frente a {sg(signo['media_pos'])} con liquidez positiva y {sg(signo['media'])} de media).")
    texto = (f"Liquidez excedente (EE. UU. {fmt(PESOS_LIQ['us'] * 100, 0)} % y zona euro {fmt(PESOS_LIQ['ea'] * 100, 0)} %) en {f:%m-%Y}: "
             f"{fmt(v, 1, ' p.p.')} ({sg(tend, 1, ' p.p.')} en 3 meses; EE. UU. {fmt(ultimo(el_us), 1)}, zona euro {fmt(ultimo(el_ea), 1)}). "
             + (f"Estimación del S&P 500 interanual a {f_obj:%m-%Y}: {sg(pred, 0)} ± {fmt(reg['sd'], 0)} p.p. (una desviación típica del error). " if reg else "")
             + fiab)
    filas = [fila("Liquidez excedente (EE. UU. + zona euro)", fmt(v, 2, " p.p."), f'{sg(tend, 2, " p.p.")} <span class="nota">en 3 meses</span>',
                  p_txt(el), "EA:LIQ", info="liq_excedente"),
             fila("· EE. UU.: M1 real − producción industrial", fmt(ultimo(el_us), 2, " p.p."),
                  f'M1 real {sg(ultimo(yoy(_m1_eeuu(nv) / cpi)))}; producción {sg(ultimo(yoy(nv["INDPRO"])))}', p_txt(el_us), "FRED:M1SL",
                  info="liq_excedente"),
             fila("· Zona euro: M1 real − producción industrial", fmt(ultimo(el_ea), 2, " p.p."),
                  f'M1 {sg(ultimo(ea["m1"]))}; IPCA {sg(ultimo(ea["hicp"]))}; producción {sg(ultimo(yoy(ea["ip"])))}', p_txt(el_ea), "EA:LIQ",
                  info="liq_excedente")]
    tabla_corr = ""
    if corr:
        tabla_corr = ('<table><tr><th>Adelanto (meses)</th>' + "".join(f"<th>{k}</th>" for k in (0, 3, 6, 9, 12, 15, 18)) + '</tr><tr><td>Correlación con el '
                      'S&amp;P 500 interanual</td>' + "".join(f"<td>{fmt(corr.get(k), 2)}</td>" for k in (0, 3, 6, 9, 12, 15, 18)) + '</tr></table>')
    graf = ""
    if spy is not None:
        adel = el.copy()
        adel.index = adel.index + pd.DateOffset(months=9)
        graf = ('<p class="nota">S&amp;P 500, % interanual (escala de la izquierda en %) y liquidez excedente adelantada 9 meses (p.p.), desde 1999. '
                'La parte de la línea de liquidez que va más allá de hoy es lo que «anticipa».</p>'
                + svg_multi([("S&P 500 interanual", PALETA[5], spy), ("Liquidez excedente ×5, adelantada 9 meses", PALETA[3], adel * 5)],
                            ref=0, desde="1999-01-01"))
    h = (f'<p>{e(texto)}</p>' + CAB_TABLA + "".join(filas) + '</table>' + tabla_corr + graf
         + '<p class="nota">En el gráfico, la liquidez se multiplica por 5 solo para verla en la misma escala que el S&amp;P 500.</p>')
    txt = [f"Liquidez excedente [{et}]: {texto} ({txt_meta('EA:LIQ')})"]
    return _bloque("b-liq-excedente", "Liquidez excedente (M1 real − crecimiento)", et, linea, h, "EA:LIQ", txt, info="liq_excedente")


INFO_BLOQUES["liq_excedente"] = ("Liquidez excedente", """
<p><b>Qué es.</b> Crecimiento real del dinero en sentido estricto (M1 descontada la inflación) menos el crecimiento de la economía (producción industrial),
ambos interanuales. Positiva: hay más dinero del que absorbe la economía real y el sobrante tiende a ir a los activos financieros. Negativa: la economía
«compite» por el dinero con los mercados. Es la idea que populariza Simon White (Bloomberg) con los países del G10.</p>
<p><b>Esta versión.</b> No es la de White (su cálculo exacto no es público y los datos de M1 y producción de la OCDE para Japón, Reino Unido, Canadá,
Suiza y Suecia dejaron de publicarse en FRED en 2023-2024). Aquí: EE. UU. (65 %) y zona euro (35 %), por su PIB, que son la mayor parte del G10.
EE. UU.: M1 de la Reserva Federal sin el salto de mayo de 2020 (cuando se añadieron los depósitos de ahorro), IPC y producción industrial.
Zona euro: crecimiento de M1 del BCE, IPCA y producción industrial de Eurostat.</p>
<p><b>Qué anticipa.</b> La web comprueba cada día con los datos desde 1999 cuánto se relaciona con el S&amp;P 500 interanual con 0 a 18 meses de
adelanto, y estima el S&amp;P 500 dentro de 9 meses con una recta de regresión y su error típico. La relación es débil e inestable entre periodos: es un
dato de contexto, no una predicción fiable. Que un gráfico con un adelanto elegido a ojo encaje bien no demuestra capacidad de anticipación.</p>""" + _NI, [
    ("BCE: agregados monetarios (BSI)", "https://data.ecb.europa.eu/data/datasets/BSI"),
    ("Reserva Federal: H.6 (M1)", "https://www.federalreserve.gov/releases/h6/"),
    ("Eurostat: producción industrial", "https://ec.europa.eu/eurostat/web/short-term-business-statistics"),
    ("Janus Henderson (Simon Ward): exceso de dinero, dos medidas", "https://www.janushenderson.com/en-be/advisor/article/less-favourable-monetary-conditions-for-markets/")])
