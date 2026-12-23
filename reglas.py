"""REGLAS DE LA ESTRATEGIA (22-12-2026): el ÚNICO sitio donde están escritas.

De aquí salen «QUÉ TOCA AHORA», INSTRUCCIONES, DUDAS DE HOY, el resumen en texto y el plan manual (docs/manual.html se rehace solo).
Para cambiar una regla se cambia aquí, y en ningún otro archivo: los umbrales son las constantes de abajo y los textos las usan.

Desde el 23-12-2026, una sola revisión al mes (estudio: sonda/op_ajuste_estudio.py y op_vuelta.py de la rama prueba-supervision). También guarda en qué
punto está la estrategia (datos/estrategia.json): si hubo aviso, qué parte de la venta o de la vuelta toca, en qué mes del paso va… Así la web da la orden
que toca, y no todas las posibles.
"""
import html
import json
import os
import re

import pandas as pd
from dateutil.easter import easter

FECHA_REGLAS = "23-12-2026"

# ---------------------------------------------------------------- umbrales
ECY_BARATA, ECY_MUY_CARA = 2.5, 1.5
COMPRA = 40                              # puntos
SAHM = 0.5
PARTES, VUELTA = 6, 3                    # meses del paso por el ECY; meses de la vuelta tras un aviso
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
_B, _MC = u(ECY_BARATA), u(ECY_MUY_CARA)
_A, _MIN = n(APORTACION, 0), f"{n(MINIMO, 0)} €"
REGLAS = [
    ("Qué es cada cosa", [
        "**Indexación:** los fondos del S&P 500 y del ACWI, juntos. Las reglas la tratan como un solo bloque.",
        f"**ANTIFRÁGIL:** {COMPOSICION}.",
        f"**Bloque fijo:** {TERCIO}, {FIJO} % del total al empezar, y {GAMMA}, {FIJO_GAMMA} %.",
        "**ECY:** ventaja que ofrece la bolsa de EE. UU. sobre el bono a 10 años, según el CAPE de Shiller. Dice si la bolsa está barata, cara o muy cara (punto 2).",
        "**Aviso de venta:** regla de Sahm (el paro de EE. UU. sube) en " + u(SAHM) + " o más y S&P 500 por debajo de su media de 40 semanas, las dos cosas a la vez.",
        f"**Señal de compra:** {COMPRA} puntos o más en la puntuación, de 0 a 100, que suma las señales de suelo que se cumplen. Anula el aviso de venta.",
        "**Vuelta:** devolver a la indexación, después de una venta por el aviso, el dinero que salió (punto 4)."]),
    ("1 · Cuándo se mira", [
        "**Un solo día al mes: el primer viernes, con su cierre.** Lo que pase entre medias no cuenta.",
        "Si ese día falta un dato que decide, se mira el primer viernes en que vuelva.",
        "La web lo enseña el sábado: decide con esa actualización y da las órdenes el lunes. Hacerlo una o dos semanas después no empeoró el resultado de 1998 a 2026.",
        "Cada orden sale durante una semana. Después queda en el REGISTRO DE ÓRDENES, que dice si sigue en pie con los datos de hoy."]),
    ("2 · Paso de cada mes, según el ECY", [
        f"**Bolsa barata** (ECY por encima de {_B}): ANTIFRÁGIL pasa a la indexación, 1/{PARTES} al mes.",
        f"**Bolsa cara** (de {_MC} a {_B}): todo se queda como está.",
        f"**Bolsa muy cara** (por debajo de {_MC}): la indexación pasa a ANTIFRÁGIL, 1/{PARTES} al mes. Con señal de compra, no.",
        f"**Cuánto es 1/{PARTES}:** la sexta parte de lo que había el mes en que empezó el paso, todos los meses lo mismo; el sexto mes, todo lo que quede. Si el "
        "ECY sale de su tramo, el paso se pausa y lo ya pasado no se deshace.",
        "Con aviso de venta, o vendido por un aviso y sin haber terminado la vuelta, el ECY no cuenta."]),
    ("3 · Venta por el aviso", [
        "**El primer mes con aviso,** vende la mitad de la indexación y pásala a ANTIFRÁGIL, con cualquier ECY.",
        "**El segundo mes con aviso,** aunque no sea seguido, vende el resto.",
        f"Si la mitad no llega a {_MIN}, se vende toda de una vez. Si toda no llega, o no tienes, nada: el ECY vuelve a contar al irse el aviso.",
        "Mientras haya aviso no entra dinero en la indexación. ANTIFRÁGIL, Tercio y Gamma Global no se venden."]),
    ("4 · Vuelta, solo después de una venta", [
        f"Empieza el primer mes sin aviso en que el S&P 500 esté **por encima de su media de 40 semanas o haya {COMPRA} puntos o más**, lo que llegue antes.",
        f"Son **{VUELTA} meses:** el primero, 1/3; el segundo, la mitad de lo que quede; el tercero, todo. Un mes en que no se cumpla ninguna de las dos cosas, se espera.",
        "**Con bolsa barata** vuelve todo ANTIFRÁGIL. **Con bolsa cara,** solo lo que vendiste por el aviso. **Con bolsa muy cara,** nada: la vuelta se termina y manda el ECY.",
        "Si salta otra vez el aviso, la vuelta se corta y se vende como en el punto 3, desde el principio. Al terminar, vuelve a mandar el ECY."]),
    ("5 · Aportaciones", [
        f"**{_A} €** el primer viernes de {_MES[MESES[0]]} y **{_A} €** el primer viernes de {_MES[MESES[1]]}.",
        "Con bolsa barata, a la indexación, salvo con aviso de venta o mientras esperas la vuelta. Si no, enteros al bloque de ANTIFRÁGIL que menos pese."]),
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
        f"El {FIJO} % de Tercio y el {FIJO_GAMMA} % de Gamma Global son el tamaño inicial: no reciben aportaciones y no se mueven con el ECY ni el aviso. Gamma Global no se toca.",
        f"**Tope de Tercio:** solo se vende si llega al {TOPE_TERCIO} % del total, y entonces hasta el {FIJO} %, de una vez: a la indexación cuando las aportaciones vayan a ella "
        f"(punto 5); si no, a ANTIFRÁGIL. Si baja del {FIJO} %, no se hace nada: ni se vende ni se completa."]),
    ("9 · Siempre", [
        f"Ningún movimiento de menos de {_MIN}: se deja para el mes siguiente y se suma. Cuenta el total, no cada fondo. Las aportaciones no tienen mínimo.",
        "Con señal de compra nunca se vende indexación, por ningún motivo.",
        "Si falta un dato que decide, no se mueve nada hasta tenerlo."]),
]

