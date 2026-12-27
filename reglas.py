"""REGLAS DE LA ESTRATEGIA (26-12-2026): el ÚNICO sitio donde están escritas.

De aquí salen «QUÉ TOCA AHORA», INSTRUCCIONES, DUDAS DE HOY y el resumen en texto.
Para cambiar una regla se cambia aquí: los umbrales son las constantes de abajo y los textos las usan (y se repite en los otros sitios que dice CLAUDE.md).

El plan del autor, aprobado el 25-12-2026 (estudio: claude/estudio-plan-indicadores-25-12-2026 del proyecto): con la bolsa cara, el dinero sale poco a poco de la indexación
y espera en ANTIFRÁGIL, también durante la caída; vuelve poco a poco cuando la bolsa se ha abaratado y hay suelo. Una sola revisión al mes, una sola orden.
Con la bolsa barata y con suelo no se vende por peligro: añadido por el autor el 26-12-2026 (estudio: claude/estudio-revision-26-12-2026).
Solo puede haber suelo después de una tendencia bajista, y lo da la subida del 15 % o el panel; si lo dan los dos, se compra en 2 meses. La Fed puede adelantar el primer tercio. Del mismo día (estudio: claude/estudio-suelo-26-12-2026).
También guarda en qué punto está la estrategia (datos/estrategia.json): cuántas órdenes de cada clase van dadas. Así la web da la orden que toca, y no todas las posibles.
"""
import html
import itertools
import json
import os
import re
from fractions import Fraction

import pandas as pd
from dateutil.easter import easter

FECHA_REGLAS = "26-12-2026"

# ---------------------------------------------------------------- umbrales
ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 1.5, 5         # por encima de 2,5, barata; por debajo de 1,5, muy cara; por encima de 5, muy barata
CAPE_CARA, CAPE_MUY_CARA = 30, 35                               # con 30 o más, cara; con 35 o más, muy cara
SAHM = 0.5                                                      # alarma del paro
INFLA, INFLA_MESES, INFLA_MIN = 2.5, 6, 3                       # alarma de la inflación: puntos que sube la interanual de EE. UU., en cuántos meses, y el % que tiene que pasar
CURVA_SEMANAS = 52                                              # alarma de la curva de tipos: semanas en que se recuerda que estuvo invertida
MEDIA = 40                                                      # semanas de la media del S&P 500
CAIDA, CAIDA_ALARMA = 20, 15                                    # tendencia bajista: % que tiene que haber caído el S&P 500 desde su cierre semanal más alto; el segundo, si hay alguna alarma encendida
CORRECCION = 10                                                 # corrección: % que tiene que haber caído, sin llegar a tendencia bajista. Está superada cuando recupera la mitad
REBOTE, REBOTE_SEMANAS = 15, 52                                 # suelo: % que tiene que haber subido desde el cierre semanal más bajo de esa tendencia bajista, y cuántas semanas vale desde ese cierre
PANEL_ALARMAS = 1                                               # suelo, la otra señal: lo da también el panel si hay como mucho estas alarmas encendidas
FED, FED_SEMANAS, FED_INFLA = 5, 4, 3                           # señal de la Fed: % que ha crecido su balance, en cuántas semanas, y la inflación interanual (%) por debajo de la que cuenta
VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 3                    # meses de la venta por peligro, de la salida de una burbuja, de la bajada con la bolsa muy cara y de la compra
RAPIDA = 2                                                      # meses de la compra si el suelo lo dan las dos señales
QUEDA = 3                                                       # con la bolsa muy cara se queda en la indexación 1/3 del dinero que se mueve
MINIMO = 1001
APORTACION, MESES = 1000, (3, 10)
FIJO, FIJO_GAMMA, TOPE_TERCIO = 15, 5, 20                       # % del total: Tercio, Gamma Global y tope de Tercio
DOLAR = 0.05                                                    # distancia a la media de 10 años

# LA PUNTUACIÓN (0 a 100) YA NO DECIDE NADA (25-12-2026): solo informa. El suelo completo del panel, tampoco: lo que cuenta es confirma_panel, que pide además que haya antes una tendencia bajista
COMPRA, NO_VENDER, ECY_NO_VENDER = 60, 50, 5                    # los topes de la puntuación sin el suelo completo, y el ECY con el que la valoración vale 50
AMPLITUD, AMPLITUD_CAIDA = 20, 10         # hundimiento: % de empresas del S&P 500 sobre su media de 50 sesiones, y % que tiene que haber caído el índice desde su máximo de 252 sesiones
ESCALONES = ((85, 15),)                  # recuperación: % de empresas sobre su media de 50 sesiones, y sus puntos
HUND_SEMANAS, RECUP_SESIONES, RECUP_SEMANAS, CAP_SEMANAS = 26, 130, 8, 13        # cuánto cuenta un hundimiento; plazo para recuperarse; cuánto cuenta la recuperación; cuánto, la capitulación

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


# ---------------------------------------------------------------- cómo está la bolsa
NIVELES = ("burbuja", "muy cara", "cara", "intermedia", "barata", "muy barata")
ALARMAS = ("paro", "inflacion", "curva")
# Lo que decide, con el cierre del viernes. ecy y cape, números; paro, inflacion y curva, ¿encendida?; bajo, ¿el S&P 500 por debajo de su media de 40 semanas?; fase, una de FASES; fed, ¿da la Fed su señal? None: falta el dato
DATOS = ("ecy", "cape", *ALARMAS, "bajo", "fase", "fed")
# normal: a menos de CORRECCION % del máximo. Al suelo solo se llega desde una tendencia bajista; a la corrección superada, desde una corrección. suelo: lo da una de las dos señales; confirmado: las dos
FASES = ("normal", "correccion", "superada", "bajista", "suelo", "confirmado")
EN_SUELO = ("suelo", "confirmado")


def _nivel(ecy, cape, curva):
    """Punto 2, con todos los datos."""
    if ecy < ECY_MUY_CARA:
        return "burbuja" if cape >= CAPE_CARA or curva else "muy cara"
    if cape >= CAPE_MUY_CARA:
        return "muy cara"
    if cape >= CAPE_CARA:
        return "cara"
    return "muy barata" if ecy > ECY_MUY_BARATA else "barata" if ecy > ECY_BARATA else "intermedia"


def hacen_falta(n, suelo):
    """Alarmas que hacen falta para que haya peligro. None: no se vende, ni con las tres (NO_SE_VENDE)."""
    return None if n == "muy barata" or n == "barata" and suelo else 1 if n in ("burbuja", "muy cara", "cara") else 2


# Cuando hacen_falta dice que no se vende
NO_SE_VENDE = {"muy barata": "con la bolsa muy barata no se vende nunca", "barata": "con la bolsa barata y con suelo no se vende"}


def _peligro(d):
    """Punto 3, con todos los datos."""
    k = hacen_falta(_nivel(d["ecy"], d["cape"], d["curva"]), d["fase"] in EN_SUELO)
    return bool(d["bajo"]) and k is not None and sum(bool(d[x]) for x in ALARMAS) >= k


# Un valor de cada tramo: lo que se prueba cuando falta el dato
_PRUEBA = {"ecy": (ECY_MUY_CARA - .5, (ECY_MUY_CARA + ECY_BARATA) / 2, ECY_BARATA + .5, ECY_MUY_BARATA + 1), "cape": (CAPE_CARA - 5, (CAPE_CARA + CAPE_MUY_CARA) / 2, CAPE_MUY_CARA + 5), "fase": FASES}


def _abiertos(d):
    """Los datos de hoy con todos los valores que podría tener lo que falta."""
    op = [(d[k],) if d[k] is not None else _PRUEBA.get(k, (True, False)) for k in DATOS]
    return [dict(zip(DATOS, x)) for x in itertools.product(*op)]


def _unico(xs):
    """El valor, si es el mismo en todos los casos; si no, None: no se puede saber."""
    xs = list(xs)
    return xs[0] if xs and all(x == xs[0] for x in xs) else None


def alguna(xs):
    """¿Hay alguna que sí? True, False o None: ninguna de las que se saben, y falta alguna."""
    xs = list(xs)
    return True if True in xs else None if None in xs else False


def nivel(d):
    """Cómo de cara está la bolsa, o None si con lo que falta no se puede saber."""
    return _unico(_nivel(x["ecy"], x["cape"], x["curva"]) for x in _abiertos(d))


def peligro(d):
    """¿Hay peligro? True, False o None."""
    return _unico(_peligro(x) for x in _abiertos(d))


def pocas(xs):
    """¿Hay PANEL_ALARMAS encendidas como mucho? None si depende de alguna que no se sabe."""
    si, no_se = xs.count(True), xs.count(None)
    return False if si > PANEL_ALARMAS else True if si + no_se <= PANEL_ALARMAS else None


