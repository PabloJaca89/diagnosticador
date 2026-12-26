"""EL TABLERO: lo primero que se ve en la web. Arriba, UNA orden (o que no hay que hacer nada) y por qué; debajo, las tres cosas que mira: cómo de cara está la bolsa, si hay peligro y si
toca comprar. No decide nada: enseña lo que dice reglas.py con los datos de hoy.
"""
import html
import re

import reglas

NOMBRES = {"muy barata": "Muy barata", "barata": "Barata", "intermedia": "Intermedia", "cara": "Cara", "muy cara": "Muy cara", "burbuja": "Burbuja"}
ESCALA = tuple(NOMBRES)
_f = reglas.n


def _t(x):
    """Texto seguro para la página, con las fechas en su letra y sin separar un número de su «%» o su «€»."""
    return re.sub(r"\b(\d\d-\d\d-\d{4}|\d\d-\d{4})\b", r'<span class="fd">\1</span>', re.sub(r"(?<=\d) (?=[%€])", "\u00a0", html.escape(str(x), quote=False)))


def explica_nivel(d):
    """Por qué la bolsa está en ese tramo, en una frase."""
    z, e, c = reglas.nivel(d), d["ecy"], d["cape"]
    a, b, m, k, q = reglas.u(reglas.ECY_MUY_CARA), reglas.u(reglas.ECY_BARATA), reglas.u(reglas.ECY_MUY_BARATA), reglas.CAPE_CARA, reglas.CAPE_MUY_CARA
    if z is None:
        return "Falta un dato para saberlo."
    if z == "burbuja":
        motivos = [x for x, si in ((f"el CAPE es de {k} o más", c is not None and c >= k), ("la curva de tipos se ha invertido en los últimos 12 meses", d["curva"])) if si]
        return f"Los dos medidores coinciden: el ECY está por debajo de {a} y {reglas.y_(motivos)}."
    if z == "muy cara":
        return f"El CAPE es de {q} o más." if e is not None and e >= reglas.ECY_MUY_CARA or e is None else f"El ECY está por debajo de {a}, pero ni el CAPE ni la curva de tipos confirman que sea una burbuja."
    if z == "cara":
        return f"El CAPE está entre {k} y {q}."
    return {"intermedia": f"El ECY está entre {a} y {b}", "barata": f"El ECY pasa de {b}", "muy barata": f"El ECY pasa de {m}"}[z] + f" y el CAPE no llega a {k}."


def _escala(z):
    return ('<div class="tb-esc" role="img" aria-label="' + (f"La bolsa está en el tramo «{NOMBRES[z]}»" if z else "Sin dato") + '">'
            + "".join(f'<div class="tb-n{k}{" aqui" if x == z else ""}"><i></i><span>{NOMBRES[x]}</span></div>' for k, x in enumerate(ESCALA)) + '</div>')


def _linea(estado, que, valor, malo):
    """Una comprobación: encendida, apagada o sin dato. malo: ¿encendida es mala noticia?"""
    clase, letra = ("nd", "?") if estado is None else (("mal", "!") if malo else ("bien", "✓")) if estado else ("off", "")
    return f'<li class="{clase}"><i>{letra}</i><span><b>{_t(que)}</b><small>{_t(valor)}</small></span></li>'


def _sn(x):
    return "?" if x is None else "SÍ" if x else "NO"


