"""EL TABLERO: lo primero que se ve en la web. Arriba, UNA orden (o que no hay que hacer nada) y por qué; debajo, las tres cosas que mira: cómo de cara está la bolsa, si hay peligro y si
toca comprar. No decide nada: enseña lo que dice reglas.py con los datos de hoy.
"""
import html
import re

import pandas as pd

import reglas

NOMBRES = {"muy barata": "Muy barata", "barata": "Barata", "intermedia": "Intermedia", "cara": "Cara", "muy cara": "Muy cara", "burbuja": "Burbuja"}
ESCALA = tuple(NOMBRES)
FASES = {"alcista": "TENDENCIA ALCISTA", "correccion": "CORRECCIÓN", "superada": "CORRECCIÓN SUPERADA", "duda": "ALCISTA EN DUDA", "bajista": "TENDENCIA BAJISTA", "suelo": "SUELO"}
EN_PEQUENO = {k: x.lower() for k, x in FASES.items()}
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


def fase(d):
    """La casilla del indicador, o None si falta un dato. Sin corrección ni tendencia bajista («normal» en reglas.FASES) hay dos, según la media de 40 semanas; en las reglas es lo mismo."""
    if d["fase"] in reglas.EN_SUELO:
        return "suelo"
    return d["fase"] if d["fase"] != "normal" else None if d["bajo"] is None else "duda" if d["bajo"] else "alcista"


def desgaste(d):
    """Con tendencia alcista, las alarmas que avisan de que puede agotarse: la de la inflación y la de la curva de tipos (la del paro no sirve para esto). Solo informa."""
    return [reglas.NOMBRE_ALARMA[k] for k in ("inflacion", "curva") if d[k]] if fase(d) == "alcista" else []


def explica_fase(d, md):
    """En qué punto está el S&P 500 y qué tiene que pasar para que cambie el indicador. md["fase"]: diagnosticador.fase_del_sp."""
    x = md.get("fase")
    if not d["fase"] or not x or x["maximo"] is None:
        return "Falta un dato para saberlo." if not d["fase"] else ""
    dia, baja, sube = lambda v: reglas.f(reglas.cierre(v)), _f(abs(x["caida"]), 1), None if x["subida"] is None else _f(x["subida"], 1)
    con_alarma = "" if reglas.alguna(d[k] for k in reglas.ALARMAS) else " con alguna alarma encendida"
    bajista = f"tendencia bajista si llega al {reglas.CAIDA_ALARMA} %" if not con_alarma else f"tendencia bajista si llega al {reglas.CAIDA} %, o al {reglas.CAIDA_ALARMA} %{con_alarma}"
    mas_alto = "más alto" + ("" if x["record"] else " desde el último suelo")          # las reglas lo cuentan desde ahí; si antes hubo otro mayor, se dice
    arriba = f"El S&P 500 está un {baja} % por debajo de su cierre semanal {mas_alto}, el del {dia(x['maximo'])}"
    if d["fase"] == "normal":
        media = "" if d["bajo"] is None else f" y por {'debajo' if d['bajo'] else 'encima'} de su media de {reglas.MEDIA} semanas"
        return (arriba if x["caida"] < -.05 else f"El S&P 500 está en su cierre semanal {mas_alto}") + f"{media}. Será una corrección si cae un {reglas.CORRECCION} %, y {bajista}." + (
            f" Hay desgaste: {reglas._alarmas_en(desgaste(d))}. Desde 1950, el S&P 500 ha caído un 20 % antes de un año en el 25 % de las semanas así; con esas dos alarmas apagadas, en el 8 %. Solo informa: no compra ni vende." if desgaste(d) else "")
    abajo = f"su cierre semanal más bajo, el del {dia(x['minimo'])}"
    hasta = f"y {'este es el cierre más bajo hasta ahora' if x['subida'] < .05 else f'ha subido un {sube} % desde {abajo}'}"
    if d["fase"] == "correccion":
        return f"Desde el {dia(x['desde'])}. {arriba}, {hasta}. Estará superada cuando recupere la mitad de lo caído. Será {bajista}."
    if d["fase"] == "superada":
        return (f"Desde el {dia(x['desde'])}. El S&P 500 ha recuperado la mitad de lo caído, o más: ha subido un {sube} % desde {abajo}. Aún está un {baja} % por debajo de su cierre {mas_alto}, el del {dia(x['maximo'])}. "
                "Se acaba cuando recupere ese máximo. Si baja de ese mínimo, vuelve a ser una corrección.")
    if d["fase"] == "bajista":
        return (f"Desde el {dia(x['desde'])}. {arriba}, {hasta}. Habrá suelo cuando suba un {reglas.REBOTE} % desde el más bajo, o antes si lo confirma el panel."
                + (" Hoy no es seguro si el panel lo confirma, porque hay días dudosos: se sigue como si no." if x.get("duda") else ""))
    ok, sube_15 = x.get("confirma"), (x.get("tope") or 0) >= reglas.REBOTE - 1e-9
    panel = f"el panel, que lo confirmó el {dia(ok)}" if ok else ""
    if d["fase"] == "confirmado":
        lo_da = f"Lo dan las dos señales: la subida, un {sube} % desde {abajo}, y {panel or 'el panel'}."
    elif sube_15:
        lo_da = f"Lo da la subida: el S&P 500 ha subido un {sube} % desde {abajo}. El panel " + ("no es seguro que lo confirme, porque hay días dudosos: se sigue como si no." if x.get("duda") else "todavía no lo confirma.")
    else:
        lo_da = f"Lo da {panel or 'el panel'}. El S&P 500 ha subido un {sube} % desde {abajo}; la otra señal llega con un {reglas.REBOTE} %."
    return (f"Desde el {dia(x['desde'])}. {lo_da} Vale hasta el {reglas.f(x['minimo'] + pd.Timedelta(weeks=reglas.REBOTE_SEMANAS))}, o hasta que recupere el máximo del {dia(x['maximo'])}. "
            "Si cierra una semana por debajo de ese mínimo, vuelve la tendencia bajista.")