def confirma_panel(p, i, minimo, alarmas, panel):
    """¿Confirma el panel, la semana i, el suelo de una tendencia bajista con el cierre más bajo en la semana minimo? True, False o None (no se sabe).
    Hacen falta: hundimiento y recuperación posterior a ese cierre (panel), el S&P 500 sobre su media de MEDIA semanas y PANEL_ALARMAS encendidas como mucho."""
    if panel is None or i <= minimo or i + 1 < MEDIA or p[i] <= sum(p[i + 1 - MEDIA:i + 1]) / MEDIA:
        return False
    a = pocas(alarmas[i])
    b = None if a is False else panel(i, minimo)
    return False if a is False or b is False else None if a is None or b is None else True


def fases(cierres, alarmas, panel=None):
    """La fase del S&P 500 semana a semana. cierres: los semanales, desde un máximo; alarmas: las tres de cada semana, ¿encendida? True, False o None (no se sabe).
    panel(i, m): la semana i, ¿hay hundimiento y recuperación posterior al cierre de la semana m? True, False o None.
    Devuelve, de cada semana, el conjunto de los estados en que puede estar: (fase, semana en que empezó, la del cierre más alto, la del más bajo de la caída, la del más alto de antes de la tendencia bajista).
    Normalmente es uno solo. Son más si algo depende de un dato que no se sabe: entonces se siguen los dos caminos.
    cualquiera sin tendencia bajista → bajista: el cierre está CAIDA % o más por debajo del más alto (contado desde el último suelo), o CAIDA_ALARMA % con alguna alarma.
    bajista → suelo: sube REBOTE % o más desde el más bajo de la tendencia bajista, o lo confirma el panel (confirma_panel). suelo → confirmado: después de ese cierre se ha dado también la otra señal.
    Desde aquí, suelo vale también para confirmado. suelo → bajista: baja de ese cierre (el suelo era falso), o vuelve a caer como arriba. suelo → normal: recupera el más alto de antes de la caída, o pasan REBOTE_SEMANAS semanas desde el más bajo.
    normal → correccion: el cierre está CORRECCION % o más por debajo del más alto. correccion → superada: recupera la mitad de lo caído.
    superada → correccion: baja del cierre más bajo de la corrección. correccion o superada → normal: recupera el más alto."""
    p, e = [float(x) for x in cierres], 1e-9
    estados, salen = {("normal", 0, 0, None, None)}, []
    for i, x in enumerate(p):
        van = set()
        alguna_ = alguna(alarmas[i])
        for estado in estados:
            m = estado[3]
            sube = lambda k: max(p[m:k + 1]) >= p[m] * (1 + REBOTE / 100) - e                       # ¿ya se había dado la subida la semana k?
            # El panel solo se mira mientras puede cambiar algo: sin suelo todavía, o con uno que dio la subida. Si el suelo está sin confirmar y no hay subida, lo dio el panel
            lo_da = confirma_panel(p, i, m, alarmas, panel) if x >= p[m or 0] and (estado[0] == "bajista" or estado[0] == "suelo" and sube(i - 1)) else False
            for por_panel in (True, False) if lo_da is None else (lo_da,):
                fase, desde, alto, minimo, previo = estado
                if fase in ("correccion", "superada") and x >= p[alto]:
                    fase, desde, minimo = "normal", i, None
                if fase != "bajista" and x > p[alto]:
                    alto = i
                if fase in ("bajista", *EN_SUELO) and x < p[minimo]:
                    fase, desde, minimo, alto = "bajista", desde if fase == "bajista" else i, i, previo
                elif fase == "suelo" and (por_panel or sube(i) and not sube(i - 1)):
                    fase = "confirmado"
                if fase == "bajista" and (por_panel or x >= p[minimo] * (1 + REBOTE / 100) - e):
                    fase, desde, alto = "confirmado" if por_panel and sube(i) else "suelo", i, max(range(minimo, i + 1), key=lambda k: p[k])
                if fase in EN_SUELO and (i - minimo >= REBOTE_SEMANAS or x >= p[previo]):
                    fase, desde, minimo, previo = "normal", i, None, None
                cae = 1 - x / p[alto]
                if fase != "bajista":
                    nueva = ("bajista", i, alto, i, alto)
                    if cae >= CAIDA / 100 - e or cae >= CAIDA_ALARMA / 100 - e and alguna_:
                        van.add(nueva)
                        continue
                    if cae >= CAIDA_ALARMA / 100 - e and alguna_ is None:
                        van.add(nueva)
                if fase == "normal" and cae >= CORRECCION / 100 - e:
                    fase, desde, minimo = "correccion", i, min(range(alto, i + 1), key=lambda k: p[k])
                elif fase == "superada" and x < p[minimo]:
                    fase, desde, minimo = "correccion", i, i
                elif fase == "correccion" and x < p[minimo]:
                    minimo = i
                elif fase == "correccion" and x - p[minimo] >= (p[alto] - p[minimo]) / 2 - e:
                    fase, desde = "superada", i
                van.add((fase, desde, alto, minimo, previo))
        estados = van
        salen.append(van)
    return salen


def senal_fed(crece, nivel_i):
    """¿Da la Fed su señal? crece: % que ha crecido su balance en FED_SEMANAS semanas; nivel_i: la inflación interanual, en %. None si con lo que falta no se puede saber."""
    a, b = None if crece is None else crece >= FED, None if nivel_i is None else nivel_i < FED_INFLA
    return False if a is False or b is False else None if a is None or b is None else True