def tarjetas(d, md, est):
    """Las tres tarjetas. md: las medidas de hoy ({nombre: número o None})."""
    z = reglas.nivel(d)
    k = reglas.hacen_falta(z, d["suelo"]) if z else None
    por = lambda x, dec=1: f"un {_f(abs(x), dec)} % por {'encima' if x >= 0 else 'debajo'}"
    # 1. Cómo de cara
    h = ['<div class="tb-c"><h3>1. ¿Cómo de cara está la bolsa?</h3>', f'<p class="tb-r n{ESCALA.index(z)}">{NOMBRES[z].upper()}</p>' if z else '<p class="tb-r nd">SIN DATO</p>', _escala(z), f'<p>{_t(explica_nivel(d))}</p><ul class="tb-v">'
         f'<li><b>ECY</b><span>{_f(d["ecy"]) if d["ecy"] is not None else "sin dato"}</span><small>Lo que ofrece la bolsa por encima de los bonos. Cuanto más bajo, más cara.</small></li>'
         f'<li><b>CAPE</b><span>{_f(d["cape"], 1) if d["cape"] is not None else "sin dato"}</span><small>Años de beneficios que se pagan por la bolsa, al precio del viernes. Cuanto más alto, más cara.</small></li></ul></div>']
    # 2. Peligro
    p = reglas.peligro(d)
    t = _sn(p)
    si = len(reglas.encendidas(d))
    regla = ("" if z is None else reglas.may(reglas.NO_SE_VENDE[z]) + (": es justo lo que hace falta para comprar." if z == "barata" else ".") if k is None else
             f"Hay peligro si el S&P 500 está bajo su media y, a la vez, {'se enciende una alarma' if k == 1 else 'se encienden dos alarmas'}: con la bolsa {'en burbuja' if z == 'burbuja' else z}, {'basta una' if k == 1 else 'hacen falta dos'}."
             + ("" if z != "barata" else " Cuando haya suelo, ya no se vende." if d["suelo"] is False else " Con suelo no se vende, y hoy no se sabe si lo hay."))
    infla = "sin dato" if md.get("infla") is None else f"{'ha subido' if md['infla'] >= 0 else 'ha bajado'} {_f(abs(md['infla']), 1)} puntos en {reglas.INFLA_MESES} meses, hasta el {_f(md['nivel_i'], 1)} %. Se enciende si sube {reglas.u(reglas.INFLA)} y pasa del {reglas.INFLA_MIN} %"
    curva = "sin dato" if md.get("curva") is None else f"lo más bajo en 12 meses, {_f(md['curva'])} puntos. Se enciende por debajo de cero"
    h.append(f'<div class="tb-c"><h3>2. ¿Hay peligro?</h3><p class="tb-r {"s-mal" if p else "nd" if p is None else "s-bien"}">{t}</p><p>{_t(regla)}</p><ul class="tb-l">'
             + _linea(d["bajo"], "S&P 500 bajo su media de 40 semanas" if d["bajo"] is not False else "S&P 500 sobre su media de 40 semanas", "sin dato" if md.get("dist40") is None else por(md["dist40"]), True)
             + _linea(d["paro"], "Alarma del paro", "sin dato" if md.get("sahm") is None else f"la regla de Sahm está en {_f(md['sahm'])}. Se enciende con {reglas.u(reglas.SAHM)}", True)
             + _linea(d["inflacion"], "Alarma de la inflación", infla, True)
             + _linea(d["curva"], "Alarma de la curva de tipos", curva, True)
             + f'</ul><p class="tb-pie">Alarmas encendidas: <b>{si} de 3</b>{" (falta algún dato)" if any(d[x] is None for x in reglas.ALARMAS) else ""}.</p></div>')
    # 3. Compra
    compra = reglas.compraria(est, d) if est else None                # sin la libreta de órdenes no se sabe
    t = "YA ESTÁ" if compra == "hecha" else _sn(compra)
    abar = True if z in ("barata", "muy barata") else False if z in ("burbuja", "muy cara") else est["abaratada"] if z and est else None
    reb = md.get("rebote")
    ancho = 0 if reb is None else max(0, min(100, 100 * reb / (2 * reglas.REBOTE)))
    barra = "" if reb is None else f'<div class="tb-bar" aria-hidden="true"><i style="width:{ancho:.0f}%"></i><u></u></div><div class="tb-bar-t" aria-hidden="true"><span>0 %</span><span>{reglas.REBOTE} %</span><span>{2 * reglas.REBOTE} %</span></div>'
    suelo_t = "sin dato" if reb is None else f"el S&P 500 ha subido un {_f(reb, 1)} % desde su cierre semanal más bajo de 12 meses. Hace falta un {reglas.REBOTE} %" + (". Vale porque se han dado el hundimiento, la recuperación y la confirmación" if d["suelo"] and reb < reglas.REBOTE else "")
    extra = ("Con la bolsa barata y las tres alarmas apagadas, el primer tercio no espera al suelo." if z in ("barata", "muy barata") else "")
    h.append(f'<div class="tb-c"><h3>3. ¿Toca comprar?</h3><p class="tb-r {"s-bien" if compra else "nd" if compra is None else "s-no"}">{t}</p><p>Se compra cuando la bolsa se ha abaratado y hay suelo: hacen falta las dos cosas. {_t(extra)}</p><ul class="tb-l">'
             + _linea(abar, "Se ha abaratado" if abar else "No se ha abaratado" if abar is False else "¿Se ha abaratado?", "está barata" if z in ("barata", "muy barata") else "desde la última vez que estuvo muy cara o en burbuja", False)
             + _linea(d["suelo"], "Hay suelo" if d["suelo"] else "No hay suelo" if d["suelo"] is False else "¿Hay suelo?", suelo_t, False) + f'</ul>{barra}</div>')
    return '<div class="tb-tres">' + "".join(h) + '</div><p class="nota tb-nota">La web mira estas tres cosas el primer viernes de cada mes y da una sola orden, la de arriba. Lo que cambie entre medias no cuenta.</p>'


