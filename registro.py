"""REGISTRO DE ÓRDENES: cada orden que ha dado la web, con su fecha y con lo que pasaría hoy si no se hizo (petición del autor, 23-12-2026).

datos/ordenes.json guarda cada orden el día en que sale y ya no se toca: si más adelante cambia una regla, lo que se ordenó sigue ahí tal como se dijo.
La web no sabe si el autor la hizo. Las de antes de 12-2026 no las dio nadie: se reconstruyen con las reglas de hoy y las señales de pruebas/senales.csv.
"""
import csv
import html
import json
import os

import pandas as pd

import reglas

RUTA = "datos/ordenes.json"
SENALES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pruebas", "senales.csv")
CAMPOS = ("dia", "tipo", "orden", "fecha", "ecy", "punt")          # dia: el viernes en que se dio; fecha: el viernes al que corresponde. Desde el 25-12-2026, también «cape»
ANTIGUAS = {"baja": "burbuja"}                                     # las de antes del plan del 25-12-2026: el sexto con la bolsa muy cara es el de la burbuja
f, n = reglas.f, reglas.n


def leer(ruta=RUTA):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as g:
        o = json.load(g)["ordenes"]
    if any(set(x) - {"cape"} != set(CAMPOS) for x in o) or [x["dia"] for x in o] != sorted(x["dia"] for x in o):
        raise ValueError("el registro de órdenes está dañado")
    return o


def anotar(ordenes, historial, viernes, ecy, cape, punt):
    """Añade las de este viernes. historial: el de la libreta. Con el registro vacío (la primera vez), todas las que haya en ella."""
    v = f"{pd.Timestamp(viernes):%Y-%m-%d}"
    ya = {(x["dia"], x["tipo"]) for x in ordenes}
    r = lambda x, k: None if x is None else round(float(x), k)
    return ordenes + [{"dia": d, "tipo": t, "orden": o, "fecha": q, "ecy": r(ecy, 2), "cape": r(cape, 1), "punt": int(punt)}
                      for d, t, o, q in historial if (d == v or not ordenes) and (d, t) not in ya]


def guardar(ordenes, ruta=RUTA):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    reglas._escribir(ruta, json.dumps({"ordenes": ordenes}, ensure_ascii=False, indent=1))


def en_pie(x, est, viernes, d):
    """(True, False o None si hoy falta un dato, por qué): si aquella orden no se hizo, ¿la darían también las reglas con los datos de hoy? d: lo que decide hoy (reglas.DATOS). Manda la última revisión."""
    m = est["mes"]
    if x["fecha"] == f"{pd.Timestamp(viernes):%Y-%m-%d}":
        return True, "es la de esta semana"
    if x["tipo"] == "aportacion":
        entra = reglas.entraria(est, d)
        return True, "es dinero nuevo; " + ("hoy no se puede saber adónde iría" if entra is None else f"hoy iría a {'la indexación' if entra else 'ANTIFRÁGIL'}")
    if x["fecha"] != m["viernes"] or not reglas.hay_orden(m) or ANTIGUAS.get(x["tipo"], x["tipo"]) != reglas.tipo(m):
        return False, "vale lo de la última revisión"
    return reglas.sigue(est, d)


def desde(sp, fecha, hasta=None):
    """Variación del S&P 500 (dólares, con dividendos) entre dos viernes, en %; None si falta alguno."""
    if sp is None or not len(sp):
        return None
    a, b = pd.Timestamp(fecha), pd.Timestamp(hasta) if hasta is not None else sp.index[-1]
    if a not in sp.index or b not in sp.index:
        return None
    return (float(sp[b]) / float(sp[a]) - 1) * 100


def del_dia(x):
    """Lo que decide (reglas.DATOS) con una fila de senales.csv. Los puntos dicen si el suelo estaba completo: sin él no se llega a 60 o, con la bolsa muy cara, a 50."""
    e = float(x["ecy"])
    completo = int(x["puntos"]) >= (reglas.NO_VENDER if e < reglas.ECY_MUY_CARA else reglas.COMPRA)
    return {"ecy": e, "cape": float(x["cape"]), "paro": float(x["sahm"]) >= reglas.SAHM, "inflacion": reglas.alarma_inflacion(float(x["infla6"]), float(x["infla"])), "curva": float(x["curva_min"]) < 0,
            "bajo": x["bajo40"] == "1", "suelo": reglas.hay_suelo(x["rebote"] == "1", completo, e)}


def antes(hasta, ruta=SENALES):
    """Las que habrían salido con las reglas de hoy, hasta el viernes «hasta» (sin incluirlo). Los meses de una misma serie, juntos. Sin las aportaciones."""
    with open(ruta, encoding="utf-8") as g:
        filas = [x for x in csv.DictReader(g) if x["viernes"] < hasta]
    est, out = reglas.libreta_nueva()["estado"], []
    for x in filas:
        d_ = del_dia(x)
        est = reglas.avanzar(est, x["viernes"], d_)
        for d, t, o, q in est["historial"]:
            if d != x["viernes"] or t == "aportacion":
                continue
            u = next((y for y in reversed(out) if y["tipo"] == t), None)
            if u and t in SERIES and "(mes 1 " not in o:
                u["fin"], u["van"] = d, u["van"] + 1
            else:
                out.append({"tipo": t, "orden": o, "fecha": d, "fin": d, "van": 1, "ecy": d_["ecy"], "cape": d_["cape"]})
    for x in out:
        if x["tipo"] in SERIES:
            x["orden"] = "{} ({} de {} meses)".format(SERIES[x["tipo"]][0], x["van"], SERIES[x["tipo"]][1])
    return out