def alarma_inflacion(sube, nivel_i):
    """¿Inflación disparada? sube: puntos que ha subido la interanual en INFLA_MESES meses; nivel_i: la interanual, en %."""
    return None if sube is None or nivel_i is None else bool(sube >= INFLA and nivel_i > INFLA_MIN)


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
_B, _MC, _MB = u(ECY_BARATA), u(ECY_MUY_CARA), u(ECY_MUY_BARATA)
_A, _MIN = n(APORTACION, 0), f"{n(MINIMO, 0)} €"
REGLAS = [
    ("La idea, en cuatro frases", [
        "**Con la bolsa cara,** el dinero sale poco a poco de la indexación y espera en ANTIFRÁGIL.",
        "**Mientras la bolsa cae,** sigue en ANTIFRÁGIL.",
        "**Cuando se ha abaratado y la caída ha hecho suelo,** vuelve poco a poco a la indexación.",
        "**La web lo calcula todo y da una sola orden al mes.** No hay que combinar nada."]),
    ("Qué es cada cosa", [
        "**BETA:** la indexación y la GESTIÓN ACTIVA, juntas. Cuando una orden dice «indexación», no toca la GESTIÓN ACTIVA.",
        "**Indexación:** los fondos del S&P 500 y del ACWI y el seguro PIAS. El PIAS se vende entero y siempre el último.",
        f"**ANTIFRÁGIL:** {COMPOSICION}.",
        f"**GESTIÓN ACTIVA:** la otra parte de BETA, con dos fondos que casi no se tocan (punto 10): {TERCIO}, {FIJO} % del total al empezar, y {GAMMA}, {FIJO_GAMMA} %.",
        "**El dinero que se mueve:** la indexación y ANTIFRÁGIL, juntos. Las fracciones de las reglas se calculan sobre ese dinero, no sobre toda la cartera.",
        "**CAPE:** cuántas veces se paga el beneficio medio de los últimos 10 años de las empresas de EE. UU. (dato de Shiller, llevado al precio del último viernes). Cuanto más alto, más cara está la bolsa.",
        "**ECY:** lo que ofrece la bolsa de EE. UU. por encima del bono a 10 años, según el CAPE y descontando la inflación. Cuanto más bajo, más cara está la bolsa comparada con los bonos.",
        f"**Las tres alarmas,** las mismas para vender y para comprar. **Paro:** la regla de Sahm está en {u(SAHM)} o más. **Inflación:** la interanual de EE. UU. pasa del {INFLA_MIN} % y está {u(INFLA)} puntos o más por encima de la de "
        f"{INFLA_MESES} meses antes. **Curva de tipos:** en algún momento de los últimos 12 meses, el bono de EE. UU. a 10 años ha dado menos interés que la letra a 3 meses (media de un mes entero).",
        f"**Tendencia alcista:** el S&P 500 está a menos de un {CORRECCION} % de su cierre semanal más alto y por encima de su media de {MEDIA} semanas. Por debajo de esa media, la tendencia alcista está **en duda.**",
        f"**Corrección:** el S&P 500 cierra una semana un {CORRECCION} % o más por debajo de su cierre semanal más alto, sin llegar a tendencia bajista. Está **superada** cuando ha recuperado la mitad de lo caído. "
        "Si después cierra una semana por debajo del cierre más bajo de la corrección, deja de estarlo. Se acaba al recuperar el máximo.",
        f"**Tendencia bajista:** empieza cuando el S&P 500 cierra una semana un {CAIDA} % o más por debajo de su cierre semanal más alto. Si está encendida alguna de las tres alarmas, basta con un {CAIDA_ALARMA} %. El cierre más alto se cuenta siempre desde el último suelo.",
        f"**Suelo:** es el final de una tendencia bajista, y sin ella no puede haberlo. Empieza con la primera de estas dos señales: el S&P 500 ha subido un {REBOTE} % o más desde el cierre semanal más bajo de esa tendencia bajista, o el panel lo confirma. Dura hasta que recupera el máximo de antes de la caída o hasta que pasan "
        "12 meses desde ese cierre más bajo. Si antes cierra una semana por debajo de él, el suelo era falso: vuelve la tendencia bajista.",
        f"**El panel confirma el suelo** si, después de ese cierre más bajo, ha habido hundimiento y recuperación, el S&P 500 está por encima de su media de {MEDIA} semanas y hay como mucho una alarma encendida. **Hundimiento:** en los {HUND_SEMANAS // 4} últimos meses, algún día solo el {AMPLITUD} % de las "
        f"empresas del S&P 500, o menos, estaban por encima de su media de 50 sesiones, con el índice un {AMPLITUD_CAIDA} % o más por debajo de su máximo de un año. **Recuperación:** en las {RECUP_SEMANAS} últimas semanas, y no más de seis meses después del hundimiento, algún día lo estaban el {ESCALONES[0][0]} % o más. Solo cuenta si es seguro: si falta algún día que podría cambiarlo, se sigue como si no lo confirmara.",
        f"**Señal de la Fed:** el banco central de EE. UU. está metiendo dinero de golpe, con la inflación baja. Su balance ha crecido un {FED} % o más en {FED_SEMANAS} semanas y la inflación interanual está por debajo del {FED_INFLA} %. Solo sirve para adelantar el primer tercio de una compra (punto 6); nunca hace vender.",
        "**Puntuación, de 0 a 100:** ya no decide nada; es solo información."]),
    ("1 · Cuándo se mira", [
        "**Un solo día al mes: el primer viernes, con su cierre.** Lo que pase entre medias no cuenta.",
        "**Solo se hace una cosa: la primera que se cumpla, en este orden:** peligro (punto 3), burbuja (punto 4), bolsa muy cara (punto 5) y compra (punto 6). Si no se cumple ninguna, todo se queda como está.",
        "Si ese día falta un dato que decide, no se mueve nada y se mira el primer viernes en que vuelva.",
        "La web lo enseña el sábado: decide con esa actualización y da las órdenes el lunes.",
        "Cada orden sale durante una semana. Después queda en el REGISTRO DE ÓRDENES, que dice si sigue en pie con los datos de hoy."]),
    ("2 · Cómo de cara está la bolsa", [
        f"**Burbuja:** ECY por debajo de {_MC} y, además, el CAPE en {CAPE_CARA} o más o la alarma de la curva de tipos encendida.",
        f"**Muy cara:** ECY por debajo de {_MC} sin nada que lo confirme, o el CAPE en {CAPE_MUY_CARA} o más.",
        f"**Cara:** CAPE de {CAPE_CARA} a {CAPE_MUY_CARA}, con el ECY en {_MC} o más.",
        f"**Intermedia:** ECY de {_MC} a {_B}, con el CAPE por debajo de {CAPE_CARA}.",
        f"**Barata:** ECY por encima de {_B}, con el CAPE por debajo de {CAPE_CARA}.",
        f"**Muy barata:** ECY por encima de {_MB}, con el CAPE por debajo de {CAPE_CARA}."]),
    ("3 · Peligro: se vende en dos veces", [
        f"**Hay peligro** cuando el S&P 500 está por debajo de su media de {MEDIA} semanas y, a la vez, están encendidas las alarmas que hacen falta:",
        "con la bolsa **en burbuja, muy cara o cara,** basta una;",
        "con la bolsa **intermedia,** o **barata pero sin suelo,** hacen falta dos;",
        "con la bolsa **barata y con suelo,** o **muy barata,** no se vende nunca.",
        "**El primer mes con peligro,** vende indexación por la mitad del dinero que se mueve y pásala a ANTIFRÁGIL. Si en la indexación tienes esa mitad o menos, véndela toda, con el PIAS.",
        "**El siguiente mes con peligro,** aunque no sea seguido, vende el resto, con el PIAS.",
        "Ejemplo: 60.000 € en la indexación y 20.000 € en ANTIFRÁGIL son 80.000 €. El primer mes se venden 40.000 € y el segundo, los 20.000 € que quedan.",
        "**Por qué no se vende con la bolsa barata y con suelo:** eso es justo lo que hace falta para comprar (punto 6). Ejemplo: el 15-05-2020 la bolsa estaba barata y el S&P 500 ya había subido un 24 % desde su cierre semanal más bajo, "
        "pero seguía por debajo de su media y había dos alarmas encendidas, la del paro y la de la curva de tipos. Vender habría sido un error: un año después estaba un 46 % más arriba."]),
    ("4 · Burbuja: se sale del todo, en 6 meses", [
        f"**Un sexto cada mes.** Como se calcula sobre lo que queda, el primer mes es 1/{SEXTOS} de los fondos de indexación; el segundo, 1/5; el tercero, 1/4; el cuarto, 1/3; el quinto, la mitad; y el sexto, todo, con el PIAS. Así sale cada mes el mismo dinero, si los precios no cambian. Ejemplo: con 60.000 € en los fondos, 10.000 € cada mes.",
        "Si la bolsa deja de estar en burbuja, se para. Si vuelve a estarlo, sigue por donde iba. Si entre medias ha habido una venta por peligro o una compra, empieza de cero."]),
    ("5 · Bolsa muy cara: se baja hasta un tercio, en 4 meses", [
        f"**En la indexación se queda un tercio del dinero que se mueve.** Lo que pasa de ese tercio es lo que sobra, y sale en {BAJADAS} meses: el primero, 1/4 de lo que sobra; el segundo, 1/3 de lo que siga sobrando; el tercero, la mitad; y el cuarto, todo.",
        "Ejemplo: 60.000 € en la indexación y 30.000 € en ANTIFRÁGIL son 90.000 €. Un tercio son 30.000 €, así que sobran 30.000 € y el primer mes salen 7.500 €.",
        "Si la bolsa deja de estar muy cara, se para. Si vuelve a estarlo, sigue por donde iba; si entre medias ha estado barata o en burbuja, empieza de cero.",
        "Si ya se ha vendido por peligro y después no ha habido ni burbuja ni compra, no se baja más. El PIAS no se toca."]),
    ("6 · Compra: se vuelve en 2 o 3 meses", [
        "**Lo primero, que la bolsa se haya abaratado:** que haya estado barata o muy barata algún primer viernes desde la última vez que estuvo muy cara o en burbuja. Después depende de cómo esté el S&P 500:",
        f"**Con suelo,** todo ANTIFRÁGIL pasa a la indexación en {TRAMOS} meses: el primero, 1/3; el segundo, la mitad de lo que quede; el tercero, todo.",
        f"**Si el suelo lo dan las dos señales,** la subida del {REBOTE} % y el panel, bastan {RAPIDA} meses: el primero, la mitad; el segundo, todo lo que quede. Si ya se había comprado el primer tercio, ese mes va todo lo que quede.",
        f"**Con tendencia alcista o con una corrección,** en {TRAMOS} meses, si las tres alarmas están apagadas: no hay suelo que esperar. Con alguna encendida no se empieza a comprar, pero una compra ya empezada se termina.",
        "**Con tendencia bajista,** se espera al suelo. Solo se adelanta el primer tercio, si ese día la bolsa está barata o muy barata y, además, las tres alarmas están apagadas o la Fed da su señal. Los otros dos esperan.",
        "Un mes de espera no hace perder nada: después se sigue por donde iba. Si salta el peligro, o si la bolsa vuelve a estar muy cara o en burbuja, la compra se corta y la próxima empieza de cero. Mientras siga barata y haya suelo, el peligro no puede cortarla.",
        "**Con la bolsa muy cara o en burbuja no se compra,** aunque una corrección esté superada.",
        "Hecha una compra entera, no empieza otra hasta que pase un primer viernes con tendencia bajista.",
        "Lo que se vendió por peligro o por burbuja vuelve también así: no hay otra manera de volver."]),
    ("7 · Aportaciones", [
        f"**{_A} €** el primer viernes de {_MES[MESES[0]]} y **{_A} €** el primer viernes de {_MES[MESES[1]]}.",
        "**A la indexación,** el mes en que toca comprar. También si la bolsa está barata, no hay peligro y la compra ya se hizo entera.",
        "**En los demás casos,** enteros al bloque de ANTIFRÁGIL que menos pese.",
        "Primero entra la aportación y después se calcula la orden del mes.",
        "**Excepción:** la aportación mensual del PIAS es fija y sigue entrando en la indexación en cualquier situación."]),
    ("8 · Reparto dentro de ANTIFRÁGIL", [
        "**Lo que entra de golpe** completa primero los bloques por debajo del 25 %, empezando por el que menos pese; lo que sobre, a partes iguales.",
        "**Lo que sale** se toma primero de lo que sobra en los bloques por encima del 25 %, empezando por el que más pese; si hace falta más, de todos en "
        "proporción.",
        "Nunca se vende un bloque solo para cuadrar pesos.",
        "Ejemplo: hay 10.000 € (oro 3.100, Global Allocation 1.800, DBMFE 2.500, market neutral 2.600) y entran 2.000: 1.200 a Global Allocation, 500 a DBMFE "
        "y 300 a market neutral."]),
    ("9 · A qué fondo de indexación: regla del dólar", [
        f"**Dólar caro** (último cierre de mes del DXY un {n(100 * DOLAR, 0)} % o más por encima de su media de 10 años): al ACWI, {FONDO_ACWI}.",
        f"**Dólar barato** (un {n(100 * DOLAR, 0)} % o más por debajo): al S&P 500, {FONDO_SP}.",
        "Entre medias, sigue como estaba. Solo cuenta para el dinero que entra; lo ya invertido no se cambia de fondo. Los dos están en MyInvestor.",
        "**Al vender indexación,** si hay dinero en los dos fondos, se saca de los dos en proporción. Ejemplo: con 6.000 € en uno y 4.000 € en el otro, vender 1.000 € son 600 € y 400 €.",
        "Lo que entra por estas reglas va siempre a un fondo, no al PIAS."]),
    ("10 · GESTIÓN ACTIVA: Tercio y Gamma Global", [
        f"El {FIJO} % de Tercio y el {FIJO_GAMMA} % de Gamma Global son el tamaño inicial: no reciben aportaciones y no se mueven con las órdenes de cada mes. Gamma Global no se toca.",
        f"**Tope de Tercio:** solo se vende si llega al {TOPE_TERCIO} % del total, y entonces hasta el {FIJO} %, de una vez: a la indexación si ese mes toca comprar; si no, a ANTIFRÁGIL. Si baja del {FIJO} %, no se hace nada: ni se vende ni se completa."]),
    ("11 · Siempre", [
        f"Ningún movimiento de menos de {_MIN}: ese mes no se mueve nada y al siguiente sale una parte mayor. Cuenta el total, no cada fondo. Las aportaciones no tienen mínimo.",
        "Si falta un dato que decide, no se mueve nada hasta tenerlo."]),
]