def _pasos(paso):
    van, de = paso
    return f'<div class="tb-pasos" role="img" aria-label="mes {van} de {de}">' + "".join(f'<i class="{"ya" if k < van else "va" if k == van else ""}"></i>' for k in range(1, de + 1)) + '</div>'


def orden(o, toca, ojo=""):
    """La tarjeta grande. o: reglas.orden_del_mes; toca: reglas.que_toca (las demás filas van debajo)."""
    CHIP = {"vende": "ESTA SEMANA", "compra": "ESTA SEMANA", "falta": "ESPERA", "nada": f"HASTA EL {o['luego']['fecha'][:10]}" if o["luego"] else "HOY"}
    h = [f'<div class="hoy toca tb-o {o["clase"]}"><h2 class="primero">Qué toca ahora</h2><p class="tb-chip">{CHIP[o["clase"]]}</p><p class="tb-t">{_t(o["titular"])}</p>']
    if o["porque"]:
        h.append(f'<p class="tb-p">{_t(o["porque"])}</p>')
    if o["clase"] in ("vende", "compra"):
        van, de = o["paso"]
        h.append(f'<p class="tb-m">Mes {van} de {de}</p>{_pasos(o["paso"])}<p class="tb-d">{_t(o["detalle"])} <a href="#sim" class="tb-sim">Calcúlalo en euros con el simulador</a></p>')
    cajas = []
    if o["hecha"]:
        x = o["hecha"]
        cajas.append(f'<div><h4>La orden de este mes salió el {_t(x["fecha"])}</h4><p>{_t(reglas.may(x["orden"]))}.</p>{_pasos(o["paso"])}<p class="tb-q">' + ("<b>¿No la hiciste? Sigue en pie:</b> " if x["sigue"] else "<b>¿No la hiciste? Ya no la hagas:</b> " if x["sigue"] is False else "<b>Hoy no se puede saber si sigue en pie:</b> ")
                     + f'{_t(x["por"])}.</p></div>')
    if o["luego"]:
        x = o["luego"]
        cajas.append(f'<div><h4>Próxima revisión: {_t(x["fecha"])}</h4><p>' + ("Hoy falta un dato para saber qué saldría." if not x["se_sabe"] else f'Si los datos siguen como hoy, tocará esto: {_t(x["orden"])}.' if x["orden"] else f'Si los datos siguen como hoy, no habrá que mover nada. {_t(x["porque"])}') + '</p></div>')
    if cajas:
        h.append(f'<div class="tb-dos">{"".join(cajas)}</div>')
    CLS = {reglas.SI: "si", reglas.NO: "no", reglas.MIRA: "mira", reglas.FALTA: "falta"}
    h.append('<table class="p-tabla toca-t">' + "".join(f'<tr class="t-{CLS.get(b, "mira")}"><td>{html.escape(a)}</td><td><b>{html.escape(b)}</b></td><td>{_t(c)}</td></tr>' for a, b, c in toca[1:]) + '</table>')
    if ojo:
        h.append(f'<p class="nota"><b>OJO.</b> {_t(ojo)}.</p>')
    return "".join(h) + '</div>'


