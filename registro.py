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
CAMPOS = ("dia", "tipo", "orden", "fecha", "ecy", "punt")          # dia: el viernes en que se dio; fecha: el viernes al que corresponde
f, n = reglas.f, reglas.n


def leer(ruta=RUTA):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as g:
        o = json.load(g)["ordenes"]
    if any(set(x) != set(CAMPOS) for x in o) or [x["dia"] for x in o] != sorted(x["dia"] for x in o):
        raise ValueError("el registro de órdenes está dañado")
    return o


def anotar(ordenes, historial, viernes, ecy, punt):
    """Añade las de este viernes. historial: el de la libreta. Con el registro vacío (la primera vez), todas las que haya en ella."""
    v = f"{pd.Timestamp(viernes):%Y-%m-%d}"
    ya = {(x["dia"], x["tipo"]) for x in ordenes}
    return ordenes + [{"dia": d, "tipo": t, "orden": o, "fecha": q, "ecy": None if ecy is None else round(float(ecy), 2), "punt": int(punt)}
                      for d, t, o, q in historial if (d == v or not ordenes) and (d, t) not in ya]


def guardar(ordenes, ruta=RUTA):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    reglas._escribir(ruta, json.dumps({"ordenes": ordenes}, ensure_ascii=False, indent=1))


def en_pie(x, ordenes, est, viernes, ecy, punt, suelo, aviso, sobre):
    """(True, False o None si hoy falta un dato, por qué): si aquella orden no se hizo, ¿la darían también las reglas con los datos de hoy? Manda lo más reciente."""
    t, ve, sit = x["tipo"], est["venta"], reglas.situacion(ecy)
    vende, freno, senal = reglas.hay_venta(aviso, suelo, ecy), reglas.no_vender(suelo, ecy), reglas.senal_compra(suelo, ecy)
    if x["fecha"] == f"{pd.Timestamp(viernes):%Y-%m-%d}":
        return True, "es la de esta semana"
    if vende is None or suelo is None or ecy is None and t not in ("venta1", "venta2"):
        return None, "hoy falta un dato"
    if t in ("venta1", "venta2"):
        return (False, "aquella venta ya pasó") if ve["fase"] != "vendida" or x["fecha"] < ve["primera"] else (True, "sigue el aviso de venta") if vende else (False, f"hay {punt} puntos: con {reglas.NO_VENDER} o más no se vende" if aviso else "ya no hay aviso de venta")
    if t == "aportacion":
        return True, "es dinero nuevo; hoy iría " + ("a la indexación" if senal or est["mes"]["entra"] and sit == "bolsa barata" and not vende else "a ANTIFRÁGIL")
    if vende:
        return False, "ahora hay aviso de venta"
    if t in ("fuerte", "vuelta") and x["fecha"] != est["mes"]["viernes"]:
        return False, "vale lo de la última revisión"
    if t == "fuerte":
        if sit == "bolsa muy cara":
            return False, "ahora la bolsa está muy cara"
        if senal:
            return True, f"sigue la señal de compra, con {punt} puntos"
        if est["mes"]["fuerte"] == 1:
            return False, "ya no hay señal de compra"
        if sobre is None:
            return None, "hoy falta un dato"
        return (True, "la compra sigue") if sobre else (False, "los datos han cambiado desde entonces")
    if t == "vuelta":
        if sobre is None:
            return None, "hoy falta un dato"
        if sit != est["mes"]["situacion"] or not sobre:
            return False, "los datos han cambiado desde entonces"
        return True, "la vuelta sigue"
    # el paso de cada mes
    if not est["mes"]["cuenta"]:
        return False, "después empezó una compra fuerte: el ECY no cuenta" if est["mes"]["fuerte"] or ve["fase"] == "fuerte" else "después hubo una venta por el aviso: el ECY no cuenta"
    if sit != {"sube": "bolsa barata", "baja": "bolsa muy cara"}[t]:
        return False, f"el ECY ha cambiado de tramo: {sit}"
    if t == "baja" and freno:
        return False, f"hay {punt} puntos: con {reglas.NO_VENDER} o más no se vende indexación"
    if x is not [y for y in ordenes if y["tipo"] == t][-1]:
        return False, "vale la más reciente"
    return True, f"sigue la {sit}"


