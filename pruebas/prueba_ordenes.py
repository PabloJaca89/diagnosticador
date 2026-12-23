"""¿LAS ÓRDENES DE LA WEB SON LAS DE LAS INSTRUCCIONES? Sin consultas ni datos de pago. Uso: python pruebas/prueba_ordenes.py [historias]

1. Un seguidor que cumple al pie de la letra lo que dice la web (seguidor.py) tiene que acabar cada semana con la misma cartera que la simulación con la que
   se calculó «Qué habría pasado» (simulacion.py, escrita aparte a partir de las INSTRUCCIONES): con las señales reales de 1998 a 2026 y con historias
   inventadas que pasan por todas las combinaciones. Las rentabilidades son inventadas: aquí solo se compara quién hace qué y cuánto.
2. Con un dato perdido, la web no puede dar una orden que dependa de él, ni decir «NO» si con él podría ser «SÍ». Y con cortes de semanas o de meses, al
   volver el dato no se pierde ni se repite ninguna aportación ni ningún sexto.
3. La libreta de órdenes: se rehace desde el principio y sale lo mismo, y dañada se detecta.
4. Unas cuantas situaciones, contadas una a una (CASOS).
5. La tabla «Qué habría pasado» corresponde a estas reglas y no a otras (pasado.json).
6. Las pruebas sirven: con errores metidos a propósito en las reglas, tienen que fallar.
"""
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import random
import sys
import tempfile
import types

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import seguidor  # noqa
import simulacion as Z  # noqa

MOV = {"index": (.0018, .024), "tercio": (.002, .028), "gamma": (.0004, .002), "ga": (.001, .012), "tendencia": (.0009, .015), "neutral": (.0011, .008), "oro": (.0014, .022)}
fecha = lambda v: f"{v:%Y-%m-%d}"


def reales():
    with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as g:
        f = list(csv.DictReader(g))
    return ([dt.date.fromisoformat(x["viernes"]) for x in f], [float(x["ecy"]) for x in f], [int(x["puntos"]) for x in f],
            [float(x["sahm"]) >= 0.5 and x["bajo40"] == "1" for x in f])


def historia(R, n=520):
    """n viernes, desde un primer viernes de mes, con el ECY, los puntos y el aviso en rachas al azar."""
    v0 = Z.primer_viernes_de(2000, R.randint(1, 12))
    e, p, a = [], [], []
    ec, meta, av, q = R.uniform(0.5, 3.5), 2.0, False, 0
    rap, pa, pp = R.choice([.02, .06, .15]), R.choice([.01, .03, .08]), R.choice([.02, .05, .12])
    for _ in range(n):
        meta = R.uniform(.5, 3.8) if R.random() < rap else meta
        ec += (meta - ec) * R.choice([.1, .3, .6]) + R.gauss(0, .03)
        av = not av if R.random() < pa else av
        q = R.choice([0, 0, 10, 20, 35, 40, 45, 50, 60, 80]) if R.random() < pp else q
        e.append(ec), a.append(av), p.append(q)
    return [v0 + dt.timedelta(weeks=i) for i in range(n)], e, p, a


def rentas(n, semilla, viva=1.0):
    R = random.Random(semilla)
    return [{k: max(-.5, R.gauss(m * (viva if k == "tercio" else 1), s * (viva if k == "tercio" else 1))) for k, (m, s) in MOV.items()} for _ in range(n)]


def web(g, est, v, e, p, pmax, compra, aviso, dolar="caro", dias=1):
    """Las órdenes que enseña la web «dias» después del viernes v."""
    return g.que_toca(v + dt.timedelta(days=dias), v, e, p, pmax, compra, "dato", aviso, "dato", "0,60" if aviso else "0,10", "1,0 % por debajo" if aviso else "1,0 % por encima", dolar, est)


