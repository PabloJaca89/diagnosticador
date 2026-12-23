"""REGLAS DE LA ESTRATEGIA (22-12-2026): el ÚNICO sitio donde están escritas.

De aquí salen «QUÉ TOCA AHORA», INSTRUCCIONES, DUDAS DE HOY, el resumen en texto y el plan manual (docs/manual.html se rehace solo).
Para cambiar una regla se cambia aquí, y en ningún otro archivo: los umbrales son las constantes de abajo y los textos las usan.

Las reglas son las que se comprobaron con la historia (sonda/op_sim.py de la rama prueba-supervision; antes, sonda/retro_cartera20.py de
pruebas-amplitud). También guarda en qué punto está la estrategia (datos/estrategia.json): si hubo aviso, cuándo toca la segunda mitad, qué
tercio de la recompra va… Así la web da la orden que toca, y no todas las posibles.
"""
import html
import json
import os
import re

import pandas as pd
from dateutil.easter import easter

FECHA_REGLAS = "23-12-2026"

# ---------------------------------------------------------------- umbrales
ECY_BARATA, ECY_MUY_CARA, ECY_GAMMA = 2.5, 1.5, 2.0
COMPRA, CHOLLAZO = 40, 50                # puntos
SAHM = 0.5
PARTES, ESPERA = 6, 4                    # sextos del paso por valoración; semanas entre mitades (venta) y tercios (recompra)
MINIMO = 1001
APORTACION, MESES = 1000, (3, 10)
FIJO, FIJO_GAMMA, TOPE_TERCIO = 15, 5, 20               # % del total: Tercio, Gamma Global y tope de Tercio
DOLAR = 0.05                             # distancia a la media de 10 años

# Señales que puntúan: nombre en el panel -> puntos (peso según su eficacia, 1998–2026)
PESOS = {"Salidas de fondos (Fed)": 29, "Estrés de crédito extremo": 14, "Precio cerca de su media de 200 semanas": 14,
         "Crédito girando a la baja desde un pico": 12, "Liquidez": 12, "Capitulación a largo": 10, "VIX vuelve a contango": 5,
         "Confirmación (S&P 500 sobre su media de 40 sem.)": 4}

# ---------------------------------------------------------------- fondos
FONDO_ACWI = "L&G MSCI ACWI IMI Equity Index Fund, clase I EUR Acc, sin cubrir (IE0003PI5332)"
FONDO_SP = "iShares US Equity Index, clase S (IE000N4ZYX28)"
TERCIO, GAMMA = "Tercio Capital A (ES0174115040)", "Gamma Global FI A (ES0140794001)"
COMPOSICION = ("4 bloques del 25 %: Global Allocation R FI (fondo macro, contrarian), DBMFE (CTA: sigue tendencias), market neutral (Jupiter Merian "
               "GEAR EUR y AQR Style Premia UCITS EUR acc, 12,5 % cada uno) y oro físico en euros (ETC)")

_MES = {3: "marzo", 10: "octubre"}


# ---------------------------------------------------------------- formato
def n(x, dec=2):
    """Número con coma decimal, punto de miles y signo menos tipográfico."""
    s = f"{abs(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if round(x, dec) < 0 else "") + s


def u(x):
    """Umbral sin decimales sobrantes: 2,5 · 2."""
    return f"{x:g}".replace(".", ",")


def f(d):
    return f"{pd.Timestamp(d):%d-%m-%Y}"


def _html(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(str(t), quote=False))


def _txt(t):
    return str(t).replace("**", "")