CSS = """.tb-o{border-left-width:8px;padding:14px 18px 8px}.tb-o.vende{border-left-color:#c0392b}.tb-o.compra{border-left-color:#1f7a45}.tb-o.falta{border-left-color:#c98a00}
.tb-o h2.primero{margin:0;font-size:.95em;color:var(--s);font-weight:600}.toca .tb-chip{display:inline-block;margin:8px 0 0;padding:3px 12px;border-radius:999px;font-size:.78em;font-weight:700;letter-spacing:.04em;color:#fff;background:#56677a}
.vende .tb-chip{background:#c0392b}.compra .tb-chip{background:#1f7a45}.falta .tb-chip{background:#8a5f00}
.toca .tb-t{font-size:1.65em;line-height:1.22;font-weight:700;margin:6px 0 6px;max-width:30em;text-wrap:balance}.toca .tb-p{font-size:1.08em;margin:0 0 8px;max-width:46em}.toca .tb-d{max-width:46em}
.tb-pasos{display:flex;align-items:center;gap:6px;margin:4px 0 10px}.tb-pasos i{width:34px;height:8px;border-radius:4px;background:var(--b)}.tb-dos .tb-pasos{margin:4px 0 6px}.tb-pasos i.ya{background:#8fa3b8}.tb-pasos i.va{background:var(--acento)}
.tb-sim{color:var(--acento)}.toca .tb-m{margin:8px 0 2px;font-size:.88em;color:var(--s)}
.vende .tb-pasos i.va{background:#c0392b}.compra .tb-pasos i.va{background:#1f7a45}
.tb-dos{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:10px;margin:8px 0 10px}.tb-dos>div{background:var(--th);border-radius:10px;padding:10px 14px}.tb-dos h4{margin:0 0 4px;font-size:.92em}.toca .tb-dos p{margin:0 0 4px}
.tb-o .toca-t{margin-top:2px}
.tb-tres{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:0 0 4px}.tb-c{background:var(--panel);border:1px solid var(--b);border-radius:12px;padding:12px 16px}.tb-c h3{margin:0;font-size:1em}.tb-c p{margin:6px 0;font-size:.92em}
.tb-c .tb-r{font-size:1.75em;font-weight:800;line-height:1.15;margin:6px 0 8px}.tb-r.s-mal,.tb-r.n5,.tb-r.n4{color:#b23421}.tb-r.s-bien,.tb-r.n0,.tb-r.n1{color:#1a6592}.tb-r.s-no,.tb-r.nd,.tb-r.n2,.tb-r.n3{color:var(--f)}
.tb-esc{display:grid;grid-template-columns:repeat(6,1fr);gap:2px;margin:2px 0 8px;font-size:.66em;text-align:center;color:var(--s);line-height:1.15}.tb-esc i{display:block;height:10px;margin:9px 0 4px;opacity:.45}.tb-esc div:first-child i{border-radius:4px 0 0 4px}.tb-esc div:last-child i{border-radius:0 4px 4px 0}
.tb-n0 i{background:#1d6fa5}.tb-n1 i{background:#86b9d9}.tb-n2 i{background:#b3bec9}.tb-n3 i{background:#f0ad99}.tb-n4 i{background:#de7a5c}.tb-n5 i{background:#b23421}
.tb-esc .aqui{color:var(--f);font-weight:700}.tb-esc .aqui i{opacity:1;height:16px;margin:3px 0 4px;border-radius:4px!important;box-shadow:0 0 0 2px #fff,0 0 0 4px var(--f)}
.tb-v,.tb-l{list-style:none;margin:8px 0 4px;padding:0}.tb-v li{display:grid;grid-template-columns:1fr auto;column-gap:8px;padding:6px 0;border-top:1px solid var(--b)}.tb-v span{font-weight:700}.tb-v small,.tb-l small{color:var(--s);font-size:.84em;line-height:1.35}.tb-v small{grid-column:1/-1}
.tb-l li{display:flex;gap:9px;padding:6px 0;border-top:1px solid var(--b)}.tb-l i{flex:0 0 18px;height:18px;margin-top:1px;border-radius:50%;border:2px solid #9aa8b6;font-style:normal;font-size:12px;font-weight:800;line-height:14px;text-align:center;color:#fff}.tb-l b{display:block;font-size:.93em}.tb-l small{display:block}
.tb-l li.mal i{background:#b23421;border-color:#b23421}.tb-l li.bien i{background:#1f7a45;border-color:#1f7a45}.tb-l li.off b{font-weight:500}.tb-l li.nd i{color:#56677a}
.tb-c .tb-pie{border-top:1px solid var(--b);padding-top:6px}.tb-bar{position:relative;height:10px;border-radius:5px;background:var(--b);margin:4px 0 0}.tb-bar i{display:block;height:100%;border-radius:5px;background:#56677a}.tb-bar u{position:absolute;left:50%;top:-4px;height:18px;border-left:2px solid var(--f)}
.tb-bar-t{display:flex;justify-content:space-between;font-size:.74em;color:var(--s);margin-top:4px}.tb-nota{margin:2px 0 14px}
@media(max-width:900px){.tb-tres{grid-template-columns:1fr}}@media(max-width:600px){.toca .tb-t{font-size:1.35em}.tb-o{padding:12px 13px 6px}.tb-pasos i{width:auto;flex:1}}"""


def html_tablero(o, toca, d, md, est, ojo=""):
    return f"<style>{CSS}</style>" + orden(o, toca, ojo) + tarjetas(d, md, est)