PASADO = [("1998", 13.2, -30.3, 8.8, -64.2), ("2003", 14.4, -30.0, 10.6, -51.1), ("2009", 14.9, -29.2, 15.6, -30.8),
          ("2012", 14.1, -28.2, 15.3, -30.8), ("2015", 11.0, -25.8, 13.8, -30.8)]
PASADO_NOTAS = [
    "Las cifras de la izquierda son siguiendo estas reglas; las de la derecha, sin vender nunca. En euros y hasta el 04-12-2026, con 10.000 € al empezar, todo en GESTIÓN ACTIVA y ANTIFRÁGIL, y las aportaciones de marzo y octubre. Sin PIAS.",
    "**La ventaja sale de las grandes caídas.** De 2000 a 2002 el S&P 500 perdió un 41 % y estas reglas ganaron un 28 %; en 2008, −37 % y +6 %; en 2022, −14 % y +7 %.",
    "**En las subidas largas se gana menos.** Quien empezó en 2009, 2012 o 2015 habría ganado más sin vender nunca. En 2023 y 2024, con la bolsa muy cara o en burbuja, el S&P 500 subió un 64 % y estas reglas ganaron un 36 %.",
    "**En una caída rápida no protege.** La peor caída fue la de febrero y marzo de 2020: en cinco semanas no dio tiempo a nada. Solo estaba encendida la alarma de la curva de tipos y todo el dinero que se mueve estaba en la indexación.",
    "**Pocos movimientos:** entre 28 y 36 desde 1998, sin contar las aportaciones, según lo reciente que sea el dato del ECY con el que se decide. Esta tabla usa el del último mes terminado, y son 28. La rentabilidad casi no cambia: de 13,1 a 13,2 % al año.",
    "**No vender con la bolsa barata y con suelo** (punto 3, añadido el 26-12-2026) no cambia ninguna orden de esta tabla: desde 1929 nunca se ha dado un primer viernes de mes. Sí otros tres viernes, en mayo y junio de 2020. Sin esta regla, quien revisara el tercer viernes de cada mes habría vendido la mitad el 15-05-2020 y la habría vuelto a comprar de junio a agosto, de media un 13 % más cara.",
    "**Con muchos más años,** de 1929 a 2026, solo el dinero que se mueve, en dólares y con datos aproximados: un 12,8 % al año siguiendo estas reglas, con una peor caída del −33 %; el S&P 500 sin vender nunca, un 9,6 % y un −83 %.",
    "**El fondo cuenta.** La regla del dólar (punto 9) solo ha cambiado de fondo dos veces desde 1998. Acertó con lo comprado en 2003 y falló de 2014 a 2024. Con todo siempre al S&P 500 habría sido un 12,8, 14,0, 15,3, 14,7 y 12,8 % al año.",
    "**Las reglas se eligieron mirando ese mismo pasado.** Lo normal es que en adelante rindan menos que en la tabla. No es una garantía.",
    "**Hay partes aproximadas:** Tercio, con un índice de pequeñas empresas baratas; Gamma Global, con letras; Global Allocation, con letras hasta 2018; GEAR, AQR y "
    "DBMFE, con índices equivalentes en los años sin datos reales; el ACWI, hasta 2008, mitad S&P 500 y mitad el resto de países desarrollados."]

# ---------------------------------------------------------------- la estrategia PERMANENTE
# La otra estrategia del autor (27-12-2026): pesos fijos, sin señales. Aquí solo está escrita: la web no da órdenes sobre ella y nada de lo de arriba depende de ella.
# (bloque, producto, % de la PERMANENTE, ¿es un fondo que se puede traspasar?). Los pesos de Tercio y Gamma Global son los mismos de la ADAPTATIVA.
FECHA_PERMANENTE = "27-12-2026"
PERMANENTE = [
    ("Indexación", "Invesco S&P 500 EUR Hedged, ETF con el dólar cubierto (IE00BRKWGL70)", 20, False),
    ("Indexación", "Amundi Prime All Country World, ETF de bolsa mundial, sin cubrir (IE0003XJA0J9)", 20, False),
    ("ANTIFRÁGIL", "DBMFE, ETF que sigue tendencias, sin cubrir (LU2951555403)", 10, False),
    ("ANTIFRÁGIL", "Oro físico en euros, ETC (IE00B4ND3602)", 10, False),
    ("ANTIFRÁGIL", "Global Allocation R FI (ES0116848005)", 10, True),
    ("ANTIFRÁGIL", "Jupiter Merian GEAR, EUR cubierto (IE00BLP5S460)", 5, True),
    ("ANTIFRÁGIL", "AQR Style Premia UCITS, EUR (LU1662506093)", 5, True),
    ("GESTIÓN ACTIVA", TERCIO, FIJO, True),
    ("GESTIÓN ACTIVA", GAMMA, FIJO_GAMMA, True)]
_AJUSTA = [x for x in PERMANENTE if x[0] != "GESTIÓN ACTIVA"]
_SUMA = sum(x[2] for x in _AJUSTA)


def _parte(peso):
    """Qué parte de lo que se ajusta es un peso: 20 de 80, 1/4."""
    a = Fraction(peso, _SUMA)
    return f"{a.numerator}/{a.denominator}"


def _ejemplo(total=40000):
    """El ejemplo del ajuste de enero, calculado con los pesos: lo que se ajusta suma «total» y solo se han movido los tres primeros."""
    toca = [total * x[2] / _SUMA for x in _AJUSTA]
    hay = [toca[0] + 1500, toca[1] + 500, toca[2] - 2000]
    return (f"Ejemplo: sin Tercio ni Gamma Global hay {n(total, 0)} €. Al Invesco le toca {_parte(_AJUSTA[0][2])}, {n(toca[0], 0)} €; si tiene {n(hay[0], 0)}, se venden {n(hay[0] - toca[0], 0)}. "
            f"Al Amundi, otros {n(toca[1], 0)} €; si tiene {n(hay[1], 0)}, se venden {n(hay[1] - toca[1], 0)}. A DBMFE le toca {_parte(_AJUSTA[2][2])}, {n(toca[2], 0)} €; si tiene {n(hay[2], 0)}, se compran {n(toca[2] - hay[2], 0)}.")