def _fases(d):
    """El indicador: las seis casillas, con la de hoy marcada. Arriba, la corrección y cómo acaba; debajo, la tendencia bajista y cómo acaba. En pequeño: si hay desgaste, o cuántas señales dan el suelo."""
    z = fase(d)
    pie = "con desgaste" if desgaste(d) else {"suelo": "con una señal", "confirmado": "con las dos señales"}.get(d["fase"], "")
    nota = f"<small>{pie}</small>" if pie else ""
    return ('<div class="tb-fas" role="img" aria-label="' + (f"Indicador: {FASES[z]}{', ' + pie if pie else ''}" if z else "Indicador: sin dato") + '">'
            + "".join(f'<span class="{k}{" aqui" if k == z else ""}">{x}{nota if k == z else ""}</span>' for k, x in FASES.items()) + '</div>')


def _escala(z):
    return ('<div class="tb-esc" role="img" aria-label="' + (f"La bolsa está en el tramo «{NOMBRES[z]}»" if z else "Sin dato") + '">'
            + "".join(f'<div class="tb-n{k}{" aqui" if x == z else ""}"><i></i><span>{NOMBRES[x]}</span></div>' for k, x in enumerate(ESCALA)) + '</div>')


# Las marcas (petición del autor, 27-12-2026): ✓ bien o se cumple; ! alarma encendida; ✘ no; ? sin dato. Una alarma apagada es ✓ y el S&P 500 bajo su media, ✘
MARCAS = {"bien": ("✓", "bien"), "alarma": ("!", "ALARMA"), "bajo": ("✘", ""), "si": ("✓", ""), "no": ("✘", ""), "nd": ("?", "sin dato")}


def _linea(marca, que, valor, mas=""):
    """Una comprobación, con su marca (MARCAS). mas: la explicación (HTML ya hecho) que se abre al pulsar la línea."""
    letra, palabra = MARCAS[marca]
    fila = f'<i>{letra}</i><span><b>{_t(que)}</b><small>{_t(valor)}</small></span>' + (f'<em>{palabra}</em>' if palabra else '')
    return f'<li class="{marca}">' + (f'<details><summary>{fila}</summary><div class="tb-mas">{mas}</div></details>' if mas else f'<div class="tb-fila">{fila}</div>') + '</li>'


def _marca(estado, si, no):
    return "nd" if estado is None else si if estado else no


def _plegado(titulo, mas):
    return f'<details class="tb-plega"><summary>{_t(titulo)}</summary><div class="tb-mas">{mas}</div></details>' if mas else ""