def desde(sp, fecha, hasta=None):
    """Variación del S&P 500 (dólares, con dividendos) entre dos viernes, en %; None si falta alguno."""
    if sp is None or not len(sp):
        return None
    a, b = pd.Timestamp(fecha), pd.Timestamp(hasta) if hasta is not None else sp.index[-1]
    if a not in sp.index or b not in sp.index:
        return None
    return (float(sp[b]) / float(sp[a]) - 1) * 100


def antes(hasta, ruta=SENALES):
    """Las que habrían salido con las reglas de hoy, hasta el viernes «hasta» (sin incluirlo). Los pasos seguidos de una misma serie, juntos. Sin las aportaciones."""
    with open(ruta, encoding="utf-8") as g:
        filas = [x for x in csv.DictReader(g) if x["viernes"] < hasta]
    est, out = reglas.libreta_nueva()["estado"], []
    for x in filas:
        e, p, a = float(x["ecy"]), int(x["puntos"]), reglas.hay_aviso(x["bajo40"] == "1", float(x["sahm"]), float(x["infla6"]), float(x["infla"]))
        est = reglas.avanzar(est, x["viernes"], a, p >= reglas.NO_VENDER if e < reglas.ECY_MUY_CARA else p >= reglas.COMPRA, p, e, p, x["bajo40"] == "0")
        for d, t, o, q in est["historial"]:
            if d != x["viernes"] or t == "aportacion":
                continue
            u = next((y for y in reversed(out) if y["tipo"] == t), None)
            if u and t in ("sube", "baja", "vuelta", "fuerte") and "(1.º" not in o:
                u["fin"], u["van"] = d, u["van"] + 1
            else:
                out.append({"tipo": t, "orden": o, "fecha": d, "fin": d, "van": 1, "ecy": e, "punt": p})
    serie = {"sube": ("Bolsa barata: de ANTIFRÁGIL a la indexación, 1/6 al mes", reglas.PARTES), "baja": ("Bolsa muy cara: de la indexación a ANTIFRÁGIL, 1/6 al mes", reglas.PARTES),
             "vuelta": ("Vuelta a la indexación tras la venta, en 3 meses", reglas.VUELTA), "fuerte": ("Compra fuerte: de ANTIFRÁGIL a la indexación, en 3 meses", reglas.TRAMOS)}
    for x in out:
        if x["tipo"] in serie:
            x["orden"] = "{} ({} de {})".format(serie[x["tipo"]][0], x["van"], serie[x["tipo"]][1])
    return out


def _pct(x):
    return "—" if x is None else ("+" if round(x, 1) > 0 else "−" if round(x, 1) < 0 else "") + n(abs(x), 1) + " %"


def filas(ordenes, est, viernes, ecy, punt, suelo, aviso, sobre, sp):
    """[(fecha, orden, ECY, puntos, S&P 500 desde entonces, True/False/None, por qué)], la más reciente primero."""
    return [(x["fecha"], x["orden"], x["ecy"], x["punt"], desde(sp, x["fecha"]), *en_pie(x, ordenes, est, viernes, ecy, punt, suelo, aviso, sobre)) for x in reversed(ordenes)]


def texto(fs):
    """Para el resumen en texto."""
    return ["REGISTRO DE ÓRDENES (la web no sabe si se hicieron; «en pie»: las reglas la darían también con los datos de hoy)"] + (
        [f"  · {f(a)}: {o}. S&P 500 desde entonces: {_pct(s)}. {'EN PIE' if v else 'YA NO' if v is False else 'NO SE PUEDE SABER HOY'}: {m}." for a, o, _, _, s, v, m in fs[:12]] or ["  · Todavía ninguna."])