_por_bloque = lambda b: sum(x[2] for x in PERMANENTE if x[0] == b)
PERMANENTE_REGLAS = [
    ("La idea", [
        "**Son dos estrategias separadas.** La **ADAPTATIVA** es la que sigue las señales de esta web: las demás INSTRUCCIONES, la orden del mes y el simulador hablan solo de ella. La **PERMANENTE** tiene siempre los mismos pesos y no mira ninguna señal.",
        "**Ninguna orden de esta web toca la PERMANENTE:** ni peligro, ni burbuja, ni bolsa muy cara, ni compra.",
        "Para qué sirve: si las señales fallaran, la mitad del dinero no dependería de ellas.",
        "Se empieza con mitad y mitad. Después no se pasa dinero de una a otra para igualarlas."]),
    ("Cómo se ajusta: una vez al año, en enero", [
        "**1.** El primer viernes de enero, apunta lo que vale cada producto de la PERMANENTE. El primer ajuste es en el enero siguiente a montarla.",
        "**2.** Aparta Tercio y Gamma Global: no se ajustan. Suma todo lo demás.",
        "**3.** Calcula lo que le toca a cada uno, multiplicando esa suma por su parte: " + "; ".join(f"{x[1].split(',')[0].split(' (')[0]}, {_parte(x[2])}" for x in _AJUSTA) + ".",
        "**4.** Vende lo que le sobre a cada uno. Entre fondos de la misma entidad, usa el traspaso en vez de vender. Los ETF y el oro no se pueden traspasar.",
        "**5.** Con ese dinero, compra lo que le falte a los demás.",
        _ejemplo(),
        "Si lo que hay que mover en un producto no llega al mínimo de la entidad, se deja como está hasta el enero siguiente."]),
    ("El resto del año", [
        "**No se hace nada,** suba o baje la bolsa.",
        f"**Tercio y Gamma Global:** igual que en la ADAPTATIVA. Gamma Global no se toca. Tercio solo se vende si en enero llega al {TOPE_TERCIO} % de la PERMANENTE, y entonces hasta el {FIJO} %; ese dinero se suma al del paso 2.",
        "**Dinero nuevo:** las aportaciones de marzo y octubre van a la ADAPTATIVA (punto 7). Si algún día metes dinero en la PERMANENTE, va a lo que más lejos esté de su peso."]),
    ("Para no mezclar las dos", [
        "**En el simulador, escribe solo lo que tengas en la ADAPTATIVA.**",
        "Hay productos que están en las dos: cuenta en cada una solo lo suyo. De Tercio, en cada una su parte."]),
]


def permanente_html():
    filas = "".join(f"<tr><td>{_html(b)}</td><td>{_html(p)}</td><td><b>{q} %</b></td></tr>" for b, p, q, _ in PERMANENTE)
    s = [f"<h4>{_html(t)}</h4><ul>" + "".join(f"<li>{_html(p)}</li>" for p in puntos) + "</ul>" for t, puntos in PERMANENTE_REGLAS]
    s.insert(1, f'<h4>Qué lleva</h4><table><tr><th>Bloque</th><th>Producto</th><th>Peso</th></tr>{filas}</table>'
                f'<p class="nota">Por bloques: indexación, {_por_bloque("Indexación")} %; ANTIFRÁGIL, {_por_bloque("ANTIFRÁGIL")} %; GESTIÓN ACTIVA, {_por_bloque("GESTIÓN ACTIVA")} %.</p>')
    return ('<details class="instr" id="permanente"><summary>INSTRUCCIONES DE LA PERMANENTE: pesos fijos, sin señales</summary>' + "".join(s)
            + f'<p class="nota">Pesos a {FECHA_PERMANENTE}.</p></details>')


def permanente_txt():
    r = [f"INSTRUCCIONES DE LA PERMANENTE (pesos a {FECHA_PERMANENTE}; no depende de las señales ni de las órdenes de esta web)"]
    r += [f"  · {b}: {p}, {q} %" for b, p, q, _ in PERMANENTE]
    for t, puntos in PERMANENTE_REGLAS:
        r.append(t.upper())
        r += [f"  · {_txt(p)}" for p in puntos]
    return r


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
# Solo lo que se ha ordenado: la web no sabe, ni apunta, qué tiene el autor (eso se escribe en el simulador y no sale de su navegador).
# Los contadores, los meses que van dados: ventas (por peligro), sextos (burbuja), bajadas (muy cara) y compras. abaratada: ¿ha estado barata algún primer viernes desde la última vez muy cara o en
# burbuja? dentro: ¿se dio la compra entera y no ha habido ninguna venta después?
# rapida: ¿es la compra de RAPIDA meses?
CUENTAS = {"ventas": 0, "sextos": 0, "bajadas": 0, "compras": 0, "rapida": False, "abaratada": False, "dentro": False}
# mes: la última revisión, con sus datos, lo que ordenó (que; van, qué mes es; de, de cuántos) y los contadores de antes · debe: aportaciones que no se pudieron ordenar en su fecha por falta de datos (una por mes hasta ponerse al día)
# historial: cada orden dada, [viernes en que se da, tipo, orden, fecha que le corresponde]. De ahí sale el REGISTRO DE ÓRDENES (registro.py)
INICIO = {"semana": None, **CUENTAS, "debe": 0, "mes": None, "historial": []}
_copia = lambda x: json.loads(json.dumps(x))
VERSION = 8                                         # al cambiar lo que se apunta, uno más


def libreta_nueva():
    return {"version": VERSION, "entradas": [], "inicio": _copia(INICIO), "estado": _copia(INICIO)}


def rehacer(lib):
    """El estado que sale de repetir todas las entradas de la libreta."""
    est = _copia(lib["inicio"])
    for x in lib["entradas"]:
        est = avanzar(est, x[0], dict(zip(DATOS, x[1:], strict=True)))
    return est


def _al_dia(lib):
    """Una libreta de reglas anteriores: lo ya ordenado se queda como se dijo y las de hoy siguen desde ahí.
    La 7 (hasta el 26-12-2026) apuntaba «suelo» en lugar de la fase y de la señal de la Fed, y todas las compras eran de TRAMOS meses. En la 6 y anteriores (antes del plan del 25-12-2026), los sextos dados con la bolsa muy cara
    son los mismos de la burbuja (entonces no se distinguían), y se siguen contando por donde iban."""
    if lib.get("version") == VERSION:
        return lib
    if lib.get("version") == 7:
        ini = {**_copia(INICIO), **_copia(lib["estado"])}
        if ini["mes"]:
            ini["mes"].update(datos={k: ini["mes"]["datos"].get(k) for k in DATOS}, de=TOPES.get(ini["mes"]["que"], 0), antes={**CUENTAS, **ini["mes"]["antes"]})
        return {"version": VERSION, "entradas": [], "inicio": ini, "estado": _copia(ini)}
    v, m = lib["estado"], lib["estado"]["mes"]
    paso = v.get("paso") or {}
    ini = {**_copia(INICIO), "semana": v["semana"], "sextos": paso.get("van", 0) if paso.get("dir") == "baja" else 0, "debe": v.get("debe", 0), "historial": v["historial"]}
    if m:
        baja = m.get("paso") == "baja"
        ini["mes"] = {"mes": m["mes"], "viernes": m["viernes"], "datos": {**dict.fromkeys(DATOS), "ecy": m["ecy"]}, "nivel": "burbuja" if baja else None, "peligro": False, "que": "burbuja" if baja else None,
                      "van": m["van"] if baja else 0, "de": SEXTOS if baja else 0, "entra": bool(m["entra"]), "aportacion": m["aportacion"], "antes": {**CUENTAS, "sextos": m["van"] - 1 if baja else ini["sextos"]}}
    return {"version": VERSION, "entradas": [], "inicio": ini, "estado": _copia(ini)}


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


def apuntar(lib, viernes, d):
    """La libreta con el viernes de hoy ya aplicado."""
    lib = _copia(lib)
    d = {k: None if d[k] is None else float(d[k]) if k in ("ecy", "cape") else str(d[k]) if k == "fase" else bool(d[k]) for k in DATOS}
    v = f"{pd.Timestamp(viernes):%Y-%m-%d}"
    est = avanzar(lib["estado"], v, d)
    if est != lib["estado"]:
        lib["entradas"].append([v, *d.values()])
        lib["estado"] = est
    return lib


TOPES = {"peligro": VENTAS, "burbuja": SEXTOS, "muy cara": BAJADAS, "compra": TRAMOS}         # en cuántos meses se hace cada cosa; la compra, a veces en RAPIDA
_TIPO = {"peligro": "peligro", "burbuja": "burbuja", "muy cara": "muycara", "compra": "compra"}        # como se apunta en el registro


def _compra(d, barata, van, de):
    """Con la bolsa ya abaratada, ¿toca comprar este mes? (punto 6). van: los meses que ya van ordenados, de los que tiene la compra (de)."""
    apagadas = not any(d[x] for x in ALARMAS)
    if d["fase"] in EN_SUELO:
        return True
    if d["fase"] == "bajista":                                               # solo el primer tercio
        return barata and not van and (apagadas or d["fed"])
    return van < de and (apagadas or van > 0)