# Resultado de estas mismas reglas en el pasado (pruebas/simulacion.py, 23-12-2026, datos hasta el 04-12-2026; en euros, semana a semana, 10.000 € al empezar
# y 1.000 € en marzo y en octubre; 0,1 % de coste por movimiento). (inicio, reglas: % anual, peor caída; S&P 500 sin vender: % anual, peor caída)
# Siguiendo al pie de la letra las órdenes de la web sale lo mismo. Si cambia una regla, pruebas/prueba_ordenes.py obliga a repetir esta tabla.
PASADO = [("1998", 12.5, -30.4, 8.8, -64.2), ("2003", 13.3, -30.3, 10.6, -51.1), ("2009", 14.3, -30.0, 15.6, -30.8),
          ("2012", 13.8, -29.7, 15.3, -30.8), ("2015", 11.7, -29.2, 13.8, -30.8)]
PASADO_NOTAS = [
    "En euros y hasta el 04-12-2026, con 10.000 € al empezar, todo en el bloque fijo y ANTIFRÁGIL, y las aportaciones de marzo y octubre.",
    "**La ventaja sale de dos crisis**, 2000–02 y 2008. Empezando después, comprar y mantener el S&P 500 rindió más, con una caída parecida.",
    "**En una caída rápida no protege:** la peor es la de marzo de 2020, con lo de ANTIFRÁGIL ya en la indexación.",
    "**De 1960 a 1997**, años que no se usaron para elegir las reglas, rindieron un 8,4 % anual frente al 11,6 % del S&P 500, con una peor caída del −31 % frente al −46 % (en dólares, "
    "con datos mensuales, letras en lugar de ANTIFRÁGIL y sin la puntuación, que no existe antes de 1998).",
    "**Sin comprobar:** desde 1998 todas las vueltas fueron con bolsa barata. Volver con bolsa cara no ha pasado nunca.",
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
INICIO = {"semana": None, "venta": {"fase": "normal"}, "paso": None, "debe": 0, "mes": None, "historial": []}
# Solo lo que se ha ordenado: la web no sabe, ni apunta, qué tiene el autor (eso se escribe en el simulador y no sale de su navegador).
# venta: fase «normal», «vendida» (partes: 1 o 2; se espera la vuelta) o «vuelta» (hechas: meses de la vuelta ya ordenados); primera: el viernes de la primera parte
# paso: el de cada mes por el ECY {"dir": "sube" o "baja", "van": de 6} · mes: la última revisión, con lo que ordenó
# debe: aportaciones que no se pudieron ordenar en su fecha por falta de datos (una por mes hasta ponerse al día)
# historial: cada orden dada, [viernes en que se da, tipo, orden, fecha que le corresponde]. De ahí sale el REGISTRO DE ÓRDENES (registro.py)
_copia = lambda x: json.loads(json.dumps(x))
VERSION = 3                                         # al cambiar lo que se apunta, uno más: la libreta guardada se rehace con sus mismos datos de mercado


def libreta_nueva():
    return {"version": VERSION, "entradas": [], "inicio": _copia(INICIO), "estado": _copia(INICIO)}


def rehacer(lib):
    """El estado que sale de repetir todas las entradas de la libreta."""
    est = _copia(lib["inicio"])
    for x in lib["entradas"]:
        est = avanzar(est, *x)
    return est


def _al_dia(lib):
    """Una libreta de una versión anterior: las órdenes se rehacen con los mismos datos de mercado. (La primera llevaba apuntado si el autor tenía indexación: se quita.
    Hasta la segunda no se apuntaba si el S&P 500 estaba sobre su media: queda como «sin dato», que solo cuenta después de una venta.)"""
    if lib.get("version") == VERSION:
        return lib
    lib = {"version": VERSION, "entradas": [[*x, None][:7] for x in lib["entradas"] if x[1] != "corrige"], "inicio": _copia(INICIO)}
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
    v, aviso, compra, punt, ecy, punt_max, sobre = datos
    datos = (v, si_no(aviso), si_no(compra), int(punt), None if ecy is None else float(ecy), int(punt_max), si_no(sobre))
    est = avanzar(lib["estado"], *datos)
    if est != lib["estado"]:
        lib["entradas"].append([f"{pd.Timestamp(datos[0]):%Y-%m-%d}", *datos[1:]])
        lib["estado"] = est
    return lib


def _sexto(paso, van):
    todo = van == PARTES
    if paso == "sube":
        que = "todo lo que quede en ANTIFRÁGIL, a la indexación" if todo else f"1/{PARTES} de ANTIFRÁGIL a la indexación"
    else:
        que = "toda la indexación que quede, a ANTIFRÁGIL" if todo else f"1/{PARTES} de la indexación a ANTIFRÁGIL"
    return f"{que} ({van}.º de {PARTES})"


def _vuelta(k, sit):
    de = "ANTIFRÁGIL" if sit == "bolsa barata" else "lo que vendiste por el aviso"
    queda = "lo que quede en ANTIFRÁGIL" if sit == "bolsa barata" else "lo que vendiste por el aviso y aún no ha vuelto"
    return f"{('1/3 de ' + de, 'la mitad de ' + queda, 'todo ' + queda)[k - 1]}, a la indexación ({k}.º de {VUELTA})"


SITUACIONES = ("bolsa barata", "bolsa cara", "bolsa muy cara")


def _decide(est, aviso, compra, sobre, sit):
    """La revisión de un mes con todos los datos: qué se ordena y cómo queda la estrategia. Aquí está toda la regla (puntos 2 a 5)."""
    ve, paso = _copia(est["venta"]), _copia(est["paso"])
    r = {"vende": bool(aviso and not compra), "venta": None, "vuelta": None, "paso": None, "van": None}
    if r["vende"]:                                                   # 3. Venta
        paso = None
        if ve["fase"] != "vendida":                                  # la primera vez, o cortando una vuelta
            r["venta"], ve = "mitad", {"fase": "vendida", "partes": 1}
        elif ve["partes"] == 1:
            r["venta"], ve["partes"] = "resto", 2
    elif ve["fase"] != "normal":                                     # 4. Vuelta
        if sit == "bolsa muy cara":
            ve = {"fase": "normal"}
        elif sobre or compra:
            k = r["vuelta"] = ve.get("hechas", 0) + 1
            ve = {**ve, "fase": "vuelta", "hechas": k}
            if k == VUELTA:                                          # con bolsa barata está todo en la indexación: no quedan pasos que dar
                ve, paso = {"fase": "normal"}, {"dir": "sube", "van": PARTES} if sit == "bolsa barata" else None
    r["cuenta"] = not r["vende"] and ve["fase"] == "normal" and not r["vuelta"]
    r["entra"] = sit == "bolsa barata" and (r["cuenta"] or bool(r["vuelta"]))
    if r["cuenta"] and paso and paso["van"] == PARTES and sit != {"sube": "bolsa barata", "baja": "bolsa muy cara"}[paso["dir"]]:
        paso = None                                                  # la serie terminó y el ECY ha salido de su tramo: la próxima vez empieza otra
    d = "sube" if sit == "bolsa barata" else "baja" if sit == "bolsa muy cara" and not compra else None
    if r["cuenta"] and d:                                            # 2. Paso de cada mes
        paso = paso if paso and paso["dir"] == d else {"dir": d, "van": 0}
        if paso["van"] < PARTES:
            paso["van"] += 1
            r["paso"], r["van"] = d, paso["van"]
    return r, ve, paso


def _posibles(est, aviso, compra, sobre, ecy):
    """Todo lo que podría salir: con cada dato que falta se prueban todos sus valores. {(aviso, compra, sobre, situación): resultado}"""
    si_no = lambda x: (True, False) if x is None else (bool(x),)
    return {(a, c, s, z): _decide(est, a, c, s, z) for a in si_no(aviso) for c in si_no(compra) for s in si_no(sobre) if not (a and s)
            for z in (SITUACIONES if ecy is None else (situacion(ecy),))}


def _unico(res):
    """El resultado, si es el mismo con cualquier valor de lo que falta; si no, None: no se puede decidir."""
    x = list(res.values())
    return x[0] if x and all(y == x[0] for y in x) else None


def _faltan(res):
    """Cuáles de los datos que faltan cambian el resultado: posiciones de (aviso, compra, sobre, situación)."""
    return [i for i in range(4) if any(a[:i] + a[i + 1:] == b[:i] + b[i + 1:] and res[a] != res[b] for a in res for b in res)] or [i for i in range(4) if len({a[i] for a in res}) > 1]


def avanzar(est, viernes, aviso, compra, punt, ecy, punt_max=None, sobre=None):
    """Aplica al estado el viernes que se acaba de cerrar. aviso (sin mirar la compra), compra y sobre (S&P 500 sobre su media de 40 semanas): True, False o
    None (no se puede saber). Solo hace algo el primer viernes de mes, o el primero en que estén los datos que deciden."""
    est = _copia(est)
    v = pd.Timestamp(viernes).normalize()
    hoy, mes, m = f"{v:%Y-%m-%d}", f"{v:%Y-%m}", est["mes"]
    if est["semana"] and hoy < est["semana"]:
        return est
    est["semana"] = hoy
    sale = None if m and m["mes"] == mes else _unico(_posibles(est, aviso, compra, sobre, ecy))
    if sale is None:
        return est
    r, ve, paso = sale
    d = hoy if m else f"{primer_viernes(v.year, v.month):%Y-%m-%d}"         # la primera vez que se usa la libreta, el mes ya puede estar empezado
    sin_mirar = pd.period_range(pd.Period(m["mes"], "M") + 1, pd.Period(mes, "M")) if m else [v]        # si un mes entero faltó un dato, su aportación se da ahora
    previa, est["paso"] = est["venta"], paso
    est["venta"] = {**ve, "primera": d if r["venta"] == "mitad" else previa.get("primera")} if ve["fase"] != "normal" else ve
    est["debe"] += sum(x.month in MESES for x in sin_mirar)
    m = est["mes"] = {"mes": mes, "viernes": d, "ecy": ecy, "situacion": None if ecy is None else situacion(ecy), "compra": compra, "aviso": aviso, "sobre": sobre, "punt": int(punt), **r,
                      "previa": previa, "aportacion": None}
    apunta = lambda tipo, t: est["historial"].append([hoy, tipo, t, d])
    if r["venta"]:
        apunta("venta1" if r["venta"] == "mitad" else "venta2", f"Aviso de venta: vende {'la mitad' if r['venta'] == 'mitad' else 'el resto'} de la indexación y pasa el dinero a ANTIFRÁGIL")
    if r["vuelta"]:
        apunta("vuelta", f"Vuelta: {_vuelta(r['vuelta'], m['situacion'])}")
    if r["paso"]:
        apunta(r["paso"], f"Bolsa {'barata' if r['paso'] == 'sube' else 'muy cara'}: {_sexto(r['paso'], r['van'])}")
    if est["debe"]:
        m["aportacion"], est["debe"] = "indexación" if r["entra"] else "ANTIFRÁGIL", est["debe"] - 1
        apunta("aportacion", f"Aportación de {_A} €: " + ("a la indexación" if r["entra"] else "al bloque de ANTIFRÁGIL que menos pese"))
    est["historial"] = est["historial"][-300:]
    return est


# ---------------------------------------------------------------- qué toca ahora
SI, FALTA, MIRA, NO = "SÍ", "NO SE PUEDE DECIDIR HOY", "COMPRUÉBALO", "NO"
_NADA = " Si no vendiste nada por el aviso, para ti sí cuenta: rellena el simulador."
_VENTA, _VUELTA, _PASO, _APOR = "Venta por el aviso", "Vuelta a la indexación", "Paso de cada mes", f"Aportación de {_A} €"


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


def _filas(m, est):
    """Lo que dice una revisión mensual ya decidida: {fila: (¿es una orden?, texto)}. est: cómo queda la estrategia."""
    sit, prox = m["situacion"], f(proxima_revision(pd.Timestamp(m["viernes"]) + pd.Timedelta(days=1)))
    o = {}
    if m["venta"] == "mitad":
        o[_VENTA] = (True, f"Vende la mitad de la indexación y pásala a ANTIFRÁGIL. Si la mitad no llega a {_MIN}, véndela toda; si toda no llega, o no tienes, nada. El {prox}, si hay aviso, el resto.")
    elif m["venta"] == "resto":
        o[_VENTA] = (True, "Vende el resto de la indexación y pásalo a ANTIFRÁGIL: es el segundo mes con aviso. Si no te queda, nada.")
    else:
        o[_VENTA] = (False, "Sigue el aviso, y las dos partes de la venta ya se ordenaron: están en el registro." if m["vende"] else "")
    if m["vuelta"]:
        t, por = _vuelta(m["vuelta"], sit), " y ".join(x for x, y in (("el S&P 500 está por encima de su media de 40 semanas", m["sobre"]), (f"hay {m['punt']} puntos", m["compra"])) if y)
        o[_VUELTA] = (True, f"Solo si vendiste por el aviso. Pasa {t}: {por}.")
    elif est["venta"]["fase"] != "normal":
        o[_VUELTA] = (False, f"Empieza cuando, sin aviso de venta, el S&P 500 supere su media de 40 semanas o haya {COMPRA} puntos." if not est["venta"].get("hechas") else
                      f"Van {est['venta']['hechas']} de {VUELTA} meses. Este mes se espera: el S&P 500 no está por encima de su media de 40 semanas ni hay {COMPRA} puntos.")
    elif m["previa"]["fase"] != "normal":
        o[_VUELTA] = (False, "Con la bolsa muy cara no se vuelve: manda el ECY.")
    resto = f" y los {PARTES} pasos ya están dados. Si algo se quedó sin pasar por no llegar a {_MIN}, pásalo cuando llegue."
    if m["paso"]:
        o[_PASO] = (True, f"Bolsa {'barata' if m['paso'] == 'sube' else 'muy cara'}: {_sexto(m['paso'], m['van'])}." + ("" if m["paso"] == "sube" else " Si no tienes indexación, nada."))
    elif m["vende"]:
        o[_PASO] = (False, "Con aviso de venta, el ECY no cuenta.")
    elif not m["cuenta"]:
        o[_PASO] = (False, "El ECY no cuenta hasta terminar la vuelta." + _NADA)
    elif sit == "bolsa barata":
        o[_PASO] = (False, "Bolsa barata," + resto)
    elif sit == "bolsa muy cara" and m["compra"]:
        o[_PASO] = (False, "Bolsa muy cara, pero con señal de compra no se vende indexación.")
    elif sit == "bolsa muy cara":
        o[_PASO] = (False, "Bolsa muy cara," + resto)
    else:
        p = est["paso"]
        o[_PASO] = (False, "Bolsa cara: todo se queda como está." + (f" El paso empezado queda en pausa ({p['van']} de {PARTES})." if p else ""))
    if m["aportacion"]:
        espera = sit == "bolsa barata" and not m["entra"] and not m["vende"]
        o[_APOR] = (True, "A la indexación." if m["aportacion"] == "indexación" else "Al bloque de ANTIFRÁGIL que menos pese" + (" (a la indexación si no vendiste nada por el aviso)." if espera else "."))
    return o


def que_toca(hoy, viernes, ecy, punt, punt_max, compra, falta_c, aviso, falta_av, sahm_t, d40_t, dolar, est, capitulacion=False, sobre=None):
    """Lo que toca con los datos de hoy: [(qué, estado, explicación)]. Solo salen las filas que hoy pueden aplicarse.
    viernes: el último cerrado. compra, aviso y sobre: True, False o None (no se puede saber). dolar: 'caro', 'barato' o None. est: el «estado» de la libreta, ya avanzado."""
    hoy, v, m = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}", est["mes"]
    pv = primer_viernes(hoy.year, hoy.month)
    fes = lambda d: f"{f(d)}{' (festivo: la orden saldrá el siguiente día hábil)' if _festivo(d) else ''}"
    baja = lambda t: (t[0].lower() + t[1:]).rstrip(".")
    podria = f"saber si hay señal de compra ({punt} puntos sin {falta_c}, que podrían llevarla hasta {punt_max})"
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])        # lo segundo: se decidió el último viernes del mes y hoy ya es el siguiente
    prox_r = proxima_revision(hoy) if hecho or hoy <= pv else primer_viernes(*((hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)))
    prox_a = lambda d=hoy, despues=False: f"La próxima, el {fes(proxima_aportacion(d, despues))}."

    # --- cómo está hoy el aviso de venta: solo informa, porque decide el primer viernes
    if aviso is None and compra is not True:
        av_t = f"Hoy no se puede saber si hay aviso (falta {falta_av})."
    elif aviso and compra is None:
        av_t = f"Hay aviso, pero falta {podria}: con ella no se vende."
    elif compra and aviso is not False:
        av_t = f"{'Hay aviso' if aviso else f'No se puede saber si hay aviso (falta {falta_av})'}, pero lo anula la señal de compra ({punt} puntos)."
    elif aviso:
        av_t = "Hay aviso, pero solo cuenta el que haya el primer viernes de mes."
    else:
        av_t = _sin_aviso(sahm_t, d40_t)
    fo = []
    if hecho:                                       # la revisión de este mes ya está hecha: la orden sale durante su semana; después está en el registro
        d, filas = pd.Timestamp(m["viernes"]), _filas(m, est)
        reciente = (hoy - d).days <= 7
        for t in (_VENTA, _VUELTA, _PASO, _APOR):
            es, x = filas.get(t, (False, ""))
            if t == _APOR and not es:
                fo.append((t, NO, prox_a(despues=True)))
            elif es and reciente:
                fo.append((t, SI, f"{x} Tocaba el {f(d)}."))
            elif es:
                fo.append((t, NO, f"Nada nuevo. Lo de este mes salió con el cierre del {f(d)}: está en el registro." + (f" El siguiente, el {fes(prox_r)}." if t != _APOR else f" {prox_a(despues=True)}")))
            elif t == _VENTA:
                fo.append((t, NO, (x if m["vende"] and v == m["viernes"] else av_t) + f" Se mira el {fes(prox_r)}."))
            elif t in filas:
                fo.append((t, NO, x + f" El siguiente, el {fes(prox_r)}."))
        if reciente:
            fo.append(("Tope de Tercio", MIRA, f"Si pesa el {TOPE_TERCIO} % o más del total, véndelo hasta el {FIJO} %, {'a la indexación' if m['entra'] else 'a ANTIFRÁGIL'}."
                                               + (" (A la indexación si no vendiste nada por el aviso.)" if m["situacion"] == "bolsa barata" and not m["entra"] and not m["vende"] else "")))
    elif hoy > pv:                                  # el primer viernes ya cerró, pero falta un dato que decide
        res, mes = _posibles(est, aviso, compra, sobre, ecy), f"{hoy:%Y-%m}"
        que = " y ".join((falta_av, podria, "saber si el S&P 500 está por encima de su media de 40 semanas", "el ECY de Shiller")[i] for i in _faltan(res))
        ordena = {_VENTA: any(r["venta"] for r, _, _ in res.values()), _VUELTA: any(r["vuelta"] for r, _, _ in res.values()), _PASO: any(r["paso"] for r, _, _ in res.values()),
                  _APOR: hoy.month in MESES or bool(est["debe"])}
        for t in (_VENTA, _VUELTA, _PASO, _APOR):
            if ordena[t]:
                fo.append((t, FALTA, f"Falta {que}. Espera a que vuelva el dato: se decide el primer viernes en que esté."))
            elif t == _VENTA:
                fo.append((t, NO, av_t))
            elif t == _PASO:
                fo.append((t, NO, "Con los datos que hay, este mes no saldría."))
            elif t == _APOR:
                fo.append((t, NO, prox_a()))
    else:                                           # antes del primer viernes: lo que saldría con los datos de hoy
        fut = avanzar(est, pv, aviso, compra, punt, ecy, punt_max, sobre)
        listo = bool(fut["mes"]) and fut["mes"]["mes"] == f"{hoy:%Y-%m}"
        filas = _filas(fut["mes"], fut) if listo else {}
        for t in (_VENTA, _VUELTA, _PASO, _APOR):
            es, x = filas.get(t, (False, ""))
            if t == _APOR and hoy.month not in MESES and not es:
                fo.append((t, NO, prox_a()))
            elif t == _VUELTA and t not in filas and est["venta"]["fase"] == "normal":
                continue
            elif not listo:
                fo.append((t, NO, f"Se mira el {fes(pv)}. Hoy falta un dato para saber qué saldría."))
            elif t == _VENTA and not es:
                fo.append((t, NO, f"{av_t} Se mira el {fes(pv)}."))
            else:
                fo.append((t, NO, f"Se mira el {fes(pv)}. Con los datos de hoy: {baja(x)}."))
    if capitulacion:
        fo.append(("Parte especulativa", SI, "Señal de rebote de 1 a 3 meses (capitulación a corto)."))
    if any("a la indexación" in x[2] and x[1] in (SI, MIRA) for x in fo):
        fo.append(("Fondo de indexación", {"caro": "ACWI", "barato": "S&P 500"}.get(dolar, FALTA),
                   f"Dólar {dolar}: {FONDO_ACWI if dolar == 'caro' else FONDO_SP}." if dolar else "Falta el índice del dólar (DXY). Espera a que vuelva el dato."))
    orden = {SI: 0, FALTA: 2, MIRA: 4, NO: 5}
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
        if b not in (SI, FALTA, MIRA, NO, "ACWI", "S&P 500") or re.search(r"\bNone\b|\bnan\b|\{|\}|  |\.\.", c):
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
            puntos = puntos[:3]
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