def _sn(x):
    return "?" if x is None else "SÍ" if x else "NO"


def tarjetas(d, md, est, mas=None):
    """Las tres tarjetas. md: las medidas de hoy ({nombre: número o None}). mas: la explicación de cada cosa, en HTML ({«nivel», «peligro» o una clave de reglas.DATOS: texto})."""
    mas = mas or {}
    z = reglas.nivel(d)
    k = reglas.hacen_falta(z, d["fase"] in reglas.EN_SUELO) if z else None
    por = lambda x, dec=1: f"un {_f(abs(x), dec)} % por {'encima' if x >= 0 else 'debajo'}"
    # 1. Cómo de cara
    h = ['<div class="tb-c"><h3>1. ¿Cómo de cara está la bolsa?</h3>', f'<p class="tb-r n{ESCALA.index(z)}">{NOMBRES[z].upper()}</p>' if z else '<p class="tb-r nd">SIN DATO</p>', _escala(z), f'<p>{_t(explica_nivel(d))}</p><ul class="tb-v">'
         f'<li><b>ECY</b><span>{_f(d["ecy"]) if d["ecy"] is not None else "sin dato"}</span><small>Lo que ofrece la bolsa por encima de los bonos. Cuanto más bajo, más cara.</small></li>'
         f'<li><b>CAPE</b><span>{_f(d["cape"], 1) if d["cape"] is not None else "sin dato"}</span><small>Años de beneficios que se pagan por la bolsa, al precio del viernes. Cuanto más alto, más cara.</small></li></ul>{_plegado("Qué miden y qué se ha comprobado", mas.get("nivel"))}</div>']
    # 2. Peligro
    p = reglas.peligro(d)
    t = _sn(p)
    si = len(reglas.encendidas(d))
    regla = ("" if z is None else reglas.may(reglas.NO_SE_VENDE[z]) + (": es justo lo que hace falta para comprar." if z == "barata" else ".") if k is None else
             f"Hay peligro si el S&P 500 está bajo su media y, a la vez, {'se enciende una alarma' if k == 1 else 'se encienden dos alarmas'}: con la bolsa {'en burbuja' if z == 'burbuja' else z}, {'basta una' if k == 1 else 'hacen falta dos'}."
             + ("" if z != "barata" else " Con suelo no se vende, y hoy no se sabe si lo hay." if d["fase"] is None else " Cuando haya suelo, ya no se vende."))
    infla = "sin dato" if md.get("infla") is None else f"{'ha subido' if md['infla'] >= 0 else 'ha bajado'} {_f(abs(md['infla']), 1)} puntos en {reglas.INFLA_MESES} meses, hasta el {_f(md['nivel_i'], 1)} %. Se enciende si sube {reglas.u(reglas.INFLA)} y pasa del {reglas.INFLA_MIN} %"
    curva = "sin dato" if md.get("curva") is None else f"lo más bajo en 12 meses, {_f(md['curva'])} puntos. Se enciende por debajo de cero"
    h.append(f'<div class="tb-c"><h3>2. ¿Hay peligro?</h3><p class="tb-r {"s-mal" if p else "nd" if p is None else "s-bien"}">{t}</p><p>{_t(regla)}</p><ul class="tb-l">'
             + _linea(_marca(d["bajo"], "bajo", "bien"), "S&P 500 bajo su media de 40 semanas" if d["bajo"] is not False else "S&P 500 sobre su media de 40 semanas", "sin dato" if md.get("dist40") is None else por(md["dist40"]), mas.get("bajo"))
             + _linea(_marca(d["paro"], "alarma", "bien"), "Alarma del paro", "sin dato" if md.get("sahm") is None else f"la regla de Sahm está en {_f(md['sahm'])}. Se enciende con {reglas.u(reglas.SAHM)}", mas.get("paro"))
             + _linea(_marca(d["inflacion"], "alarma", "bien"), "Alarma de la inflación", infla, mas.get("inflacion"))
             + _linea(_marca(d["curva"], "alarma", "bien"), "Alarma de la curva de tipos", curva, mas.get("curva"))
             + f'</ul><p class="tb-pie">Alarmas encendidas: <b>{si} de 3</b>{" (falta algún dato)" if any(d[x] is None for x in reglas.ALARMAS) else ""}.</p>{_plegado("Qué se ha comprobado", mas.get("peligro"))}</div>')
    # 3. Compra
    compra = reglas.compraria(est, d) if est else None                # sin la libreta de órdenes no se sabe
    t = "YA ESTÁ" if compra == "hecha" else _sn(compra)
    abar = True if z in ("barata", "muy barata") else False if z in ("burbuja", "muy cara") else est["abaratada"] if z and est else None
    f_, barata, si = d["fase"], z in ("barata", "muy barata"), reglas.encendidas(d)
    alarmas = reglas.alguna(d[x] for x in reglas.ALARMAS)
    ls = [_linea(_marca(abar, "si", "no"), "Se ha abaratado" if abar else "No se ha abaratado" if abar is False else "¿Se ha abaratado?", "está barata" if barata else "desde la última vez que estuvo muy cara o en burbuja")]
    apagadas = _linea(_marca(alarmas, "no", "si"), "Las tres alarmas están apagadas" if alarmas is False else "Hay alguna alarma encendida" if alarmas else "¿Están apagadas las tres alarmas?", reglas.may(reglas.y_(si)) if si else "falta algún dato" if alarmas is None else "paro, inflación y curva de tipos")
    if f_ in reglas.EN_SUELO:
        frase = "Hay suelo: se compra si la bolsa se ha abaratado" + (f", en {reglas.RAPIDA} meses en vez de en {reglas.TRAMOS}, porque lo dan las dos señales." if f_ == "confirmado" else f", en {reglas.TRAMOS} meses.")
    elif f_ in ("normal", "correccion", "superada"):
        empezada = bool(est) and est["compras"] > 0 and not reglas.compra_hecha(est)
        frase = "Sin tendencia bajista no hay suelo que esperar: se compra si la bolsa se ha abaratado y las tres alarmas están apagadas." + (" La compra ya está empezada: se termina aunque se encienda alguna." if empezada else "")
        ls.append(apagadas)
    elif f_ == "bajista":
        frase = "Con tendencia bajista se espera al suelo. Solo se adelanta el primer tercio, si la bolsa está barata y las tres alarmas están apagadas o la Fed da su señal."
        fed = "falta un dato" if md.get("fed") is None or md.get("nivel_i") is None else f"su balance ha {'crecido' if md['fed'] >= 0 else 'bajado'} un {_f(abs(md['fed']), 1)} % en {reglas.FED_SEMANAS} semanas (hace falta un {reglas.FED} %) y la inflación está en el {_f(md['nivel_i'], 1)} % (menos del {reglas.FED_INFLA} %)"
        ls += [apagadas, _linea(_marca(d["fed"], "si", "no"), "La Fed da su señal" if d["fed"] else "La Fed no da su señal" if d["fed"] is False else "¿Da la Fed su señal?", fed, mas.get("fed"))]
    else:
        frase = "Falta un dato para saber si hay corrección, tendencia bajista o suelo."
    h.append(f'<div class="tb-c"><h3>3. ¿Toca comprar?</h3><p class="tb-r {"s-bien" if compra else "nd" if compra is None else "s-no"}">{t}</p>{_fases(d)}<p>{_t(explica_fase(d, md))}</p><p>{_t(frase)}</p><ul class="tb-l">' + "".join(ls) + '</ul>'
             + _plegado("Qué es cada situación y qué se ha comprobado", mas.get("fase")) + (_plegado("Señal de la Fed: hoy no cuenta", mas.get("fed")) if f_ != "bajista" else "") + '</div>')
    return '<div class="tb-tres">' + "".join(h) + '</div><p class="nota tb-nota">La web mira estas tres cosas el primer viernes de cada mes y da una sola orden, la de arriba. Lo que cambie entre medias no cuenta. Pulsa una línea con ⓘ para ver qué mide y qué se ha comprobado.</p>'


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
        h.append(f'<p class="tb-m">Mes {van} de {de}</p>{_pasos(o["paso"])}<p class="tb-d">{_t(o["detalle"])} <a href="#sim" class="tb-sim">Calcúlalo en euros con el simulador</a></p>' + (f'<p class="tb-d nota">{_t(o["aclara"])}</p>' if o["aclara"] else ""))
    cajas = []
    if o["hecha"]:
        x = o["hecha"]
        cajas.append(f'<div><h4>La orden de este mes salió el {_t(x["fecha"])}</h4><p>{_t(reglas.may(x["orden"]))}.</p>{_pasos(o["paso"])}<p class="tb-q">' + ("<b>¿No la hiciste? Sigue en pie:</b> " if x["sigue"] else "<b>¿No la hiciste? Ya no la hagas:</b> " if x["sigue"] is False else "<b>Hoy no se puede saber si sigue en pie:</b> ")
                     + f'{_t(x["por"])}.</p></div>')
    if o["luego"]:
        x = o["luego"]
        cajas.append(f'<div><h4>Próxima revisión: {_t(x["fecha"])}</h4><p>' + ("Hoy falta un dato para saber qué saldría." if not x["se_sabe"] else f'Si los datos siguen como hoy, tocará esto: {_t(x["orden"])}.' if x["orden"] else f'Si los datos siguen como hoy, no habrá que mover nada. {_t(x["porque"])}') + '</p>' + (f'<p class="nota">{_t(x["aclara"])}</p>' if x.get("aclara") else "") + '</div>')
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
.tb-l li{border-top:1px solid var(--b)}.tb-l .tb-fila,.tb-l summary{display:flex;gap:9px;padding:6px 0;align-items:flex-start}.tb-l span{flex:1;min-width:0}.tb-l i{flex:0 0 18px;height:18px;margin-top:1px;border-radius:50%;border:2px solid #9aa8b6;font-style:normal;font-size:12px;font-weight:800;line-height:14px;text-align:center;color:#fff}.tb-l b{display:block;font-size:.93em}.tb-l small{display:block}
.tb-l .alarma i,.tb-l .bajo i{background:#b23421;border-color:#b23421}.tb-l .bien i,.tb-l .si i{background:#1f7a45;border-color:#1f7a45}.tb-l .no i{background:#6b7a8c;border-color:#6b7a8c}.tb-l .nd i{color:#56677a}
.tb-l em{flex:0 0 auto;font-style:normal;font-size:.76em;font-weight:700;margin-top:2px;padding:1px 8px;border-radius:999px;background:var(--th);color:var(--s)}.tb-l .bien em{color:#1f7a45}.tb-l .alarma em{background:#b23421;color:#fff}.tb-l .nd em{background:#8a5f00;color:#fff}
.tb-c summary{cursor:pointer;list-style:none}.tb-c summary::-webkit-details-marker{display:none}.tb-c summary b::after,.tb-plega>summary::after{content:" ⓘ";color:var(--acento);font-size:.85em;font-weight:400}.tb-plega{border-top:1px solid var(--b)}.tb-plega>summary{padding:7px 0;font-size:.88em;color:var(--acento)}.tb-plega>summary::after{content:" ▾"}.tb-plega[open]>summary::after{content:" ▴"}
.tb-c .tb-mas{background:var(--th);border-radius:8px;padding:4px 12px;margin:0 0 8px;overflow-wrap:anywhere}.tb-c .tb-mas p{font-size:.86em;margin:7px 0}.tb-l .tb-mas b{display:inline;font-size:1em}
.tb-c .tb-pie{border-top:1px solid var(--b);padding-top:6px}.tb-fas{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;margin:2px 0 8px}.tb-fas span{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;font-size:.72em;line-height:1.15;padding:7px 4px;border-radius:6px;background:var(--th);color:var(--s)}
.tb-fas small{font-size:.86em;font-weight:600}.tb-fas .aqui{font-weight:800;color:#fff;background:#56677a}.tb-fas .alcista.aqui{background:#1f7a45}.tb-fas .correccion.aqui,.tb-fas .duda.aqui{background:#9a5a00}.tb-fas .superada.aqui{background:#22688f}.tb-fas .bajista.aqui{background:#b23421}.tb-fas .suelo.aqui{background:#1f7a45}.tb-nota{margin:2px 0 14px}
@media(max-width:900px){.tb-tres{grid-template-columns:1fr}}@media(max-width:600px){.toca .tb-t{font-size:1.35em}.tb-o{padding:12px 13px 6px}.tb-pasos i{width:auto;flex:1}}"""


def html_tablero(o, toca, d, md, est, ojo=""):
    return f"<style>{CSS}</style>" + orden(o, toca, ojo) + tarjetas(d, md, est)