def _decide(c, d):
    """La revisión de un mes con todos los datos: ({que, van, de, entra}, contadores). Aquí está toda la regla (puntos 1 a 7). c: los contadores de antes.
    que: «peligro», «burbuja», «muy cara», «compra» o None; van: qué mes es; de: de cuántos; si van pasa de ese número, ya estaba todo ordenado; entra: ¿la aportación va a la indexación?"""
    c, z = dict(c), _nivel(d["ecy"], d["cape"], d["curva"])
    barata, alta = z in ("barata", "muy barata"), z in ("burbuja", "muy cara")
    if barata:
        c.update(abaratada=True, bajadas=0)
    elif alta:
        c["abaratada"] = False
    de_compra = RAPIDA if c["rapida"] else TRAMOS
    if _peligro(d):                                                          # 3
        que, van = "peligro", c["ventas"] + 1
        c.update(ventas=van, sextos=0, compras=0, rapida=False, dentro=False)
    elif z == "burbuja":                                                     # 4
        que, van = "burbuja", c["sextos"] + 1
        c.update(sextos=van, ventas=0, bajadas=0, compras=0, rapida=False, dentro=False)
    elif z == "muy cara":                                                    # 5. Si ya se vendió por peligro, no se baja más
        que, van = (None, 0) if c["ventas"] else ("muy cara", c["bajadas"] + 1)
        c.update(bajadas=van or c["bajadas"], compras=0, rapida=False, dentro=False)
    elif c["abaratada"] and _compra(d, barata, c["compras"], de_compra):      # 6
        que, van = "compra", c["compras"] + 1
        if d["fase"] == "confirmado" and van <= RAPIDA:                      # las dos señales: se acaba en RAPIDA meses, contando el que ya vaya
            c["rapida"], de_compra = True, RAPIDA
        c.update(compras=van, ventas=0, sextos=0, dentro=c["dentro"] or van >= de_compra)
    else:
        que, van = None, 0
        if c["compras"] >= de_compra and d["fase"] == "bajista":             # la compra está hecha y la bolsa vuelve a caer: la próxima será otra
            c.update(compras=0, rapida=False)
    topes = {**TOPES, "compra": de_compra}
    c.update({k: min(c[k], topes[t] + 1) for k, t in (("ventas", "peligro"), ("sextos", "burbuja"), ("bajadas", "muy cara"), ("compras", "compra"))})      # de «ya está todo» no se pasa
    return {"que": que, "van": min(van, topes[que] + 1) if que else 0, "de": topes[que] if que else 0, "entra": que == "compra" or que is None and barata and c["dentro"]}, c


def _posibles(c, d):
    """[(datos, resultado)]: con cada dato que falta se prueban todos sus valores."""
    return [(x, _decide(c, x)) for x in _abiertos(d)]


def _faltan(c, d):
    """Cuáles de los datos que faltan cambian el resultado."""
    res, faltan = _posibles(c, d), [k for k in DATOS if d[k] is None]
    igual = lambda x, k: tuple(v for q, v in x.items() if q != k)
    cambia = []
    for k in faltan:
        ve = {}
        for x, r in res:
            ve.setdefault(igual(x, k), []).append(r)
        if any(_unico(v) is None for v in ve.values()):
            cambia.append(k)
    return cambia or faltan


def avanzar(est, viernes, d):
    """Aplica al estado el viernes que se acaba de cerrar. d: lo que decide (DATOS). Solo hace algo el primer viernes de mes, o el primero en que estén los datos que deciden."""
    est = _copia(est)
    v = pd.Timestamp(viernes).normalize()
    hoy, mes, m = f"{v:%Y-%m-%d}", f"{v:%Y-%m}", est["mes"]
    if est["semana"] and hoy < est["semana"]:
        return est
    est["semana"] = hoy
    if m and m["mes"] == mes:
        return est
    antes = {k: est[k] for k in CUENTAS}
    sale = _unico(r for _, r in _posibles(antes, d))
    if sale is None:
        return est
    r, c = sale
    f_ = hoy if m else f"{primer_viernes(v.year, v.month):%Y-%m-%d}"         # la primera vez que se usa la libreta, el mes ya puede estar empezado
    sin_mirar = pd.period_range(pd.Period(m["mes"], "M") + 1, pd.Period(mes, "M")) if m else [v]        # si un mes entero faltó un dato, su aportación se da ahora
    est["debe"] += sum(x.month in MESES for x in sin_mirar)
    est.update(c)
    m = est["mes"] = {"mes": mes, "viernes": f_, "datos": {k: d[k] for k in DATOS}, "nivel": nivel(d), "peligro": peligro(d), **r, "aportacion": None, "antes": antes}
    if hay_orden(m):
        est["historial"].append([hoy, tipo(m), f"{TITULO[m['que']]}: {orden(m['que'], m['van'], m['de'])}", f_])
    if est["debe"]:
        m["aportacion"], est["debe"] = "indexación" if r["entra"] else "ANTIFRÁGIL", est["debe"] - 1
        est["historial"].append([hoy, "aportacion", f"Aportación de {_A} €: " + ("a la indexación" if r["entra"] else "al bloque de ANTIFRÁGIL que menos pese"), f_])
    est["historial"] = est["historial"][-300:]
    return est


def compra_hecha(c):
    """¿Se han ordenado ya todos los meses de la compra? c: los contadores."""
    return c["compras"] >= (RAPIDA if c["rapida"] else TRAMOS)


def tipo(m):
    """Cómo se apunta esa orden en el registro."""
    return _TIPO[m["que"]] + (str(m["van"]) if m["que"] == "peligro" else "")


def hay_orden(m):
    """¿La revisión de ese mes ordenó mover algo entre la indexación y ANTIFRÁGIL?"""
    return bool(m and m["que"] and m["van"] <= m["de"])


def sigue(est, d):
    """(True, False o None, por qué): la orden de la última revisión, ¿la darían también las reglas con los datos de hoy?"""
    m = est["mes"]
    res = {(r["que"], r["van"]) == (m["que"], m["van"]) for _, (r, _) in _posibles(m["antes"], d)}
    if res == {True}:
        return True, {"peligro": "sigue el peligro", "burbuja": "la bolsa sigue en burbuja", "muy cara": "la bolsa sigue muy cara", "compra": "se sigue cumpliendo lo que hace falta para comprar"}.get(m["que"], "nada ha cambiado")
    if len(res) > 1:
        return None, "hoy falta " + y_(NOMBRE_DATO[k] for k in _faltan(m["antes"], d))
    r = _unico(r["que"] for _, (r, _) in _posibles(m["antes"], d))
    return False, {"peligro": "ahora hay peligro", "burbuja": "ahora la bolsa está en burbuja", "muy cara": "ahora la bolsa está muy cara", "compra": "ahora toca comprar"}.get(
        r, {"peligro": "ya no hay peligro", "burbuja": "la bolsa ya no está en burbuja", "muy cara": "la bolsa ya no está muy cara", "compra": "ya no se cumple lo que hace falta para comprar"}[m["que"]])


# ---------------------------------------------------------------- qué toca ahora
SI, FALTA, MIRA, NO = "SÍ", "NO SE PUEDE DECIDIR HOY", "COMPRUÉBALO", "NO"
_MESF, _APOR, _TOPE, _FONDO = "Orden del mes", f"Aportación de {_A} €", "Tope de Tercio", "Fondo de indexación"
TITULO = {"peligro": "Peligro", "burbuja": "Burbuja", "muy cara": "Bolsa muy cara", "compra": "Compra"}
NOMBRE_DATO = {"ecy": "el ECY de Shiller", "cape": "el CAPE de Shiller", "paro": "el paro (regla de Sahm)", "inflacion": "la inflación", "curva": "la curva de tipos",
               "bajo": f"la distancia del S&P 500 a su media de {MEDIA} semanas", "fase": "saber si hay corrección, tendencia bajista o suelo", "fed": "el balance de la Fed"}
NOMBRE_ALARMA = {"paro": "el paro", "inflacion": "la inflación", "curva": "la curva de tipos"}
FRASE_FASE = {"confirmado": "Hay suelo, y lo dan las dos señales", "normal": "El S&P 500 no está en corrección ni en tendencia bajista", "correccion": "El S&P 500 está en una corrección", "superada": "El S&P 500 ha superado una corrección", "bajista": "Hay tendencia bajista y todavía no hay suelo", "suelo": "Hay suelo", None: "No se sabe si hay corrección, tendencia bajista o suelo"}
FRASE_NIVEL = {"burbuja": "La bolsa está en burbuja", **{z: f"La bolsa está {z}" for z in NIVELES[1:3]}, "intermedia": "La bolsa no está ni cara ni barata", **{z: f"La bolsa está {z}" for z in NIVELES[4:]}, None: "No se sabe cómo de cara está la bolsa"}
_PARTE = {1: "todo", 2: "la mitad", 3: "un tercio", 4: "un cuarto", 5: "un quinto", 6: "un sexto"}