def seguir(g, v, e, p, a, capital, semilla, viva=1.0, cada=None, r=None):
    """El seguidor contra la simulación. Devuelve (órdenes cumplidas, diferencias, qué se hizo cada día). cada(t, estado antes): para probar otras cosas.
    r: las rentabilidades de cada viernes; si no se dan, inventadas."""
    r, s = r or rentas(len(v), semilla, viva), seguidor.Seguidor(capital)
    caja = {"est": g.libreta_nueva()["estado"], "n": 0, "mal": [], "hecho": []}

    def dentro(t, c, h):
        if t:
            s.crece(r[t])
        antes, compra = caja["est"], p[t] >= 40
        est = g.avanzar(antes, v[t], a[t], compra, p[t], e[t], p[t])
        try:
            hs = s.cumple(web(g, est, v[t], e[t], p[t], p[t], compra, a[t]), v[t])
            ve = est["venta"]
            if ve["fase"] == "vendida" and ve["primera"] == fecha(v[t]) and not s.vendio:         # sin indexación, o la mitad no llega al mínimo: para él manda el ECY
                est = {**est, "venta": {"fase": "normal"}, "paso": antes["paso"]}
        except Exception as ex:  # noqa
            hs = [(f"error: {type(ex).__name__}: {str(ex)[:150]}", 0)]
        caja["est"] = est
        caja["n"] += len(h)
        caja["hecho"] += [[fecha(v[t]), sorted(q for q, _ in hs)]] if hs else []
        if max(abs(s.x[k] - c.x[k]) for k in c.x) > 1e-6 * c.total():
            caja["mal"].append(f"{v[t]:%d-%m-%Y}: por las INSTRUCCIONES {[(q, round(m)) for q, m in h]}, por la web {[(q, round(m)) for q, m in hs]}")
            s.x = dict(c.x)
        if cada:
            cada(t, antes)

    Z.simular(v, e, p, a, r, capital, 0.0, dentro)
    return caja["n"], caja["mal"], caja["hecho"]


def _es_orden(b, c, v):
    return b == "SÍ" or b == "COMPRUÉBALO" and f"Tocaba el {v:%d-%m-%Y}" in c


def sin_dato(g, est, v, e, p, a, R):
    """Quita datos un viernes y compara con todo lo que podría salir si estuvieran. Devuelve los fallos."""
    mal = []
    compra, pmax = p >= 40, min(100, p + R.choice([10, 20, 40, 60]))
    casos = [(e, p, p, compra, None), (e, p, pmax, True if compra else None if pmax >= 40 else False, a), (None, p, p, compra, a),
             (e, p, pmax, True if compra else None if pmax >= 40 else False, None), (None, p, pmax, True if compra else None if pmax >= 40 else False, None)]
    for ec, lo, hi, co, av in casos:
        falta = web(g, g.avanzar(est, v, av, co, lo, ec, hi), v, ec, lo, hi, co, av)
        f = {x: (b, c.split(". ")[0]) for x, b, c in falta if _es_orden(b, c, v)}
        dudas = {x for x, b, _ in falta if b == g.FALTA}
        for e2 in ([ec] if ec is not None else [0.9, 1.7, 2.3, 3.0]):
            for p2 in sorted({lo, hi, *[q for q in (40, 50) if lo <= q <= hi]}):
                for a2 in ([av] if av is not None else [True, False]):
                    lleno = web(g, g.avanzar(est, v, a2, p2 >= 40, p2, e2, p2), v, e2, p2, p2, p2 >= 40, a2)
                    ll = {x: (b, c.split(". ")[0]) for x, b, c in lleno if _es_orden(b, c, v)}
                    for x in f:
                        if x not in ll or ll[x][1] != f[x][1]:
                            mal.append(f"{v:%d-%m-%Y}: sin un dato ordena «{x}: {f[x][1]}» y con él no (ecy {ec}, puntos {lo}-{hi}, aviso {av})")
                    for x in ll:
                        if x not in f and x not in dudas:
                            mal.append(f"{v:%d-%m-%Y}: sin un dato no avisa de «{x}: {ll[x][1]}» (ecy {ec}, puntos {lo}-{hi}, aviso {av})")
                    # y si el dato vuelve el mismo viernes, todo queda como si no hubiera faltado
                    luego = g.avanzar(g.avanzar(est, v, av, co, lo, ec, hi), v, a2, p2 >= 40, p2, e2, p2)
                    if {**luego, "historial": 0} != {**g.avanzar(est, v, a2, p2 >= 40, p2, e2, p2), "historial": 0}:
                        mal.append(f"{v:%d-%m-%Y}: al volver el dato no queda igual (ecy {ec}, puntos {lo}-{hi}, aviso {av})")
    return mal