# ---------------------------------------------------------------- textos de las reglas
_B, _MC, _G, _E = u(ECY_BARATA), u(ECY_MUY_CARA), u(ECY_GAMMA), ESPERA
_A = n(APORTACION, 0)
REGLAS = [
    ("Qué es cada cosa", [
        "**Indexación:** los fondos del S&P 500 y del ACWI, juntos. Las reglas la tratan como un solo bloque.",
        f"**ANTIFRÁGIL:** {COMPOSICION}.",
        f"**Bloque fijo:** {TERCIO}, {FIJO} % del total al empezar, y {GAMMA}, {FIJO_GAMMA} %.",
        "**ECY:** ventaja que ofrece la bolsa de EE. UU. sobre el bono a 10 años, según el CAPE de Shiller. Dice si la bolsa está barata, cara o muy cara (punto 2).",
        f"**Puntuación de compra:** de 0 a 100; suma las señales de suelo que se cumplen. Con {COMPRA} o más hay señal de compra.",
        f"**Aviso de venta:** regla de Sahm en {u(SAHM)} o más y S&P 500 por debajo de su media de 40 semanas al cierre del viernes, las dos cosas a la vez. "
        "Con señal de compra queda anulado."]),
    ("1 · Cuándo se mira", [
        "**Cada viernes:** el aviso de venta y la puntuación de compra (puntos 3, 4 y 8).",
        "**El primer viernes de cada mes:** el ECY, el dólar y el peso de Tercio (puntos 2, 5, 7 y 8).",
        "La web enseña el cierre de un viernes el sábado (y el dato de paro de EE. UU., el sábado del primer viernes): decide con esa actualización y da las "
        "órdenes el lunes. Moverse una o dos semanas después no empeoró el resultado de 1998 a 2026.",
        "Cada orden sale durante una semana. Después queda en el REGISTRO DE ÓRDENES, que dice si sigue en pie con los datos de hoy."]),
    ("2 · Cada mes: dónde va el dinero", [
        f"**Bolsa barata** (ECY por encima de {_B}): ANTIFRÁGIL pasa a la indexación, 1/{PARTES} al mes.",
        f"**Bolsa cara** (de {_MC} a {_B}): todo se queda como está.",
        f"**Bolsa muy cara** (por debajo de {_MC}): la indexación pasa a ANTIFRÁGIL, 1/{PARTES} al mes.",
        "**Cuánto es un sexto:** la sexta parte de lo que había el mes en que empezó el paso, todos los meses lo mismo; el sexto mes, todo lo que quede. Si el "
        "ECY sale de su tramo, el paso se pausa y lo ya pasado no se deshace.",
        "Con aviso de venta, con la indexación vendida por un aviso o con una recompra en marcha, el ECY no cuenta."]),
    ("3 · Venta por el aviso", [
        "Con aviso de venta, **vende la mitad de la indexación** y pásala a ANTIFRÁGIL, con cualquier ECY.",
        f"**{_E} semanas después**, si sigue el aviso, vende la otra mitad. Si no sigue, esa mitad se queda, y ya no se vende nada más hasta haber recomprado.",
        "Mientras haya aviso no entra dinero en la indexación. ANTIFRÁGIL, Tercio y Gamma Global no se venden.",
        f"Si no hay indexación, o la mitad no llega a {n(MINIMO, 0)} €, nada: el ECY vuelve a contar al irse el aviso."]),
    ("4 · Recompra, solo después de una venta", [
        f"Empieza la primera semana con {COMPRA} puntos o más.",
        f"Pasa a la indexación **un tercio de ANTIFRÁGIL** (incluido lo vendido); a las {_E} semanas, otro; a las {2 * _E}, el resto.",
        f"Si entre medias vuelve el aviso (con menos de {COMPRA} puntos), la recompra se anula y se vende como en el punto 3.",
        "Al terminar, vuelve a mandar el ECY. Si no vendiste nada, no hay recompra."]),
    ("5 · Aportaciones", [
        f"**{_A} €** el primer viernes de {_MES[MESES[0]]} y **{_A} €** el primer viernes de {_MES[MESES[1]]}.",
        "Con bolsa barata, a la indexación. Si no, o cuando el ECY no cuenta (punto 2), enteros al bloque de ANTIFRÁGIL que menos pese.",
        f"**Adelanto:** si un primer viernes de mes hay bolsa barata y {COMPRA} puntos o más, se adelanta la siguiente aportación y en su fecha ya no se hace. "
        "Solo una cada vez."]),
    ("6 · Reparto dentro de ANTIFRÁGIL", [
        "**Lo que entra de golpe** completa primero los bloques por debajo del 25 %, empezando por el que menos pese; lo que sobre, a partes iguales.",
        "**Lo que sale** se toma primero de lo que sobra en los bloques por encima del 25 %, empezando por el que más pese; si hace falta más, de todos en "
        "proporción.",
        "Nunca se vende un bloque solo para cuadrar pesos.",
        "Ejemplo: hay 10.000 € (oro 3.100, Global Allocation 1.800, DBMFE 2.500, market neutral 2.600) y entran 2.000: 1.200 a Global Allocation, 500 a DBMFE "
        "y 300 a market neutral."]),
    ("7 · A qué fondo de indexación: regla del dólar", [
        f"**Dólar caro** (último cierre de mes del DXY un {n(100 * DOLAR, 0)} % o más por encima de su media de 10 años): al ACWI, {FONDO_ACWI}.",
        f"**Dólar barato** (un {n(100 * DOLAR, 0)} % o más por debajo): al S&P 500, {FONDO_SP}.",
        "Entre medias, sigue como estaba. Solo cuenta para el dinero que entra; lo ya invertido no se cambia de fondo. Los dos están en MyInvestor."]),
    ("8 · Bloque fijo", [
        f"El {FIJO} % de Tercio y el {FIJO_GAMMA} % de Gamma Global son el tamaño inicial: no reciben aportaciones y no se mueven con el ECY ni el aviso.",
        f"**Al empezar:** el Tercio que pase del {FIJO} % completa primero el {FIJO_GAMMA} % de Gamma Global; lo que sobre, a ANTIFRÁGIL en sextos, una sola vez.",
        f"**Tope de Tercio:** solo se vende si llega al {TOPE_TERCIO} % del total, y entonces hasta el {FIJO} %, de una vez: a la indexación con bolsa barata; si no, a ANTIFRÁGIL. No cuenta "
        f"mientras estés pasando el sobrante del principio. Si baja del {FIJO} %, no se hace nada: ni se vende ni se completa.",
        "**Si Tercio cambia** de gestor, de gestora o de estilo, sale entero, en sextos, con ese mismo destino.",
        f"**Chollazo** (ECY por encima de {_B} y {CHOLLAZO} puntos o más): la mitad de Gamma Global a la indexación; la otra, a las {_E} semanas, si el ECY "
        f"sigue por encima de {_B} con {COMPRA} puntos o más. No hay otro hasta que el ECY baje de {_G}.",
        f"**Recuperar Gamma Global:** terminado el chollazo, con el ECY por debajo de {_G}, lo que le falte para el {FIJO_GAMMA} % sale de la indexación en sextos; se pausa con el ECY en {_G} o "
        "más. Mientras le falte, todo lo que salga de la indexación lo completa primero. Una vez completa, no se reajusta."]),
    ("9 · Siempre", [
        f"Ningún movimiento de menos de {n(MINIMO, 0)} €: se deja para el mes siguiente y se suma. Cuenta el total, no cada fondo. Las aportaciones no tienen mínimo.",
        "Con señal de compra nunca se vende indexación, por ningún motivo.",
        "Si falta un dato, no se mueve nada hasta tenerlo."]),
]

# Resultado de estas mismas reglas en el pasado (pruebas/simulacion.py, 23-12-2026, datos hasta el 04-12-2026; en euros, semana a semana, 10.000 € al empezar
# y 1.000 € en marzo y en octubre; 0,1 % de coste por movimiento). (inicio, reglas: % anual, peor caída; S&P 500 sin vender: % anual, peor caída)
# Siguiendo al pie de la letra las órdenes de la web sale lo mismo. Si cambia una regla, pruebas/prueba_ordenes.py obliga a repetir esta tabla.
PASADO = [("1998", 12.3, -30.4, 8.8, -64.2), ("2003", 13.1, -30.3, 10.6, -51.1), ("2009", 14.0, -30.0, 15.6, -30.8),
          ("2012", 13.6, -29.7, 15.3, -30.8), ("2015", 11.5, -29.2, 13.8, -30.8)]
PASADO_NOTAS = [
    "En euros y hasta el 04-12-2026, con 10.000 € al empezar, todo en el bloque fijo y ANTIFRÁGIL, y las aportaciones de marzo y octubre.",
    "**La ventaja sale de dos crisis**, 2000–02 y 2008. Empezando después, comprar y mantener el S&P 500 rindió más, con una caída parecida.",
    "**En una caída rápida no protege:** la peor es la de marzo de 2020, con lo de ANTIFRÁGIL ya en la indexación.",
    "**De 1960 a 1997**, años que no se usaron para elegir las reglas, la versión anterior (sin bloque fijo) rindió un 9,1 % anual frente al 11,6 % del S&P 500, con la misma peor caída (−39 %; en dólares, con datos mensuales).",
    "**Hay partes aproximadas:** Tercio, con un índice de pequeñas empresas baratas; Gamma Global, con letras; Global Allocation, con letras hasta 2018; GEAR, AQR y "
    "DBMFE, con índices equivalentes en los años sin datos reales. No es una garantía."]


def situacion(ecy):
    return "sin dato" if ecy is None else "bolsa barata" if ecy > ECY_BARATA else "bolsa cara" if ecy >= ECY_MUY_CARA else "bolsa muy cara"


def instrucciones_html():
    s = []
    for tit, puntos in REGLAS:
        s.append(f"<h4>{_html(tit)}</h4><ul>" + "".join(f"<li>{_html(p)}</li>" for p in puntos) + "</ul>")
    s.append('<h4>Qué habría pasado</h4><table><tr><th>Empezando en</th><th>Estas reglas, al año</th><th>Peor caída</th><th>S&amp;P 500 sin vender, al año</th><th>Peor caída</th></tr>'
             + "".join(f"<tr><td>{a}</td><td><b>{n(b, 1)} %</b></td><td>{n(c, 1)} %</td><td>{n(d, 1)} %</td><td>{n(e_, 1)} %</td></tr>"
                       for a, b, c, d, e_ in PASADO) + "</table>")
    s.append("<ul>" + "".join(f"<li>{_html(p)}</li>" for p in PASADO_NOTAS) + "</ul>")
    return ('<details class="instr"><summary>INSTRUCCIONES</summary>' + "".join(s)
            + f'<p class="nota">Reglas a {FECHA_REGLAS}. En una hoja, para imprimir: <a href="manual.html">plan manual</a>.</p></details>')


