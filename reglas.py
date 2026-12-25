"""REGLAS DE LA ESTRATEGIA (22-12-2026): el ÚNICO sitio donde están escritas.

De aquí salen «QUÉ TOCA AHORA», INSTRUCCIONES, DUDAS DE HOY y el resumen en texto.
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

FECHA_REGLAS = "25-12-2026"

# ---------------------------------------------------------------- umbrales
ECY_BARATA, ECY_MUY_CARA = 2.5, 1.5
ECY_NO_VENDER = 5                        # por encima, la bolsa está tan barata que el aviso de venta no cuenta: da NO_VENDER puntos por sí solo
COMPRA, NO_VENDER = 60, 50               # puntos: desde COMPRA, compra fuerte; desde NO_VENDER, no se vende indexación
SAHM = 0.5
AMPLITUD, AMPLITUD_CAIDA = 20, 10         # hundimiento: % de empresas del S&P 500 sobre su media de 50 sesiones, y % que tiene que haber caído el índice desde su máximo de 252 sesiones
ESCALONES = ((85, 15),)                  # recuperación: % de empresas sobre su media de 50 sesiones, y sus puntos
HUND_SEMANAS, RECUP_SESIONES, RECUP_SEMANAS, CAP_SEMANAS = 26, 130, 8, 13        # cuánto cuenta un hundimiento; plazo para recuperarse; cuánto cuenta la recuperación; cuánto, la capitulación
INFLA, INFLA_MESES, INFLA_MIN = 2.5, 6, 3        # puntos que sube la inflación interanual de EE. UU., en cuántos meses, y el % que tiene que pasar
PARTES, VUELTA, TRAMOS = 6, 3, 3         # meses del paso por el ECY; de la vuelta tras un aviso; de la compra fuerte
MINIMO = 1001
APORTACION, MESES = 1000, (3, 10)
FIJO, FIJO_GAMMA, TOPE_TERCIO = 15, 5, 20               # % del total: Tercio, Gamma Global y tope de Tercio
DOLAR = 0.05                             # distancia a la media de 10 años

# Lo que puntúa: nombre en el panel -> puntos como mucho (tabla aprobada por el autor el 25-12-2026; estudio: claude/estudio-puntuacion-25-12-2026/estudio.md)
VALORACION, CONFIRMACION = "Valoración (ECY)", "Confirmación (tendencia o capitulación)"
HUNDIMIENTO, RECUPERACION = "Hundimiento de la bolsa", "Recuperación tras el hundimiento"
TENDENCIA, CAPITULACION = "Tendencia (S&P 500 sobre su media de 40 semanas)", "Capitulación a largo"
PESOS = {VALORACION: 50, HUNDIMIENTO: 15, RECUPERACION: 15, CONFIRMACION: 20}
VALOR = (0, 10, 15, 50)                  # puntos de la valoración: muy cara, cara, barata y muy barata (ECY por encima de ECY_NO_VENDER)
SUELO = (HUNDIMIENTO, RECUPERACION, TENDENCIA, CAPITULACION)          # suelo completo: hundimiento, recuperación y, además, tendencia o capitulación
# Señales que se siguen calculando dos veces y enseñando, pero no dan puntos: quitarlas no cambiaba ninguna orden desde 1998
CONSULTA = ("Salidas de fondos (Fed)", "Precio cerca de su media de 200 semanas", "Estrés de crédito extremo", "Crédito girando a la baja desde un pico", "Liquidez", "VIX vuelve a contango")


def valoracion(ecy):
    """Los puntos que da el ECY."""
    return VALOR[3] if ecy > ECY_NO_VENDER else VALOR[2] if ecy > ECY_BARATA else VALOR[1] if ecy >= ECY_MUY_CARA else VALOR[0]


def puntuar(senales, ecy, techo=None):
    """La puntuación, de 0 a 100. senales: {nombre: True, False o None (sin dato)}; la recuperación, sus puntos (0 o 15) o None; ecy: None si falta; techo: los puntos que podría dar la
    recuperación si no se sabe. Sin el suelo completo no se llega a COMPRA y, si la bolsa no está muy barata, tampoco a NO_VENDER.
    Devuelve puntos (sin lo que falta), maximo (con lo que falta), suma (sin el tope), suelo (¿completo?: True, False o None) y partes {nombre: puntos, o None si no se sabe}."""
    def con(hay):
        v = {k: hay if senales.get(k) is None else senales[k] for k in SUELO}
        rec = senales.get(RECUPERACION)
        pts = {VALORACION: valoracion(ecy) if ecy is not None else VALOR[3] if hay else VALOR[0], HUNDIMIENTO: PESOS[HUNDIMIENTO] if v[HUNDIMIENTO] else 0,
               RECUPERACION: rec if rec is not None else 0 if not hay else PESOS[RECUPERACION] if techo is None else techo, CONFIRMACION: PESOS[CONFIRMACION] if v[TENDENCIA] or v[CAPITULACION] else 0}
        suelo = all(pts[k] == PESOS[k] for k in (HUNDIMIENTO, RECUPERACION, CONFIRMACION))
        suma = sum(pts.values())
        return suma, suma if suelo else min(suma, COMPRA - 1 if pts[VALORACION] == VALOR[3] else NO_VENDER - 1), suelo, pts
    (suma, punt, a, x), (_, maximo, b, y) = con(False), con(True)
    return {"puntos": punt, "maximo": maximo, "suma": suma, "suelo": a if a == b else None, "partes": {k: x[k] if x[k] == y[k] else None for k in PESOS}}


def senal_compra(suelo, ecy):
    """¿COMPRA puntos o más? suelo: ¿está completo? None: no se puede saber."""
    if suelo is False or ecy is not None and ecy < ECY_MUY_CARA:
        return False
    return None if suelo is None or ecy is None else True


def no_vender(suelo, ecy):
    """¿NO_VENDER puntos o más? None: no se puede saber."""
    if suelo or ecy is not None and ecy > ECY_NO_VENDER:
        return True
    return None if suelo is None or ecy is None else False


def hay_venta(aviso, suelo, ecy):
    """¿Se vende por el aviso? Con aviso y menos de NO_VENDER puntos. None: no se puede saber."""
    freno = no_vender(suelo, ecy)
    return False if aviso is False or freno else None if aviso is None or freno is None else True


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
        "**BETA:** la indexación y la GESTIÓN ACTIVA, juntas. Cuando una orden dice «indexación», no toca la GESTIÓN ACTIVA.",
        "**Indexación:** los fondos del S&P 500 y del ACWI y el seguro PIAS. El PIAS se vende entero y siempre el último (punto 7).",
        f"**ANTIFRÁGIL:** {COMPOSICION}.",
        f"**GESTIÓN ACTIVA:** la otra parte de BETA, con dos fondos que casi no se tocan (punto 8): {TERCIO}, {FIJO} % del total al empezar, y {GAMMA}, {FIJO_GAMMA} %.",
        "**ECY:** ventaja que ofrece la bolsa de EE. UU. sobre el bono a 10 años, según el CAPE de Shiller. Dice si la bolsa está barata, cara o muy cara (punto 2).",
        "**Aviso de venta:** S&P 500 por debajo de su media de 40 semanas y, a la vez, un salto del paro o de la inflación de EE. UU., cualquiera de los dos. **Paro:** la regla de Sahm está en "
        f"{u(SAHM)} o más. **Inflación:** la interanual pasa del {INFLA_MIN} % y está {u(INFLA)} puntos o más por encima de la de {INFLA_MESES} meses antes; por ejemplo, va del 3 % al 5,5 %.",
        f"**Puntuación, de 0 a 100.** Valoración: {VALOR[0]} puntos con un ECY por debajo de {_MC}; {VALOR[1]}, de {_MC} a {_B}; {VALOR[2]}, por encima de {_B}; y {VALOR[3]}, por encima de {u(ECY_NO_VENDER)}. "
        f"Hundimiento de la bolsa, {PESOS[HUNDIMIENTO]}. Recuperación (el {ESCALONES[-1][0]} % o más de las empresas), {PESOS[RECUPERACION]}. Confirmación (tendencia o capitulación a largo, basta una), {PESOS[CONFIRMACION]}.",
        f"**Suelo completo:** hundimiento, recuperación y confirmación a la vez. Sin él, la puntuación no pasa de {NO_VENDER - 1} o, con un ECY por encima de {u(ECY_NO_VENDER)}, de {COMPRA - 1}.",
        f"**Con {NO_VENDER} puntos o más no se vende indexación,** y el aviso de venta no cuenta: es como si no lo hubiera. Pasa con el suelo completo o con un ECY por encima de {u(ECY_NO_VENDER)}.",
        f"**Señal de compra:** {COMPRA} puntos o más: suelo completo y la bolsa sin estar muy cara. Empieza la compra fuerte (punto 4).",
        f"**Compra fuerte:** pasar todo ANTIFRÁGIL a la indexación en {TRAMOS} meses, nunca de una vez (punto 4).",
        "**Vuelta:** devolver a la indexación, después de una venta por el aviso, el dinero que salió (punto 4)."]),
    ("1 · Cuándo se mira", [
        "**Un solo día al mes: el primer viernes, con su cierre.** Lo que pase entre medias no cuenta.",
        "**Manda lo primero que se cumpla, en este orden:** aviso de venta (punto 3), compra fuerte (punto 4), vuelta tras una venta (punto 4) y paso del ECY (punto 2).",
        "Si ese día falta un dato que decide, se mira el primer viernes en que vuelva.",
        "La web lo enseña el sábado: decide con esa actualización y da las órdenes el lunes. Hacerlo una o dos semanas después no empeoró el resultado de 1998 a 2026.",
        "Cada orden sale durante una semana. Después queda en el REGISTRO DE ÓRDENES, que dice si sigue en pie con los datos de hoy."]),
    ("2 · Paso de cada mes, según el ECY", [
        f"**Bolsa barata** (ECY por encima de {_B}): ANTIFRÁGIL pasa a la indexación, 1/{PARTES} al mes.",
        f"**Bolsa cara** (de {_MC} a {_B}): todo se queda como está.",
        f"**Bolsa muy cara** (por debajo de {_MC}): la indexación pasa a ANTIFRÁGIL, 1/{PARTES} al mes. Con {NO_VENDER} puntos o más, no.",
        f"**Cuánto es 1/{PARTES}:** la sexta parte de lo que había el mes en que empezó el paso, todos los meses lo mismo; el sexto mes, todo lo que quede. Si el "
        "ECY sale de su tramo, el paso se pausa y lo ya pasado no se deshace.",
        f"**De la indexación,** 1/{PARTES} se calcula solo con los fondos. El PIAS sale entero con el último 1/{PARTES}, aunque ya no queden fondos.",
        "Con aviso de venta, con una compra fuerte sin terminar, o vendido por un aviso y sin haber terminado la vuelta, el ECY no cuenta."]),
    ("3 · Venta por el aviso", [
        f"**El primer mes con aviso** y menos de {NO_VENDER} puntos, vende la mitad de los fondos de indexación y pásala a ANTIFRÁGIL.",
        f"**El segundo mes con aviso** y menos de {NO_VENDER} puntos, aunque no sea seguido, vende el resto y el PIAS.",
        f"Si la mitad no llega a {_MIN}, se vende toda la indexación de una vez, con el PIAS. Si toda no llega, o no tienes, nada: el ECY vuelve a contar al irse el aviso.",
        "Mientras haya aviso no entra dinero en la indexación, salvo la aportación mensual fija del PIAS (punto 5). ANTIFRÁGIL y GESTIÓN ACTIVA (Tercio y Gamma Global) no se venden por el aviso."]),
    ("4 · Compra fuerte, y vuelta después de una venta", [
        f"**Compra fuerte:** con {COMPRA} puntos o más (con la bolsa muy cara no se llega), **todo ANTIFRÁGIL pasa a la indexación en {TRAMOS} meses:** el primero, 1/3; el segundo, la mitad de lo que "
        "quede; el tercero, todo. Sustituye a la vuelta que hubiera pendiente y al paso del ECY que hubiera empezado.",
        f"**Para el segundo y el tercer mes** basta con que haya {COMPRA} puntos o que el S&P 500 esté por encima de su media de 40 semanas. Si no se da ninguna de las dos cosas, ese mes se espera.",
        "**La compra fuerte se corta** si salta el aviso de venta (se vende como en el punto 3, desde el principio) o si la bolsa pasa a estar muy cara (manda el ECY). Terminada, no empieza otra hasta que la "
        f"puntuación baje de {COMPRA} y vuelva a subir.",
        f"**Con el suelo completo y la bolsa muy cara** hay {NO_VENDER} puntos: ni se compra ni se vende.",
        "**Vuelta,** solo si vendiste por el aviso y no ha llegado antes una compra fuerte. Empieza el primer mes sin aviso en que el S&P 500 esté **por encima de su media de 40 semanas.**",
        f"Son **{VUELTA} meses:** el primero, 1/3; el segundo, la mitad de lo que quede; el tercero, todo. Un mes en que el S&P 500 no esté por encima de esa media, se espera.",
        "**Con bolsa barata** vuelve todo ANTIFRÁGIL. **Con bolsa cara,** solo lo que vendiste por el aviso. **Con bolsa muy cara,** nada: la vuelta se termina y manda el ECY.",
        "Si salta otra vez el aviso, la vuelta se corta y se vende como en el punto 3, desde el principio. Al terminar, vuelve a mandar el ECY."]),
    ("5 · Aportaciones", [
        f"**{_A} €** el primer viernes de {_MES[MESES[0]]} y **{_A} €** el primer viernes de {_MES[MESES[1]]}.",
        "Con bolsa barata, a la indexación, salvo con aviso de venta o mientras esperas la vuelta. Mientras haya señal de compra, y los meses en que se haga una parte de la compra fuerte, también a la indexación, aunque la bolsa esté cara. Si no, enteros al bloque de ANTIFRÁGIL "
        "que menos pese.",
        "**Excepción:** la aportación mensual del PIAS es fija y sigue entrando en la indexación en cualquier situación."]),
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
        "Entre medias, sigue como estaba. Solo cuenta para el dinero que entra; lo ya invertido no se cambia de fondo. Los dos están en MyInvestor.",
        "**Al vender indexación,** si hay dinero en los dos fondos, se saca de los dos en proporción. Ejemplo: con 6.000 € en uno y 4.000 € en el otro, vender 1.000 € son 600 € y 400 €.",
        "**El PIAS, entero y el último:** con el último 1/6 o, si es por el aviso de venta, con la segunda parte. Nunca se rescata solo un trozo. Lo que entra por estas reglas va siempre a un fondo, no al PIAS."]),
    ("8 · GESTIÓN ACTIVA: Tercio y Gamma Global", [
        f"El {FIJO} % de Tercio y el {FIJO_GAMMA} % de Gamma Global son el tamaño inicial: no reciben aportaciones y no se mueven con el ECY ni el aviso. Gamma Global no se toca.",
        f"**Tope de Tercio:** solo se vende si llega al {TOPE_TERCIO} % del total, y entonces hasta el {FIJO} %, de una vez: a la indexación cuando las aportaciones vayan a ella "
        f"(punto 5); si no, a ANTIFRÁGIL. Si baja del {FIJO} %, no se hace nada: ni se vende ni se completa."]),
    ("9 · Siempre", [
        f"Ningún movimiento de menos de {_MIN}: se deja para el mes siguiente y se suma. Cuenta el total, no cada fondo. Las aportaciones no tienen mínimo.",
        f"Con {NO_VENDER} puntos o más nunca se vende indexación, por ningún motivo.",
        "Si falta un dato que decide, no se mueve nada hasta tenerlo."]),
]

# Resultado de estas mismas reglas en el pasado (pruebas/simulacion.py, 25-12-2026, datos hasta el 04-12-2026; en euros, semana a semana, 10.000 € al empezar
# y 1.000 € en marzo y en octubre; 0,1 % de coste por movimiento; el dinero nuevo de indexación, al fondo que dice la regla del dólar). (inicio, reglas: % anual, peor caída; S&P 500 sin vender: % anual, peor caída)
# Siguiendo al pie de la letra las órdenes de la web sale lo mismo. Si cambia una regla, pruebas/prueba_ordenes.py obliga a repetir esta tabla.
PASADO = [("1998", 13.1, -30.5, 8.8, -64.2), ("2003", 13.6, -30.4, 10.6, -51.1), ("2009", 14.8, -30.3, 15.6, -30.8),
          ("2012", 13.5, -30.1, 15.3, -30.8), ("2015", 9.8, -29.9, 13.8, -30.8)]
PASADO_NOTAS = [
    "En euros y hasta el 04-12-2026, con 10.000 € al empezar, todo en GESTIÓN ACTIVA y ANTIFRÁGIL, y las aportaciones de marzo y octubre. Sin PIAS ni su aportación mensual.",
    "**La ventaja sale de dos crisis**, 2000–02 y 2008. Empezando después, comprar y mantener el S&P 500 rindió más, con una caída parecida.",
    "**La compra fuerte** habría movido dinero 7 veces desde 1998, empezando en 12-1998, 05-2003, 05-2009, 10-2010, 03-2019, 12-2022 y 01-2024; las demás veces no quedaba nada que pasar. Probada en todas las ocasiones, con todo en ANTIFRÁGIL al empezar y "
    "siguiendo después estas reglas: +16 % de media al cabo de 1 año (10 casos; uno en pérdidas, del −1 %), +50 % a los 3 (10 casos), +93 % a los 5 (8 casos) y +277 % a los 10 (6 casos), sin pérdidas.",
    "**Hacerla en 3 meses cuesta algo:** de una vez habría rendido un 13,6, 13,9, 15,0, 13,7 y 9,8 % anual, con la misma peor caída. Algo más de la mitad de la diferencia desde 1998 sale de la compra de 12-1998.",
    "**El fondo cuenta mucho:** el dinero nuevo de indexación va al que dice la regla del dólar (punto 7), que solo ha cambiado dos veces desde 1998. Acertó con lo comprado en 2003 "
    "y falló de 2014 a 2024. Con todo siempre al S&P 500 habría sido un 12,7, 13,4, 15,2, 14,3 y 12,3 % anual.",
    "**El aviso por la inflación** (desde el 24-12-2026) solo habría saltado una vez desde 1998, en 05-2022: vender la mitad dejó ese año en un −6 % en vez de un −13 %.",
    f"**No vender por el aviso con un ECY por encima de {u(ECY_NO_VENDER)}** (desde el 25-12-2026) solo cambia lo de quien empezó en 2009: sin eso habría sido un 14,4 % anual. De 1929 a 1997, con datos aproximados, "
    "la cartera habría rendido un 12,6 % anual en vez de un 12,1 %, con la misma peor caída (−44 %).",
    "**En una caída rápida no protege:** la peor es la de marzo de 2020, con lo de ANTIFRÁGIL ya en la indexación.",
    "**De 1960 a 1997**, años que solo se usaron para elegir el aviso por la inflación, rindieron un 9,4 % anual frente al 11,6 % del S&P 500, con una peor caída del −30 % frente al −46 % (en dólares, "
    "con datos mensuales, letras en lugar de ANTIFRÁGIL y, de la puntuación, solo la valoración).",
    "**Sin comprobar:** la vuelta con bolsa cara. Desde 1998 no habría pasado nunca: el único paso de vuelta, el de 08-2010, fue con bolsa barata.",
    "**Hay partes aproximadas:** Tercio, con un índice de pequeñas empresas baratas; Gamma Global, con letras; Global Allocation, con letras hasta 2018; GEAR, AQR y "
    "DBMFE, con índices equivalentes en los años sin datos reales; el ACWI, hasta 2008, mitad S&P 500 y mitad el resto de países desarrollados. No es una garantía."]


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
            + f'<p class="nota">Reglas a {FECHA_REGLAS}.</p></details>')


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
# o «fuerte» (compra fuerte empezada; hechas: meses ya ordenados). comprada: ya se hizo entera con esta misma señal. Al empezar no queda ni venta pendiente de volver ni paso empezado
# paso: el de cada mes por el ECY {"dir": "sube" o "baja", "van": de 6} · mes: la última revisión, con lo que ordenó
# debe: aportaciones que no se pudieron ordenar en su fecha por falta de datos (una por mes hasta ponerse al día)
# historial: cada orden dada, [viernes en que se da, tipo, orden, fecha que le corresponde]. De ahí sale el REGISTRO DE ÓRDENES (registro.py)
_copia = lambda x: json.loads(json.dumps(x))
VERSION = 6                                         # al cambiar lo que se apunta, uno más: la libreta guardada se rehace con sus mismos datos de mercado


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
    v, aviso, suelo, punt, ecy, punt_max, sobre = datos
    datos = (v, si_no(aviso), si_no(suelo), int(punt), None if ecy is None else float(ecy), int(punt_max), si_no(sobre))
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
_MUY_BARATA = "bolsa muy barata"                     # ECY por encima de ECY_NO_VENDER: como la barata, y además el aviso no cuenta
_VENDIDO = ("vendida", "vuelta")                     # hay una venta por el aviso sin haber vuelto del todo


def _decide(est, aviso, suelo, sobre, sit):
    """La revisión de un mes con todos los datos: qué se ordena y cómo queda la estrategia. Aquí está toda la regla (puntos 2 a 5). suelo: ¿está completo?"""
    ve, paso = _copia(est["venta"]), _copia(est["paso"])
    freno = bool(suelo or sit == _MUY_BARATA)                        # NO_VENDER puntos o más
    sit = "bolsa barata" if sit == _MUY_BARATA else sit
    senal = bool(suelo and sit != "bolsa muy cara")                  # COMPRA puntos o más
    r = {"vende": bool(aviso and not freno), "fuerte": None, "venta": None, "vuelta": None, "paso": None, "van": None}
    if ve.get("comprada") and not senal:                             # la señal se ha apagado: la próxima vez es otra compra
        ve = {"fase": "normal"}
    if r["vende"]:                                                   # 3. Venta
        paso = None
        if ve["fase"] != "vendida":                                  # la primera vez, o cortando una vuelta
            r["venta"], ve = "mitad", {"fase": "vendida", "partes": 1}
        elif ve["partes"] == 1:
            r["venta"], ve["partes"] = "resto", 2
    elif ve["fase"] == "fuerte" and sit == "bolsa muy cara":         # 4. Compra fuerte: con la bolsa muy cara se corta
        ve = {"fase": "normal"}
    elif ve["fase"] == "fuerte" or senal and not ve.get("comprada"):
        ve, paso = {"fase": "fuerte", "hechas": ve["hechas"] if ve["fase"] == "fuerte" else 0}, None
        if senal or sobre:
            k = r["fuerte"] = ve["hechas"] = ve["hechas"] + 1
            if k == TRAMOS:                                          # con bolsa barata está todo en la indexación: no quedan pasos que dar
                ve, paso = {"fase": "normal", **({"comprada": True} if senal else {})}, {"dir": "sube", "van": PARTES} if sit == "bolsa barata" else None
    elif ve["fase"] != "normal":                                     # 4. Vuelta
        if sit == "bolsa muy cara":
            ve = {"fase": "normal"}
        elif sobre:
            k = r["vuelta"] = ve.get("hechas", 0) + 1
            ve = {**ve, "fase": "vuelta", "hechas": k}
            if k == VUELTA:                                          # con bolsa barata está todo en la indexación: no quedan pasos que dar
                ve, paso = {"fase": "normal"}, {"dir": "sube", "van": PARTES} if sit == "bolsa barata" else None
    r["cuenta"] = not r["vende"] and not r["fuerte"] and ve["fase"] == "normal" and not r["vuelta"]
    r["entra"] = bool(r["fuerte"]) or senal or sit == "bolsa barata" and (r["cuenta"] or bool(r["vuelta"]))
    if r["cuenta"] and paso and paso["van"] == PARTES and sit != {"sube": "bolsa barata", "baja": "bolsa muy cara"}[paso["dir"]]:
        paso = None                                                  # la serie terminó y el ECY ha salido de su tramo: la próxima vez empieza otra
    d = "sube" if sit == "bolsa barata" else "baja" if sit == "bolsa muy cara" and not freno else None
    if r["cuenta"] and d:                                            # 2. Paso de cada mes
        paso = paso if paso and paso["dir"] == d else {"dir": d, "van": 0}
        if paso["van"] < PARTES:
            paso["van"] += 1
            r["paso"], r["van"] = d, paso["van"]
    return r, ve, paso


def _posibles(est, aviso, suelo, sobre, ecy):
    """Todo lo que podría salir: con cada dato que falta se prueban todos sus valores. {(aviso, suelo, sobre, situación): resultado}"""
    si_no = lambda x: (True, False) if x is None else (bool(x),)
    return {(a, c, s, z): _decide(est, a, c, s, z) for a in si_no(aviso) for c in si_no(suelo) for s in si_no(sobre) if not (a and s)
            for z in ((*SITUACIONES, _MUY_BARATA) if ecy is None else (_MUY_BARATA if ecy > ECY_NO_VENDER else situacion(ecy),))}


def _unico(res):
    """El resultado, si es el mismo con cualquier valor de lo que falta; si no, None: no se puede decidir."""
    x = list(res.values())
    return x[0] if x and all(y == x[0] for y in x) else None


def _faltan(res):
    """Cuáles de los datos que faltan cambian el resultado: posiciones de (aviso, suelo, sobre, situación)."""
    return [i for i in range(4) if any(a[:i] + a[i + 1:] == b[:i] + b[i + 1:] and res[a] != res[b] for a in res for b in res)] or [i for i in range(4) if len({a[i] for a in res}) > 1]


def avanzar(est, viernes, aviso, suelo, punt, ecy, punt_max=None, sobre=None):
    """Aplica al estado el viernes que se acaba de cerrar. aviso (sin mirar los puntos), suelo (¿completo?) y sobre (S&P 500 sobre su media de 40 semanas): True, False o
    None (no se puede saber). Solo hace algo el primer viernes de mes, o el primero en que estén los datos que deciden."""
    est = _copia(est)
    v = pd.Timestamp(viernes).normalize()
    hoy, mes, m = f"{v:%Y-%m-%d}", f"{v:%Y-%m}", est["mes"]
    if est["semana"] and hoy < est["semana"]:
        return est
    est["semana"] = hoy
    sale = None if m and m["mes"] == mes else _unico(_posibles(est, aviso, suelo, sobre, ecy))
    if sale is None:
        return est
    r, ve, paso = sale
    d = hoy if m else f"{primer_viernes(v.year, v.month):%Y-%m-%d}"         # la primera vez que se usa la libreta, el mes ya puede estar empezado
    sin_mirar = pd.period_range(pd.Period(m["mes"], "M") + 1, pd.Period(mes, "M")) if m else [v]        # si un mes entero faltó un dato, su aportación se da ahora
    previa, est["paso"] = est["venta"], paso
    est["venta"] = {**ve, "primera": d if r["venta"] == "mitad" else previa.get("primera")} if ve["fase"] in _VENDIDO else ve
    est["debe"] += sum(x.month in MESES for x in sin_mirar)
    m = est["mes"] = {"mes": mes, "viernes": d, "ecy": ecy, "situacion": None if ecy is None else situacion(ecy), "suelo": suelo, "aviso": aviso, "sobre": sobre, "punt": int(punt), **r,
                      "previa": previa, "aportacion": None}
    apunta = lambda tipo, t: est["historial"].append([hoy, tipo, t, d])
    if r["venta"]:
        apunta("venta1" if r["venta"] == "mitad" else "venta2", f"Aviso de venta: vende {'la mitad' if r['venta'] == 'mitad' else 'el resto'} de la indexación y pasa el dinero a ANTIFRÁGIL")
    if r["fuerte"]:
        apunta("fuerte", f"Compra fuerte: {_vuelta(r['fuerte'], 'bolsa barata')}")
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
_VENTA, _FUERTE, _VUELTA, _PASO, _APOR = "Venta por el aviso", "Compra fuerte", "Vuelta a la indexación", "Paso de cada mes", f"Aportación de {_A} €"


def _festivo(d):
    d = pd.Timestamp(d)
    return (d.month, d.day) == (1, 1) or d.date() == easter(d.year) - pd.Timedelta(days=2).to_pytimedelta()


def hay_aviso(bajo, sahm, infla, nivel):
    """¿Hay aviso de venta, sin contar los puntos? bajo: ¿S&P 500 por debajo de su media de 40 semanas?; sahm: regla de Sahm; infla: puntos que ha subido la inflación interanual en
    INFLA_MESES meses; nivel: inflación interanual, en %. Cualquiera puede ser None (sin dato): entonces, True o False solo si los demás bastan; si no, None."""
    salto = None if infla is None or nivel is None else infla >= INFLA and nivel > INFLA_MIN
    if sahm is not None and sahm >= SAHM or salto:
        return bajo
    if sahm is None or salto is None:
        return False if bajo is False else None
    return False


def _sin_aviso(sahm_t, d40_t, infla_t="sin dato", nivel_t="sin dato"):
    """Por qué no hay aviso de venta: qué le falta. infla_t: puntos que ha subido la inflación en 6 meses, ya escrito («−0,4»); nivel_t: la inflación, en %."""
    def num(t):
        try:
            return float(t.replace("−", "-").replace(",", "."))
        except ValueError:
            return None
    sp = f"el S&P 500 está un {d40_t} de su media de 40 semanas" if "por " in d40_t else "falta la distancia del S&P 500 a su media de 40 semanas"
    s, i, k = num(sahm_t), num(infla_t), num(nivel_t)
    salto, poca = i is not None and i >= INFLA and k is not None and k > INFLA_MIN, i is not None and i >= INFLA and k is not None and k <= INFLA_MIN
    paro = None if s is None else f"la regla de Sahm está en {sahm_t}" + ("" if s >= SAHM else f" y salta con {u(SAHM)}")
    prec = None if i is None else f"la inflación ha {'subido' if i > 0 else 'bajado'} {infla_t.lstrip('−')} puntos en {INFLA_MESES} meses" + (f", pero está en el {nivel_t} % y tiene que pasar del {INFLA_MIN} %" if poca else "" if salto else f" y salta con {u(INFLA)} de subida")
    ya = [x for x, si in ((paro, s is not None and s >= SAHM), (prec, salto)) if si]
    if ya:
        return f"No hay aviso: {' y '.join(ya)}, pero {sp}."
    faltan = "; ".join(x for x in (paro, prec) if x)
    if not faltan:
        return f"No hay aviso: {sp}."
    if "por debajo" in d40_t:
        return f"No hay aviso: {sp}, pero no han saltado ni el paro ni la inflación. {faltan[0].upper() + faltan[1:]}."
    return f"No hay aviso: {faltan}" + (f". Además, {sp}." if "por encima" in d40_t else ".")


def _filas(m, est):
    """Lo que dice una revisión mensual ya decidida: {fila: (¿es una orden?, texto)}. est: cómo queda la estrategia."""
    sit, prox = m["situacion"], f(proxima_revision(pd.Timestamp(m["viernes"]) + pd.Timedelta(days=1)))
    o = {}
    if m["venta"] == "mitad":
        o[_VENTA] = (True, f"Vende la mitad de la indexación y pásala a ANTIFRÁGIL. Si la mitad no llega a {_MIN}, véndela toda; si toda no llega, o no tienes, nada. El {prox}, si hay aviso, el resto. La mitad es de los fondos; el PIAS se vende con el resto, o ya si se vende toda.")
    elif m["venta"] == "resto":
        o[_VENTA] = (True, "Vende el resto de la indexación y pásalo a ANTIFRÁGIL: es el segundo mes con aviso. Si no te queda, nada. El PIAS también.")
    else:
        o[_VENTA] = (False, "Sigue el aviso, y las dos partes de la venta ya se ordenaron: están en el registro." if m["vende"] else "")
    if m["fuerte"]:
        o[_FUERTE] = (True, f"Pasa {_vuelta(m['fuerte'], 'bolsa barata')}: " + (f"hay {COMPRA} puntos o más" if m["suelo"] else "la compra está empezada y el S&P 500 está por encima de su media de 40 semanas")
                      + f". Si no llega a {_MIN}, nada" + ("." if m["fuerte"] == TRAMOS else ": se suma al mes siguiente."))
    elif est["venta"]["fase"] == "fuerte":
        o[_FUERTE] = (False, f"Van {est['venta']['hechas']} de {TRAMOS} meses. Este mes se espera: no hay {COMPRA} puntos ni está el S&P 500 por encima de su media de 40 semanas.")
    elif m["previa"]["fase"] == "fuerte":
        o[_FUERTE] = (False, "El aviso de venta corta la que estaba empezada." if m["vende"] else "Con la bolsa muy cara se corta la que estaba empezada: manda el ECY.")
    elif est["venta"].get("comprada"):
        o[_FUERTE] = (False, f"La última se hizo entera. Otra no empieza hasta que la puntuación baje de {COMPRA} y vuelva a subir.")
    if m["vuelta"]:
        o[_VUELTA] = (True, f"Solo si vendiste por el aviso. Pasa {_vuelta(m['vuelta'], sit)}: el S&P 500 está por encima de su media de 40 semanas.")
    elif est["venta"]["fase"] in _VENDIDO:
        o[_VUELTA] = (False, "Empieza cuando, sin aviso de venta, el S&P 500 supere su media de 40 semanas." if not est["venta"].get("hechas") else
                      f"Van {est['venta']['hechas']} de {VUELTA} meses. Este mes se espera: el S&P 500 no está por encima de su media de 40 semanas.")
    elif m["previa"]["fase"] in _VENDIDO and m["fuerte"]:
        o[_VUELTA] = (False, f"La compra fuerte la sustituye: pasa todo ANTIFRÁGIL en {TRAMOS} meses.")
    elif m["previa"]["fase"] in _VENDIDO:
        o[_VUELTA] = (False, "Con la bolsa muy cara no se vuelve: manda el ECY.")
    resto = f" y los {PARTES} pasos ya están dados. Si algo se quedó sin pasar por no llegar a {_MIN}, pásalo cuando llegue."
    if m["paso"]:
        o[_PASO] = (True, f"Bolsa {'barata' if m['paso'] == 'sube' else 'muy cara'}: {_sexto(m['paso'], m['van'])}." + ("" if m["paso"] == "sube" else " Si no tienes indexación, nada." + (" El PIAS también." if m["van"] == PARTES else f" El PIAS no: se vende entero con el último 1/{PARTES}.")))
    elif m["vende"]:
        o[_PASO] = (False, "Con aviso de venta, el ECY no cuenta.")
    elif m["fuerte"]:
        o[_PASO] = (False, "Con la compra fuerte, el ECY no cuenta este mes.")
    elif est["venta"]["fase"] == "fuerte":
        o[_PASO] = (False, "El ECY no cuenta hasta terminar la compra fuerte.")
    elif not m["cuenta"]:
        o[_PASO] = (False, "El ECY no cuenta hasta terminar la vuelta." + _NADA)
    elif sit == "bolsa barata":
        o[_PASO] = (False, "Bolsa barata," + resto)
    elif sit == "bolsa muy cara" and m["suelo"]:
        o[_PASO] = (False, f"Bolsa muy cara, pero con {NO_VENDER} puntos o más no se vende indexación.")
    elif sit == "bolsa muy cara":
        o[_PASO] = (False, "Bolsa muy cara," + resto)
    else:
        p = est["paso"]
        o[_PASO] = (False, "Bolsa cara: todo se queda como está." + (f" El paso empezado queda en pausa ({p['van']} de {PARTES})." if p else ""))
    if m["aportacion"]:
        espera = sit == "bolsa barata" and not m["entra"] and not m["vende"] and est["venta"]["fase"] in _VENDIDO
        o[_APOR] = (True, "A la indexación." if m["aportacion"] == "indexación" else "Al bloque de ANTIFRÁGIL que menos pese" + (" (a la indexación si no vendiste nada por el aviso)." if espera else "."))
    return o


def que_toca(hoy, viernes, ecy, punt, punt_max, suelo, falta_c, aviso, falta_av, sahm_t, d40_t, dolar, est, capitulacion=False, sobre=None, infla_t="sin dato", nivel_t="sin dato"):
    """Lo que toca con los datos de hoy: [(qué, estado, explicación)]. Solo salen las filas que hoy pueden aplicarse.
    viernes: el último cerrado. suelo (¿completo?), aviso y sobre: True, False o None (no se puede saber). dolar: 'caro', 'barato' o None. est: el «estado» de la libreta, ya avanzado."""
    hoy, v, m = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}", est["mes"]
    pv = primer_viernes(hoy.year, hoy.month)
    fes = lambda d: f"{f(d)}{' (festivo: la orden saldrá el siguiente día hábil)' if _festivo(d) else ''}"
    baja = lambda t: (t[0].lower() + t[1:]).rstrip(".")
    podria = f"saber cuántos puntos hay ({punt} sin {falta_c}; podrían ser hasta {punt_max})"
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])        # lo segundo: se decidió el último viernes del mes y hoy ya es el siguiente
    prox_r = proxima_revision(hoy) if hecho or hoy <= pv else primer_viernes(*((hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)))
    prox_a = lambda d=hoy, despues=False: f"La próxima, el {fes(proxima_aportacion(d, despues))}."

    # --- cómo está hoy el aviso de venta: solo informa, porque decide el primer viernes
    freno, senal = no_vender(suelo, ecy), senal_compra(suelo, ecy)
    if aviso is None and not freno:
        av_t = f"Hoy no se puede saber si hay aviso (falta {falta_av})."
    elif aviso and freno is None:
        av_t = f"Hay aviso, pero falta {podria if suelo is None else 'el ECY de Shiller'}: con {NO_VENDER} puntos o más no se vende."
    elif freno and aviso is not False:
        av_t = f"{'Hay aviso' if aviso else f'No se puede saber si hay aviso (falta {falta_av})'}, pero no cuenta: con {NO_VENDER} puntos o más no se vende, y hay {punt}."
    elif aviso:
        av_t = "Hay aviso, pero solo cuenta el que haya el primer viernes de mes."
    else:
        av_t = _sin_aviso(sahm_t, d40_t, infla_t, nivel_t)
    # --- y la compra fuerte
    muy = "" if ecy is None or situacion(ecy) != "bolsa muy cara" else f"; además, la bolsa está muy cara (ECY {n(ecy)}; tiene que ser de {_MC} o más)"
    if suelo and ecy is None:
        fu_t = f"El suelo está completo ({punt} puntos), pero falta el ECY de Shiller."
    elif senal is None:
        fu_t = f"Hoy falta {podria}."
    elif senal:
        fu_t = f"Hay {punt} puntos, pero solo cuenta lo que haya el primer viernes de mes."
    elif suelo:
        fu_t = f"Hay {punt} puntos: con la bolsa muy cara no se compra, solo se deja de vender indexación."
    else:
        fu_t = f"Hay {punt} puntos y hacen falta {COMPRA}{muy}."
    TODAS = (_VENTA, _FUERTE, _VUELTA, _PASO, _APOR)
    fo = []
    if hecho:                                       # la revisión de este mes ya está hecha: la orden sale durante su semana; después está en el registro
        d, filas = pd.Timestamp(m["viernes"]), _filas(m, est)
        reciente = (hoy - d).days <= 7
        for t in TODAS:
            es, x = filas.get(t, (False, ""))
            if t == _APOR and not es:
                fo.append((t, NO, prox_a(despues=True)))
            elif es and reciente:
                fo.append((t, SI, f"{x} Tocaba el {f(d)}."))
            elif es:
                fo.append((t, NO, f"Nada nuevo. Lo de este mes salió con el cierre del {f(d)}: está en el registro." + (f" El siguiente, el {fes(prox_r)}." if t != _APOR else f" {prox_a(despues=True)}")))
            elif t == _VENTA:
                fo.append((t, NO, (x if m["vende"] and v == m["viernes"] else av_t) + f" Se mira el {fes(prox_r)}."))
            elif t == _FUERTE and t not in filas:
                fo.append((t, NO, f"{fu_t} Se mira el {fes(prox_r)}."))
            elif t in filas:
                fo.append((t, NO, x + f" El siguiente, el {fes(prox_r)}."))
        if reciente:
            fo.append(("Tope de Tercio", MIRA, f"Si pesa el {TOPE_TERCIO} % o más del total, véndelo hasta el {FIJO} %, {'a la indexación' if m['entra'] else 'a ANTIFRÁGIL'}."
                                               + (" (A la indexación si no vendiste nada por el aviso.)" if m["situacion"] == "bolsa barata" and not m["entra"] and not m["vende"] and est["venta"]["fase"] in _VENDIDO else "")))
    elif hoy > pv:                                  # el primer viernes ya cerró, pero falta un dato que decide
        res = _posibles(est, aviso, suelo, sobre, ecy)
        que = " y ".join((falta_av, podria, "saber si el S&P 500 está por encima de su media de 40 semanas", "el ECY de Shiller")[i] for i in _faltan(res))
        ordena = {_VENTA: any(r["venta"] for r, _, _ in res.values()), _FUERTE: any(r["fuerte"] for r, _, _ in res.values()), _VUELTA: any(r["vuelta"] for r, _, _ in res.values()), _PASO: any(r["paso"] for r, _, _ in res.values()),
                  _APOR: hoy.month in MESES or bool(est["debe"])}
        for t in TODAS:
            if ordena[t]:
                fo.append((t, FALTA, f"Falta {que.rstrip('.')}. Espera a que vuelva el dato: se decide el primer viernes en que esté."))
            elif t in (_VENTA, _FUERTE):
                fo.append((t, NO, av_t if t == _VENTA else fu_t))
            elif t == _PASO:
                fo.append((t, NO, "Con los datos que hay, este mes no saldría."))
            elif t == _APOR:
                fo.append((t, NO, prox_a()))
    else:                                           # antes del primer viernes: lo que saldría con los datos de hoy
        fut = avanzar(est, pv, aviso, suelo, punt, ecy, punt_max, sobre)
        listo = bool(fut["mes"]) and fut["mes"]["mes"] == f"{hoy:%Y-%m}"
        filas = _filas(fut["mes"], fut) if listo else {}
        for t in TODAS:
            es, x = filas.get(t, (False, ""))
            if t == _APOR and hoy.month not in MESES and not es:
                fo.append((t, NO, prox_a()))
            elif t == _VUELTA and t not in filas and est["venta"]["fase"] not in _VENDIDO:
                continue
            elif not listo:
                fo.append((t, NO, f"Se mira el {fes(pv)}. Hoy falta un dato para saber qué saldría."))
            elif t == _VENTA and not es or t == _FUERTE and t not in filas:
                fo.append((t, NO, f"{av_t if t == _VENTA else fu_t} Se mira el {fes(pv)}."))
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
    if _VENTA in hoy and any("a la indexación" in c.split(".")[0] and "de la indexación" not in c.split(".")[0] for a, c in hoy.items() if a != _VENTA):
        raise ValueError("hay una orden de vender y otra de comprar indexación")
    if _FUERTE in hoy and {_VENTA, _VUELTA, _PASO} & set(hoy):
        raise ValueError("con una compra fuerte no puede haber venta, vuelta ni paso del ECY")
    for a, b, c in toca:
        if b not in (SI, FALTA, MIRA, NO, "ACWI", "S&P 500") or re.search(r"\bNone\b|\bnan\b|\{|\}|  |\.\.", c):
            raise ValueError(f"orden con huecos: {a}")
    return toca