def y_(xs):
    """«a, b y c»."""
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1] if xs else ""


def orden(que, van, de=None):
    """La orden de un mes, en una frase y sin el punto final. de: en cuántos meses se hace; sin él, los de siempre."""
    if que == "peligro":
        return ("vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL, y pásala a ANTIFRÁGIL; si tienes esa cantidad o menos, véndela toda, con el PIAS (1.º de 2)" if van == 1 else
                "vende toda la indexación que te quede, con el PIAS, y pásala a ANTIFRÁGIL (2.º de 2)")
    de = de or TOPES[que]
    q = de + 1 - van
    if que == "burbuja":
        return (f"pasa {_PARTE[q]} de {'tus' if van == 1 else 'lo que te quede en tus'} fondos de indexación a ANTIFRÁGIL" if q > 1 else "pasa toda la indexación que te quede, con el PIAS, a ANTIFRÁGIL") + f" (mes {van} de {SEXTOS})"
    if que == "muy cara":
        return f"pasa a ANTIFRÁGIL {_PARTE[q]} {'de ' if q > 1 else ''}lo que {'sobra' if van == 1 else 'siga sobrando'} en la indexación (mes {van} de {BAJADAS})"
    return f"pasa {_PARTE[q]} {'de lo' if q == 2 and van > 1 else 'lo' if q == 1 else 'de'} {'que quede en ' if van > 1 else ''}ANTIFRÁGIL a la indexación (mes {van} de {de})"


def aclara(que, van, de):
    """Por qué la fracción crece cada mes y el dinero no: solo en los meses de en medio, que son los que dicen «un quinto», «un cuarto»… de lo que queda."""
    q = de + 1 - van
    if que not in ("burbuja", "muy cara", "compra") or van < 2 or q < 2:
        return ""
    mes, total, sale = 10000, 10000 * de, 10000 * (van - 1)
    donde = {"burbuja": "en los fondos de indexación", "muy cara": "de más en la indexación", "compra": "en ANTIFRÁGIL"}[que]
    return (f"{may(_PARTE[q])} de lo que queda es lo mismo que {_PARTE[de]} de lo que había al empezar, si los precios no cambian. Ejemplo: había {n(total, 0)} € {donde} y ya han salido {n(sale, 0)} €. "
            f"De los {n(total - sale, 0)} € que quedan, {_PARTE[q]} son otros {n(mes, 0)} €.")


def detalle(que, van):
    """Lo que hay que saber para hacerla bien."""
    minimo = f" Si no llega a {_MIN}, este mes nada."
    if que == "peligro":
        return "Si no tienes indexación, nada." + minimo
    if que == "burbuja":
        return ("El PIAS no se toca: se vende entero el último mes. " if van < SEXTOS else "") + "Si no tienes indexación, nada." + minimo
    if que == "muy cara":
        return "Sobra lo que pase de un tercio de lo que suman la indexación y ANTIFRÁGIL; si no pasa, nada. El PIAS no se toca." + minimo
    return "Si no tienes nada en ANTIFRÁGIL, nada." + minimo


def encendidas(d):
    """Las alarmas encendidas, por su nombre."""
    return [NOMBRE_ALARMA[k] for k in ALARMAS if d[k]]


def _alarmas_en(si):
    """«está encendida la alarma del paro», «están encendidas las alarmas del paro y la inflación»."""
    return f"{'está encendida la alarma de ' if len(si) == 1 else 'están encendidas las alarmas de '}{y_(si)}".replace("de el ", "del ")


def _espera(d):
    """Qué falta para comprar, con la bolsa ya abaratada: «hay tendencia bajista, todavía no hay suelo y está encendida la alarma del paro»."""
    si = encendidas(d)
    x = {"bajista": ["hay tendencia bajista", "todavía no hay suelo"], None: ["no se sabe si hay corrección, tendencia bajista o suelo"]}.get(d["fase"], []) + ([_alarmas_en(si)] if si else [])
    return y_(x) or "no se puede comprar todavía"


def porque(m):
    """Por qué sale lo que sale en una revisión, en una o dos frases."""
    d, z, a, van = m["datos"], m["nivel"], m["antes"], m["van"]
    if m["que"] == "peligro":
        x = f"Hay peligro: el S&P 500 está por debajo de su media de {MEDIA} semanas y {_alarmas_en(encendidas(d))}."
        return x + ("" if van <= VENTAS else " Las dos ventas ya se ordenaron: no debería quedar nada en la indexación.")
    if m["que"] == "burbuja":
        return "La bolsa está en burbuja: se sale del todo, poco a poco." if van <= SEXTOS else f"La bolsa sigue en burbuja y los {SEXTOS} meses ya se ordenaron. Si algo no se pasó por no llegar a {_MIN}, pásalo cuando llegue."
    if m["que"] == "muy cara":
        return "La bolsa está muy cara: se baja poco a poco, hasta dejar en la indexación un tercio." if van <= BAJADAS else f"La bolsa sigue muy cara y los {BAJADAS} meses ya se ordenaron: se queda el tercio."
    if m["que"] == "compra":
        if van > m["de"]:
            return f"La compra ya se ordenó entera. Si algo no se pasó por no llegar a {_MIN}, pásalo cuando llegue."
        sin = "La bolsa se ha abaratado y las tres alarmas están apagadas" if not encendidas(d) else "La compra ya está empezada y se termina, aunque haya alguna alarma encendida"
        return {"suelo": f"La bolsa se ha abaratado y hay suelo: se vuelve en {m['de']} meses.",
                "confirmado": f"La bolsa se ha abaratado y el suelo lo dan las dos señales, la subida del {REBOTE} % y el panel: " + ("se vuelve en 2 meses, en vez de en 3." if m["de"] == RAPIDA else "se termina la compra."),
                **dict.fromkeys(("normal", "correccion", "superada"), f"{sin}. No hay tendencia bajista, así que no hay suelo que esperar."),
                "bajista": "La bolsa está barata y " + ("la Fed está metiendo dinero de golpe con la inflación baja" if encendidas(d) else "las tres alarmas están apagadas") + ": se adelanta el primer tercio, sin esperar al suelo."}.get(
                    d["fase"], "La bolsa se ha abaratado y se cumple lo que hace falta para comprar.")
    if z == "muy cara":
        return "La bolsa está muy cara, pero ya se vendió por peligro: no se baja más."
    if a["compras"] and not compra_hecha(a):
        return f"La compra va por el mes {a['compras']} de {RAPIDA if a['rapida'] else TRAMOS}. Este mes se espera: {_espera(d)}."
    if a["dentro"]:
        return "La compra ya se hizo entera: la indexación se queda como está."
    if z in ("barata", "muy barata"):
        return f"La bolsa está {z}, pero {_espera(d)}. Se espera."
    x = FRASE_NIVEL[z]
    return f"{x}. Se ha abaratado, pero {_espera(d)}. Se espera." if a["abaratada"] else f"{x} y no se ha abaratado desde la última vez que estuvo muy cara. Todo se queda como está."


def _festivo(d):
    """¿Cierra ese viernes la Bolsa de Nueva York? Año Nuevo, Viernes Santo, 19 de junio (desde 2022), 4 de julio y Navidad; de los tres últimos, también el viernes si caen en sábado."""
    d = pd.Timestamp(d).normalize()
    s, fijos = d + pd.Timedelta(days=1), ((7, 4), (12, 25), *(((6, 19),) if d.year >= 2022 else ()))
    return ((d.month, d.day) in ((1, 1), *fijos) or (s.month, s.day) in fijos) or d == pd.Timestamp(easter(d.year)) - pd.Timedelta(days=2)


def cierre(viernes):
    """El último día con bolsa de la semana que acaba ese viernes: si es festivo, el jueves."""
    v = pd.Timestamp(viernes).normalize()
    return v - pd.Timedelta(days=int(_festivo(v)))


def con_festivo(d):
    return f"{f(d)}{f' (festivo: cuenta el cierre del {f(cierre(d))} y la orden sale el sábado)' if _festivo(d) else ''}"


def revisiones(hoy, viernes, est):
    """(¿está hecha la de este mes?, ¿sale todavía su orden?, la próxima)."""
    hoy, v, m = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}", est["mes"]
    pv = primer_viernes(hoy.year, hoy.month)
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])        # lo segundo: se decidió el último viernes del mes y hoy ya es el siguiente
    prox = proxima_revision(hoy) if hecho or hoy <= pv else primer_viernes(*((hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)))
    return hecho, hecho and (hoy - pd.Timestamp(m["viernes"])).days <= 7, prox