SERIES = {"burbuja": ("Burbuja: de la indexación a ANTIFRÁGIL", reglas.SEXTOS), "muycara": ("Bolsa muy cara: de la indexación a ANTIFRÁGIL, hasta dejar un tercio", reglas.BAJADAS),
          "compra": ("Compra: de ANTIFRÁGIL a la indexación", reglas.TRAMOS)}


def _pct(x):
    return "—" if x is None else ("+" if round(x, 1) > 0 else "−" if round(x, 1) < 0 else "") + n(abs(x), 1) + " %"


def filas(ordenes, est, viernes, d, sp):
    """[(fecha, orden, ECY, CAPE, S&P 500 desde entonces, True/False/None, por qué)], la más reciente primero."""
    return [(x["fecha"], x["orden"], x["ecy"], x.get("cape"), desde(sp, x["fecha"]), *en_pie(x, est, viernes, d)) for x in reversed(ordenes)]


def texto(fs):
    """Para el resumen en texto."""
    return ["REGISTRO DE ÓRDENES (la web no sabe si se hicieron; «en pie»: las reglas la darían también con los datos de hoy)"] + (
        [f"  · {f(a)}: {o}. S&P 500 desde entonces: {_pct(s)}. {'EN PIE' if v else 'YA NO' if v is False else 'NO SE PUEDE SABER HOY'}: {m}." for a, o, _, _, s, v, m in fs[:12]] or ["  · Todavía ninguna."])


CSS = """details.reg{margin:0 0 12px;font-size:.95em;border-left:5px solid var(--acento)}details.reg .reg-caja{overflow-x:auto;max-width:100%}details.reg table{display:table;width:100%;font-size:.93em}
details.reg td,details.reg th{padding:5px 7px;vertical-align:top;text-align:left;white-space:normal}details.reg td.c,details.reg th.c{text-align:right}details.reg td.c{white-space:nowrap}details.reg td:first-child{white-space:nowrap}
details.reg .si{color:#1f7a45}details.reg .no{color:#7a4a45}details.reg details{margin:10px 0 4px}details.reg summary+*{margin-top:8px}
@media(max-width:560px){details.reg .ancho{display:none}details.reg table{font-size:.8em}details.reg td,details.reg th{padding:5px 3px}}"""


def html_registro(fs, viejas, sp):
    e, q_ = html.escape, lambda x, k: "—" if x is None else n(x, k)
    ult = f" (última: {f(fs[0][0])})" if fs else ""
    t = "".join(f'<tr><td>{f(a)}</td><td>{e(o)}</td><td class="c ancho">{q_(q, 2)}</td><td class="c ancho">{q_(p, 1)}</td><td class="c">{_pct(s)}</td>'
                f'<td><b class="{"si" if v else "no"}">{"SÍ" if v else "NO" if v is False else "NO SE SABE"}</b>: {e(m)}</td></tr>' for a, o, q, p, s, v, m in fs)
    v_ = "".join(f'<tr><td>{f(x["fecha"])}{" a<br>" + f(x["fin"]) if x["fin"] != x["fecha"] else ""}</td><td>{e(x["orden"])}</td><td class="c ancho">{n(x["ecy"])}</td><td class="c ancho">{n(x["cape"], 1)}</td>'
                 f'<td class="c">{_pct(desde(sp, x["fecha"], pd.Timestamp(x["fecha"]) + pd.Timedelta(weeks=52)))}</td></tr>' for x in reversed(viejas))
    return (f'<style>{CSS}</style><details class="instr reg" id="registro"><summary>REGISTRO DE ÓRDENES{ult}</summary>'
            '<p class="nota">Cada orden que ha dado esta web, desde 12-2026. La web no sabe si la hiciste. <b>¿Sigue en pie?</b> SÍ: si no la hiciste, las reglas la darían también hoy. NO: ha cambiado la situación. '
            'Cuánto mover, en el simulador. S&amp;P 500: variación desde ese viernes hasta el último cerrado, en dólares y con dividendos.</p>'
            + (f'<div class="reg-caja"><table class="reg-hoy"><tr><th>Fecha</th><th>Orden</th><th class="c ancho">ECY</th><th class="c ancho">CAPE</th><th class="c">S&amp;P 500 desde entonces</th>'
               f'<th>¿Sigue en pie?</th></tr>{t}</table></div>' if fs else '<p>Todavía ninguna.</p>')
            + ((f'<details><summary>Las que habrían salido antes, de 1998 a {f(max(x["fin"] for x in viejas))[3:]}</summary><p class="nota"><b>No las dio nadie:</b> se han reconstruido con las reglas de hoy y los datos que se '
                'conocían cada viernes. Las reglas se eligieron mirando estos mismos años, así que no prueban que vayan a acertar. No salen las aportaciones de marzo y octubre. Una orden sale aunque ya no quede nada que mover: '
                'la web no sabe lo que tienes. Los meses de una misma serie van en una fila, con el ECY y el CAPE del primero. S&amp;P 500 un año después: desde la primera fecha, en dólares y con dividendos.</p>'
                '<div class="reg-caja"><table class="reg-antes"><tr><th>Fecha</th><th>Orden</th>'
                f'<th class="c ancho">ECY</th><th class="c ancho">CAPE</th><th class="c">S&amp;P 500 un año después</th></tr>{v_}</table></div></details>') if viejas else "") + '</details>')