def instrucciones_txt():
    r = [f"INSTRUCCIONES (reglas a {FECHA_REGLAS})"]
    for tit, puntos in REGLAS:
        r.append(tit.upper())
        r += [f"  · {_txt(p)}" for p in puntos]
    r.append("QUÉ HABRÍA PASADO")
    r += [f"  · Empezando en {a}: estas reglas {n(b, 1)} % anual, peor caída {n(c, 1)} %; S&P 500 sin vender {n(d, 1)} % anual, {n(e_, 1)} %"
          for a, b, c, d, e_ in PASADO]
    r += [f"  · {_txt(p)}" for p in PASADO_NOTAS]
    return r


# ---------------------------------------------------------------- calendario
def primer_viernes(y, m):
    d = pd.Timestamp(year=y, month=m, day=1)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7)


def proxima_aportacion(hoy, despues=False):
    """Primer viernes de marzo u octubre: el de hoy o el siguiente (despues=True: siempre posterior a hoy)."""
    hoy = pd.Timestamp(hoy).normalize()
    fs = [primer_viernes(y, m) for y in (hoy.year, hoy.year + 1) for m in MESES]
    return next(d for d in fs if (d > hoy if despues else d >= hoy))


def proxima_revision(hoy):
    """Primer viernes del mes: el de este mes si no ha pasado; si no, el del siguiente."""
    hoy = pd.Timestamp(hoy).normalize()
    pv = primer_viernes(hoy.year, hoy.month)
    s = hoy + pd.offsets.MonthBegin(1)
    return pv if pv >= hoy else primer_viernes(s.year, s.month)


# ---------------------------------------------------------------- en qué punto está la estrategia
# La libreta de la web (datos/estrategia.json). «estado»: qué se ha ordenado hasta ahora. «entradas»: los datos de cada viernes con los que se ordenó.
# Al leerla se rehacen las órdenes desde el principio: si no sale el mismo estado, está dañada y se usa la copia del día anterior; si tampoco vale, no se
# decide nada. Un paso por viernes cerrado; lo que ya pasó no se reescribe aunque luego cambie un dato.
INICIO = {"semana": None, "venta": {"fase": "normal"}, "gamma": {"fase": "normal"}, "paso": None, "adelantada": None, "debe": 0, "mes": None, "historial": []}
# Solo lo que se ha ordenado: la web no sabe, ni apunta, qué tiene el autor (eso se escribe en el simulador y no sale de su navegador).
# historial: cada orden dada, [viernes en que se da, tipo, orden, fecha que le corresponde]. De ahí sale el REGISTRO DE ÓRDENES (registro.py)
# paso: sextos por el ECY {"dir": "sube" o "baja", "van": de 6} · adelantada: aportación ya adelantada
# debe: aportaciones que no se pudieron ordenar en su fecha por falta de datos (una por mes hasta ponerse al día)
_copia = lambda x: json.loads(json.dumps(x))
VERSION = 2                                         # al cambiar lo que se apunta, uno más: la libreta guardada se rehace con sus mismos datos de mercado


def libreta_nueva():
    return {"version": VERSION, "entradas": [], "inicio": _copia(INICIO), "estado": _copia(INICIO)}


def rehacer(lib):
    """El estado que sale de repetir todas las entradas de la libreta."""
    est = _copia(lib["inicio"])
    for x in lib["entradas"]:
        est = avanzar(est, *x)
    return est


def _al_dia(lib):
    """Una libreta de una versión anterior: las órdenes se rehacen con los mismos datos de mercado. (La primera llevaba apuntado si el autor tenía indexación: se quita.)"""
    if lib.get("version") == VERSION:
        return lib
    lib = {"version": VERSION, "entradas": [x for x in lib["entradas"] if x[1] != "corrige"], "inicio": {k: x for k, x in lib["inicio"].items() if k != "indexacion"}}
    return {**lib, "estado": rehacer(lib)}


def leer_libreta(ruta):
    """(libreta, aviso o None). Sin archivo (la primera vez), una nueva. Si está dañada, la copia; si la copia tampoco vale, error: no se puede decidir."""
    copia = ruta.replace(".json", "_copia.json")
    if not os.path.exists(ruta) and not os.path.exists(copia):
        return libreta_nueva(), None
    fallo = None
    for r in (ruta, copia):
        try:
            with open(r, encoding="utf-8") as g:
                lib = _al_dia(json.load(g))
            if rehacer(lib) != lib["estado"]:
                raise ValueError("las órdenes apuntadas no salen de sus datos")
            return lib, (f"la libreta de órdenes estaba dañada ({fallo}); se usa la copia anterior y se repite lo que faltaba" if fallo else None)
        except Exception as ex:  # noqa
            fallo = fallo or f"{type(ex).__name__}: {str(ex)[:80]}"
    raise ValueError(f"la libreta de órdenes y su copia están dañadas ({fallo})")


