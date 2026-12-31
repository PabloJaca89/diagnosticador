"""¿LAS ÓRDENES DE LA WEB SON LAS DE LAS INSTRUCCIONES? Sin consultas ni datos de pago. Uso: python pruebas/prueba_ordenes.py [historias]

1. Un seguidor que cumple al pie de la letra lo que dice la web (seguidor.py) tiene que acabar cada semana con la misma cartera que la simulación con la que
   se calculó «Qué habría pasado» (simulacion.py, escrita aparte a partir de las INSTRUCCIONES): con las señales reales de 1998 a 2026 y con historias
   inventadas que pasan por todas las combinaciones. Las rentabilidades son inventadas: aquí solo se compara quién hace qué y cuánto.
2. Con un dato perdido, la web no puede dar una orden que dependa de él, ni decir «NO» si con él podría ser «SÍ». Y con cortes de semanas o de meses, al
   volver el dato no se pierde ni se repite ninguna aportación ni ningún mes de una venta o de una compra.
3. La libreta de órdenes: se rehace desde el principio y sale lo mismo, y dañada se detecta. La de antes del plan nuevo se pone al día sin perder lo ya ordenado.
4. Cómo de cara está la bolsa, las alarmas, el peligro y la señal de la Fed, contados uno a uno (NIVELES, INFLACION, SENAL_FED), y unas cuantas situaciones (CASOS). El peligro, también con el segundo cálculo
   (verificacion.py) y con todas las combinaciones; y con los datos reales, los viernes de 2020 en que la bolsa estaba barata y con suelo. La tendencia bajista y el suelo se prueban en prueba_puntos.py.
5. La tabla «Qué habría pasado» corresponde a estas reglas y no a otras (pasado.json), también en el fondo al que va el dinero nuevo: la regla del dólar.
6. Un viernes festivo no tiene cierre: el que cuenta es el del jueves, y así lo dicen la orden y el simulador.
7. Las pruebas sirven: con errores metidos a propósito en las reglas, tienen que fallar.
"""
import collections
import csv
import datetime as dt
import hashlib
import itertools
import json
import os
import random
import re
import sys
import tempfile
import types
from concurrent.futures import ProcessPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import seguidor  # noqa
import simulacion as Z  # noqa
import verificacion  # noqa

MOV = {"index": (.0018, .024), "tercio": (.002, .028), "bonos": (.001, .02), "tendencia": (.0009, .015), "neutral": (.0011, .008), "oro": (.0014, .022)}
fecha = lambda v: f"{v:%Y-%m-%d}"
SI_NO = ("paro", "inflacion", "curva", "bajo", "fed")
FASES = ("normal", "correccion", "superada", "bajista", "suelo", "confirmado")
SIGUE = {"normal": ("correccion", "correccion", "bajista"), "correccion": ("superada", "bajista", "normal"), "superada": ("normal", "correccion", "bajista"), "bajista": ("suelo", "suelo", "confirmado"),
         "suelo": ("confirmado", "normal", "correccion", "bajista"), "confirmado": ("normal", "correccion", "bajista")}      # de qué fase se va a cuál. confirmado: el suelo lo dan las dos señales


def del_dia(x):
    """Lo que se sabía un viernes, a partir de una fila de senales.csv."""
    return Z.Dia(float(x["ecy"]), float(x["cape"]), float(x["sahm"]) >= 0.5, float(x["infla6"]) >= 2.5 and float(x["infla"]) > 3, float(x["curva_min"]) < 0, x["bajo40"] == "1", x["fase"], x["fed"] == "1")


def reales():
    with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as g:
        f = list(csv.DictReader(g))
    return [dt.date.fromisoformat(x["viernes"]) for x in f], [del_dia(x) for x in f]


def historia(R, n=520):
    """n viernes, desde un primer viernes de mes, con el ECY y el CAPE dando vueltas por todos sus tramos, y las alarmas, la media, la fase y la señal de la Fed cambiando en rachas al azar."""
    v0 = Z.primer_viernes_de(2000, R.randint(1, 12))
    ec, ca, me, mc, x = R.uniform(0.5, 3.5), R.uniform(18, 38), 2.0, 28.0, {**dict.fromkeys(SI_NO, False), "fase": "normal"}
    alto, techo = R.choice([3.8, 3.8, 7.5]), R.choice([29, 40, 40])
    rap, pa = R.choice([.02, .06, .15]), R.choice([.01, .03, .08])
    veces, cambia = {"paro": 1, "inflacion": 1, "curva": 1, "bajo": 2, "fed": 2}, R.choice([1, 3])
    dias = []
    for _ in range(n):
        me, mc = R.uniform(.5, alto) if R.random() < rap else me, R.uniform(15, techo) if R.random() < rap else mc
        ec += (me - ec) * R.choice([.1, .3, .6]) + R.gauss(0, .03)
        ca += (mc - ca) * R.choice([.1, .3, .6]) + R.gauss(0, .1)
        for k in SI_NO:
            if R.random() < pa * veces[k]:
                x[k] = not x[k]
        if R.random() < pa * cambia:                                # al suelo solo se llega desde una tendencia bajista
            x["fase"] = R.choice(SIGUE[x["fase"]])
        dias.append(Z.Dia(ec, ca, **x))
    return [v0 + dt.timedelta(weeks=i) for i in range(n)], dias


def rentas(n, semilla, viva=1.0):
    R = random.Random(semilla)
    return [{k: max(-.5, R.gauss(m * (viva if k == "tercio" else 1), s * (viva if k == "tercio" else 1))) for k, (m, s) in MOV.items()} for _ in range(n)]


def web(g, est, v, d, dolar="caro", dias=1):
    """Las órdenes que enseña la web «dias» después del viernes v. d: lo que se sabe (Dia o dict; None, lo que falta)."""
    return g.que_toca(v + dt.timedelta(days=dias), v, d if isinstance(d, dict) else d._asdict(), est, dolar)


def seguir(g, v, dias, capital, semilla, viva=1.0, cada=None, r=None, abaratada=False):
    """El seguidor contra la simulación.
    Devuelve (órdenes cumplidas, diferencias, qué se hizo cada día). cada(t, estado antes): para probar otras cosas.
    r: las rentabilidades de cada viernes; si no se dan, inventadas. abaratada: ¿había estado barata antes de empezar?"""
    r, s = r or rentas(len(v), semilla, viva), seguidor.Seguidor(capital)
    caja = {"est": {**g.libreta_nueva()["estado"], "abaratada": abaratada}, "n": 0, "mal": [], "hecho": []}

    def dentro(t, c, h):
        if t:
            s.crece(r[t])
        antes = caja["est"]
        est = caja["est"] = g.avanzar(antes, v[t], dias[t]._asdict())
        try:
            hs = s.cumple(web(g, est, v[t], dias[t]), v[t])
        except Exception as ex:  # noqa
            hs = [(f"error: {type(ex).__name__}: {str(ex)[:300]}", 0)]
        caja["n"] += len(h)
        caja["hecho"] += [[fecha(v[t]), sorted(q for q, _ in hs)]] if hs else []
        if max(abs(s.x[k] - c.x[k]) for k in c.x) > 1e-6 * c.total():
            caja["mal"].append(f"{v[t]:%d-%m-%Y}: por las INSTRUCCIONES {[(q, round(m)) for q, m in h]}, por la web {[(q, round(m)) for q, m in hs]}")
            s.x = dict(c.x)
        if cada:
            cada(t, antes)

    Z.simular(v, dias, r, capital, 0.0, dentro, abaratada=abaratada)
    return caja["n"], caja["mal"], caja["hecho"]


def _es_orden(b, c, v):
    return b == "SÍ" or b == "COMPRUÉBALO" and f"Tocaba el {v:%d-%m-%Y}" in c


def _ordenes(toca, v):
    """{qué: lo que manda hacer, sin el porqué}."""
    return {x: (b, re.split(r"\. (?=La bolsa|La compra|Hay peligro|Tocaba)", c)[0]) for x, b, c in toca if _es_orden(b, c, v)}


def sin_dato(g, est, v, d, R):
    """Quita datos un viernes y compara con todo lo que podría salir si estuvieran. Devuelve los fallos."""
    mal, d = [], d._asdict()
    TODOS = {"ecy": (0.9, 1.5, 2.3, 2.5, 3.0, 5.5), "cape": (20, 29.9, 30, 34.9, 35), "fase": FASES, **{k: (True, False) for k in SI_NO}}
    for _ in range(3):
        faltan = R.sample(list(d), R.choice([1, 1, 2, 2, 3]))
        hueco = {k: None if k in faltan else x for k, x in d.items()}
        est1 = g.avanzar(est, v, hueco)
        falta = web(g, est1, v, hueco)
        f, dudas = _ordenes(falta, v), {x for x, b, _ in falta if b == g.FALTA}
        dato = f"(sin {', '.join(faltan)}; {d})"
        if dudas and not all(any(g.NOMBRE_DATO[k] in c for k in faltan) for _, b, c in falta if b == g.FALTA):
            mal.append(f"{v:%d-%m-%Y}: no dice qué dato falta {dato}")
        llenos = [{}]
        for k in faltan:
            llenos = [{**x, k: y} for x in llenos for y in TODOS[k]]
        for x in R.sample(llenos, min(len(llenos), 14)):
            d2 = {**d, **x}
            est2 = g.avanzar(est, v, d2)
            ll = _ordenes(web(g, est2, v, d2), v)
            for q in f:
                if q not in ll or ll[q] != f[q]:
                    mal.append(f"{v:%d-%m-%Y}: sin un dato ordena «{q}: {f[q][1]}» y con él no {dato}")
            for q in ll:
                if q not in f and q not in dudas and q != "Tope de Tercio" and q != "Fondo de indexación":
                    mal.append(f"{v:%d-%m-%Y}: sin un dato no avisa de «{q}: {ll[q][1]}» {dato}")
            # y si el dato vuelve el mismo viernes, todo queda como si no hubiera faltado (salvo lo que se sabía al decidir, que se apunta como estaba)
            luego = g.avanzar(est1, v, d2)
            limpio = lambda z: {**z, "mes": {k: q for k, q in (z["mes"] or {}).items() if k not in ("datos", "nivel", "peligro")}}
            if limpio(luego) != limpio(est2):
                mal.append(f"{v:%d-%m-%Y}: al volver el dato no queda igual {dato}")
    return mal