def cortes(g, semilla):
    """Datos que faltan durante semanas o meses: ni órdenes perdidas ni repetidas. Devuelve los fallos."""
    R = random.Random(semilla)
    v, e, p, a = historia(R, 520)
    r, s, est, mal = rentas(520, semilla), seguidor.Seguidor(100000.0), g.libreta_nueva()["estado"], []
    quedan, debidas, dadas, sextos, orden_mes = {"ecy": 0, "aviso": 0, "puntos": 0}, 0, 0, [], {}
    for t in range(520):
        if t:
            s.crece(r[t])
        for k in quedan:
            quedan[k] = quedan[k] - 1 if quedan[k] > 0 else R.randint(1, 11) if t > 8 and R.random() < 0.03 else 0
        ec, av = None if quedan["ecy"] else e[t], None if quedan["aviso"] else a[t]
        pmax = min(100, p[t] + 45) if quedan["puntos"] else p[t]
        compra = True if p[t] >= 40 else None if pmax >= 40 else False
        est = g.avanzar(est, v[t], av, compra, p[t], ec, pmax)
        try:
            toca = web(g, est, v[t], ec, p[t], pmax, compra, av, dias=1)
            for d in (3, 6, 7):                                     # los demás días de la semana también tiene que haber órdenes, sin errores
                web(g, est, v[t], ec, p[t], pmax, compra, av, dias=d)
            hs = s.cumple(toca, v[t])
        except Exception as ex:  # noqa
            return [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {type(ex).__name__}: {str(ex)[:200]}"]
        debidas += Z.primer_viernes(v[t]) and v[t].month in (3, 10)
        dadas += sum(q.startswith(("aportación", "adelanto")) for q, _ in hs)
        for x, b, c in toca:
            m = c.split("(")[1][0] if x == "Paso de cada mes" and _es_orden(b, c, v[t]) and ".º de 6)" in c else None
            if m:
                k = (v[t].year, v[t].month)
                if k in orden_mes:
                    mal.append(f"cortes {semilla}, {v[t]:%d-%m-%Y}: dos sextos el mismo mes")
                orden_mes[k] = 1
                d = c.startswith("Bolsa barata")
                if sextos and sextos[-1][0] == d and int(m) not in (sextos[-1][1] + 1, 1):
                    mal.append(f"cortes {semilla}, {v[t]:%d-%m-%Y}: del sexto {sextos[-1][1]} pasa al {m}")
                sextos.append((d, int(m)))
        if dadas > debidas + 1:
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {dadas} aportaciones y solo tocaban {debidas}"]
        if not any(quedan.values()) and est["mes"]["mes"] == f"{v[t]:%Y-%m}" and not est["mes"]["falta"] and dadas != debidas + bool(est["adelantada"]) - est["debe"]:
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: con todos los datos, {dadas} aportaciones y tocaban {debidas} (adelantada: {est['adelantada']})"]
    return mal


# Situaciones contadas una a una: (qué es, [(viernes, ecy, puntos, puntos que podrían ser, aviso)], fila, lo que tiene que decir el último sábado)
CASOS = [
    ("un dato que faltó el primer viernes y vuelve el siguiente", [("2027-02-05", 1.0, 20, 60, False), ("2027-02-12", 1.0, 20, 20, False)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6). Si no tienes indexación, nada. Tocaba el 12-02-2027."),
    ("lo mismo, pero al volver el dato hay aviso: se vende por el aviso, no el sexto", [("2027-02-05", 1.0, 20, 60, False), ("2027-02-12", 1.0, 20, 20, True)], "Paso de cada mes", "NO. "),
    ("lo mismo: la venta", [("2027-02-05", 1.0, 20, 60, False), ("2027-02-12", 1.0, 20, 20, True)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("mientras falta el dato", [("2027-02-05", 1.0, 20, 60, False)], "Paso de cada mes", "NO SE PUEDE DECIDIR HOY. "),
    ("el dato vuelve el último viernes del mes y el sábado ya es del siguiente", [("2027-04-02", None, 0, 0, False), ("2027-04-30", 1.0, 0, 0, False)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6"),
    ("aviso con señal de compra", [("2027-02-12", 1.0, 40, 40, True)], "Venta por el aviso", "NO. Hay aviso, pero lo anula la señal de compra (40 puntos)."),
    ("bolsa muy cara con señal de compra", [("2027-02-05", 1.0, 40, 40, False)], "Paso de cada mes", "NO. Bolsa muy cara, pero con señal de compra no se vende indexación."),
    ("aportación con bolsa cara", [("2027-03-05", 2.0, 0, 0, False)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("aportación con bolsa barata", [("2027-03-05", 2.51, 0, 0, False)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("justo en 2,5 no es barata", [("2027-03-05", 2.5, 0, 0, False)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL"),
    ("justo en 1,5 no es muy cara", [("2027-02-05", 1.5, 0, 0, False)], "Paso de cada mes", "NO. Bolsa cara: todo se queda como está."),
    ("chollazo", [("2027-02-12", 2.6, 50, 50, False)], "Gamma Global", "SÍ. Chollazo: pasa la mitad a la indexación. La otra mitad, el 12-03-2027,"),
    ("sin chollazo con 49 puntos", [("2027-02-12", 2.6, 49, 49, False)], "Gamma Global", None),
    ("con aviso se manda vender siempre: la web no sabe si hay indexación", [("2027-02-12", 1.0, 0, 0, True)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación y pásala a ANTIFRÁGIL. La otra mitad, el 12-03-2027, si sigue el aviso. Si no tienes indexación o la mitad no llega a 1.001 €, nada."),
    ("tras un chollazo, la salida de la indexación empieza de cero", [("2027-02-05", 1.0, 0, 0, False), ("2027-02-12", 2.6, 50, 50, False), ("2027-02-19", 1.0, 0, 0, False), ("2027-03-05", 1.0, 0, 0, False)],
     "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)."),
    ("bolsa muy cara: el sexto se manda siempre", [("2027-02-05", 1.0, 0, 0, False)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6). Si no tienes indexación, nada."),
]


def casos(g):
    mal = []
    for que, pasos, fila, dice in CASOS:
        lib = g.libreta_nueva()
        lib["inicio"]["semana"] = lib["estado"]["semana"] = "2027-01-01"
        lib["inicio"]["mes"] = lib["estado"]["mes"] = g.avanzar(g.libreta_nueva()["estado"], "2027-01-01", False, False, 0, 2.0)["mes"]
        for d, ec, lo, hi, av in pasos:
            d, co = dt.date.fromisoformat(d), True if lo >= 40 else None if hi >= 40 else False
            lib = g.apuntar(lib, d, av, co, lo, ec, hi)
        sale = next((f"{b}. {c}" for a, b, c in web(g, lib["estado"], d, ec, lo, hi, co, av) if a == fila), None)
        if (dice is None) != (sale is None) or dice and not sale.startswith(dice):
            mal.append(f"caso «{que}»: dice «{sale}»")
        if g.rehacer(lib) != lib["estado"]:
            mal.append(f"caso «{que}»: la libreta no se rehace igual")
    return mal


def libreta(g):
    """Se rehace, se guarda, se corrige, se daña y se recupera."""
    v, e, p, a = historia(random.Random(5), 120)
    mal, lib = [], g.libreta_nueva()
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "x", "estrategia.json")
        copia = ruta.replace(".json", "_copia.json")
        if g.leer_libreta(ruta)[0] != g.libreta_nueva():
            mal.append("sin libreta no empieza una nueva")
        for t in range(120):
            lib = g.apuntar(lib, v[t], a[t], p[t] >= 40, p[t], e[t], p[t])
            if g.apuntar(lib, v[t], a[t], p[t] >= 40, p[t], e[t], p[t]) != lib:
                mal.append("el mismo viernes apuntado dos veces cambia la libreta")
            anterior = g.leer_libreta(ruta)[0]
            g.guardar_libreta(ruta, lib)
            if g.leer_libreta(ruta) != (lib, None) or t and json.load(open(copia, encoding="utf-8")) != anterior:
                mal.append("lo guardado no es lo leído")
        if "indexacion" in json.dumps(lib):
            mal.append("la libreta apunta qué tiene el autor")
        otra = os.path.join(d, "vieja", "estrategia.json")                  # una libreta de antes del 23-12-2026, con lo que tenía el autor: se quita y lo demás queda igual
        os.makedirs(os.path.dirname(otra))
        json.dump({"entradas": [["2000-01-01", "corrige", {"indexacion": False}], *lib["entradas"]], "inicio": {**lib["inicio"], "indexacion": None},
                   "estado": {**lib["estado"], "indexacion": False}}, open(otra, "w", encoding="utf-8"))
        if g.leer_libreta(otra) != (lib, None):
            mal.append("la libreta antigua no se pone al día")
        bien = open(ruta, encoding="utf-8").read()
        for que, txt in (("vacía", ""), ("cortada", bien[:len(bien) // 2]), ("con la venta borrada", json.dumps({**lib, "estado": {**lib["estado"], "venta": {"fase": "recompra"}}})),
                         ("sin una entrada", json.dumps({**lib, "entradas": lib["entradas"][:-1]}))):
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


def huella(g):
    """Qué días se hace qué con las señales reales de 1998 a 2026."""
    v, e, p, a = reales()
    return hashlib.sha256(json.dumps(seguir(g, v, e, p, a, 1e6, 1)[2], ensure_ascii=False).encode()).hexdigest()[:16]


def todo(g, historias=60, corto=False):
    """Todas las comprobaciones: (cuentas, fallos). corto: para en el primer fallo."""
    cta, mal = collections.Counter(), casos(g)
    if corto and mal:
        return cta, mal
    v, e, p, a = reales()
    lote = [(v[i:], e[i:], p[i:], a[i:], ini, 1.0) for ini in ((1998, 2003, 2009, 2012, 2015) if not corto else (1998,)) for i in [next(k for k, x in enumerate(v) if x.year >= ini and x.day <= 7)]]
    for s in range(historias):
        R = random.Random(s)
        lote.append((*historia(R, 520 if not corto else 300), s, R.choice([1.0, 1.0, 1.6])))
    for k, (v, e, p, a, s, viva) in enumerate(lote):
        R = random.Random(1000 + s)
        faltas = []

        def cada(t, est):
            if R.random() < (0.04 if not corto else 0.1):
                faltas.extend(sin_dato(g, est, v[t], e[t], p[t], a[t], R))
                cta["semanas sin algún dato"] += 1
        for cap in ((100000.0, 10000.0) if not corto else (100000.0,)):
            n, m, _ = seguir(g, v, e, p, a, cap, s, viva, cada if cap == 100000.0 else None)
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
    with open(os.path.join(AQUI, "pasado.json"), encoding="utf-8") as f:
        pas = json.load(f)
    if huella(g) != pas["huella"] or [list(x) for x in g.PASADO] != pas["tabla"]:
        mal.append("«Qué habría pasado» no corresponde a estas reglas: hay que repetir la simulación con dinero (sonda/op_tabla.py) y poner su resultado en PASADO y en pasado.json")
    return cta, mal


# Errores metidos a propósito: (qué, texto del programa, texto cambiado). Todos tienen que ser detectados.
AVERIAS = [
    ("vende con señal de compra", 'vende = bool(aviso and compra is False)\n    # ---', 'vende = bool(aviso)\n    # ---'),
    ("segunda mitad a las 5 semanas", '"segunda": mas(ESPERA), "hecha": None, "anulada"', '"segunda": mas(5), "hecha": None, "anulada"'),
    ("no anula la segunda mitad", 've["anulada"] = True', 'pass'),
    ("recompra con 50 puntos", 'elif ve["fase"] == "vendida" and compra:', 'elif ve["fase"] == "vendida" and compra and punt >= 50:'),
    ("tercer tercio olvidado", 'if ve["hechos"] == 3:                   #', 'if ve["hechos"] == 2:                   #'),
    ("el ECY cuenta durante la recompra", 'cuenta = ve["fase"] == "normal" and ve.get("fin") != hoy', 'cuenta = ve["fase"] != "vendida"'),
    ("el ECY cuenta con la indexación vendida", 'cuenta = ve["fase"] == "normal" and', 'cuenta = ve["fase"] != "recompra" and'),
    ("vende sin saber si hay compra", 'if "paso" in m["falta"] and not compra:', 'if "paso" in m["falta"]:'),
    ("adelanta sin señal de compra", 'if "adelanto" in m["falta"] and compra:', 'if "adelanto" in m["falta"]:'),
    ("adelanta dos veces", 'elif m["entra"] and not est["adelantada"] and not', 'elif m["entra"] and not'),
    ("olvida que ya se adelantó", 'if est["debe"] and est["adelantada"]:', 'if False:'),
    ("aportación siempre a la indexación", '"indexación" if m["entra"] else "ANTIFRÁGIL"', '"indexación"'),
    ("orden perdida al cambiar de mes el sábado", 'm["mes"] == f"{hoy:%Y-%m}" or v in (m["viernes"], *m["fechas"].values())', 'm["mes"] == f"{hoy:%Y-%m}"'),
    ("aportación en abril", 'sum(x.month in MESES for x in sin_mirar)', 'sum(x.month in (4, 10) for x in sin_mirar)'),
    ("pierde la aportación si falta un dato todo el mes", 'sum(x.month in MESES for x in sin_mirar)', '(v.month in MESES)'),
    ("no retoma lo que quedó pendiente", 'if m["falta"] and m["mes"] == mes and compra is not None:', 'if m["falta"] and m["viernes"] == hoy and compra is not None:'),
    ("retoma un sexto en plena venta", 'or est["venta"]["fase"] != "normal" or vende:', 'or False:'),
    ("siete sextos", 'if p["van"] < PARTES:\n                p["van"] += 1\n                m["paso"], m["van"] = "sube"', 'if p["van"] <= PARTES:\n                p["van"] += 1\n                m["paso"], m["van"] = "sube"'),
    ("no empieza otra serie", 'p = est["paso"] if est["paso"] and est["paso"]["dir"] == "sube" else', 'p = est["paso"] if est["paso"] else'),
    ("la serie completa no se cierra", 'est["paso"] = None                      # la serie terminó', 'pass                                    # la serie terminó'),
    ("siete sextos de salida", 'if p["van"] < PARTES:\n                p["van"] += 1\n                m["paso"], m["van"] = "baja"', 'if p["van"] <= PARTES:\n                p["van"] += 1\n                m["paso"], m["van"] = "baja"'),
    ("tras un chollazo sigue la salida a medias", 'est["paso"] = None              # entra dinero', 'pass              # entra dinero'),
    ("la libreta antigua no se pone al día", 'if lib.get("version") == VERSION:', 'if True:'),
    ("chollazo con 40 puntos", 'sabe = punt >= CHOLLAZO', 'sabe = punt >= COMPRA'),
    ("chollazo repetido", 'or ga["fase"] == "vendida" and ga["bajo2"]) and ecy', 'or ga["fase"] == "vendida") and ecy'),
    ("segunda mitad de Gamma sin mirar", 'ok = bool(ecy > ECY_BARATA and compra)', 'ok = True'),
    ("no recupera Gamma Global", 'm["falta"].append("gamma")', 'pass'),
    ("recupera Gamma con señal de compra", 'if "gamma" in m["falta"] and not compra:', 'if "gamma" in m["falta"]:'),
    ("Gamma Global nunca se da por completa", 'if ga["van"] == PARTES:\n', 'if ga["van"] == 7:\n'),
    ("olvida completar Gamma al vender", 'completa = _COMPLETA if ga["fase"] != "normal" else ""', 'completa = ""'),
    ("olvida completar Gamma en los sextos", 'completa = _COMPLETA if est["gamma"]["fase"] != "normal" or m["gamma"] == PARTES else ""', 'completa = ""'),
    ("tope de Tercio al revés", "'a la indexación' if m['entra'] else 'a ANTIFRÁGIL'}. No cuenta", "'a ANTIFRÁGIL' if m['entra'] else 'a la indexación'}. No cuenta"),
    ("tope de Tercio cada semana", '<= 7:          # se mira', '<= 40:          # se mira'),
    ("Tercio se vende hasta el 10 % y no hasta el 15", 'TOPE_TERCIO = 15, 5, 20', 'TOPE_TERCIO = 10, 5, 20'),
    ("tope de Tercio al 18 %", 'TOPE_TERCIO = 15, 5, 20', 'TOPE_TERCIO = 15, 5, 18'),
    ("dice NO sin saber si hay aviso", 'elif dudoso:', 'elif False:'),
    ("sin ECY sigue como si nada", 'if ecy is None:\n        return est', 'if ecy is None:\n        ecy = 2.0\n    if False:\n        return est'),
    ("sin dato da el viernes por visto", 've["fase"] != "vendida"):\n            return est', 've["fase"] != "vendida"):\n            est["semana"] = hoy\n            return est'),
    ("no avisa de que falta el dato para recuperar Gamma", 'elif sin_r:', 'elif False:'),
    ("no avisa de que falta el dato del adelanto", 'elif not est["adelantada"] and compra is not False and situacion(ecy) in', 'elif False and situacion(ecy) in'),
    ("no avisa de que falta el dato del chollazo", 'elif sin_g:', 'elif False:'),
    ("libreta dañada dada por buena", 'raise ValueError("las órdenes apuntadas no salen de sus datos")', 'pass'),
    ("barata desde 2,0", 'ECY_BARATA, ', 'ECY_BARATA, '),
]


def averias():
    """Cada avería tiene que hacer fallar las pruebas. Devuelve (cuántas, las que no se detectan)."""
    with open(os.path.join(os.path.dirname(AQUI), "reglas.py"), encoding="utf-8") as f:
        src = f.read()
    libres = []
    for que, a, b in AVERIAS:
        if a == b:                                          # umbral: se cambia en el módulo ya cargado
            m = types.ModuleType("reglas_averiadas")
            exec(compile(src, "reglas.py", "exec"), m.__dict__)
            m.ECY_BARATA = 2.0
        else:
            if src.count(a) != 1:
                libres.append(f"{que} (el texto de la avería ya no está en reglas.py: hay que ponerla al día)")
                continue
            m = types.ModuleType("reglas_averiadas")
            exec(compile(src.replace(a, b), "reglas.py", "exec"), m.__dict__)
        try:
            mal = todo(m, 14, corto=True)[1]
        except Exception as ex:  # noqa
            mal = [str(ex)]
        if not mal:
            libres.append(que)
    return len(AVERIAS), libres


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