def guardar_libreta(ruta, lib):
    """Primero la copia de la que había (si es buena); después, la nueva, de una vez."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        with open(ruta, encoding="utf-8") as g:
            vieja = g.read()
        buena = _al_dia(json.loads(vieja))
        if rehacer(buena) == buena["estado"]:
            _escribir(ruta.replace(".json", "_copia.json"), json.dumps(buena, ensure_ascii=False, indent=1))
    except Exception:  # noqa  (no había, o estaba dañada: se conserva la copia que hubiera)
        pass
    _escribir(ruta, json.dumps(lib, ensure_ascii=False, indent=1))


def _escribir(ruta, txt):
    with open(ruta + ".tmp", "w", encoding="utf-8") as g:
        g.write(txt)
    os.replace(ruta + ".tmp", ruta)


def apuntar(lib, *datos):
    """La libreta con el viernes de hoy ya aplicado (datos: los de avanzar)."""
    lib = _copia(lib)
    si_no = lambda x: None if x is None else bool(x)
    v, aviso, compra, punt, ecy, punt_max = datos
    datos = (v, si_no(aviso), si_no(compra), int(punt), None if ecy is None else float(ecy), int(punt_max))
    est = avanzar(lib["estado"], *datos)
    if est != lib["estado"]:
        lib["entradas"].append([f"{pd.Timestamp(datos[0]):%Y-%m-%d}", *datos[1:]])
        lib["estado"] = est
    return lib


def _sexto(paso, van):
    todo = van == PARTES
    if paso == "sube":
        que = "todo lo que quede en ANTIFRÁGIL, a la indexación" if todo else f"1/{PARTES} de ANTIFRÁGIL a la indexación"
    elif paso == "baja":
        que = "toda la indexación que quede, a ANTIFRÁGIL" if todo else f"1/{PARTES} de la indexación a ANTIFRÁGIL"
    else:
        que = "de la indexación, " + ("lo que le falte" if todo else f"1/{PARTES} de lo que le faltaba al empezar") + f" para su {FIJO_GAMMA} %"
    return f"{que} ({van}.º de {PARTES})"


def avanzar(est, viernes, aviso, compra, punt, ecy, punt_max=None):
    """Aplica al estado el viernes que se acaba de cerrar. aviso (sin mirar la compra) y compra: True, False o None (no se puede saber). Cada parte se da una
    sola vez; si le falta un dato que la decide, se queda sin dar y se vuelve a intentar cuando vuelva."""
    est = _copia(est)
    v = pd.Timestamp(viernes).normalize()
    hoy, mes = f"{v:%Y-%m-%d}", f"{v:%Y-%m}"
    if est["semana"] and hoy < est["semana"]:
        return est
    punt_max = punt if punt_max is None else punt_max
    primera_vez = est["semana"] is None
    mas = lambda sem: f"{v + pd.Timedelta(weeks=sem):%Y-%m-%d}"
    apunta = lambda tipo, t, fecha=None: est["historial"].append([hoy, tipo, t, fecha or hoy])
    vende = bool(aviso and compra is False)
    # --- venta por el aviso y recompra
    if est["semana"] != hoy:
        ve = est["venta"]
        if not (compra is True or compra is False and aviso is not None or compra is None and aviso is False and ve["fase"] != "vendida"):
            return est
        if vende and ve["fase"] != "vendida":
            est["venta"], est["paso"] = {"fase": "vendida", "primera": hoy, "segunda": mas(ESPERA), "hecha": None, "anulada": False}, None
            apunta("venta1", "Vende la mitad de la indexación y pásala a ANTIFRÁGIL")
        elif ve["fase"] == "vendida" and compra:
            est["venta"] = {"fase": "recompra", "tramos": [hoy, mas(ESPERA), mas(2 * ESPERA)], "hechos": 1, "ultimo": hoy}
            apunta("recompra", "Recompra: un tercio de ANTIFRÁGIL a la indexación")
        elif ve["fase"] == "vendida" and not ve["hecha"] and not ve["anulada"] and hoy >= ve["segunda"]:
            if vende:
                ve["hecha"] = hoy
                apunta("venta2", "Vende la otra mitad de la indexación y pásala a ANTIFRÁGIL")
            else:
                ve["anulada"] = True
        elif ve["fase"] == "recompra" and hoy >= ve["tramos"][ve["hechos"]]:
            ve["hechos"], ve["ultimo"] = ve["hechos"] + 1, hoy
            apunta("recompra", "Recompra: " + ("otro tercio a la indexación (la mitad de lo que queda en ANTIFRÁGIL)" if ve["hechos"] == 2 else "el resto de ANTIFRÁGIL a la indexación"))
            if ve["hechos"] == 3:                   # todo está ya en la indexación: con bolsa barata no quedan sextos que dar
                est["venta"], est["paso"] = {"fase": "normal", "fin": hoy}, {"dir": "sube", "van": PARTES}
        est["semana"] = hoy
    if ecy is None:
        return est                                  # sin ECY no se da ninguno de los pasos que siguen
    # --- chollazo de Gamma Global
    ga = est["gamma"]
    if ga.get("semana") != hoy:
        sabe = True
        if ga["fase"] == "mitad" and hoy >= ga["segunda"]:
            sabe = not (ecy > ECY_BARATA and compra is None)
            if sabe:
                ok = bool(ecy > ECY_BARATA and compra)
                ga.update(fase="vendida", hecha=hoy if ok else None)
                if ok:
                    apunta("chollazo", "Chollazo: la otra mitad de Gamma Global a la indexación")
        elif (ga["fase"] == "normal" or ga["fase"] == "vendida" and ga["bajo2"]) and ecy > ECY_BARATA and punt_max >= CHOLLAZO:
            sabe = punt >= CHOLLAZO
            if sabe:
                ga = est["gamma"] = {"fase": "mitad", "primera": hoy, "segunda": mas(ESPERA), "hecha": None, "bajo2": False, "van": 0, "previo": ga["fase"] == "vendida"}
                if est["paso"] and est["paso"]["dir"] == "baja":
                    est["paso"] = None              # entra dinero en la indexación: si vuelve la bolsa muy cara, los sextos empiezan de cero
                apunta("chollazo", "Chollazo: la mitad de Gamma Global a la indexación")
        if sabe:
            ga["semana"] = hoy
            if ecy < ECY_GAMMA and ga["fase"] != "normal":
                ga["bajo2"] = True
    # --- lo de cada mes: el primer viernes (o el primero en que estén todos los datos)
    m = est["mes"]
    if not m or m["mes"] != mes:
        ve, sit = est["venta"], situacion(ecy)
        cuenta = ve["fase"] == "normal" and ve.get("fin") != hoy             # con aviso, la fase ya es «vendida»
        d = f"{primer_viernes(v.year, v.month):%Y-%m-%d}" if primera_vez else hoy
        sin_mirar = pd.period_range(pd.Period(m["mes"], "M") + 1, pd.Period(mes, "M")) if m else [v]        # si un mes entero faltó un dato, su aportación se da ahora
        m = est["mes"] = {"mes": mes, "viernes": d, "situacion": sit, "cuenta": cuenta, "entra": cuenta and sit == "bolsa barata", "aviso": vende, "aportacion": None, "paso": None,
                          "gamma": None, "falta": [], "fechas": {}, "compra": compra, "ecy": ecy}
        est["debe"] += sum(x.month in MESES for x in sin_mirar)
        if est["debe"] and est["adelantada"]:
            m["aportacion"], m["antes"], est["adelantada"], est["debe"] = "ya", est["adelantada"], None, est["debe"] - 1
        if est["debe"]:
            m["aportacion"], est["debe"] = "indexación" if m["entra"] else "ANTIFRÁGIL", est["debe"] - 1
            apunta("aportacion", f"Aportación de {_A} €: " + ("a la indexación" if m["entra"] else "al bloque de ANTIFRÁGIL que menos pese"), d)
        elif m["entra"] and not est["adelantada"] and not m["aportacion"]:
            m["falta"].append("adelanto")
        if est["paso"] and est["paso"]["van"] == PARTES and sit != {"sube": "bolsa barata", "baja": "bolsa muy cara"}[est["paso"]["dir"]]:
            est["paso"] = None                      # la serie terminó y el ECY ha salido de su tramo: la próxima vez empieza otra
        if cuenta and sit == "bolsa barata":
            ga["van"] = 0
            p = est["paso"] if est["paso"] and est["paso"]["dir"] == "sube" else {"dir": "sube", "van": 0}
            if p["van"] < PARTES:
                p["van"] += 1
                m["paso"], m["van"] = "sube", p["van"]
                apunta("sube", f"Bolsa barata: {_sexto('sube', p['van'])}", d)
            est["paso"] = p
        elif cuenta and sit == "bolsa muy cara":
            m["falta"].append("paso")
        if cuenta and ecy < ECY_GAMMA and ga["fase"] == "vendida":
            m["falta"].append("gamma")
    if m["mes"] == mes and m["compra"] is None:
        m["compra"] = compra
    if m["falta"] and m["mes"] == mes and compra is not None:       # lo que además depende de la señal de compra: el primer viernes del mes en que se sepa
        if not primera_vez and hoy != m["viernes"]:
            m["fechas"] = dict.fromkeys(m["falta"], hoy)
            if situacion(ecy) != m["situacion"] or est["venta"]["fase"] != "normal" or vende:       # entretanto ha cambiado todo: este mes ya no
                m["falta"] = []
        if "adelanto" in m["falta"] and compra:
            m["aportacion"], est["adelantada"] = "adelanto", f"{proxima_aportacion(v):%Y-%m-%d}"
            apunta("adelanto", f"Adelanta la aportación del {f(est['adelantada'])}: {_A} € a la indexación", m["viernes"] if primera_vez else None)
        if "paso" in m["falta"] and not compra:
            p = est["paso"] if est["paso"] and est["paso"]["dir"] == "baja" else {"dir": "baja", "van": 0}
            if p["van"] < PARTES:
                p["van"] += 1
                m["paso"], m["van"] = "baja", p["van"]
                apunta("baja", f"Bolsa muy cara: {_sexto('baja', p['van'])}", m["viernes"] if primera_vez else None)
            est["paso"] = p
        if "gamma" in m["falta"] and not compra:
            ga["van"] += 1
            m["gamma"] = ga["van"]
            apunta("gamma", f"Recuperar Gamma Global, si no está completa: {_sexto('gamma', ga['van'])}", m["viernes"] if primera_vez else None)
            if ga["van"] == PARTES:
                est["gamma"] = {"fase": "normal", "semana": hoy}
        m["compra"], m["falta"] = compra, []
    est["historial"] = est["historial"][-300:]
    return est


# ---------------------------------------------------------------- qué toca ahora
SI, FALTA, MARCHA, MIRA, NO = "SÍ", "NO SE PUEDE DECIDIR HOY", "EN MARCHA", "COMPRUÉBALO", "NO"
_MIN = f"{n(MINIMO, 0)} €"
_COMPLETA = f" Antes, si Gamma Global no se ha completado desde el chollazo, complétala hasta su {FIJO_GAMMA} %."
_NADA = " Si no vendiste nada por el aviso, para ti sí cuenta: rellena el simulador."


def _festivo(d):
    d = pd.Timestamp(d)
    return (d.month, d.day) == (1, 1) or d.date() == easter(d.year) - pd.Timedelta(days=2).to_pytimedelta()


def _sin_aviso(sahm_t, d40_t):
    """Por qué no hay aviso de venta: qué le falta."""
    sp = f"el S&P 500 está un {d40_t} de su media de 40 semanas" if "por " in d40_t else "falta la distancia del S&P 500 a su media de 40 semanas"
    try:
        sahm = float(sahm_t.replace("−", "-").replace(",", "."))
    except ValueError:
        return f"No hay aviso: {sp}."
    if sahm >= SAHM:
        return f"No hay aviso: la regla de Sahm ya está en {sahm_t}, pero {sp}."
    if "por debajo" in d40_t:
        return f"No hay aviso: {sp}, pero la regla de Sahm está en {sahm_t} y salta con {u(SAHM)}."
    return f"No hay aviso: la regla de Sahm está en {sahm_t} y salta con {u(SAHM)}" + (f"; además, {sp}." if "por encima" in d40_t else ".")


def _del_mes(m, est, hoy):
    """(paso, aportación) de una revisión mensual ya hecha: [estado, texto] de cada una."""
    def orden(que, texto):
        """Una orden sale durante su semana. Después está en el registro: aquí solo se dice que ya salió."""
        d = m["fechas"].get(que, m["viernes"])
        if (hoy - pd.Timestamp(d)).days <= 7:
            return [SI, f"{texto} Tocaba el {f(d)}."]
        return [NO, f"Nada nuevo. Lo de este mes salió con el cierre del {f(d)}: está en el registro."]
    sit = m["situacion"]
    completa = _COMPLETA if est["gamma"]["fase"] != "normal" or m["gamma"] == PARTES else ""        # el último sexto para recuperarla se da el mismo día
    # --- paso por el ECY
    if m["paso"] == "sube":
        paso = orden("paso", f"Bolsa barata: {_sexto('sube', m['van'])}.")
    elif m["paso"] == "baja":
        paso = orden("paso", f"Bolsa muy cara: {_sexto('baja', m['van'])}. Si no tienes indexación, nada.{completa}")
    elif "paso" in m["falta"]:
        paso = [FALTA, "Bolsa muy cara, pero falta saber si hay señal de compra: con ella no se vende."]
    elif m["aviso"]:
        paso = [NO, "Con aviso de venta, el ECY no cuenta."]
    elif not m["cuenta"]:
        paso = [NO, "El ECY no cuenta hasta terminar la recompra." + _NADA]
    elif sit == "bolsa barata":
        paso = [NO, f"Bolsa barata, pero los {PARTES} pasos ya están dados. Si algo se quedó sin pasar por no llegar a {_MIN}, pásalo cuando llegue."]
    elif sit == "bolsa cara":
        p = est["paso"]
        paso = [NO, "Bolsa cara: todo se queda como está." + (f" El paso empezado queda en pausa ({p['van']} de {PARTES})." if p else "")]
    elif m["compra"]:
        paso = [NO, "Bolsa muy cara, pero con señal de compra no se vende indexación."]
    else:
        paso = [NO, "Bolsa muy cara: no entra dinero en la indexación" + (f", y los {PARTES} pasos ya están dados. Si algo se quedó sin pasar por no llegar a {_MIN}, pásalo cuando llegue."
                                                                         if m["compra"] is False and est["paso"] and est["paso"]["van"] == PARTES else ".")]
    # --- aportación
    ap, menor = m["aportacion"], "al bloque de ANTIFRÁGIL que menos pese"
    if ap in ("indexación", "ANTIFRÁGIL"):
        otra = sit == "bolsa barata" and not m["cuenta"] and not m["aviso"]
        apor = orden("adelanto", f"{'A la indexación' if ap == 'indexación' else menor[0].upper() + menor[1:]}" + (" (a la indexación si no vendiste nada por el aviso)." if otra else "."))
    elif ap == "ya":
        apor = [NO, f"La del {f(m['antes'])} ya se adelantó."]
    elif ap == "adelanto":
        apor = orden("adelanto", f"Adelanta la del {f(est['adelantada'])}, a la indexación: hay bolsa barata y {COMPRA} puntos o más.")
    elif "adelanto" in m["falta"]:
        apor = [FALTA, f"Falta saber si hay señal de compra, que adelantaría la del {f(proxima_aportacion(hoy))}."]
    else:
        apor = None
    return paso, apor


def que_toca(hoy, viernes, ecy, punt, punt_max, compra, falta_c, aviso, falta_av, sahm_t, d40_t, dolar, est, capitulacion=False):
    """Lo que toca con los datos de hoy: [(qué, estado, explicación)]. Solo salen las filas que hoy pueden aplicarse.
    viernes: el último cerrado. compra y aviso: True, False o None (no se puede saber). dolar: 'caro', 'barato' o None. est: el «estado» de la libreta, ya avanzado."""
    hoy, v = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}"
    ve, ga, m = est["venta"], est["gamma"], est["mes"]
    vende = bool(aviso is True and compra is False)
    al_dia = est["semana"] == v                     # el último viernes ya está aplicado (si no, falta un dato que decide)
    dudoso = not al_dia
    podria = f"{punt} puntos sin {falta_c}, que podrían llevarla hasta {punt_max}"
    falta = lambda que: f"Falta {que}. Espera a que vuelva el dato."
    por_que = (f"un dato para saber si hay aviso de venta ({falta_av})" if aviso is None else f"saber si hay señal de compra ({podria})")
    completa = _COMPLETA if ga["fase"] != "normal" else ""
    cond = f" Si no tienes indexación o la mitad no llega a {_MIN}, nada."
    fo = []

    # --- Venta por el aviso
    t = "Venta por el aviso"
    if ve["fase"] == "vendida" and dudoso and not ve["hecha"] and not ve["anulada"] and v >= ve["segunda"]:
        fo.append((t, FALTA, falta(por_que) + f" Decide si se vende la otra mitad (la primera tocó el {f(ve['primera'])})."))
    elif ve["fase"] == "vendida" and ve["primera"] == v:
        fo.append((t, SI, f"Vende la mitad de la indexación y pásala a ANTIFRÁGIL.{completa} La otra mitad, el {f(ve['segunda'])}, si sigue el aviso.{cond}"))
    elif ve["fase"] == "vendida" and ve["hecha"] == v:
        fo.append((t, SI, f"Vende la otra mitad de la indexación y pásala a ANTIFRÁGIL: el aviso sigue {ESPERA} semanas después.{completa}"))
    elif ve["fase"] == "vendida" and ve["hecha"]:
        fo.append((t, NO, f"Nada nuevo. Las dos mitades salieron con los cierres del {f(ve['primera'])} y del {f(ve['hecha'])}: están en el registro."))
    elif ve["fase"] == "vendida" and ve["anulada"]:
        fo.append((t, NO, f"La primera mitad tocó el {f(ve['primera'])}. La otra no se vende: a las {ESPERA} semanas ya no había aviso."))
    elif ve["fase"] == "vendida":
        fo.append((t, MARCHA, f"La primera mitad salió con el cierre del {f(ve['primera'])} (registro). La otra, el {f(ve['segunda'])}, solo si ese viernes sigue el aviso (ahora "
                              f"{'no se puede saber' if dudoso else 'sigue' if vende else 'no sigue'})."))
    elif dudoso:
        fo.append((t, FALTA, falta(por_que)))
    elif aviso is None:
        fo.append((t, NO, f"No se puede saber si hay aviso (falta {falta_av}), pero la señal de compra ({punt} puntos) lo anularía."))
    elif aviso:
        fo.append((t, NO, f"Hay aviso, pero lo anula la señal de compra ({punt} puntos)."))
    else:
        fo.append((t, NO, _sin_aviso(sahm_t, d40_t)))

    # --- Recompra (solo si hubo venta)
    t = "Recompra"
    if ve["fase"] == "vendida":
        fo.append((t, FALTA, falta(f"saber si hay señal de compra ({podria})")) if compra is None else (t, NO, f"Empieza la primera semana con {COMPRA} puntos o más; ahora {punt}."))
    elif ve["fase"] == "recompra" or ve.get("fin") == v:
        k = ve.get("hechos", 3)
        que = ("Pasa un tercio de ANTIFRÁGIL a la indexación.", "Pasa otro tercio a la indexación (la mitad de lo que queda en ANTIFRÁGIL).", "Pasa el resto de ANTIFRÁGIL a la indexación.")[k - 1]
        sig = f" El siguiente, el {f(ve['tramos'][k])}." if k < 3 else " Después vuelve a mandar el ECY."
        if k < 3 and dudoso and v >= ve["tramos"][k]:
            fo.append((t, FALTA, falta(por_que) + f" Decide si se sigue con la recompra (van {k} tercios de 3)."))
        else:
            fo.append((t, SI, "Solo si vendiste por el aviso. " + que + sig) if k == 3 or ve["ultimo"] == v else (t, MARCHA, f"Van {k} de 3 tercios (el último, el {f(ve['ultimo'])}: está en el registro).{sig}"))

    # --- Paso de cada mes y aportación: lo que se ordenó el primer viernes de este mes; antes de ese viernes, lo que saldría con los datos de hoy
    pv, prox_r, ta = primer_viernes(hoy.year, hoy.month), proxima_revision(hoy), f"Aportación de {_A} €"
    fes = lambda d: " (festivo: la orden saldrá el siguiente día hábil)" if _festivo(d) else ""
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v in (m["viernes"], *m["fechas"].values()))        # lo segundo: se dio el último viernes del mes y hoy ya es el siguiente
    if hecho:
        paso, apor = _del_mes(m, est, hoy)
        fo.append(("Paso de cada mes", paso[0], paso[1] + f" El siguiente, el {f(prox_r)}{fes(prox_r)}."))
        prox = proxima_aportacion(hoy, despues=True)
        if apor and apor[0] != NO:
            fo.append((ta, apor[0], apor[1]))
        else:
            ya = est["adelantada"]
            if ya:
                prox = proxima_aportacion(pd.Timestamp(ya), despues=True)
            fo.append((ta, NO, (f"La del {f(ya)} ya está adelantada. " if ya else apor[1] + " " if apor else "") + f"La próxima, el {f(prox)}."))
    elif hoy > pv:                                  # el primer viernes ya cerró, pero faltaba un dato que lo decide
        que = "el ECY de Shiller" if al_dia else por_que
        fo.append(("Paso de cada mes", FALTA, falta(que)))
        if hoy.month in MESES and not est["adelantada"]:
            fo.append((ta, FALTA, falta(que)))
        elif not est["adelantada"] and compra is not False and situacion(ecy) in ("sin dato", "bolsa barata"):
            fo.append((ta, FALTA, falta(que) + f" Decide si se adelanta la del {f(proxima_aportacion(hoy))}."))
        else:
            prox = proxima_aportacion(pd.Timestamp(est["adelantada"]), despues=True) if est["adelantada"] else proxima_aportacion(hoy)
            fo.append((ta, NO, (f"La del {f(est['adelantada'])} ya está adelantada. " if est["adelantada"] else "") + f"La próxima, el {f(prox)}."))
    else:
        fut = avanzar(est, pv, aviso, compra, punt, ecy, punt_max)
        listo = bool(fut["mes"]) and fut["mes"]["mes"] == f"{hoy:%Y-%m}"
        paso, apor = _del_mes(fut["mes"], fut, pv) if listo else (None, None)
        limpia = lambda x: x.split(" Tocaba el ")[0].rstrip(".")
        fo.append(("Paso de cada mes", NO, f"Se mira el {f(pv)}{fes(pv)}." + (f" Con los datos de hoy: {limpia(paso[1])[0].lower()}{limpia(paso[1])[1:]}." if listo else " Hoy falta un dato para saber qué saldría.")))
        if hoy.month in MESES and not (listo and fut["mes"]["aportacion"] == "ya"):
            fo.append((ta, NO, f"Toca el {f(pv)}." + (f" Con los datos de hoy, {limpia(apor[1])[0].lower()}{limpia(apor[1])[1:]}." if listo else "")))
        else:
            prox = proxima_aportacion(hoy) if not est["adelantada"] else proxima_aportacion(pd.Timestamp(est["adelantada"]), despues=True)
            fo.append((ta, NO, (f"La del {f(est['adelantada'])} ya está adelantada. " if est["adelantada"] else "") + f"La próxima, el {f(prox)}."
                       + (f" Con los datos de hoy se adelantaría el {f(pv)}." if listo and fut["mes"]["aportacion"] == "adelanto" else "")))

    # --- Gamma Global (solo si hay o hubo un chollazo)
    t = "Gamma Global"
    seg = f"si el ECY sigue por encima de {_B} y la puntuación en {COMPRA} o más"
    sin_g = (ga.get("semana") != v and (ga["fase"] == "normal" or ga["fase"] == "vendida" and ga["bajo2"])                                 # no se puede saber si hay chollazo
             and punt_max >= CHOLLAZO and (ecy is None or ecy > ECY_BARATA and punt < CHOLLAZO))
    sin_r = (ga["fase"] == "vendida" and compra is not True and (ecy is None or ecy < ECY_GAMMA)         # ni si toca un sexto de recuperarla
             and (hoy > pv and not hecho or hecho and "gamma" in m["falta"]))
    if ga["fase"] == "mitad" and ga["primera"] == v:
        fo.append((t, SI, f"Chollazo: pasa la mitad a la indexación. La otra mitad, el {f(ga['segunda'])}, {seg}."))
    elif ga["fase"] == "mitad" and v >= ga["segunda"]:
        fo.append((t, FALTA, falta(f"un dato para saber si toca pasar la otra mitad ({seg})")))
    elif ga["fase"] == "mitad":
        fo.append((t, MARCHA, f"La primera mitad salió con el cierre del {f(ga['primera'])} (registro). La otra, el {f(ga['segunda'])}, {seg}."))
    elif ga["fase"] == "vendida" and ga.get("hecha") == v:
        fo.append((t, SI, "Chollazo: pasa la otra mitad a la indexación."))
    elif sin_g:
        fo.append((t, FALTA, falta(f"saber si hay chollazo ({podria if ecy is not None else 'falta el ECY'})")))
    elif sin_r:
        fo.append((t, FALTA, falta(f"{'el ECY de Shiller' if ecy is None else por_que}") + " Decide si toca un sexto para recuperarla."))
    elif hecho and m["gamma"]:
        d_g = m["fechas"].get("gamma", m["viernes"])
        que = "lo que le falte" if m["gamma"] == PARTES else f"1/{PARTES} de lo que le faltaba al empezar"
        fo.append((t, MIRA, f"Si no se ha completado desde el chollazo, pasa de la indexación {que} para su {FIJO_GAMMA} % ({m['gamma']}.º de {PARTES}). Tocaba el {f(d_g)}.")
                  if (hoy - pd.Timestamp(d_g)).days <= 7 else (t, NO, f"Nada nuevo. Lo de este mes salió con el cierre del {f(d_g)}: está en el registro."))
    elif ga["fase"] == "vendida":
        fo.append((t, NO, f"Se vendió en el chollazo del {f(ga['primera'])}. Se recupera con el ECY por debajo de {_G}."))

    # --- Tercio, parte especulativa y fondo
    if hecho and 0 <= (hoy - pd.Timestamp(m["viernes"])).days <= 7:          # se mira el primer viernes de cada mes; el resto del mes lo recuerda la nota de la web
        fo.append(("Tope de Tercio", MIRA, f"Si pesa el {TOPE_TERCIO} % o más del total, véndelo hasta el {FIJO} %, {'a la indexación' if m['entra'] else 'a ANTIFRÁGIL'}. No cuenta mientras estés "
                                           "pasando el sobrante del principio."))
    if capitulacion:
        fo.append(("Parte especulativa", SI, "Señal de rebote de 1 a 3 meses (capitulación a corto)."))
    if any("a la indexación" in x[2] and x[1] not in (NO, FALTA) for x in fo):
        fo.append(("Fondo de indexación", {"caro": "ACWI", "barato": "S&P 500"}.get(dolar, FALTA),
                   f"Dólar {dolar}: {FONDO_ACWI if dolar == 'caro' else FONDO_SP}." if dolar else falta("el índice del dólar (DXY)")))
    orden = {SI: 0, FALTA: 2, MARCHA: 3, MIRA: 4, NO: 5}
    return comprobar(sorted(fo, key=lambda x: orden.get(x[1], 1)))


def comprobar(toca):
    """Última barrera: órdenes repetidas, opuestas o con huecos no salen (error: «NO SE PUEDE DECIDIR HOY»)."""
    ya = [a for a, _, _ in toca]
    if len(set(ya)) != len(ya):
        raise ValueError("hay dos órdenes para lo mismo")
    hoy = {a: c for a, b, c in toca if b == SI}
    if "Venta por el aviso" in hoy and any("a la indexación" in c.split(".")[0] and "de la indexación" not in c.split(".")[0] for a, c in hoy.items() if a != "Venta por el aviso"):
        raise ValueError("hay una orden de vender y otra de comprar indexación")
    for a, b, c in toca:
        if b not in (SI, FALTA, MARCHA, MIRA, NO, "ACWI", "S&P 500") or re.search(r"\bNone\b|\bnan\b|\{|\}|  |\.\.", c):
            raise ValueError(f"orden con huecos: {a}")
    return toca


# ---------------------------------------------------------------- plan manual (docs/manual.html)
_MANUAL_PUNTOS = {
    "Salidas de fondos (Fed)": "BOGZ1FA653064100Q + BOGZ1FA563064100Q, dividido entre 4.000: {umbral} mil M$ o menos en el último trimestre (sube con la inflación)",
    "Estrés de crédito extremo": "BAA10Y más alto que hace 13 semanas y VIX por encima del VIX3M",
    "Precio cerca de su media de 200 semanas": "S&P 500 a menos de un 5 % por encima, o por debajo (reciente)",
    "Crédito girando a la baja desde un pico": "BAA10Y subió un 40 % o más sobre su mínimo de un año, ya ha bajado un 15 % desde ese pico y su media de 4 semanas "
                                               "está bajo la de 13 (reciente)",
    "Liquidez": "En 13 semanas sube WALCL − WTREGEN − RRPONTSYD (este último, por 1.000) y baja NFCI",
    "Capitulación a largo": "No se puede calcular a mano: déjala en 0",
    "VIX vuelve a contango": "Tras estar por encima del VIX3M, dos viernes seguidos por debajo de 0,95 veces (reciente)",
    "Confirmación (S&P 500 sobre su media de 40 sem.)": "S&P 500 por encima de su media de 40 semanas"}
_MANUAL_CSS = """:root{--t:#1b2a3a;--s:#51637a;--b:#cfd9e6;--a:#2f6fdb;--f:#eef4fb}
*{box-sizing:border-box}body{margin:0 auto;max-width:820px;padding:18px 16px 40px;color:var(--t);background:#fff;font:15.5px/1.42 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
h1{font-size:1.5em;margin:0 0 2px}h2{font-size:1.08em;margin:14px 0 4px;color:#1f4f9e;border-bottom:1px solid var(--b);padding-bottom:3px}
p{margin:4px 0}ul{margin:4px 0;padding-left:21px}li{margin:2.5px 0}a{color:var(--a)}.n{color:var(--s);font-size:.9em}
.c{background:var(--f);border-left:4px solid var(--a);border-radius:6px;padding:7px 11px;margin:8px 0}
table{border-collapse:collapse;width:100%;font-size:.94em}th,td{border-bottom:1px solid var(--b);padding:4px 7px;text-align:left;vertical-align:top}th{color:var(--s);font-weight:600}td.p{text-align:right;font-weight:700;white-space:nowrap}
.tb{overflow-x:auto}.fuentes td:nth-child(1){width:19%}.fuentes td:nth-child(2){width:40%}.puntos td:nth-child(1){width:32%}
@media print{@page{size:A4;margin:10mm 12mm}body{font-size:9.7pt;line-height:1.27;padding:0;max-width:none}h1{font-size:14pt}h2{margin:7px 0 2px;break-after:avoid}li,tr{break-inside:avoid}li{margin:1.5px 0}p,ul{margin:3px 0}th,td{padding:2.5px 6px}a{color:inherit}}
@media(max-width:600px){.fuentes tr{display:block;border-bottom:1px solid var(--b);padding:5px 0}.fuentes tr:first-child{display:none}.fuentes td{display:block;border:0;padding:1px 0}}"""


def manual_html(umbral_salidas=None, dolar=None):
    """El plan manual completo, con las mismas reglas que la web. umbral_salidas (mil M$) y dolar: los de la última actualización."""
    fuentes = [
        ("**ECY**", '<a href="https://shillerdata.com/">shillerdata.com</a>, archivo «ie_data», columna Excess CAPE Yield (0,0096 = 0,96)',
         f"Más de {_B}, barata · de {_MC} a {_B}, cara · menos de {_MC}, muy cara"),
        ("**Regla de Sahm**", '<a href="https://fred.stlouisfed.org/series/SAHMREALTIME">fred.stlouisfed.org/series/SAHMREALTIME</a>', f"Alarma con {u(SAHM)} o más"),
        ("**S&P 500 y su media de 40 semanas**", "TradingView u otra gráfica: SPX, velas semanales, media simple de 40", "Alarma si el cierre del viernes queda por debajo"),
        ("**Dólar (DXY)**", "La misma gráfica: DXY, velas mensuales, media simple de 120",
         f"Último cierre de mes: {n(100 * DOLAR, 0)} % o más por encima, caro; {n(100 * DOLAR, 0)} % o más por debajo, barato; entre medias, como estaba"
         + (f" (última lectura de la web: {dolar})" if dolar else ""))]
    um = f"−{n(umbral_salidas, 0)}" if umbral_salidas else "−26"
    s = ['<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><meta name="robots" content="noindex, nofollow, noarchive, nosnippet">'
         '<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Plan manual del diagnosticador</title>\n<style>\n' + _MANUAL_CSS + '\n</style></head><body>',
         f'<h1>Plan manual</h1>\n<p class="n">Para seguir la estrategia si la web del diagnosticador deja de funcionar. Reglas a {FECHA_REGLAS}. Imprímelo o guárdalo en PDF.</p>',
         '<h2>Qué mirar</h2>\n<div class="tb"><table class="fuentes"><tr><th>Dato</th><th>Dónde</th><th>Cómo se lee</th></tr>'
         + "".join(f"<tr><td>{_html(a)}</td><td>{b}</td><td>{_html(c)}</td></tr>" for a, b, c in fuentes) + '</table></div>',
         '<p class="n">ECY sin Shiller: 100 ÷ CAPE − (interés del bono de EE. UU. a 10 años − inflación media anual de los últimos 10 años). El CAPE sale en multpl.com/shiller-pe.</p>']
    for tit, puntos in REGLAS:
        if tit.startswith("1 "):                 # el punto 1 habla de la web: aquí sobra lo del sábado
            puntos = puntos[:2]
        puntos = [x for x in puntos if not x.startswith("Ejemplo")]
        s.append(f"<h2>{_html(tit)}</h2>\n<ul>" + "".join(f"<li>{_html(p)}</li>" for p in puntos) + "</ul>")
    s.append('<h2>La puntuación de compra, a mano</h2>\n<p>Suma los puntos de cada señal que se cumpla. Las series están en <a href="https://fred.stlouisfed.org/">fred.stlouisfed.org</a>, '
             'buscando el código. «Reciente» = se ha cumplido en alguna de las últimas 13 semanas.</p>\n<div class="tb"><table class="puntos"><tr><th>Señal</th><th>Se cumple si…</th><th>Puntos</th></tr>'
             + "".join(f'<tr><td>{_html(k)}</td><td>{_html(_MANUAL_PUNTOS[k].format(umbral=um))}</td><td class="p">{p}</td></tr>' for k, p in PESOS.items()) + '</table></div>')
    cap = PESOS["Capitulación a largo"]
    s.append(f'<p>Si te salen entre {COMPRA - cap} y {COMPRA - 1}, la capitulación podría llevarte a {COMPRA}: no lo des por seguro en ningún sentido y espera.</p>')
    s.append('<p><b>Si un fondo desaparece</b>, busca otro que haga lo mismo; las reglas no cambian.</p>')
    s.append('<p class="n">El código, los datos guardados y la guía para reconstruir la web están en github.com/PabloJaca89/diagnosticador. Este documento recoge las reglas del autor de la web; '
             'no es asesoramiento financiero.</p>\n</body></html>\n')
    return "\n".join(s)