def cortes(g, semilla):
    """Datos que faltan durante semanas o meses: ni órdenes perdidas ni repetidas. Devuelve los fallos."""
    R = random.Random(semilla)
    v, dias = historia(R, 520)
    r, s, est, mal = rentas(520, semilla), seguidor.Seguidor(100000.0), g.libreta_nueva()["estado"], []
    quedan, debidas, dadas, ult, orden_mes = dict.fromkeys(Z.Dia._fields, 0), 0, 0, {}, set()
    for t in range(520):
        if t:
            s.crece(r[t])
        for k in quedan:
            quedan[k] = quedan[k] - 1 if quedan[k] > 0 else R.randint(1, 11) if t > 8 and R.random() < 0.012 else 0
        d = {k: None if quedan[k] else x for k, x in dias[t]._asdict().items()}
        est = g.avanzar(est, v[t], d)
        try:
            toca = web(g, est, v[t], d)
            for n in (3, 6, 7):                                     # los demás días de la semana también tiene que haber órdenes, sin errores
                web(g, est, v[t], d, dias=n)
            hs = s.cumple(toca, v[t])
        except Exception as ex:  # noqa
            return [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {type(ex).__name__}: {str(ex)[:300]}"]
        debidas += Z.primer_viernes(v[t]) and v[t].month in (3, 10)
        dadas += sum(q.startswith("aportación") for q, _ in hs)
        for q, b, c in toca:
            m = re.search(r"\((?:mes )?(\d)(?:\.º)? de (\d)\)", c) if q == "Orden del mes" and _es_orden(b, c, v[t]) else None
            if m:
                k, que, va = (v[t].year, v[t].month), est["mes"]["que"], int(m.group(1))
                if k in orden_mes:
                    mal.append(f"cortes {semilla}, {v[t]:%d-%m-%Y}: dos órdenes el mismo mes")
                orden_mes.add(k)
                if va not in (ult.get(que, 0) + 1, 1):
                    mal.append(f"cortes {semilla}, {v[t]:%d-%m-%Y}: {que}, del mes {ult.get(que, 0)} pasa al {va}")
                ult[que] = va
        if dadas > debidas:
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {dadas} aportaciones y solo tocaban {debidas}"]
        if not any(quedan.values()) and (est["mes"]["mes"] != f"{v[t]:%Y-%m}" or dadas != debidas - est["debe"]):
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: con todos los datos, {dadas} aportaciones y tocaban {debidas}, o el mes sin decidir"]
    return mal


# ---------------------------------------------------------------- contado uno a uno
_N = None
# (ECY, CAPE, curva, S&P 500 bajo su media, alarma del paro, alarma de la inflación[, ¿hay suelo?]) -> (cómo de cara, ¿peligro?). None: falta el dato o no se puede saber.
# Sin el suelo, es que da igual: tiene que salir lo mismo si lo hay, si no lo hay y si no se sabe. Solo cuenta con la bolsa barata: entonces no se vende (26-12-2026)
NIVELES = [((1.49, 30, 0, 0, 0, 0), ("burbuja", False)), ((1.49, 29.9, 0, 0, 0, 0), ("muy cara", False)), ((1.49, 20, 1, 0, 0, 0), ("burbuja", False)), ((1.5, 35, 0, 0, 0, 0), ("muy cara", False)),
           ((1.5, 34.9, 1, 0, 0, 0), ("cara", False)), ((6, 30, 0, 0, 0, 0), ("cara", False)), ((6, 35, 0, 0, 0, 0), ("muy cara", False)), ((1.5, 29.9, 1, 0, 0, 0), ("intermedia", False)), ((2.5, 20, 0, 0, 0, 0), ("intermedia", False)),
           ((2.51, 29.9, 0, 0, 0, 0), ("barata", False)), ((5, 20, 0, 0, 0, 0), ("barata", False)), ((5.01, 20, 0, 0, 0, 0), ("muy barata", False)),
           ((1.0, 38, 0, 1, 0, 0), ("burbuja", False)), ((1.0, 38, 0, 1, 1, 0), ("burbuja", True)), ((1.0, 38, 0, 1, 0, 1), ("burbuja", True)), ((1.0, 38, 1, 1, 0, 0), ("burbuja", True)), ((1.0, 38, 1, 0, 1, 1), ("burbuja", False)),
           ((1.0, 20, 0, 1, 1, 0), ("muy cara", True)), ((2.0, 32, 0, 1, 0, 1), ("cara", True)), ((2.0, 32, 1, 1, 0, 0), ("cara", True)), ((2.0, 32, 0, 1, 0, 0), ("cara", False)),
           ((2.0, 25, 0, 1, 1, 0), ("intermedia", False)), ((2.0, 25, 1, 1, 0, 0), ("intermedia", False)), ((2.0, 25, 1, 1, 1, 0), ("intermedia", True)), ((2.0, 25, 0, 1, 1, 1), ("intermedia", True)), ((2.0, 25, 1, 0, 1, 1), ("intermedia", False)),
           ((3.0, 25, 0, 1, 0, 1), ("barata", False)), ((3.0, 25, 1, 1, 0, 1, 0), ("barata", True)), ((5.5, 15, 1, 1, 1, 1), ("muy barata", False)),
           ((3.0, 25, 1, 1, 0, 1, 1), ("barata", False)), ((3.0, 25, 1, 1, 0, 1, _N), ("barata", _N)), ((3.0, 25, 1, 1, 1, 1, 0), ("barata", True)), ((3.0, 25, 1, 1, 1, 1, 1), ("barata", False)), ((3.0, 25, 1, _N, 1, 1, 1), ("barata", False)),
           ((2.51, 29.9, 1, 1, 1, 0, 1), ("barata", False)), ((2.5, 29.9, 1, 1, 1, 0, 1), ("intermedia", True)), ((2.51, 30, 0, 1, 1, 0, 1), ("cara", True)), ((5, 29.9, 1, 1, 1, 0, 1), ("barata", False)), ((5, 29.9, 1, 1, 1, 0, 0), ("barata", True)),
           ((1.0, _N, 1, 1, 0, 0), ("burbuja", True)), ((1.0, _N, 0, 1, 1, 0), (_N, True)), ((1.0, _N, 0, 1, 0, 0), (_N, False)), ((_N, 36, 0, 1, 1, 0), (_N, True)), ((_N, 25, 0, 1, 1, 0), (_N, _N)), ((_N, 25, 1, 1, 1, 1), (_N, _N)), ((_N, _N, _N, 0, _N, _N), (_N, False)),
           ((3.0, 25, _N, 1, 1, 0, 0), ("barata", _N)), ((3.0, 25, _N, 1, 1, 0, 1), ("barata", False)), ((3.0, 25, _N, 1, 0, 0), ("barata", False)), ((3.0, 25, _N, 1, 1, 1, 0), ("barata", True)), ((3.0, 25, _N, 1, 1, 1, 1), ("barata", False)), ((5.5, 15, _N, _N, _N, _N), ("muy barata", False)), ((1.0, 38, 0, _N, 1, 0), ("burbuja", _N)), ((1.0, 38, _N, 1, 1, _N), ("burbuja", True))]
# (puntos que sube la inflación en 6 meses, inflación) -> ¿alarma?
INFLACION = [(2.5, 3.01, True), (2.5, 3.0, False), (2.49, 6.0, False), (4.6, 2.72, False), (-0.43, 3.73, False), (4.0, -0.5, False), (_N, 3.5, _N), (2.6, _N, _N)]
# (% que ha crecido el balance de la Fed en 4 semanas, inflación) -> ¿da su señal?
SENAL_FED = [(5, 2.99, True), (4.99, 2.0, False), (5, 3.0, False), (12.0, -0.5, True), (_N, 2.0, _N), (_N, 3.0, False), (6.0, _N, _N), (1.0, _N, False), (_N, _N, _N)]


def d(ecy, cape, *si):
    """Un viernes: el ECY, el CAPE y lo que se cumple («paro», «inflacion», «curva», «bajo», «fed»; con «?» detrás, no se sabe). La fase: una de FASES o «fase?»; si no se dice, hay tendencia bajista."""
    assert all(x.rstrip("?") in (*SI_NO, "fase", *FASES) for x in si)
    return {"ecy": ecy, "cape": cape, **{k: None if k + "?" in si else k in si for k in SI_NO}, "fase": None if "fase?" in si else next((x for x in FASES if x in si), "bajista")}


F, M, A, Y, J = "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04"         # primeros viernes
BU, MC, CA, IN, BA, MB = (1.0, 38), (2.0, 36), (2.0, 32), (2.0, 25), (3.0, 25), (5.5, 20)         # burbuja, muy cara, cara, intermedia, barata y muy barata
_O, _P, _V1 = "Orden del mes", "Aportación de 500 €", "SÍ. Vende indexación por la mitad de lo que suman"
_C = "SÍ. Pasa un tercio de ANTIFRÁGIL a la indexación (mes 1 de 3)."
_M, _T = "SÍ. Pasa la mitad de ANTIFRÁGIL a la indexación (mes 1 de 2).", "SÍ. Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 2)."
C3 = [(F, d(*BA, "suelo")), (M, d(*BA, "suelo")), (A, d(*BA, "suelo"))]                       # una compra entera
# (qué es, [(viernes, lo que se sabe)], fila, lo que tiene que decir el último sábado)
CASOS = [
    ("un dato que faltó el primer viernes y vuelve el siguiente", [(F, d(*BU, "bajo", "paro?")), ("2027-02-12", d(*BU))], _O,
     "SÍ. Pasa un sexto de tus fondos de indexación a ANTIFRÁGIL (mes 1 de 6). La bolsa está en burbuja: se sale del todo, poco a poco. Si no tienes indexación, nada. Si no llega a 1.001 €, este mes nada. Tocaba el 12-02-2027."),
    ("lo mismo, pero al volver el dato hay peligro", [(F, d(*BU, "bajo", "paro?")), ("2027-02-12", d(*BU, "bajo", "paro"))], _O, _V1),
    ("mientras falta el dato", [(F, d(*BU, "bajo", "paro?"))], _O, "NO SE PUEDE DECIDIR HOY. Falta el paro (regla de Sahm). No muevas nada: se decide el primer viernes en que esté."),
    ("si el dato que falta no cambia nada, se decide", [(F, d(*BU, "paro?"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("sin el ECY no se decide", [(F, d(None, 25))], _O, "NO SE PUEDE DECIDIR HOY. Falta el ECY de Shiller."),
    ("sin el CAPE, con el ECY por debajo de 1,5, tampoco: podría ser burbuja o solo muy cara", [(F, d(1.0, None))], _O, "NO SE PUEDE DECIDIR HOY. Falta el CAPE de Shiller."),
    ("sin el CAPE, pero con la curva invertida, sí: es burbuja en cualquier caso", [(F, d(1.0, None, "curva"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("el dato vuelve el último viernes del mes y el sábado ya es del siguiente", [(A, d(None, 38)), ("2027-04-30", d(*BU))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("burbuja, segundo mes", [(F, d(*BU)), (M, d(*BU))], _O, "SÍ. Pasa un quinto de lo que te quede en tus fondos de indexación a ANTIFRÁGIL (mes 2 de 6)."),
    ("burbuja, sexto mes: todo", [("2027-01-08", d(*IN))] + [(x, d(*BU)) for x in (F, M, A, Y, J, "2027-07-02")], _O, "SÍ. Pasa toda la indexación que te quede a ANTIFRÁGIL (mes 6 de 6)."),
    ("burbuja, séptimo mes: ya está todo ordenado", [(x, d(*BU)) for x in (F, M, A, Y, J, "2027-07-02", "2027-08-06")], _O, "NO. Este mes no hay orden nueva. La bolsa sigue en burbuja y los 6 meses ya se ordenaron. Si algo no se pasó"),
    ("si deja de haber burbuja, se para", [(F, d(*BU)), (M, d(*CA))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara y no se ha abaratado desde la última vez que estuvo muy cara. Todo se queda como está. Se vuelve a mirar el 02-04-2027."),
    ("y si vuelve, sigue por donde iba", [(F, d(*BU)), (M, d(*CA)), (A, d(*BU))], _O, "SÍ. Pasa un quinto de lo que te quede en tus fondos de indexación a ANTIFRÁGIL (mes 2 de 6)."),
    ("si entre medias hubo peligro, empieza de cero", [(F, d(*BU)), (M, d(*BU, "bajo", "paro")), (A, d(*BU))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("el ECY bajo sin nada que lo confirme no es burbuja: se baja a un tercio", [(F, d(1.0, 25))], _O,
     "SÍ. Pasa a ANTIFRÁGIL un cuarto de lo que sobra en la indexación (mes 1 de 4). La bolsa está muy cara: se baja poco a poco, hasta dejar en la indexación un tercio. Sobra lo que pase de un tercio de lo que suman la indexación y ANTIFRÁGIL; si no pasa, nada."),
    ("con la curva invertida sí lo es", [(F, d(1.0, 25, "curva"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("un CAPE de 35 es muy cara aunque el ECY no sea bajo", [(F, d(2.0, 35))], _O, "SÍ. Pasa a ANTIFRÁGIL un cuarto"),
    ("con 34,9, no", [(F, d(2.0, 34.9))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara"),
    ("muy cara, cuarto mes", [(x, d(*MC)) for x in (F, M, A, Y)], _O, "SÍ. Pasa a ANTIFRÁGIL todo lo que siga sobrando en la indexación (mes 4 de 4)."),
    ("muy cara, quinto mes: se queda el tercio", [(x, d(*MC)) for x in (F, M, A, Y, J)], _O, "NO. Este mes no hay orden nueva. La bolsa sigue muy cara y los 4 meses ya se ordenaron: se queda el tercio."),
    ("de burbuja a muy cara: se baja hasta un tercio", [(F, d(*BU)), (M, d(*MC))], _O, "SÍ. Pasa a ANTIFRÁGIL un cuarto"),
    ("muy cara después de una venta por peligro: no se baja más", [(F, d(*MC, "bajo", "paro")), (M, d(*MC))], _O, "NO. Este mes no hay orden nueva. La bolsa está muy cara, pero ya se vendió por peligro: no se baja más."),
    ("con la bolsa cara basta una alarma", [(F, d(*CA, "bajo", "inflacion"))], _O,
     "SÍ. Vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL, y pásala a ANTIFRÁGIL; si tienes esa cantidad o menos, véndela toda (1.º de 2). Hay peligro: el S&P 500 está por debajo de su media de 40 semanas y está encendida la alarma de la inflación. Si no tienes"),
    ("sin estar bajo su media, no hay peligro", [(F, d(*CA, "paro", "inflacion", "curva"))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara"),
    ("con la intermedia una no basta", [(F, d(*IN, "bajo", "paro"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata y no se ha abaratado"),
    ("dos, sí", [(F, d(*IN, "bajo", "paro", "curva"))], _O, "SÍ. Vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL, y pásala a ANTIFRÁGIL; si tienes esa cantidad o menos, véndela toda (1.º de 2). Hay peligro: el S&P 500 está por debajo de su media de 40 semanas y están encendidas las alarmas del paro y la curva de tipos."),
    ("con la barata, dos", [(F, d(*BA, "bajo", "inflacion", "curva"))], _O, _V1),
    ("con la muy barata, ni tres", [(F, d(*MB, "bajo", "paro", "inflacion", "curva"))], _O, "NO. Este mes no hay orden nueva. La bolsa está muy barata, pero hay tendencia bajista, todavía no hay suelo y están encendidas las alarmas del paro, la inflación y la curva de tipos. Se espera."),
    ("segundo mes con peligro, aunque no sea seguido", [(F, d(*CA, "bajo", "paro")), (M, d(*CA)), (A, d(*CA, "bajo", "paro"))], _O, "SÍ. Vende toda la indexación que te quede y pásala a ANTIFRÁGIL (2.º de 2)."),
    ("peligro, burbuja y otra vez peligro: las ventas por peligro empiezan de cero", [(F, d(*CA, "bajo", "paro")), (M, d(*BU)), (A, d(*BU, "bajo", "paro"))], _O, _V1),
    ("tercer mes con peligro: ya no queda nada que ordenar", [(x, d(*CA, "bajo", "paro")) for x in (F, M, A)], _O, "NO. Este mes no hay orden nueva. Hay peligro: el S&P 500 está por debajo de su media de 40 semanas y está encendida la alarma del paro. Las dos ventas ya se ordenaron"),
    ("peligro a mitad de mes: no cuenta", [(F, d(*CA)), ("2027-02-12", d(*CA, "bajo", "paro"))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara"),
    ("que el S&P 500 vuelva a estar sobre su media no hace volver", [(F, d(*CA, "bajo", "paro")), (M, d(*CA))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara y no se ha abaratado"),
    ("barata y con suelo: compra", [(F, d(*BA, "suelo", "paro"))], _O,
     _C + " La bolsa se ha abaratado y hay suelo: se vuelve en 3 meses. Si no tienes nada en ANTIFRÁGIL, nada. Si no llega a 1.001 €, este mes nada. Tocaba el 05-02-2027."),
    ("se abarató un mes y el suelo llega después, ya sin estar barata", [(F, d(*BA, "paro")), (M, d(*IN)), (A, d(*CA, "suelo"))], _O, _C),
    ("y mientras tanto se espera", [(F, d(*BA, "paro")), (M, d(*IN))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata. Se ha abaratado, pero hay tendencia bajista y todavía no hay suelo. Se espera."),
    ("si se abarató a mitad de mes no cuenta", [(F, d(*IN)), ("2027-02-12", d(*BA)), (M, d(*IN, "suelo"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata y no se ha abaratado"),
    ("si entre medias estuvo muy cara, hay que esperar a que se abarate otra vez", [(F, d(*BA, "paro")), (M, d(*MC)), (A, d(*IN, "suelo"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata y no se ha abaratado"),
    ("suelo sin haberse abaratado: no se compra", [(F, d(*CA, "suelo"))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara y no se ha abaratado"),
    ("barata, sin suelo y sin alarmas: solo el primer tercio", [(F, d(*BA))], _O, _C + " La bolsa está barata y las tres alarmas están apagadas: se adelanta el primer tercio, sin esperar al suelo."),
    ("y el segundo espera al suelo", [(F, d(*BA)), (M, d(*BA))], _O, "NO. Este mes no hay orden nueva. La compra va por el mes 1 de 3. Este mes se espera: hay tendencia bajista y todavía no hay suelo."),
    ("y con el suelo, sigue", [(F, d(*BA)), (M, d(*BA)), (A, d(*IN, "suelo"))], _O, "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)."),
    ("con una alarma encendida no se adelanta", [(F, d(*BA, "curva"))], _O, "NO. Este mes no hay orden nueva. La bolsa está barata, pero hay tendencia bajista, todavía no hay suelo y está encendida la alarma de la curva de tipos. Se espera."),
    ("salvo que la Fed dé su señal", [(F, d(*BA, "curva", "fed"))], _O, _C + " La bolsa está barata y la Fed está metiendo dinero de golpe con la inflación baja: se adelanta el primer tercio, sin esperar al suelo."),
    ("ni con las tres alarmas: la Fed también lo adelanta, si no hay peligro", [(F, d(*BA, "paro", "inflacion", "curva", "fed"))], _O, _C),
    ("la señal de la Fed solo vale para el primer tercio", [(F, d(*BA, "curva", "fed")), (M, d(*BA, "curva", "fed"))], _O, "NO. Este mes no hay orden nueva. La compra va por el mes 1 de 3. Este mes se espera: hay tendencia bajista, todavía no hay suelo y está encendida la alarma de la curva de tipos."),
    ("la señal de la Fed no quita el peligro", [(F, d(*BA, "bajo", "paro", "curva", "fed"))], _O, _V1),
    ("la señal de la Fed no vale si ya no está barata ese día", [(F, d(*BA, "paro")), (M, d(*IN, "paro", "fed"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata. Se ha abaratado, pero hay tendencia bajista, todavía no hay suelo y está encendida la alarma del paro. Se espera."),
    ("la señal de la Fed no compra en burbuja (como el 21-09-2001)", [(F, d(*BU, "fed"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("sin tendencia bajista, la Fed no cuenta", [(F, d(*BA, "normal", "curva", "fed"))], _O, "NO. Este mes no hay orden nueva. La bolsa está barata, pero está encendida la alarma de la curva de tipos. Se espera."),
    ("sin el balance de la Fed, si de él depende, no se decide", [(F, d(*BA, "curva", "fed?"))], _O, "NO SE PUEDE DECIDIR HOY. Falta el balance de la Fed. No muevas nada"),
    ("y si no depende, sí", [(F, d(*BA, "fed?"))], _O, _C),
    ("sin tendencia bajista y con las alarmas apagadas, se compra entera: 2019", [(F, d(*BA, "normal"))], _O,
     _C + " La bolsa se ha abaratado y las tres alarmas están apagadas. No hay tendencia bajista, así que no hay suelo que esperar."),
    ("en plena corrección, igual", [(F, d(*BA, "correccion"))], _O, _C + " La bolsa se ha abaratado y las tres alarmas están apagadas. No hay tendencia bajista, así que no hay suelo que esperar."),
    ("y con la corrección superada", [(F, d(*BA, "superada"))], _O, _C),
    ("con una alarma encendida se espera, aunque la corrección esté superada", [(F, d(*BA, "superada", "curva"))], _O, "NO. Este mes no hay orden nueva. La bolsa está barata, pero está encendida la alarma de la curva de tipos. Se espera."),
    ("en burbuja no se compra, aunque la corrección esté superada: diciembre de 2026", [(F, d(1.0, 38, "superada"))], _O, "SÍ. Pasa un sexto de tus fondos de indexación a ANTIFRÁGIL (mes 1 de 6)."),
    ("sin haberse abaratado, una corrección superada no hace comprar", [(F, d(*IN, "superada"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata y no se ha abaratado"),
    ("el segundo mes", [(F, d(*BA, "normal")), (M, d(*IN, "normal"))], _O, "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)."),
    ("y el tercero", [(F, d(*BA, "normal")), (M, d(*IN, "normal")), (A, d(*CA, "normal"))], _O, "SÍ. Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 3 de 3)."),
    ("después no se repite", [*((x, d(*BA, "normal")) for x in (F, M, A, Y))], _O, "NO. Este mes no hay orden nueva. La compra ya se hizo entera: la indexación se queda como está."),
    ("ni aunque se encienda una alarma y se apague", [*((x, d(*BA, "normal")) for x in (F, M, A)), (Y, d(*BA, "normal", "paro")), (J, d(*BA, "normal"))], _O, "NO. Este mes no hay orden nueva. La compra ya se hizo entera"),
    ("sin tendencia bajista, con una alarma se espera", [(F, d(*BA, "normal", "paro"))], _O, "NO. Este mes no hay orden nueva. La bolsa está barata, pero está encendida la alarma del paro. Se espera."),
    ("pero la compra empezada se termina", [(F, d(*BA, "normal")), (M, d(*IN, "normal", "paro"))], _O,
     "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3). La compra ya está empezada y se termina, aunque haya alguna alarma encendida. No hay tendencia bajista, así que no hay suelo que esperar."),
    ("también si empezó con suelo y el S&P 500 ya ha recuperado el máximo", [(F, d(*BA, "suelo", "paro")), (M, d(*IN, "suelo", "paro")), (A, d(*CA, "normal", "paro"))], _O, "SÍ. Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 3 de 3)."),
    ("y si no está barata, igual", [(F, d(*BA, "paro")), (M, d(*IN, "normal", "paro"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata. Se ha abaratado, pero está encendida la alarma del paro. Se espera."),
    ("sin tendencia bajista y sin haberse abaratado no se compra", [(F, d(*IN, "normal"))], _O, "NO. Este mes no hay orden nueva. La bolsa no está ni cara ni barata y no se ha abaratado"),
    ("empieza sin tendencia bajista, la hay al mes siguiente: los otros dos tercios esperan al suelo", [(F, d(*BA, "normal")), (M, d(*BA))], _O, "NO. Este mes no hay orden nueva. La compra va por el mes 1 de 3. Este mes se espera: hay tendencia bajista y todavía no hay suelo."),
    ("empieza con suelo y se acaba: sigue si las alarmas están apagadas", [(F, d(*BA, "suelo")), (M, d(*IN, "normal"))], _O, "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)."),
    ("si no se sabe la fase y hay una alarma, no se decide", [(F, d(*BA, "curva", "fase?"))], _O, "NO SE PUEDE DECIDIR HOY. Falta"),
    ("ni sin alarmas: con las dos señales del suelo sería la mitad, y no un tercio", [(F, d(*BA, "fase?"))], _O, "NO SE PUEDE DECIDIR HOY. Falta saber si hay corrección, tendencia bajista o suelo. No muevas nada"),
    ("sin la fase, pero en burbuja, sí: no cambia nada", [(F, d(*BU, "fase?"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("compra, tercer mes: todo", C3, _O, "SÍ. Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 3 de 3)."),
    # ---- el suelo, con las dos señales: la compra, en 2 meses
    ("suelo con las dos señales: la mitad", [(F, d(*BA, "confirmado"))], _O,
     _M + " La bolsa se ha abaratado y el suelo lo dan las dos señales, la subida del 15 % y el panel: se vuelve en 2 meses, en vez de en 3. Si no tienes nada en ANTIFRÁGIL, nada. Si no llega a 1.001 €, este mes nada. Tocaba el 05-02-2027."),
    ("y al mes siguiente, todo", [(F, d(*BA, "confirmado")), (M, d(*IN, "confirmado"))], _O, _T + " La bolsa se ha abaratado y el suelo lo dan las dos señales"),
    ("también con las tres alarmas encendidas", [(F, d(*BA, "paro", "inflacion", "curva", "bajo", "confirmado"))], _O, _M),
    ("ya iba un tercio con una señal: ese mes, todo lo demás", [(F, d(*BA, "suelo")), (M, d(*BA, "confirmado"))], _O, _T),
    ("ya iba el tercio adelantado sin suelo: igual", [(F, d(*BA)), (M, d(*BA, "confirmado"))], _O, _T),
    ("ya iban dos tercios: el tercer mes, como siempre", [(F, d(*BA, "suelo")), (M, d(*BA, "suelo")), (A, d(*BA, "confirmado"))], _O,
     "SÍ. Pasa todo lo que quede en ANTIFRÁGIL a la indexación (mes 3 de 3). La bolsa se ha abaratado y el suelo lo dan las dos señales, la subida del 15 % y el panel: se termina la compra."),
    ("empezada en 2 meses, se termina aunque ya haya recuperado el máximo y haya una alarma", [(F, d(*BA, "confirmado")), (M, d(*IN, "normal", "paro"))], _O, _T + " La compra ya está empezada y se termina"),
    ("empezada en 2 meses, si pierde el mínimo se espera", [(F, d(*BA, "confirmado")), (M, d(*BA))], _O, "NO. Este mes no hay orden nueva. La compra va por el mes 1 de 2. Este mes se espera: hay tendencia bajista y todavía no hay suelo."),
    ("y con el suelo siguiente, aunque lo dé una sola señal, se termina", [(F, d(*BA, "confirmado")), (M, d(*BA)), (A, d(*BA, "suelo"))], _O, _T + " La bolsa se ha abaratado y hay suelo: se vuelve en 2 meses."),
    ("hecha en 2 meses, no se repite", [(F, d(*BA, "confirmado")), (M, d(*BA, "confirmado")), (A, d(*BA, "confirmado"))], _O, "NO. Este mes no hay orden nueva. La compra ya se ordenó entera."),
    ("ni cuando se acaba el suelo", [(F, d(*BA, "confirmado")), (M, d(*BA, "confirmado")), (A, d(*BA, "normal"))], _O, "NO. Este mes no hay orden nueva. La compra ya se hizo entera: la indexación se queda como está."),
    ("hecha en 2 meses, otra tendencia bajista y otro suelo con una señal: en 3", [(F, d(*BA, "confirmado")), (M, d(*BA, "confirmado")), (A, d(*BA, "paro")), (Y, d(*BA, "suelo"))], _O, _C),
    ("si el peligro corta la compra en 2 meses, la siguiente empieza de cero", [(F, d(*BA, "confirmado")), (M, d(*IN, "bajo", "paro", "curva", "confirmado")), (A, d(*BA, "suelo"))], _O, _C),
    ("si la corta la burbuja, igual", [(F, d(*BA, "confirmado")), (M, d(*BU)), (A, d(*BA, "suelo"))], _O, _C),
    ("si la corta la bolsa muy cara, igual", [(F, d(*BA, "confirmado")), (M, d(*MC)), (A, d(*BA, "suelo"))], _O, _C),
    ("las dos señales sin haberse abaratado: no se compra", [(F, d(*CA, "confirmado"))], _O, "NO. Este mes no hay orden nueva. La bolsa está cara y no se ha abaratado"),
    ("las dos señales en burbuja: se vende", [(F, d(*BU, "confirmado"))], _O, "SÍ. Pasa un sexto de tus fondos"),
    ("las dos señales y la bolsa barata: no hay peligro", [(F, d(*BA, "suelo")), (M, d(*BA, "suelo")), (A, d(*BA, "suelo")), (Y, d(*BA, "bajo", "paro", "curva", "confirmado"))], _O, "NO. Este mes no hay orden nueva. La compra ya se ordenó entera."),
    ("hecha en 2 meses y barata: la aportación, a la indexación", [("2027-08-06", d(*BA, "confirmado")), ("2027-09-03", d(*BA, "confirmado")), ("2027-10-01", d(*BA, "normal", "paro"))], _P, "SÍ. A la indexación."),
    ("a medias en 2 meses y esperando: a ANTIFRÁGIL", [(F, d(*BA, "confirmado")), (M, d(*BA))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    # ----
    ("terminada, no empieza otra con el mismo suelo", [*C3, (Y, d(*BA, "suelo"))], _O, "NO. Este mes no hay orden nueva. La compra ya se ordenó entera."),
    ("tras otra tendencia bajista, sí", [*C3, (Y, d(*BA, "paro")), (J, d(*BA, "suelo"))], _O, _C),
    ("si entre medias no ha habido tendencia bajista, no", [*C3, (Y, d(*BA, "normal", "paro")), (J, d(*BA, "suelo"))], _O, "NO. Este mes no hay orden nueva. La compra ya se ordenó entera."),
    ("el peligro corta la compra", [(F, d(*BA, "suelo")), (M, d(*BA, "bajo", "paro", "curva"))], _O, _V1),
    ("mayo de 2020: barata y con suelo, aunque esté bajo su media y con dos alarmas, no se vende y la compra sigue", [(F, d(*BA, "suelo")), (M, d(*BA, "bajo", "paro", "curva", "suelo"))], _O,
     "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL a la indexación (mes 2 de 3)."),
    ("ni con las tres alarmas: se compra", [(F, d(*BA, "bajo", "paro", "inflacion", "curva", "suelo"))], _O, _C),
    ("vendida la mitad por peligro, llega el suelo: el resto no se vende, se compra", [(F, d(*BA, "bajo", "paro", "curva")), (M, d(*BA, "bajo", "paro", "curva", "suelo"))], _O, _C),
    ("con la compra ya hecha tampoco se vende", [*C3, (Y, d(*BA, "bajo", "paro", "curva", "suelo"))], _O, "NO. Este mes no hay orden nueva. La compra ya se ordenó entera."),
    ("si el suelo era falso y sigue el peligro, se vende", [(F, d(*BA, "bajo", "paro", "curva", "suelo")), (M, d(*BA, "bajo", "paro", "curva"))], _O, _V1),
    ("si el suelo se acaba porque ha recuperado el máximo, y hay peligro, se vende", [(F, d(*BA, "suelo")), (M, d(*BA, "normal", "bajo", "paro", "curva"))], _O, _V1),
    ("si ya no está barata, con suelo también se vende", [(F, d(*BA, "suelo")), (M, d(*IN, "bajo", "paro", "curva", "suelo"))], _O, _V1),
    ("con la cara y con suelo, igual: basta una alarma", [(F, d(*BA, "suelo")), (M, d(*CA, "bajo", "paro", "suelo"))], _O, _V1),
    ("barata, con dos alarmas y sin saber si hay suelo, no se decide", [(F, d(*BA, "bajo", "paro", "curva", "fase?"))], _O, "NO SE PUEDE DECIDIR HOY. Falta saber si hay corrección, tendencia bajista o suelo. No muevas nada"),
    ("y la siguiente empieza de cero", [(F, d(*BA, "suelo")), (M, d(*BA, "bajo", "paro", "curva")), (A, d(*BA, "suelo"))], _O, _C),
    ("si se pone muy cara, la compra se deja", [(F, d(*BA, "suelo")), (M, d(*MC, "suelo"))], _O, "SÍ. Pasa a ANTIFRÁGIL un cuarto"),
    ("con una burbuja entre medias, la compra siguiente empieza de cero", [(F, d(*BA, "suelo")), (M, d(*BU)), (A, d(*BA, "suelo"))], _O, _C),
    ("con una burbuja entre medias, la bajada a un tercio empieza de cero", [(F, d(*MC)), (M, d(*BU)), (A, d(*MC))], _O, "SÍ. Pasa a ANTIFRÁGIL un cuarto de lo que sobra"),
    ("si deja de estar muy cara y vuelve a estarlo, la bajada sigue por donde iba", [(F, d(*MC)), (M, d(*CA)), (A, d(*MC))], _O, "SÍ. Pasa a ANTIFRÁGIL un tercio de lo que siga sobrando en la indexación (mes 2 de 4)."),
    ("y si entre medias se abarató, empieza de cero", [(F, d(*MC)), (M, d(*BA, "paro")), (A, d(*MC))], _O, "SÍ. Pasa a ANTIFRÁGIL un cuarto de lo que sobra"),
    ("una venta por peligro después de una compra vuelve a ser la primera", [(F, d(*IN, "bajo", "paro", "curva")), (M, d(*BA, "suelo")), (A, d(*IN, "bajo", "paro", "curva"))], _O, _V1),
    ("aportación con la bolsa intermedia", [(M, d(*IN))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("aportación el mes en que toca comprar", [(M, d(*BA, "suelo"))], _P, "SÍ. A la indexación."),
    ("también si ya no está barata", [(F, d(*BA, "suelo")), (M, d(*CA, "suelo"))], _P, "SÍ. A la indexación."),
    ("barata, sin comprar todavía: a ANTIFRÁGIL", [(M, d(*BA, "paro"))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("sin tendencia bajista, el mes en que toca comprar", [(M, d(*BA, "normal"))], _P, "SÍ. A la indexación."),
    ("con el primer tercio que adelanta la Fed, también", [(M, d(*BA, "paro", "fed"))], _P, "SÍ. A la indexación."),
    ("barata, con la compra a medias y esperando: a ANTIFRÁGIL", [(F, d(*BA)), (M, d(*BA))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("barata y con la compra ya hecha: a la indexación", [("2027-07-02", d(*BA, "suelo")), ("2027-08-06", d(*BA, "suelo")), ("2027-09-03", d(*BA, "suelo")), ("2027-10-01", d(*BA, "paro"))], _P, "SÍ. A la indexación."),
    ("con la compra ya hecha, pero sin estar barata: a ANTIFRÁGIL", [("2027-07-02", d(*BA, "suelo")), ("2027-08-06", d(*BA, "suelo")), ("2027-09-03", d(*BA, "suelo")), ("2027-10-01", d(*IN))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("con peligro, a ANTIFRÁGIL", [(M, d(*BA, "bajo", "paro", "curva"))], _P, "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("barata y con suelo no hay peligro: a la indexación", [(M, d(*BA, "bajo", "paro", "curva", "suelo"))], _P, "SÍ. A la indexación."),
    ("fuera de marzo y octubre no hay", [(F, d(*BA))], _P, "NO. La próxima, el 05-03-2027."),
    ("Tercio, el mes en que toca comprar", [(F, d(*BA, "suelo"))], "Tope de Tercio", "COMPRUÉBALO. Si pesa más del 25 % de la ADAPTATIVA, vende solo lo que pase de ese 25 % y pásalo a la indexación. Si no llega a 1.001 €, este mes nada."),
    ("Tercio, los demás", [(F, d(*BA, "paro"))], "Tope de Tercio", "COMPRUÉBALO. Si pesa más del 25 % de la ADAPTATIVA, vende solo lo que pase de ese 25 % y pásalo a ANTIFRÁGIL. Si no llega a 1.001 €, este mes nada."),
    ("con una compra se dice a qué fondo", [(F, d(*BA, "suelo"))], "Fondo de indexación", "ACWI. Dólar caro: "),
    ("sin nada que comprar, no", [(F, d(*BU))], "Fondo de indexación", None),
]


def contado(g):
    """NIVELES, INFLACION y SENAL_FED."""
    mal = []
    for (e, c, cu, ba, pa, inf, *hay), dice in NIVELES:
        for su in hay or (0, 1, None):
            for fa in (None,) if su is None else FASES[4:] if su else FASES[:4]:
                x = {"curva": cu, "bajo": ba, "paro": pa, "inflacion": inf}
                x = {"ecy": e, "cape": c, **{k: q if q is None else bool(q) for k, q in x.items()}, "fase": fa, "fed": None}
                if (g.nivel(x), g.peligro(x)) != dice:
                    mal.append(f"con {x} dice {(g.nivel(x), g.peligro(x))} y tiene que ser {dice}")
                if verificacion.situacion(x) != dice:
                    mal.append(f"con {x} el segundo cálculo dice {verificacion.situacion(x)} y tiene que ser {dice}")
                if None not in (e, c, cu, ba, pa, inf, fa) and dice != (Z.nivel(e, c, cu), Z.peligro(Z.Dia(e, c, pa, inf, cu, ba, fa, False))):
                    mal.append(f"con {x} la simulación dice otra cosa")
    mal += [f"inflación {a}: dice {g.alarma_inflacion(*a[:2])}" for a in INFLACION if g.alarma_inflacion(*a[:2]) is not a[2]]
    return mal + [f"señal de la Fed {a}: dice {g.senal_fed(*a[:2])}" for a in SENAL_FED if g.senal_fed(*a[:2]) is not a[2]]


def cruzado(g):
    """Los dos cálculos de la web tienen que dar el mismo tramo y el mismo peligro con cualquier combinación de datos, también con los que faltan."""
    for e, c, fa, *si in itertools.product((None, 1.49, 1.5, 2.5, 2.51, 5, 5.01), (None, 29.9, 30, 34.9, 35), (None, *FASES), *[(None, False, True)] * 4):
        x = {"ecy": e, "cape": c, **dict(zip(SI_NO, si)), "fase": fa, "fed": False}
        if (g.nivel(x), g.peligro(x)) != verificacion.situacion(x):
            return [f"con {x}, un cálculo dice {(g.nivel(x), g.peligro(x))} y el otro {verificacion.situacion(x)}"]
    return []


# Los viernes de verdad en que el S&P 500 estaba bajo su media y había dos alarmas o más, pero la bolsa estaba barata y con suelo: no hay peligro. Desde 1998 son estos tres
BARATA_CON_SUELO = ["2020-05-15", "2020-05-22", "2020-06-26"]


def de_verdad(g):
    """BARATA_CON_SUELO, con las señales reales (senales.csv)."""
    hay = [(fecha(v), g.peligro(x._asdict())) for v, x in zip(*reales()) if x.bajo and x.fase in FASES[4:] and Z.alarmas(x) >= 2 and Z.nivel(x.ecy, x.cape, x.curva) == "barata"]
    return [] if hay == [(v, False) for v in BARATA_CON_SUELO] else [f"barata y con suelo, de verdad: {hay}"]


def casos(g):
    mal = contado(g) + cruzado(g) + de_verdad(g)
    for que, pasos, fila, dice in CASOS:
        lib = g.libreta_nueva()
        lib["inicio"] = g.avanzar(lib["inicio"], "2027-01-01", d(*IN))
        lib["estado"] = json.loads(json.dumps(lib["inicio"]))
        for v, x in pasos:
            v = dt.date.fromisoformat(v)
            lib = g.apuntar(lib, v, x)
        sale = next((f"{b}. {c}" for a, b, c in web(g, lib["estado"], v, x) if a == fila), None)
        if (dice is None) != (sale is None) or dice and not sale.startswith(dice):
            mal.append(f"caso «{que}»: dice «{sale}»")
        if g.rehacer(lib) != lib["estado"]:
            mal.append(f"caso «{que}»: la libreta no se rehace igual")
    return mal


# La libreta tal como estaba el 25-12-2026, antes del plan nuevo (versión 5): el primer sexto, ya ordenado
VIEJA = {"version": 5, "entradas": [["2026-12-18", False, False, 0, 0.9588, 0, None]], "inicio": {"semana": None, "venta": {"fase": "normal"}, "paso": None, "debe": 0, "mes": None, "historial": []},
         "estado": {"semana": "2026-12-18", "venta": {"fase": "normal"}, "paso": {"dir": "baja", "van": 1}, "debe": 0,
                    "mes": {"mes": "2026-12", "viernes": "2026-12-04", "ecy": 0.9588, "situacion": "bolsa muy cara", "compra": False, "aviso": False, "sobre": None, "punt": 0, "vende": False, "fuerte": None, "venta": None, "vuelta": None,
                            "paso": "baja", "van": 1, "cuenta": True, "entra": False, "previa": {"fase": "normal"}, "aportacion": None},
                    "historial": [["2026-12-18", "baja", "Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)", "2026-12-04"]]}}


# Y la del 26-12-2026 (versión 7), con «suelo» en lugar de la fase y de la señal de la Fed
VIEJA_7 = {"version": 7, "entradas": [["2026-12-25", 0.9587913269336085, 38.53377532958984, False, False, False, False, True]],
           "inicio": {"semana": "2026-12-18", "ventas": 0, "sextos": 1, "bajadas": 0, "compras": 0, "abaratada": False, "dentro": False, "debe": 0,
                      "mes": {"mes": "2026-12", "viernes": "2026-12-04", "datos": {"ecy": 0.9587913269336085, "cape": None, "paro": None, "inflacion": None, "curva": None, "bajo": None, "suelo": None}, "nivel": "burbuja", "peligro": False,
                              "que": "burbuja", "van": 1, "entra": False, "aportacion": None, "antes": {"ventas": 0, "sextos": 0, "bajadas": 0, "compras": 0, "abaratada": False, "dentro": False}},
                      "historial": [["2026-12-18", "baja", "Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)", "2026-12-04"]]}}
VIEJA_7["estado"] = {**VIEJA_7["inicio"], "semana": "2026-12-25"}


def al_dia(g):
    """Las libretas de reglas anteriores: no se pierde ni se repite el sexto ya ordenado, y se sigue por el segundo."""
    return [f"versión {x['version']}: {y}" for x in (VIEJA, VIEJA_7) for y in _al_dia(g, x)]


def _al_dia(g, VIEJA):
    mal = []
    with tempfile.TemporaryDirectory() as t:
        ruta = os.path.join(t, "estrategia.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(VIEJA, f)
        lib, aviso = g.leer_libreta(ruta)
        if aviso or lib["version"] != g.VERSION or lib["estado"]["historial"] != VIEJA["estado"]["historial"]:
            return ["la libreta antigua no se pone al día o pierde lo ya ordenado"]
        v = dt.date(2026, 12, 25)
        l2 = g.apuntar(lib, v, d(0.96, 38.7))
        if l2["estado"]["historial"] != lib["estado"]["historial"] or l2["estado"]["sextos"] != 1:
            mal.append("la libreta antigua, puesta al día, repite la orden de diciembre")
        x = web(g, l2["estado"], v, d(0.96, 38.7))[0]
        if x[1] != "NO" or not x[2].startswith("Nada nuevo. La de este mes salió con el cierre del 04-12-2026: pasa un sexto de tus fondos de indexación a ANTIFRÁGIL (mes 1 de 6). Si no la hiciste, sigue en pie: la bolsa sigue en burbuja. La siguiente, el 01-01-2027 (festivo: cuenta el cierre del 31-12-2026 y la orden sale el sábado)."):
            mal.append(f"con la libreta antigua, en diciembre dice «{x[1]}. {x[2]}»")
        g.guardar_libreta(ruta, l2)
        if g.leer_libreta(ruta) != (l2, None):
            mal.append("la libreta antigua, puesta al día y guardada, no se lee igual")
        l3 = g.apuntar(l2, dt.date(2027, 1, 1), d(0.96, 38.7))
        x = web(g, l3["estado"], dt.date(2027, 1, 1), d(0.96, 38.7))[0]
        if x[1] != "SÍ" or not x[2].startswith("Pasa un quinto de lo que te quede en tus fondos de indexación a ANTIFRÁGIL (mes 2 de 6)."):
            mal.append(f"con la libreta antigua, en enero dice «{x[1]}. {x[2]}»")
    return mal


def libreta(g):
    """Se rehace, se guarda, se corrige, se daña y se recupera."""
    v, dias = historia(random.Random(5), 120)
    mal, lib = al_dia(g), g.libreta_nueva()
    with tempfile.TemporaryDirectory() as t_:
        ruta = os.path.join(t_, "x", "estrategia.json")
        copia = ruta.replace(".json", "_copia.json")
        if g.leer_libreta(ruta)[0] != g.libreta_nueva():
            mal.append("sin libreta no empieza una nueva")
        for t in range(120):
            lib = g.apuntar(lib, v[t], dias[t]._asdict())
            if g.apuntar(lib, v[t], dias[t]._asdict()) != lib:
                mal.append("el mismo viernes apuntado dos veces cambia la libreta")
            anterior = g.leer_libreta(ruta)[0]
            g.guardar_libreta(ruta, lib)
            if g.leer_libreta(ruta) != (lib, None) or t and json.load(open(copia, encoding="utf-8")) != anterior:
                mal.append("lo guardado no es lo leído")
        if set(lib["estado"]) != {"semana", "ventas", "sextos", "bajadas", "compras", "rapida", "abaratada", "dentro", "debe", "mes", "historial"} or set(lib["estado"]["mes"]) != {"mes", "viernes", "datos", "nivel", "peligro", "que", "van", "de", "entra", "aportacion", "antes"}:
            mal.append("la libreta apunta algo más que las órdenes: no puede guardar nada de lo que tiene el autor")
        if g.apuntar(lib, v[100], dias[3]._asdict()) != lib:
            mal.append("un viernes ya pasado reescribe lo ordenado")
        bien = open(ruta, encoding="utf-8").read()
        for que, txt in (("vacía", ""), ("cortada", bien[:len(bien) // 2]), ("con un contador cambiado", json.dumps({**lib, "estado": {**lib["estado"], "ventas": lib["estado"]["ventas"] + 1}})),
                         ("sin una entrada", json.dumps({**lib, "entradas": lib["entradas"][:-1]})), ("con una entrada incompleta", json.dumps({**lib, "entradas": [x[:-1] for x in lib["entradas"]]}))):
            open(ruta, "w", encoding="utf-8").write(txt)
            l2, av = g.leer_libreta(ruta)
            if l2 != anterior or not av:
                mal.append(f"libreta {que}: no usa la copia o no avisa")
        open(copia, "w", encoding="utf-8").write("{")
        try:
            g.leer_libreta(ruta)
            mal.append("las dos dañadas y no da error")
        except ValueError:
            pass
        os.remove(ruta)
        try:
            g.leer_libreta(ruta)
            mal.append("sin libreta y con la copia dañada empieza una nueva")
        except ValueError:
            pass
    return mal


def desde(ini):
    """Las señales reales desde el primer viernes de mes de ese año: (viernes, días, ¿se había abaratado antes?)."""
    v, dias = reales()
    k = next(k for k, x in enumerate(v) if x.year >= int(ini) and x.day <= 7)
    return v[k:], dias[k:], Z.se_ha_abaratado(list(zip(v[:k], dias[:k])))


def huella(g):
    """Qué días se hace qué con las señales reales, empezando en cada uno de los años de la tabla: una regla puede cambiar solo lo de quien empezó más tarde."""
    hecho = []
    for ini in (x[0] for x in g.PASADO):
        v, dias, ab = desde(ini)
        hecho.append(seguir(g, v, dias, 1e6, 1, abaratada=ab)[2])
    return hashlib.sha256(json.dumps(hecho, ensure_ascii=False).encode()).hexdigest()[:16]


def cambios_del_dolar(g):
    """Desde qué mes está caro o barato el dólar, con el DXY guardado y el umbral de las reglas, en los meses de la tabla."""
    m = {}
    with open(os.path.join(os.path.dirname(AQUI), "datos", "dxy.csv"), encoding="utf-8") as f:
        for x in csv.DictReader(f):
            if x["dxy"] and x["fecha"] < "2026-12":
                m[tuple(int(q) for q in x["fecha"].split("-")[:2])] = float(x["dxy"])
    d = Z.dolar(m, g.DOLAR)
    return [f"{a[1]:02d}-{a[0]} {b}" for k, (a, b) in enumerate(d) if k == 0 or d[k - 1][1] != b]


def dos_fondos():
    """La simulación con dos fondos de indexación, contada a mano."""
    v = [Z.primer_viernes_de(2001, 3) + dt.timedelta(7 * k) for k in range(12)]
    cero = {k: 0.0 for k in ("index", "acwi", "tercio", *Z.BLOQUES)}
    compra = Z.Dia(3.0, 25, False, False, False, False, "suelo", False)
    def fin(fondo, sp, ac):                                 # bolsa barata y con suelo: 96.000 € en marzo, abril y mayo de 2001, un tercio cada mes, y 500 € en marzo. Aquí Tercio no llega a su tope
        r = [dict(cero, index=sp if k == 11 else 0.0, acwi=ac if k == 11 else 0.0) for k in range(12)]
        return Z.simular(v, [compra] * 12, r, 120000.0, fondo=fondo)["cartera"].x["index"]
    una, abril = 32000 * .999, Z.primer_viernes_de(2001, 4)
    dentro = ["caro" if x < abril else "barato" for x in v]
    mal = []
    for que, da, sale in (("todo sin moverse", fin(dentro, 0, 0), 3 * una + 499.5), ("sube el ACWI", fin(dentro, 0, .1), 3 * una + 499.5 + .1 * (una + 499.5)),
                          ("sube el S&P 500", fin(dentro, .1, 0), 3 * una + 499.5 + .1 * 2 * una), ("sube el S&P 500 y todo está en el ACWI", fin(["caro"] * 12, .1, 0), 3 * una + 499.5)):
        if abs(da - sale) > .01:
            mal.append(f"dos fondos, {que}: {da:.2f} en vez de {sale:.2f}")
    return mal


def pasado(g):
    """¿«Qué habría pasado» es de estas reglas?"""
    mal = []
    with open(os.path.join(AQUI, "pasado.json"), encoding="utf-8") as f:
        pas = json.load(f)
    if huella(g) != pas["huella"] or [list(x) for x in g.PASADO] != pas["tabla"]:
        mal.append("«Qué habría pasado» no corresponde a estas reglas: hay que repetir la simulación con dinero (estudio-plan-indicadores-25-12-2026, tabla_web.py) y poner su resultado en PASADO y en pasado.json")
    c = Z.Cartera(100.0, 0.3)                              # los pesos al empezar: los de las reglas, y que sumen el dinero que hay (28-12-2026: al subir Tercio sumaban 105)
    if abs(c.total() - 100) > 1e-9 or abs(c.x["tercio"] - g.FIJO) > 1e-9 or abs(c.anti() - (100 - g.FIJO - 30)) > 1e-9 or set(c.x) != {"index", "tercio", *Z.BLOQUES}:       # todo lo que no es Tercio se mueve (31-12-2026: sin Gamma Global)
        mal.append(f"la simulación no empieza con los pesos de las reglas: Tercio {c.x['tercio']:.1f}, ANTIFRÁGIL {c.anti():.1f} y en total {c.total():.1f} de 100; piezas, {sorted(c.x)}")
    if cambios_del_dolar(g) != pas.get("dolar"):
        mal.append(f"«Qué habría pasado» no está hecha con la regla del dólar de estas reglas: {cambios_del_dolar(g)}")
    return mal


def bolsa_cerrada():
    """Los viernes en que cierra la Bolsa de Nueva York, por otro camino que reglas.py: el calendario de festivos de pandas con las normas de la Bolsa."""
    from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, Holiday, nearest_workday

    class Bolsa(AbstractHolidayCalendar):
        rules = [Holiday("Año Nuevo", month=1, day=1), GoodFriday, Holiday("19 de junio", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
                 Holiday("4 de julio", month=7, day=4, observance=nearest_workday), Holiday("Navidad", month=12, day=25, observance=nearest_workday)]
    return {x.date() for x in Bolsa().holidays("1998-01-01", "2045-12-31") if x.weekday() == 4}


def festivos(g):
    """Un viernes sin bolsa no tiene cierre: vale el del jueves, y la web lo dice con su fecha (hasta el 26-12-2026 decía «cierre del 25-12-2026»)."""
    import simulador
    mal, cerrados = [], bolsa_cerrada()
    v = dt.date(1998, 1, 2)
    while v.year < 2046:
        bien = v - dt.timedelta(v in cerrados)
        if g.cierre(v).date() != bien:
            mal.append(f"viernes {v}: el último cierre es el del {bien} y dice {g.cierre(v).date()}")
        v += dt.timedelta(7)
    lib = g.INICIO
    for v, dice in ((dt.date(2026, 12, 25), "24-12-2026"), (dt.date(2027, 1, 1), "31-12-2026"), (dt.date(2027, 1, 8), "08-01-2027")):
        est = g.avanzar(lib, v, d(0.96, 38.7))
        x = simulador.datos(v + dt.timedelta(1), v, d(0.96, 38.7), "caro", est, web(g, est, v, d(0.96, 38.7)))
        if f"Datos del cierre del {dice}." not in x["mercado"]:
            mal.append(f"el simulador, el viernes {v}: «{x['mercado'][:45]}» en vez del {dice}")
    est = g.avanzar(lib, dt.date(2027, 1, 1), d(0.96, 38.7))
    x = web(g, est, dt.date(2027, 1, 8), d(0.96, 38.7))[0][2]
    if "La de este mes salió con el cierre del 31-12-2026:" not in x:
        mal.append(f"la orden de un primer viernes festivo dice «{x[:90]}»")
    x = simulador.datos(dt.date(2027, 1, 9), dt.date(2027, 1, 8), d(0.96, 38.7), "caro", est, web(g, est, dt.date(2027, 1, 8), d(0.96, 38.7)))["mes"]
    if x.get("cierre") != "2026-12-31":
        mal.append(f"el simulador pregunta por la orden de un primer viernes festivo con el cierre del {x.get('cierre')}")
    return mal


def aclaraciones(g):
    """«Un quinto de lo que quede» se explica con un ejemplo, y sus cuentas tienen que salir: solo en los meses de en medio, y con la misma fracción que dice la orden."""
    mal, partes = [], {"un sexto": 6, "un quinto": 5, "un cuarto": 4, "un tercio": 3, "la mitad": 2}
    for que, de in (("burbuja", 6), ("muy cara", 4), ("compra", 3), ("compra", 2), ("peligro", 2)):
        for van in range(1, de + 1):
            o, t, quien = g.orden(que, van, de), g.aclara(que, van, de), f"{que}, mes {van} de {de}"
            medio = que != "peligro" and 1 < van < de
            if bool(t) != medio:
                mal.append(f"aclaración de {quien}: {'falta' if medio else 'sobra'}")
            if que != "peligro" and van > 1 and not re.search(r"lo que (?:te )?quede|que te quede|lo que siga sobrando", o):
                mal.append(f"la orden de {quien} no dice que la parte es de lo que queda: «{o}»")
            if not t or not medio:
                continue
            c = [int(x.replace(".", "")) for x in re.findall(r"([\d.]+) €", t)]
            p = [partes[x.lower()] for x in re.findall(r"un sexto|un quinto|un cuarto|un tercio|la mitad", t, re.I)]
            if len(c) != 4 or p != [de + 1 - van, de, de + 1 - van] or next(k for k in partes if k in o) != next(k for k, x in partes.items() if x == p[0]):
                mal.append(f"aclaración de {quien}: «{t}»")
            elif c[2] != c[0] - c[1] or c[3] * p[0] != c[2] or c[3] * de != c[0] or c[1] != c[3] * (van - 1):
                mal.append(f"aclaración de {quien}: las cuentas no salen: «{t}»")
    return mal


def textos():
    """La compra nunca se hace de una vez, y ya no existen el aviso de venta, la compra fuerte ni la vuelta: ningún texto de la web puede decirlo."""
    mal, aqui = [], os.path.dirname(AQUI)
    for x in ("reglas.py", "diagnosticador.py", "tablero.py", "dudas.py", "registro.py", "simulador.py", "bloques.py", "comprobacion.py"):
        with open(os.path.join(aqui, x), encoding="utf-8") as f:
            t = f.read()
        mal += [f"{x} dice «{z}»" for z in re.findall(r"(?:todo ANTIFRÁGIL[^.<\n]{0,40}|compra[^.<\n]{0,60})(?<!nunca )de una vez", t, re.I)]
        mal += [f"{x} pone el viernes como día del cierre, y puede ser festivo: «{z}»" for z in re.findall(r"cierre del (?:\{(?![^}]*cierre\()[^}]*viernes[^}]*\}|'\+(?:SIM\.)?f\((?:m\.fecha|R\.previsto)\))", t, re.I)]
        mal += [f"{x} dice «{z}»: es de las reglas de antes" for z in re.findall(r"[^\n]{0,30}(?:compra fuerte|aviso de venta|paso del ECY)[^\n]{0,30}", t, re.I)]
    return mal


def todo(g, historias=60, corto=False):
    """Todas las comprobaciones: (cuentas, fallos). corto: para en el primer fallo."""
    cta, mal = collections.Counter(), casos(g) + aclaraciones(g) + pasado(g) + festivos(g)            # lo rápido, primero
    if corto and mal:
        return cta, mal
    lote = [(*desde(ini), ini, 1.0) for ini in ((1998, 2003, 2009, 2012, 2015) if not corto else (1998,))]
    for s in range(historias):
        R = random.Random(s)
        lote.append((*historia(R, 520 if not corto else 300), R.random() < .5, s, R.choice([1.0, 1.0, 1.6])))
    for k, (v, dias, ab, s, viva) in enumerate(lote):
        R = random.Random(1000 + s)
        faltas = []

        def cada(t, est):
            if R.random() < ((0.04 if not corto else 0.1) if not Z.primer_viernes(v[t]) else 0.3):
                faltas.extend(sin_dato(g, est, v[t], dias[t], R))
                cta["semanas sin algún dato"] += 1
        for cap in ((100000.0, 10000.0) if not corto else (100000.0,)):
            n, m, _ = seguir(g, v, dias, cap, s, viva, cada if cap == 100000.0 else None, abaratada=ab)
            cta["órdenes"] += n
            cta["historias"] += 1
            mal += [f"historia {s}, {cap:.0f} €, {x}" for x in m]
        mal += [f"historia {s}, {x}" for x in faltas]
        if corto and mal:
            return cta, mal
    for s in range(4 * historias):
        mal += cortes(g, s)
        cta["historias con cortes de datos"] += 1
        if corto and mal:
            return cta, mal
    mal += [f"libreta: {x}" for x in libreta(g)]
    return cta, mal + dos_fondos() + textos()


# Errores metidos a propósito: (qué, texto del programa, texto cambiado). Todos tienen que ser detectados.
AVERIAS = [
    ("el ejemplo de lo que queda no cuadra", "10000 * (van - 1)", "10000 * van"),
    ("la orden no dice que la parte es de lo que queda", "'tus' if van == 1 else 'lo que te quede en tus'", "'tus'"),
    ("la inflación salta con 3 puntos", 'INFLA, INFLA_MESES, INFLA_MIN = 2.5, 6, 3', 'INFLA, INFLA_MESES, INFLA_MIN = 3.0, 6, 3'),
    ("la inflación salta por debajo del 3 %", 'bool(sube >= INFLA and nivel_i > INFLA_MIN)', 'bool(sube >= INFLA)'),
    ("sin el dato de inflación, no hay alarma", 'return None if sube is None or nivel_i is None else', 'return False if sube is None or nivel_i is None else'),
    ("barata desde 2,0", 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 1.5, 5 ', 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.0, 1.5, 5 '),
    ("muy cara desde 2,0", 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 1.5, 5 ', 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 2.0, 5 '),
    ("muy barata desde 4", 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 1.5, 5 ', 'ECY_BARATA, ECY_MUY_CARA, ECY_MUY_BARATA = 2.5, 1.5, 4 '),
    ("cara desde un CAPE de 31", 'CAPE_CARA, CAPE_MUY_CARA = 30, 35', 'CAPE_CARA, CAPE_MUY_CARA = 31, 35'),
    ("muy cara desde un CAPE de 36", 'CAPE_CARA, CAPE_MUY_CARA = 30, 35', 'CAPE_CARA, CAPE_MUY_CARA = 30, 36'),
    ("la curva no confirma la burbuja", 'cape >= CAPE_CARA or curva else "muy cara"', 'cape >= CAPE_CARA else "muy cara"'),
    ("con la muy barata también hay peligro", 'return None if n == "muy barata" or', 'return None if'),
    ("con la barata y con suelo también hay peligro", 'or n == "barata" and suelo else', 'else'),
    ("con la barata nunca hay peligro, ni sin suelo", 'or n == "barata" and suelo else', 'or n == "barata" else'),
    ("con la intermedia y con suelo no hay peligro", 'or n == "barata" and suelo else', 'or n in ("barata", "intermedia") and suelo else'),
    ("con la cara y con suelo no hay peligro", 'or n == "barata" and suelo else', 'or n in ("barata", "cara") and suelo else'),
    ("con la cara hacen falta dos alarmas", '1 if n in ("burbuja", "muy cara", "cara") else 2', '1 if n in ("burbuja", "muy cara") else 2'),
    ("con la intermedia basta una", '1 if n in ("burbuja", "muy cara", "cara") else 2', '1 if n in ("burbuja", "muy cara", "cara", "intermedia") else 2'),
    ("hay peligro aunque el S&P 500 esté sobre su media", 'return bool(d["bajo"]) and k is not None', 'return k is not None'),
    ("la Fed da su señal con un 4 %", 'FED, FED_SEMANAS, FED_INFLA = 5, 4, 3 ', 'FED, FED_SEMANAS, FED_INFLA = 4, 4, 3 '),
    ("la Fed da su señal con cualquier inflación", 'None if nivel_i is None else nivel_i < FED_INFLA', 'True'),
    ("sin el balance de la Fed dice que no da su señal", 'return False if a is False or b is False else None if a is None or b is None else True\n\n\ndef alarma_inflacion', 'return False if a is False or b is False else False if a is None or b is None else True\n\n\ndef alarma_inflacion'),
    ("dólar caro o barato con un 10 %", 'DOLAR = 0.05 ', 'DOLAR = 0.10 '),
    ("la compra va antes que el peligro", 'if _peligro(d):                                                          # 3', 'if _peligro(d) and not (c["abaratada"] and d["fase"] in EN_SUELO):'),
    ("el peligro no corta la compra", 'c.update(ventas=van, sextos=0, compras=0, rapida=False, dentro=False)', 'c.update(ventas=van, sextos=0, rapida=False, dentro=False)'),
    ("el peligro no pone a cero la burbuja", 'c.update(ventas=van, sextos=0, compras=0, rapida=False, dentro=False)', 'c.update(ventas=van, compras=0, rapida=False, dentro=False)'),
    ("tras el peligro sigue contando como todo dentro", 'c.update(ventas=van, sextos=0, compras=0, rapida=False, dentro=False)', 'c.update(ventas=van, sextos=0, compras=0, rapida=False)'),
    ("vende en tres veces", 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 3', 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 3, 6, 4, 3'),
    ("la burbuja, en 5 meses", 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 3', 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 5, 4, 3'),
    ("muy cara, en 3 meses", 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 3', 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 3, 3'),
    ("la compra, en 4 meses", 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 3', 'VENTAS, SEXTOS, BAJADAS, TRAMOS = 2, 6, 4, 4'),
    ("la burbuja no borra la venta por peligro", 'c.update(sextos=van, ventas=0, bajadas=0, compras=0, rapida=False, dentro=False)', 'c.update(sextos=van, bajadas=0, compras=0, rapida=False, dentro=False)'),
    ("la burbuja no corta la compra", 'c.update(sextos=van, ventas=0, bajadas=0, compras=0, rapida=False, dentro=False)', 'c.update(sextos=van, ventas=0, bajadas=0, rapida=False, dentro=False)'),
    ("la burbuja no pone a cero la bajada a un tercio", 'c.update(sextos=van, ventas=0, bajadas=0, compras=0, rapida=False, dentro=False)', 'c.update(sextos=van, ventas=0, compras=0, rapida=False, dentro=False)'),
    ("muy cara baja más aunque se haya vendido por peligro", 'que, van = (None, 0) if c["ventas"] else ("muy cara", c["bajadas"] + 1)', 'que, van = "muy cara", c["bajadas"] + 1'),
    ("muy cara no corta la compra", 'c.update(bajadas=van or c["bajadas"], compras=0, rapida=False, dentro=False)', 'c.update(bajadas=van or c["bajadas"], rapida=False, dentro=False)'),
    ("compra sin haberse abaratado", 'elif c["abaratada"] and _compra(', 'elif _compra('),
    ("compra solo si está barata ese día", 'elif c["abaratada"] and _compra(', 'elif barata and _compra('),
    ("con tendencia bajista no espera nunca", 'barata and not van and (apagadas', 'barata and (apagadas'),
    ("no se adelanta el primer tercio", 'and (apagadas or d["fed"])\n', 'and d["fed"]\n'),
    ("se adelanta aunque haya alarmas", 'and (apagadas or d["fed"])\n', '\n'),
    ("la Fed no adelanta el primer tercio", 'and (apagadas or d["fed"])\n', 'and apagadas\n'),
    ("la Fed cuenta sin tendencia bajista", 'return van < de and (apagadas or van > 0)', 'return van < de and (apagadas or van > 0 or barata and bool(d["fed"]))'),
    ("se adelanta aunque ya no esté barata", 'return barata and not van and', 'return not van and'),
    ("sin tendencia bajista no se compra", 'return van < de and (apagadas or van > 0)', 'return False'),
    ("sin tendencia bajista se compra aunque haya alarmas", 'return van < de and (apagadas or van > 0)', 'return van < de'),
    ("sin tendencia bajista la compra no se acaba", 'return van < de and (apagadas or van > 0)', 'return apagadas or van > 0'),
    ("la compra empezada se para si se enciende una alarma", 'return van < de and (apagadas or van > 0)', 'return van < de and apagadas'),
    ("la corrección superada basta para comprar con alarmas", 'return van < de and (apagadas or van > 0)', 'return van < de and (apagadas or van > 0 or d["fase"] == "superada")'),
    ("con las dos señales, también en 3 meses", 'RAPIDA = 2 ', 'RAPIDA = 3 '),
    ("con las dos señales, de golpe", 'RAPIDA = 2 ', 'RAPIDA = 1 '),
    ("con una sola señal, en 2 meses", 'if d["fase"] == "confirmado" and van <= RAPIDA:', 'if d["fase"] in EN_SUELO and van <= RAPIDA:'),
    ("sin ninguna señal, en 2 meses", 'if d["fase"] == "confirmado" and van <= RAPIDA:', 'if d["fase"] != "suelo" and van <= RAPIDA:'),
    ("con dos tercios comprados, las dos señales pierden el último", 'if d["fase"] == "confirmado" and van <= RAPIDA:', 'if d["fase"] == "confirmado":'),
    ("con un tercio comprado, las dos señales no aceleran", 'if d["fase"] == "confirmado" and van <= RAPIDA:', 'if d["fase"] == "confirmado" and van < RAPIDA:'),
    ("el segundo mes olvida que la compra era de 2", 'de_compra = RAPIDA if c["rapida"] else TRAMOS', 'de_compra = TRAMOS'),
    ("el peligro no olvida que la compra era de 2 meses", 'c.update(ventas=van, sextos=0, compras=0, rapida=False, dentro=False)', 'c.update(ventas=van, sextos=0, compras=0, dentro=False)'),
    ("la burbuja no lo olvida", 'c.update(sextos=van, ventas=0, bajadas=0, compras=0, rapida=False, dentro=False)', 'c.update(sextos=van, ventas=0, bajadas=0, compras=0, dentro=False)'),
    ("la bolsa muy cara no lo olvida", 'c.update(bajadas=van or c["bajadas"], compras=0, rapida=False, dentro=False)', 'c.update(bajadas=van or c["bajadas"], compras=0, dentro=False)'),
    ("la compra siguiente no lo olvida", 'c.update(compras=0, rapida=False)\n', 'c.update(compras=0)\n'),
    ("hecha en 2 meses, dice que falta uno", 'c["compras"] >= (RAPIDA if c["rapida"] else TRAMOS)', 'c["compras"] >= TRAMOS'),
    ("no prueba las dos señales cuando falta la fase", '"fase": FASES}', '"fase": FASES[:5]}'),
    ("muy cara no borra que se había abaratado", 'elif alta:\n        c["abaratada"] = False', 'elif False:\n        c["abaratada"] = False'),
    ("barata no pone a cero la bajada a un tercio", 'c.update(abaratada=True, bajadas=0)', 'c.update(abaratada=True)'),
    ("la compra no borra la venta por peligro", 'c.update(compras=van, ventas=0, sextos=0, dentro=', 'c.update(compras=van, sextos=0, dentro='),
    ("la compra no pone a cero la burbuja", 'c.update(compras=van, ventas=0, sextos=0, dentro=', 'c.update(compras=van, ventas=0, dentro='),
    ("tras una compra entera no empieza otra", 'if c["compras"] >= de_compra and d["fase"] == "bajista":', 'if False:'),
    ("un mes sin suelo hace empezar la compra de cero", 'if c["compras"] >= de_compra and d["fase"] == "bajista":', 'if d["fase"] == "bajista":'),
    ("tras una compra entera empieza otra sin tendencia bajista entre medias", 'if c["compras"] >= de_compra and d["fase"] == "bajista":', 'if c["compras"] >= de_compra and d["fase"] not in EN_SUELO:'),
    ("barata y sin comprar, la aportación va a la indexación", 'que is None and barata and c["dentro"]}, c', 'que is None and barata}, c'),
    ("con compra la aportación va a ANTIFRÁGIL", '"entra": que == "compra" or que is None', '"entra": que is None'),
    ("aportación siempre a la indexación", '"indexación" if r["entra"] else "ANTIFRÁGIL", est["debe"] - 1', '"indexación", est["debe"] - 1'),
    ("mira dos veces el mismo mes", 'if m and m["mes"] == mes:', 'if m and m["viernes"] == hoy:'),
    ("orden perdida al cambiar de mes el sábado", 'm["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])', 'm["mes"] == f"{hoy:%Y-%m}")'),
    ("aportación en abril", 'sum(x.month in MESES for x in sin_mirar)', 'sum(x.month in (4, 10) for x in sin_mirar)'),
    ("pierde la aportación si falta un dato todo el mes", 'sum(x.month in MESES for x in sin_mirar)', '(v.month in MESES)'),
    ("decide con lo primero que salga aunque falte un dato", 'return xs[0] if xs and all(x == xs[0] for x in xs) else None', 'return xs[0] if xs else None'),
    ("no prueba la bolsa muy barata cuando falta el ECY", 'ECY_BARATA + .5, ECY_MUY_BARATA + 1)', 'ECY_BARATA + .5)'),
    ("no prueba la bolsa muy cara cuando falta el CAPE", '(CAPE_CARA + CAPE_MUY_CARA) / 2, CAPE_MUY_CARA + 5)', '(CAPE_CARA + CAPE_MUY_CARA) / 2)'),
    ("no prueba el suelo cuando falta la fase", '"fase": FASES}', '"fase": FASES[:4]}'),
    ("no prueba la tendencia bajista cuando falta la fase", '"fase": FASES}', '"fase": FASES[::2] + FASES[1:2]}'),
    ("la libreta del 26-12-2026 pierde lo ordenado", 'ini = {**_copia(INICIO), **_copia(lib["estado"])}', 'ini = _copia(INICIO)'),
    ("no avisa de que falta un dato", 'if any(hay_orden(x) for _, (x, _) in _posibles(c, d)):', 'if False:'),
    ("la libreta antigua pierde el sexto ya ordenado", '"sextos": paso.get("van", 0) if paso.get("dir") == "baja" else 0, "debe"', '"sextos": 0, "debe"'),
    ("tope de Tercio al revés", "'a la indexación' if m['que'] == 'compra' else 'a ANTIFRÁGIL'}. Si", "'a ANTIFRÁGIL' if m['que'] == 'compra' else 'a la indexación'}. Si"),
    ("la orden sale todo el mes", '(hoy - pd.Timestamp(m["viernes"])).days <= 7', 'True'),
    ("Tercio se vende hasta su tamaño inicial, y no solo lo que pasa del tope", 'vende solo lo que pase de ese {TOPE_TERCIO} %', 'véndelo hasta el {FIJO} %'),
    ("tope de Tercio en el 20 %, como antes", 'TOPE_TERCIO = 20, 25', 'TOPE_TERCIO = 20, 20'),
    ("libreta dañada dada por buena", 'raise ValueError("las órdenes apuntadas no salen de sus datos")', 'pass'),
    ("no sabe que el Viernes Santo es festivo", ' or d == pd.Timestamp(easter(d.year)) - pd.Timedelta(days=2)', ''),
    ("no sabe que el festivo del sábado se guarda el viernes", ' or (s.month, s.day) in fijos)', ')'),
    ("la orden de diciembre deja de estar en pie sin motivo", 'if res == {True}:', 'if False:'),
]


def averia(k):
    """¿Se detecta la avería k? None si la detectan las pruebas; si no, por qué no vale."""
    que, a, b = AVERIAS[k]
    with open(os.path.join(os.path.dirname(AQUI), "reglas.py"), encoding="utf-8") as f:
        src = f.read()
    if src.count(a) != 1:
        return f"{que} (el texto de la avería ya no está en reglas.py: hay que ponerla al día)"
    m = types.ModuleType("reglas_averiadas")
    exec(compile(src.replace(a, b), "reglas.py", "exec"), m.__dict__)
    try:
        mal = todo(m, 14, corto=True)[1] or libreta(m)
    except Exception as ex:  # noqa
        mal = [str(ex)]
    return None if mal else que


def averias():
    """Cada avería tiene que hacer fallar las pruebas. Devuelve (cuántas, las que no se detectan). Varias a la vez, cada una en su proceso."""
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        return len(AVERIAS), [x for x in ex.map(averia, range(len(AVERIAS))) if x]


if __name__ == "__main__":
    import reglas
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    if "--huella" in sys.argv:
        print(huella(reglas))
        sys.exit()
    cta, mal = todo(reglas, N)
    print(f"Órdenes: {cta['órdenes']} en {cta['historias']} historias; {cta['semanas sin algún dato']} semanas con datos perdidos y {cta['historias con cortes de datos']} historias con cortes; fallos: {len(mal)}")
    for x in mal[:12]:
        print("  ·", x[:700])
    n, libres = averias()
    print(f"Averías metidas a propósito: {n}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