def prevista(est, d, cuando):
    """La revisión que saldría el día «cuando» si los datos fueran los de hoy; None si no se puede saber."""
    fut = avanzar({**est, "semana": None}, cuando, d)["mes"]
    return fut if fut and fut["mes"] == f"{pd.Timestamp(cuando):%Y-%m}" else None


def entraria(est, d):
    """Con los datos de hoy, ¿la aportación iría a la indexación? True, False o None (no se sabe)."""
    return _unico(r["entra"] for _, (r, _) in _posibles(est["mes"]["antes"] if est["mes"] else {k: est[k] for k in CUENTAS}, d))


def compraria(est, d):
    """¿Tocaría comprar con los datos de hoy? True, False, None (no se sabe) o «hecha» (toca, pero ya está todo ordenado)."""
    return _unico(("hecha" if r["van"] > r["de"] else True) if r["que"] == "compra" else False for _, (r, _) in _posibles({k: est[k] for k in CUENTAS}, d))


def may(t):
    return t[0].upper() + t[1:]


def orden_del_mes(hoy, viernes, d, est):
    """Todo lo que hay que decir de la orden del mes, para la tabla, el resumen y el tablero (tablero.py):
    estado; clase («vende», «compra», «nada» o «falta»); titular (lo que hay que hacer); porque; detalle; paso (mes, de cuántos); hecha: la orden de este mes si su semana ya pasó, y si sigue
    en pie; luego: la próxima revisión y lo que saldría si los datos fueran los de hoy; texto: todo seguido."""
    hoy, m = pd.Timestamp(hoy).normalize(), est["mes"]
    pv = primer_viernes(hoy.year, hoy.month)
    hecho, reciente, prox = revisiones(hoy, viernes, est)
    r = {"estado": NO, "clase": "nada", "titular": "Ahora no tienes que mover nada", "porque": "", "detalle": "", "paso": None, "aclara": "", "hecha": None, "luego": None}

    def luego(cuando):
        x = prevista(est, d, cuando)
        r["luego"] = {"fecha": con_festivo(cuando), "se_sabe": x is not None, "orden": orden(x["que"], x["van"], x["de"]) if hay_orden(x) else None, "porque": porque(x) if x else "",
                      "aclara": aclara(x["que"], x["van"], x["de"]) if hay_orden(x) else ""}
        return x
    if hecho:                                       # la revisión de este mes ya está hecha: la orden sale durante su semana; después está en el registro
        luego(prox)
        r["porque"] = porque(m)
        if not reciente or not hay_orden(m):
            r["porque"] += " Se decide una vez al mes, el primer viernes."
        if hay_orden(m) and reciente:
            t = orden(m["que"], m["van"], m["de"])
            titular, _, resto = re.sub(r" \([^()]*de \d\)$", "", t).partition("; ")
            r.update(estado=SI, clase="compra" if m["que"] == "compra" else "vende", titular=may(titular), detalle=(f"{may(resto)}. " if resto else "") + detalle(m["que"], m["van"]), paso=(m["van"], m["de"]), aclara=aclara(m["que"], m["van"], m["de"]),
                     texto=f"{may(t)}. {porque(m)} {detalle(m['que'], m['van'])} Tocaba el {f(m['viernes'])}.")
        elif hay_orden(m):
            si, por = sigue(est, d)
            r["hecha"] = {"fecha": f(m["viernes"]), "orden": orden(m["que"], m["van"], m["de"]), "sigue": si, "por": por}
            r["paso"] = (m["van"], m["de"])
            r["texto"] = (f"Nada nuevo. La de este mes salió con el cierre del {f(cierre(m['viernes']))}: {orden(m['que'], m['van'], m['de'])}. Si no la hiciste, "
                          + (f"sigue en pie: {por}." if si else f"ya no la hagas: {por}." if si is False else f"no se puede saber si sigue en pie: {por}.") + f" La siguiente, el {con_festivo(prox)}.")
        else:
            r.update(titular="Este mes no hay nada que mover", texto=f"Este mes no hay orden nueva. {porque(m)} Se vuelve a mirar el {con_festivo(prox)}.")
    elif hoy > pv:                                  # el primer viernes ya cerró, pero falta un dato que decide
        c = {k: est[k] for k in CUENTAS}
        que = [NOMBRE_DATO[k] for k in _faltan(c, d)]
        espera = f"Falta{'n' if len(que) > 1 else ''} {y_(que)}. No muevas nada: se decide el primer viernes en que esté{'n' if len(que) > 1 else ''}."
        if any(hay_orden(x) for _, (x, _) in _posibles(c, d)):
            r.update(estado=FALTA, clase="falta", titular="No muevas nada: falta un dato", porque=espera, texto=espera)
        else:
            r.update(porque=espera, texto=f"Con los datos que hay, este mes no saldría ninguna orden. {espera}")
    else:                                           # antes del primer viernes: lo que saldría con los datos de hoy
        x = luego(pv)
        r["texto"] = f"Se mira el {con_festivo(pv)}. " + ("Hoy falta un dato para saber qué saldría." if x is None else
                                                          f"Con los datos de hoy saldría: {orden(x['que'], x['van'], x['de'])}. {porque(x)}" if hay_orden(x) else f"Con los datos de hoy no se movería nada. {porque(x)}")
    return r


def que_toca(hoy, viernes, d, est, dolar, capitulacion=False):
    """Lo que toca con los datos de hoy: [(qué, estado, explicación)]. viernes: el último cerrado; d: lo que decide (DATOS); dolar: «caro», «barato» o None; est: el «estado» de la libreta, ya avanzado."""
    hoy, m = pd.Timestamp(hoy).normalize(), est["mes"]
    pv = primer_viernes(hoy.year, hoy.month)
    hecho, reciente, _ = revisiones(hoy, viernes, est)
    apor = lambda x: "a la indexación" if x == "indexación" else "al bloque de ANTIFRÁGIL que menos pese"
    prox_a = lambda despues=False: f"La próxima, el {con_festivo(proxima_aportacion(hoy, despues))}."
    o = orden_del_mes(hoy, viernes, d, est)
    fo = [(_MESF, o["estado"], o["texto"])]
    if hecho:
        fo.append((_APOR, SI, f"{may(apor(m['aportacion']))}. Tocaba el {f(m['viernes'])}.") if m["aportacion"] and reciente else (_APOR, NO, prox_a(True)))
        if reciente:
            fo.append((_TOPE, MIRA, f"Si pesa el {TOPE_TERCIO} % o más del total, véndelo hasta el {FIJO} %, {'a la indexación' if m['que'] == 'compra' else 'a ANTIFRÁGIL'}."))
    elif hoy > pv:
        toca = hoy.month in MESES or est["debe"]
        fo.append((_APOR, FALTA, o["porque"]) if toca else (_APOR, NO, prox_a()))
    else:
        x = prevista(est, d, pv)
        fo.append((_APOR, NO, f"Se mira el {con_festivo(pv)}. " + ("Hoy falta un dato para saber adónde iría." if x is None else f"Con los datos de hoy iría {apor(x['aportacion'])}.")) if hoy.month in MESES or x and x["aportacion"] else (_APOR, NO, prox_a()))
    if capitulacion:
        fo.append(("Parte especulativa", SI, "Señal de rebote de 1 a 3 meses (capitulación a corto)."))
    if any(b in (SI, MIRA) and "a la indexación" in t for _, b, t in fo):
        fo.append((_FONDO, {"caro": "ACWI", "barato": "S&P 500"}.get(dolar, FALTA),
                   f"Dólar {dolar}: {FONDO_ACWI if dolar == 'caro' else FONDO_SP}." if dolar else "Falta el índice del dólar (DXY). Espera a que vuelva el dato."))
    return comprobar(fo, est if hecho and reciente else None)


def comprobar(toca, est=None):
    """Última barrera: órdenes repetidas, opuestas o con huecos no salen (error: «NO SE PUEDE DECIDIR HOY»). est: el estado, si sale la orden de la última revisión."""
    ya = [a for a, _, _ in toca]
    if len(set(ya)) != len(ya):
        raise ValueError("hay dos órdenes para lo mismo")
    si, m = {a: c for a, b, c in toca if b == SI}, est and est["mes"]
    if m and m["que"] in ("peligro", "burbuja", "muy cara") and "a la indexación" in si.get(_APOR, "").lower():
        raise ValueError("hay una orden de vender indexación y otra de comprarla")
    if m and m["que"] == "compra" and "ANTIFRÁGIL" in si.get(_APOR, ""):
        raise ValueError("con una compra, la aportación tiene que ir a la indexación")
    for a, b, c in toca:
        if b not in (SI, FALTA, MIRA, NO, "ACWI", "S&P 500") or re.search(r"\bNone\b|\bnan\b|\{|\}|  |\.\.", c):
            raise ValueError(f"orden con huecos: {a}: {c}")
    return toca