CSS = """details.reg{margin:0 0 12px;font-size:.95em;border-left:5px solid var(--acento)}details.reg .reg-caja{overflow-x:auto;max-width:100%}details.reg table{display:table;width:100%;font-size:.93em}
details.reg td,details.reg th{padding:5px 7px;vertical-align:top;text-align:left;white-space:normal}details.reg td.c,details.reg th.c{text-align:right}details.reg td.c{white-space:nowrap}details.reg td:first-child{white-space:nowrap}
details.reg .si{color:#1f7a45}details.reg .no{color:#7a4a45}details.reg details{margin:10px 0 4px}details.reg summary+*{margin-top:8px}
@media(max-width:560px){details.reg .ancho{display:none}details.reg table{font-size:.8em}details.reg td,details.reg th{padding:5px 3px}}"""


def html_registro(fs, viejas, sp):
    e = html.escape
    ult = f" (última: {f(fs[0][0])})" if fs else ""
    t = "".join(f'<tr><td>{f(a)}</td><td>{e(o)}</td><td class="c ancho">{n(q) if q is not None else "—"}</td><td class="c ancho">{p}</td><td class="c">{_pct(s)}</td>'
                f'<td><b class="{"si" if v else "no"}">{"SÍ" if v else "NO" if v is False else "NO SE SABE"}</b>: {e(m)}</td></tr>' for a, o, q, p, s, v, m in fs)
    v_ = "".join(f'<tr><td>{f(x["fecha"])}{" a<br>" + f(x["fin"]) if x["fin"] != x["fecha"] else ""}</td><td>{e(x["orden"])}</td><td class="c ancho">{n(x["ecy"])}</td><td class="c ancho">{x["punt"]}</td>'
                 f'<td class="c">{_pct(desde(sp, x["fecha"], pd.Timestamp(x["fecha"]) + pd.Timedelta(weeks=52)))}</td></tr>' for x in reversed(viejas))
    return (f'<style>{CSS}</style><details class="instr reg" id="registro"><summary>REGISTRO DE ÓRDENES{ult}</summary>'
            '<p class="nota">Cada orden que ha dado esta web, desde 12-2026. La web no sabe si la hiciste. <b>¿Sigue en pie?</b> SÍ: si no la hiciste, las reglas la darían también hoy. NO: ha cambiado la situación. '
            'Cuánto mover, en el simulador. S&amp;P 500: variación desde ese viernes hasta el último cerrado, en dólares y con dividendos.</p>'
            + (f'<div class="reg-caja"><table class="reg-hoy"><tr><th>Fecha</th><th>Orden</th><th class="c ancho">ECY</th><th class="c ancho">Puntos</th><th class="c">S&amp;P 500 desde entonces</th>'
               f'<th>¿Sigue en pie?</th></tr>{t}</table></div>' if fs else '<p>Todavía ninguna.</p>')
            + ((f'<details><summary>Las que habrían salido antes, de 1998 a {f(max(x["fin"] for x in viejas))[3:]}</summary><p class="nota"><b>No las dio nadie:</b> se han reconstruido con las reglas de hoy y los datos que se '
                'conocían cada viernes. Las reglas se eligieron mirando estos mismos años, así que no prueban que vayan a acertar. No salen las aportaciones de marzo y octubre. Los pasos de una misma serie van en una fila, '
                'con el ECY y los puntos del primero. S&amp;P 500 un año después: desde la primera fecha, en dólares y con dividendos.</p><div class="reg-caja"><table class="reg-antes"><tr><th>Fecha</th><th>Orden</th>'
                f'<th class="c ancho">ECY</th><th class="c ancho">Puntos</th><th class="c">S&amp;P 500 un año después</th></tr>{v_}</table></div></details>') if viejas else "") + '</details>')
