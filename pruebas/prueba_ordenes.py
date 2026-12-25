"""¿LAS ÓRDENES DE LA WEB SON LAS DE LAS INSTRUCCIONES? Sin consultas ni datos de pago. Uso: python pruebas/prueba_ordenes.py [historias]

1. Un seguidor que cumple al pie de la letra lo que dice la web (seguidor.py) tiene que acabar cada semana con la misma cartera que la simulación con la que
   se calculó «Qué habría pasado» (simulacion.py, escrita aparte a partir de las INSTRUCCIONES): con las señales reales de 1998 a 2026 y con historias
   inventadas que pasan por todas las combinaciones. Las rentabilidades son inventadas: aquí solo se compara quién hace qué y cuánto.
2. Con un dato perdido, la web no puede dar una orden que dependa de él, ni decir «NO» si con él podría ser «SÍ». Y con cortes de semanas o de meses, al
   volver el dato no se pierde ni se repite ninguna aportación ni ningún sexto.
3. La libreta de órdenes: se rehace desde el principio y sale lo mismo, y dañada se detecta.
4. Unas cuantas situaciones, contadas una a una (CASOS).
5. La tabla «Qué habría pasado» corresponde a estas reglas y no a otras (pasado.json), también en el fondo al que va el dinero nuevo: la regla del dólar.
6. Las pruebas sirven: con errores metidos a propósito en las reglas, tienen que fallar.
"""
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import random
import re
import sys
import tempfile
import types

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import seguidor  # noqa
import simulacion as Z  # noqa

MOV = {"index": (.0018, .024), "tercio": (.002, .028), "gamma": (.0004, .002), "ga": (.001, .012), "tendencia": (.0009, .015), "neutral": (.0011, .008), "oro": (.0014, .022)}
fecha = lambda v: f"{v:%Y-%m-%d}"
TODO_EL_SUELO = 50                                          # lo que suman hundimiento, recuperación y confirmación
parcial = lambda e, q: (e >= 1.5) * 10 + (e > 2.5) * 5 + (e > 5) * 35 + q
puntos = lambda e, q: parcial(e, q) if q == TODO_EL_SUELO else min(parcial(e, q), 59 if e > 5 else 49)          # q: los del suelo; sin él entero, el tope
suelo = lambda e, p: p >= (50 if e is None or e < 1.5 else 60)                                                  # ¿esa puntuación solo sale con el suelo completo?


def reales():
    with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as g:
        f = list(csv.DictReader(g))
    return ([dt.date.fromisoformat(x["viernes"]) for x in f], [float(x["ecy"]) for x in f], [int(x["puntos"]) for x in f],
            [(float(x["sahm"]) >= 0.5 or float(x["infla6"]) >= 2.5 and float(x["infla"]) > 3) and x["bajo40"] == "1" for x in f], [x["bajo40"] == "0" for x in f])


def historia(R, n=520):
    """n viernes, desde un primer viernes de mes, con el ECY (a veces, por encima de 5), los puntos, el aviso y si el S&P 500 está sobre su media, en rachas al azar."""
    v0 = Z.primer_viernes_de(2000, R.randint(1, 12))
    e, p, a, s = [], [], [], []
    ec, meta, paro, bajo, q = R.uniform(0.5, 3.5), 2.0, False, False, 0
    alto = R.choice([3.8, 3.8, 7.5])
    rap, pa, pp = R.choice([.02, .06, .15]), R.choice([.01, .03, .08]), R.choice([.02, .05, .12])
    for _ in range(n):
        meta = R.uniform(.5, alto) if R.random() < rap else meta
        ec += (meta - ec) * R.choice([.1, .3, .6]) + R.gauss(0, .03)
        paro = not paro if R.random() < pa else paro
        bajo = not bajo if R.random() < 2 * pa else bajo
        q = R.choice([0, 0, 15, 20, 35, 30, 50, 50, 50, 50]) if R.random() < pp else q
        e.append(ec), a.append(paro and bajo), p.append(puntos(ec, q)), s.append(not bajo)
    return [v0 + dt.timedelta(weeks=i) for i in range(n)], e, p, a, s


def rentas(n, semilla, viva=1.0):
    R = random.Random(semilla)
    return [{k: max(-.5, R.gauss(m * (viva if k == "tercio" else 1), s * (viva if k == "tercio" else 1))) for k, (m, s) in MOV.items()} for _ in range(n)]


def web(g, est, v, e, p, pmax, compl, aviso, sobre, dolar="caro", dias=1):
    """Las órdenes que enseña la web «dias» después del viernes v."""
    return g.que_toca(v + dt.timedelta(days=dias), v, e, p, pmax, compl, "la recuperación", aviso, "el IPC de EE. UU.", "0,60" if aviso else "0,10", "1,0 % por debajo" if aviso else "1,0 % por encima", dolar, est, False, sobre)


def seguir(g, v, e, p, a, so, capital, semilla, viva=1.0, cada=None, r=None, pias=0.0):
    """El seguidor contra la simulación. pias: la parte que está en el PIAS (y un 1 % de ella más, cada mes).
    Devuelve (órdenes cumplidas, diferencias, qué se hizo cada día). cada(t, estado antes): para probar otras cosas.
    r: las rentabilidades de cada viernes; si no se dan, inventadas."""
    r, s = r or rentas(len(v), semilla, viva), seguidor.Seguidor(capital, pias=pias)
    caja = {"est": g.libreta_nueva()["estado"], "n": 0, "mal": [], "hecho": []}

    def dentro(t, c, h):
        if t:
            s.crece(r[t])
        if pias and Z.primer_viernes(v[t]):
            s.x["pias"] += capital * pias / 100
        antes, compl = caja["est"], suelo(e[t], p[t])
        est = g.avanzar(antes, v[t], a[t], compl, p[t], e[t], p[t], so[t])
        try:
            hs = s.cumple(web(g, est, v[t], e[t], p[t], p[t], compl, a[t], so[t]), v[t])
            if est["mes"]["viernes"] == fecha(v[t]) and est["mes"]["venta"] == "mitad" and not s.vendio:         # sin indexación, o no llega al mínimo: para él manda el ECY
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

    Z.simular(v, e, p, a, r, capital, 0.0, dentro, sobre=so, pias=pias, mensual=capital * pias / 100)
    return caja["n"], caja["mal"], caja["hecho"]


def _es_orden(b, c, v):
    return b == "SÍ" or b == "COMPRUÉBALO" and f"Tocaba el {v:%d-%m-%Y}" in c


def sin_dato(g, est, v, e, p, a, so, R):
    """Quita datos un viernes y compara con todo lo que podría salir si estuvieran. Devuelve los fallos."""
    mal = []
    q = TODO_EL_SUELO if suelo(e, p) else p - parcial(e, 0)
    qmax = q if q == TODO_EL_SUELO else R.choice([min(35, q + 15), 50, 50])
    casos = [(e, q, q, None, so), (e, q, q, None, None), (e, q, qmax, a, so), (None, q, q, a, so), (e, q, qmax, None, None), (None, q, qmax, a, so), (None, q, qmax, None, None)]
    for ec, q1, q2, av, sb in casos:
        if av is None and sb:                                       # sobre su media no puede haber aviso: la web lo sabe
            av = False
        lo, hi, co = puntos(0.9 if ec is None else ec, q1), puntos(5.5 if ec is None else ec, q2), True if q1 == TODO_EL_SUELO else None if q2 == TODO_EL_SUELO else False
        falta = web(g, g.avanzar(est, v, av, co, lo, ec, hi, sb), v, ec, lo, hi, co, av, sb)
        f = {x: (b, c.split(". ")[0]) for x, b, c in falta if _es_orden(b, c, v)}
        dudas = {x for x, b, _ in falta if b == g.FALTA}
        for e2 in ([ec] if ec is not None else [0.9, 1.7, 2.3, 3.0, 5.5]):
            for qs in sorted({q1, q2}):
                p2, c2 = puntos(e2, qs), qs == TODO_EL_SUELO
                for a2, s2 in ((x, y) for x in ([av] if av is not None else [True, False]) for y in ([sb] if sb is not None else [True, False]) if not (x and y)):
                    est2 = g.avanzar(est, v, a2, c2, p2, e2, p2, s2)
                    lleno = web(g, est2, v, e2, p2, p2, c2, a2, s2)
                    ll = {x: (b, c.split(". ")[0]) for x, b, c in lleno if _es_orden(b, c, v)}
                    dato = f"(ecy {ec}, puntos {lo}-{hi}, aviso {av}, sobre {sb})"
                    for x in f:
                        if x not in ll or ll[x][1] != f[x][1]:
                            mal.append(f"{v:%d-%m-%Y}: sin un dato ordena «{x}: {f[x][1]}» y con él no {dato}")
                    for x in ll:
                        if x not in f and x not in dudas:
                            mal.append(f"{v:%d-%m-%Y}: sin un dato no avisa de «{x}: {ll[x][1]}» {dato}")
                    # y si el dato vuelve el mismo viernes, todo queda como si no hubiera faltado (salvo lo que se sabía al decidir, que se apunta como estaba)
                    luego = g.avanzar(g.avanzar(est, v, av, co, lo, ec, hi, sb), v, a2, c2, p2, e2, p2, s2)
                    limpio = lambda z: {**z, "mes": {k: q for k, q in (z["mes"] or {}).items() if k not in ("ecy", "situacion", "suelo", "aviso", "sobre", "punt")}}
                    if limpio(luego) != limpio(est2):
                        mal.append(f"{v:%d-%m-%Y}: al volver el dato no queda igual {dato}")
    return mal


def cortes(g, semilla):
    """Datos que faltan durante semanas o meses: ni órdenes perdidas ni repetidas. Devuelve los fallos."""
    R = random.Random(semilla)
    v, e, p, a, so = historia(R, 520)
    r, s, est, mal = rentas(520, semilla), seguidor.Seguidor(100000.0), g.libreta_nueva()["estado"], []
    quedan, debidas, dadas, sextos, orden_mes = {"ecy": 0, "aviso": 0, "puntos": 0}, 0, 0, [], {}
    for t in range(520):
        if t:
            s.crece(r[t])
        for k in quedan:
            quedan[k] = quedan[k] - 1 if quedan[k] > 0 else R.randint(1, 11) if t > 8 and R.random() < 0.03 else 0
        ec, av = None if quedan["ecy"] else e[t], None if quedan["aviso"] else a[t]
        sb = None if quedan["aviso"] and semilla % 2 else so[t]        # unas veces falta el paro y otras el precio
        av = False if sb else av
        compl = suelo(e[t], p[t]) or (None if quedan["puntos"] else False)
        lo, pmax = p[t] if ec else max(0, p[t] - parcial(e[t], 0)), puntos(ec or 5.5, 50) if compl is not False else p[t] if ec else 59
        est = g.avanzar(est, v[t], av, compl, lo, ec, pmax, sb)
        try:
            toca = web(g, est, v[t], ec, lo, pmax, compl, av, sb, dias=1)
            for d in (3, 6, 7):                                     # los demás días de la semana también tiene que haber órdenes, sin errores
                web(g, est, v[t], ec, lo, pmax, compl, av, sb, dias=d)
            hs = s.cumple(toca, v[t])
        except Exception as ex:  # noqa
            return [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {type(ex).__name__}: {str(ex)[:200]}"]
        debidas += Z.primer_viernes(v[t]) and v[t].month in (3, 10)
        dadas += sum(q.startswith("aportación") for q, _ in hs)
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
        if dadas > debidas:
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: {dadas} aportaciones y solo tocaban {debidas}"]
        if not any(quedan.values()) and (est["mes"]["mes"] != f"{v[t]:%Y-%m}" or dadas != debidas - est["debe"]):
            return mal + [f"cortes {semilla}, {v[t]:%d-%m-%Y}: con todos los datos, {dadas} aportaciones y tocaban {debidas}, o el mes sin decidir"]
    return mal


# Situaciones contadas una a una: (qué es, [(viernes, ecy, puntos, puntos que podrían ser, aviso)], fila, lo que tiene que decir el último sábado)
VUELTA3 = [("2027-02-05", 3.0, 15, 15, True, False)] + [(x, 3.0, 15, 15, False, True) for x in ("2027-03-05", "2027-04-02", "2027-05-07")]
F1, F2 = ("2027-02-05", 2.0, 60, 60, False, True), ("2027-03-05", 2.0, 60, 60, False, True)      # los dos primeros meses de una compra fuerte
CASOS = [
    ("un dato que faltó el primer viernes y vuelve el siguiente", [("2027-02-05", 1.0, 20, 50, False, True), ("2027-02-12", 1.0, 20, 20, False, True)], "Paso de cada mes",
     "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6). Si no tienes indexación, nada. El PIAS no: se vende entero con el último 1/6. Tocaba el 12-02-2027."),
    ("lo mismo, pero al volver el dato hay aviso: se vende por el aviso, no el 1/6", [("2027-02-05", 1.0, 20, 50, False, True), ("2027-02-12", 1.0, 20, 20, True, False)], "Paso de cada mes", "NO. Con aviso de venta, el ECY no cuenta."),
    ("lo mismo: la venta", [("2027-02-05", 1.0, 20, 50, False, True), ("2027-02-12", 1.0, 20, 20, True, False)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("mientras falta el dato", [("2027-02-05", 1.0, 20, 50, False, True)], "Paso de cada mes", "NO SE PUEDE DECIDIR HOY. "),
    ("si el dato que falta no cambia nada, se decide", [("2027-02-05", 3.0, 35, 35, False, None)], "Paso de cada mes", "SÍ. Bolsa barata: 1/6 de ANTIFRÁGIL a la indexación (1.º de 6)."),
    ("con bolsa barata, si pudiera haber 60 puntos no se decide: sería 1/6 o 1/3", [("2027-02-05", 3.0, 35, 65, False, True)], "Paso de cada mes", "NO SE PUEDE DECIDIR HOY. "),
    ("el dato vuelve el último viernes del mes y el sábado ya es del siguiente", [("2027-04-02", None, 0, 0, False, True), ("2027-04-30", 1.0, 0, 0, False, True)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6"),
    ("aviso con el suelo completo", [("2027-02-05", 1.0, 50, 50, True, False)], "Venta por el aviso", "NO. Hay aviso, pero no cuenta: con 50 puntos o más no se vende, y hay 50."),
    ("bolsa muy cara con el suelo completo", [("2027-02-05", 1.0, 50, 50, False, True)], "Paso de cada mes", "NO. Bolsa muy cara, pero con 50 puntos o más no se vende indexación."),
    ("aviso a mitad de mes: no cuenta", [("2027-02-05", 2.0, 10, 10, False, True), ("2027-02-12", 2.0, 10, 10, True, False)], "Venta por el aviso", "NO. Hay aviso, pero solo cuenta el que haya el primer viernes de mes. Se mira el 05-03-2027."),
    ("aportación con bolsa cara", [("2027-03-05", 2.0, 10, 10, False, True)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL que menos pese."),
    ("aportación con bolsa barata", [("2027-03-05", 2.51, 15, 15, False, True)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("justo en 2,5 no es barata", [("2027-03-05", 2.5, 10, 10, False, True)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL"),
    ("justo en 1,5 no es muy cara", [("2027-02-05", 1.5, 10, 10, False, True)], "Paso de cada mes", "NO. Bolsa cara: todo se queda como está."),
    ("con aviso se manda vender siempre: la web no sabe si hay indexación", [("2027-02-05", 1.0, 0, 0, True, False)], "Venta por el aviso",
     "SÍ. Vende la mitad de la indexación y pásala a ANTIFRÁGIL. Si la mitad no llega a 1.001 €, véndela toda; si toda no llega, o no tienes, nada. El 05-03-2027, si hay aviso, el resto."),
    ("segundo mes con aviso, aunque no sea seguido", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 10, 10, False, False), ("2027-04-02", 2.0, 10, 10, True, False)], "Venta por el aviso", "SÍ. Vende el resto de la indexación"),
    ("tercer mes con aviso: ya no queda nada que ordenar", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 10, 10, True, False), ("2027-04-02", 2.0, 10, 10, True, False)], "Venta por el aviso", "NO. Sigue el aviso, y las dos partes"),
    ("la vuelta, con la media y bolsa cara: solo lo vendido", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 10, 10, False, True)], "Vuelta a la indexación",
     "SÍ. Solo si vendiste por el aviso. Pasa 1/3 de lo que vendiste por el aviso, a la indexación (1.º de 3): el S&P 500 está por encima de su media de 40 semanas. Tocaba el 05-03-2027."),
    ("la vuelta, con la media y bolsa barata: todo ANTIFRÁGIL", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 3.0, 15, 15, False, True)], "Vuelta a la indexación",
     "SÍ. Solo si vendiste por el aviso. Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3): el S&P 500 está por encima de su media de 40 semanas. Tocaba el 05-03-2027."),
    ("con 49 puntos y bajo su media se espera", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 3.0, 49, 49, False, False)], "Vuelta a la indexación", "NO. Empieza cuando, sin aviso de venta, el S&P 500 supere su media de 40 semanas. El siguiente, el 02-04-2027."),
    ("compra fuerte con bolsa barata", [("2027-02-05", 3.0, 65, 65, False, True)], "Compra fuerte",
     "SÍ. Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3): hay 60 puntos o más. Si no llega a 1.001 €, nada: se suma al mes siguiente. Tocaba el 05-02-2027."),
    ("compra fuerte con bolsa cara, justo en 1,5", [("2027-02-05", 1.5, 60, 60, False, True)], "Compra fuerte", "SÍ. Pasa 1/3 de ANTIFRÁGIL, a la indexación (1.º de 3): hay 60 puntos o más"),
    ("con 49 puntos no hay compra fuerte", [("2027-02-05", 3.0, 49, 49, False, True)], "Compra fuerte", "NO. Hay 49 puntos y hacen falta 60. Se mira el 05-03-2027."),
    ("con bolsa muy cara no hay compra fuerte", [("2027-02-05", 1.49, 50, 50, False, True)], "Compra fuerte", "NO. Hay 50 puntos: con la bolsa muy cara no se compra, solo se deja de vender indexación. Se mira el 05-03-2027."),
    ("ni se vende", [("2027-02-05", 1.49, 50, 50, False, True)], "Paso de cada mes", "NO. Bolsa muy cara, pero con 50 puntos o más no se vende indexación."),
    ("60 puntos a mitad de mes no cuentan", [("2027-02-05", 2.0, 10, 10, False, True), ("2027-02-12", 2.0, 60, 60, False, True)], "Compra fuerte", "NO. Hay 60 puntos, pero solo cuenta lo que haya el primer viernes de mes. Se mira el 05-03-2027."),
    ("la compra fuerte anula el aviso", [("2027-02-05", 2.0, 60, 60, True, False)], "Compra fuerte", "SÍ. Pasa 1/3 de ANTIFRÁGIL"),
    ("la compra fuerte, con una venta sin volver: 1/3 de todo ANTIFRÁGIL", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 60, 60, True, False)], "Compra fuerte", "SÍ. Pasa 1/3 de ANTIFRÁGIL"),
    ("y sustituye a la vuelta", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 60, 60, True, False)], "Vuelta a la indexación", "NO. La compra fuerte la sustituye: pasa todo ANTIFRÁGIL en 3 meses."),
    ("al mes siguiente ya no hay vuelta que seguir", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 60, 60, True, False), ("2027-04-02", 2.0, 10, 10, False, True)], "Vuelta a la indexación", None),
    ("compra fuerte, segundo mes con 60 puntos y bajo su media", [F1, ("2027-03-05", 2.0, 60, 60, False, False)], "Compra fuerte", "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL, a la indexación (2.º de 3): hay 60 puntos o más"),
    ("compra fuerte, segundo mes sin 60 puntos y sobre su media", [F1, ("2027-03-05", 2.0, 10, 10, False, True)], "Compra fuerte", "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL, a la indexación (2.º de 3): la compra está empezada y el S&P 500 está por encima de su media de 40 semanas."),
    ("compra fuerte, segundo mes sin ninguna de las dos cosas: se espera", [F1, ("2027-03-05", 2.0, 45, 45, False, False)], "Compra fuerte", "NO. Van 1 de 3 meses. Este mes se espera: no hay 60 puntos ni está el S&P 500 por encima de su media de 40 semanas. El siguiente, el 02-04-2027."),
    ("y ese mes, la aportación va a ANTIFRÁGIL", [F1, ("2027-03-05", 3.0, 49, 49, False, False)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL que menos pese. "),
    ("y el ECY no cuenta", [F1, ("2027-03-05", 3.0, 49, 49, False, False)], "Paso de cada mes", "NO. El ECY no cuenta hasta terminar la compra fuerte."),
    ("y después sigue por donde iba", [F1, ("2027-03-05", 2.0, 10, 10, False, False), ("2027-04-02", 2.0, 10, 10, False, True)], "Compra fuerte", "SÍ. Pasa la mitad de lo que quede en ANTIFRÁGIL, a la indexación (2.º de 3)"),
    ("compra fuerte, tercer mes: todo", [F1, F2, ("2027-04-02", 2.0, 10, 10, False, True)], "Compra fuerte", "SÍ. Pasa todo lo que quede en ANTIFRÁGIL, a la indexación (3.º de 3): la compra está empezada y el S&P 500 está por encima de su media de 40 semanas. Si no llega a 1.001 €, nada. "),
    ("terminada, no empieza otra con la misma señal", [F1, F2, ("2027-04-02", 2.0, 60, 60, False, True), ("2027-05-07", 2.0, 60, 60, False, True)], "Compra fuerte", "NO. La última se hizo entera. Otra no empieza hasta que la puntuación baje de 60 y vuelva a subir."),
    ("si la señal se apaga y vuelve, sí", [F1, F2, ("2027-04-02", 2.0, 60, 60, False, True), ("2027-05-07", 2.0, 45, 45, False, True), ("2027-06-04", 2.0, 60, 60, False, True)], "Compra fuerte", "SÍ. Pasa 1/3 de ANTIFRÁGIL"),
    ("terminada y con la señal todavía, la aportación va a la indexación", [("2027-07-02", 2.0, 60, 60, False, True), ("2027-08-06", 2.0, 60, 60, False, True), ("2027-09-03", 2.0, 60, 60, False, True), ("2027-10-01", 2.0, 60, 60, False, True)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("terminada con bolsa barata no quedan pasos que dar", [("2027-02-05", 3.0, 65, 65, False, True), ("2027-03-05", 3.0, 65, 65, False, True), ("2027-04-02", 3.0, 15, 15, False, True), ("2027-05-07", 3.0, 15, 15, False, True)], "Paso de cada mes", "NO. Bolsa barata, y los 6 pasos ya están dados."),
    ("con la bolsa muy cara, la compra empezada se corta", [F1, ("2027-03-05", 1.4, 50, 50, False, True)], "Compra fuerte", "NO. Con la bolsa muy cara se corta la que estaba empezada: manda el ECY."),
    ("y si no hay 50 puntos, ese mismo mes empieza el paso a ANTIFRÁGIL", [F1, ("2027-03-05", 1.4, 0, 0, False, True)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)."),
    ("el aviso la corta", [F1, ("2027-03-05", 2.0, 10, 10, True, False)], "Compra fuerte", "NO. El aviso de venta corta la que estaba empezada."),
    ("con compra fuerte no hay paso del ECY", [("2027-02-05", 3.0, 65, 65, False, True)], "Paso de cada mes", "NO. Con la compra fuerte, el ECY no cuenta este mes."),
    ("la compra fuerte sustituye al paso del ECY empezado", [("2027-02-05", 3.0, 15, 15, False, True), ("2027-03-05", 3.0, 65, 65, False, True), ("2027-04-02", 3.0, 15, 15, False, True)], "Paso de cada mes", "NO. Con la compra fuerte, el ECY no cuenta este mes."),
    ("cortada por la bolsa muy cara, el paso del ECY empieza de cero", [("2027-02-05", 1.0, 0, 0, False, True), F2, ("2027-04-02", 1.0, 0, 0, False, True)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)."),
    ("aportación con compra fuerte y bolsa cara: a la indexación", [("2027-03-05", 2.0, 60, 60, False, True)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("un aviso después de una compra fuerte vende la mitad", [("2027-02-05", 2.0, 60, 60, False, True), ("2027-03-05", 2.0, 10, 10, True, False)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("si no se sabe si hay 60 puntos, no se decide", [("2027-02-05", 2.0, 30, 60, False, True)], "Compra fuerte", "NO SE PUEDE DECIDIR HOY. "),
    ("con el suelo completo y sin el ECY tampoco", [("2027-02-05", None, 50, 50, False, True)], "Compra fuerte", "NO SE PUEDE DECIDIR HOY. "),
    ("con bolsa muy cara no se vuelve", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 1.4, 50, 50, False, True)], "Vuelta a la indexación", "NO. Con la bolsa muy cara no se vuelve: manda el ECY."),
    ("y después tampoco, aunque deje de estar muy cara", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 1.4, 0, 0, False, True), ("2027-04-02", 2.0, 60, 60, False, True)], "Vuelta a la indexación", None),
    ("otro aviso corta la vuelta y se vende desde el principio", [("2027-02-05", 2.0, 10, 10, True, False), ("2027-03-05", 2.0, 10, 10, True, False), ("2027-04-02", 2.0, 10, 10, False, True), ("2027-05-07", 2.0, 10, 10, True, False)],
     "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("durante la vuelta, con bolsa barata, la aportación va a la indexación", [("2027-02-05", 3.0, 15, 15, True, False), ("2027-03-05", 3.0, 15, 15, False, True)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("esperando la vuelta, no", [("2027-02-05", 3.0, 15, 15, True, False), ("2027-03-05", 3.0, 15, 15, False, False)], "Aportación de 1.000 €", "SÍ. Al bloque de ANTIFRÁGIL que menos pese (a la indexación si no vendiste nada por el aviso)."),
    ("el tercer mes de la vuelta", [*VUELTA3], "Vuelta a la indexación", "SÍ. Solo si vendiste por el aviso. Pasa todo lo que quede en ANTIFRÁGIL, a la indexación (3.º de 3): "),
    ("el tercer mes de la vuelta todavía no cuenta el ECY", [*VUELTA3], "Paso de cada mes", "NO. El ECY no cuenta hasta terminar la vuelta."),
    ("después de la vuelta con bolsa barata no quedan pasos que dar", [*VUELTA3, ("2027-06-04", 3.0, 15, 15, False, True)], "Paso de cada mes", "NO. Bolsa barata, y los 6 pasos ya están dados."),
    ("bolsa muy cara: el 1/6 se manda siempre", [("2027-02-05", 1.0, 0, 0, False, True)], "Paso de cada mes", "SÍ. Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6). Si no tienes indexación, nada."),
    ("con un ECY por encima de 5 el aviso no cuenta", [("2027-02-05", 5.01, 50, 50, True, False)], "Venta por el aviso", "NO. Hay aviso, pero no cuenta: con 50 puntos o más no se vende, y hay 50."),
    ("y sigue el paso de la bolsa barata", [("2027-02-05", 5.01, 50, 50, True, False)], "Paso de cada mes", "SÍ. Bolsa barata: 1/6 de ANTIFRÁGIL a la indexación (1.º de 6)."),
    ("y la aportación va a la indexación", [("2027-03-05", 5.01, 50, 50, True, False)], "Aportación de 1.000 €", "SÍ. A la indexación."),
    ("justo en 5 el aviso sí cuenta", [("2027-02-05", 5.0, 15, 15, True, False)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("49 puntos no impiden vender", [("2027-02-05", 3.0, 49, 49, True, False)], "Venta por el aviso", "SÍ. Vende la mitad de la indexación"),
    ("vendida la mitad, con el ECY por encima de 5 no se vende el resto", [("2027-02-05", 3.0, 15, 15, True, False), ("2027-03-05", 5.5, 59, 59, True, False)], "Venta por el aviso", "NO. Hay aviso, pero no cuenta: con 50 puntos o más no se vende, y hay 59."),
    ("y se espera la vuelta", [("2027-02-05", 3.0, 15, 15, True, False), ("2027-03-05", 5.5, 59, 59, True, False)], "Vuelta a la indexación", "NO. Empieza cuando"),
    ("el aviso con el ECY por encima de 5 no corta la compra fuerte", [F1, ("2027-03-05", 5.5, 59, 59, True, False)], "Compra fuerte", "NO. Van 1 de 3 meses. Este mes se espera"),
    ("con 59 puntos y el ECY por encima de 5 no hay compra fuerte", [("2027-02-05", 5.5, 59, 59, False, True)], "Compra fuerte", "NO. Hay 59 puntos y hacen falta 60. "),
    ("con aviso y sin el ECY no se decide: podría pasar de 5", [("2027-02-05", None, 0, 59, True, False)], "Venta por el aviso", "NO SE PUEDE DECIDIR HOY. "),
]


# El aviso de venta: (S&P 500 bajo su media, regla de Sahm, subida de la inflación en 6 meses, inflación) -> ¿hay aviso? None: falta el dato
_N = None
AVISOS = [(True, 0.5, 0.0, 2.0, True), (True, 0.49, 2.49, 6.0, False), (True, 0.1, 2.5, 5.0, True), (True, 0.6, 3.0, 6.0, True), (False, 0.6, 3.0, 6.0, False), (False, _N, _N, _N, False), (_N, 0.1, 0.1, 2.0, False),
          (_N, 0.6, 0.1, 2.0, _N), (_N, 0.1, 2.6, 5.0, _N), (True, _N, 0.1, 2.0, _N), (True, _N, 2.6, 5.0, True), (True, 0.1, _N, _N, _N), (True, 0.6, _N, _N, True), (True, _N, _N, _N, _N), (_N, _N, _N, _N, _N),
          (True, -0.03, -0.43, 3.73, False), (True, 0.1, 2.6, 3.0, False), (True, 0.1, 2.6, 3.01, True), (True, 0.1, 4.6, 2.72, False), (True, 0.1, 4.0, -0.5, False), (True, 0.6, 4.0, 1.0, True), (True, _N, 4.0, 1.0, _N)]


def casos(g):
    mal = [f"aviso con {a}: dice {g.hay_aviso(*a[:4])}" for a in AVISOS if g.hay_aviso(*a[:4]) is not a[4]]
    for que, pasos, fila, dice in CASOS:
        lib = g.libreta_nueva()
        lib["inicio"]["semana"] = lib["estado"]["semana"] = "2027-01-01"
        lib["inicio"]["mes"] = lib["estado"]["mes"] = g.avanzar(g.libreta_nueva()["estado"], "2027-01-01", False, False, 0, 2.0, 0, True)["mes"]
        for d, ec, lo, hi, av, sb in pasos:
            d, co = dt.date.fromisoformat(d), True if suelo(ec, lo) else None if hi >= 60 or hi >= 50 and ec is not None and ec < 1.5 else False
            lib = g.apuntar(lib, d, av, co, lo, ec, hi, sb)
        sale = next((f"{b}. {c}" for a, b, c in web(g, lib["estado"], d, ec, lo, hi, co, av, sb) if a == fila), None)
        if (dice is None) != (sale is None) or dice and not sale.startswith(dice):
            mal.append(f"caso «{que}»: dice «{sale}»")
        if g.rehacer(lib) != lib["estado"]:
            mal.append(f"caso «{que}»: la libreta no se rehace igual")
    return mal


def libreta(g):
    """Se rehace, se guarda, se corrige, se daña y se recupera."""
    v, e, p, a, so = historia(random.Random(5), 120)
    mal, lib = [], g.libreta_nueva()
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "x", "estrategia.json")
        copia = ruta.replace(".json", "_copia.json")
        if g.leer_libreta(ruta)[0] != g.libreta_nueva():
            mal.append("sin libreta no empieza una nueva")
        for t in range(120):
            lib = g.apuntar(lib, v[t], a[t], suelo(e[t], p[t]), p[t], e[t], p[t], so[t])
            if g.apuntar(lib, v[t], a[t], suelo(e[t], p[t]), p[t], e[t], p[t], so[t]) != lib:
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
    """Qué días se hace qué con las señales reales, empezando en cada uno de los años de la tabla: una regla puede cambiar solo lo de quien empezó más tarde."""
    r, hecho = reales(), []
    for ini in (x[0] for x in g.PASADO):
        k = next(k for k, x in enumerate(r[0]) if x.year >= int(ini) and x.day <= 7)
        hecho.append(seguir(g, *(x[k:] for x in r), 1e6, 1)[2])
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


def vueltas_sin_barata(g):
    """Los días de vuelta desde 1998 en que la bolsa no estaba barata: lo que dice la nota «Volver con bolsa cara» tiene que ser verdad."""
    est, sale = g.libreta_nueva()["estado"], []
    for v, e, p, a, so in zip(*reales()):
        est = g.avanzar(est, v, a, suelo(e, p), p, e, p, so)
        sale += [f"{d} {g.situacion(e)}" for d, q, _, _ in est["historial"] if d == str(v) and q == "vuelta" and e <= 2.5]
    return sale


def dos_fondos():
    """La simulación con dos fondos de indexación, contada a mano."""
    v = [Z.primer_viernes_de(2001, 3) + dt.timedelta(7 * k) for k in range(12)]
    cero = {k: 0.0 for k in ("index", "acwi", "tercio", "gamma", *Z.BLOQUES)}
    def fin(fondo, sp, ac):                                 # bolsa barata: 1/6 en marzo, abril y mayo de 2001, y 1.000 € en marzo
        r = [dict(cero, index=sp if k == 11 else 0.0, acwi=ac if k == 11 else 0.0) for k in range(12)]
        return Z.simular(v, [3.0] * 12, [0] * 12, [False] * 12, r, 90000.0, sobre=[True] * 12, fondo=fondo)["cartera"].x["index"]
    una, abril = 12000 * .999, Z.primer_viernes_de(2001, 4)
    dentro = ["caro" if x < abril else "barato" for x in v]
    mal = []
    for que, da, sale in (("todo sin moverse", fin(dentro, 0, 0), 3 * una + 999), ("sube el ACWI", fin(dentro, 0, .1), 3 * una + 999 + .1 * (una + 999)),
                          ("sube el S&P 500", fin(dentro, .1, 0), 3 * una + 999 + .1 * 2 * una), ("sube el S&P 500 y todo está en el ACWI", fin(["caro"] * 12, .1, 0), 3 * una + 999)):
        if abs(da - sale) > .01:
            mal.append(f"dos fondos, {que}: {da:.2f} en vez de {sale:.2f}")
    return mal


def pasado(g):
    """¿«Qué habría pasado» y sus notas son de estas reglas?"""
    mal = []
    with open(os.path.join(AQUI, "pasado.json"), encoding="utf-8") as f:
        pas = json.load(f)
    if huella(g) != pas["huella"] or [list(x) for x in g.PASADO] != pas["tabla"]:
        mal.append("«Qué habría pasado» no corresponde a estas reglas: hay que repetir la simulación con dinero (sonda/op_definitiva.py, rama prueba-krinsky) y poner su resultado en PASADO y en pasado.json")
    if vueltas_sin_barata(g) != pas.get("vueltas_sin_barata"):
        mal.append(f"la nota sobre volver con bolsa cara ya no es verdad: {vueltas_sin_barata(g)}")
    if cambios_del_dolar(g) != pas.get("dolar"):
        mal.append(f"«Qué habría pasado» no está hecha con la regla del dólar de estas reglas: {cambios_del_dolar(g)}")
    return mal


def textos():
    """La compra fuerte nunca se hace de una vez: ningún texto de la web puede decirlo."""
    mal, aqui = [], os.path.dirname(AQUI)
    for x in ("reglas.py", "diagnosticador.py", "dudas.py", "registro.py", "simulador.py", "bloques.py", "comprobacion.py"):
        with open(os.path.join(aqui, x), encoding="utf-8") as f:
            mal += [f"{x} dice «{z}»" for z in re.findall(r"(?:todo ANTIFRÁGIL[^.<\n]{0,40}|compra fuerte[^.<\n]{0,60})(?<!nunca )de una vez", f.read(), re.I)]
    return mal


def todo(g, historias=60, corto=False):
    """Todas las comprobaciones: (cuentas, fallos). corto: para en el primer fallo."""
    cta, mal = collections.Counter(), casos(g) + pasado(g)            # lo rápido, primero
    if corto and mal:
        return cta, mal
    v, e, p, a, so = reales()
    lote = [(v[i:], e[i:], p[i:], a[i:], so[i:], ini, 1.0) for ini in ((1998, 2003, 2009, 2012, 2015) if not corto else (1998,)) for i in [next(k for k, x in enumerate(v) if x.year >= ini and x.day <= 7)]]
    for s in range(historias):
        R = random.Random(s)
        lote.append((*historia(R, 520 if not corto else 300), s, R.choice([1.0, 1.0, 1.6])))
    for k, (v, e, p, a, so, s, viva) in enumerate(lote):
        R = random.Random(1000 + s)
        faltas = []

        def cada(t, est):
            if R.random() < (0.04 if not corto else 0.1):
                faltas.extend(sin_dato(g, est, v[t], e[t], p[t], a[t], so[t], R))
                cta["semanas sin algún dato"] += 1
        for cap in ((100000.0, 10000.0) if not corto else (100000.0,)):
            n, m, _ = seguir(g, v, e, p, a, so, cap, s, viva, cada if cap == 100000.0 else None, pias=(0.0, 0.05, 0.2)[k % 3])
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
    ("la inflación salta con 3 puntos", 'INFLA, INFLA_MESES, INFLA_MIN = 2.5, 6, 3', 'INFLA, INFLA_MESES, INFLA_MIN = 3.0, 6, 3'),
    ("sin el dato de inflación, no hay aviso", 'if sahm is None or salto is None:', 'if sahm is None:'),
    ("hace falta que suban el paro y la inflación", 'if sahm is not None and sahm >= SAHM or salto:', 'if sahm is not None and sahm >= SAHM and salto:'),
    ("la inflación salta por debajo del 3 %", 'infla >= INFLA and nivel > INFLA_MIN', 'infla >= INFLA'),
    ("vende con el suelo completo", 'freno = bool(suelo or sit == _MUY_BARATA)', 'freno = sit == _MUY_BARATA'),
    ("vende con el ECY por encima de 5", 'freno = bool(suelo or sit == _MUY_BARATA)', 'freno = bool(suelo)'),
    ("nunca vende con bolsa barata", 'ECY_NO_VENDER = 5 ', 'ECY_NO_VENDER = 2.5 '),
    ("sin el ECY vende igual", '(*SITUACIONES, _MUY_BARATA) if ecy is None', 'SITUACIONES if ecy is None'),
    ("vende con puntos de sobra", 'r = {"vende": bool(aviso and not freno)', 'r = {"vende": bool(aviso)'),
    ("dólar caro o barato con un 10 %", 'DOLAR = 0.05 ', 'DOLAR = 0.10 '),
    ("dice que compra con 65 puntos", 'COMPRA, NO_VENDER = 60, 50 ', 'COMPRA, NO_VENDER = 65, 50 '),
    ("el segundo mes no vende el resto", 'r["venta"], ve["partes"] = "resto", 2', 've["partes"] = 2'),
    ("vende el resto todos los meses", 'r["venta"], ve["partes"] = "resto", 2', 'r["venta"] = "resto"'),
    ("otro aviso no corta la vuelta", 'if ve["fase"] != "vendida":  ', 'if ve["fase"] == "normal":  '),
    ("vuelve con la bolsa muy cara", 'if sit == "bolsa muy cara":\n            ve = ', 'if False:\n            ve = '),
    ("vuelve sin esperar a nada", 'elif sobre:\n', 'elif True:\n'),
    ("compra fuerte con la bolsa muy cara", 'senal = bool(suelo and sit != "bolsa muy cara")', 'senal = bool(suelo)'),
    ("compra fuerte solo con bolsa barata", 'senal = bool(suelo and sit != "bolsa muy cara")', 'senal = bool(suelo and sit == "bolsa barata")'),
    ("sin compra fuerte", 'senal = bool(suelo and sit != "bolsa muy cara")', 'senal = False'),
    ("compra fuerte de una vez", 'if k == TRAMOS:  ', 'if True:  '),
    ("compra fuerte en 4 meses", 'PARTES, VUELTA, TRAMOS = 6, 3, 3', 'PARTES, VUELTA, TRAMOS = 6, 3, 4'),
    ("la compra fuerte espera siempre a los 60 puntos", 'if senal or sobre:\n', 'if senal:\n'),
    ("la compra fuerte no espera nunca", 'if senal or sobre:\n', 'if True:\n'),
    ("la compra fuerte sigue con la bolsa muy cara", 'elif ve["fase"] == "fuerte" and sit == "bolsa muy cara":', 'elif False:'),
    ("otra compra fuerte con la misma señal", 'elif ve["fase"] == "fuerte" or senal and not ve.get("comprada"):', 'elif ve["fase"] == "fuerte" or senal:'),
    ("la señal apagada no cuenta como otra compra", 'if ve.get("comprada") and not senal:', 'if False:'),
    ("la compra fuerte empieza por donde iba la vuelta", 've["hechas"] if ve["fase"] == "fuerte" else 0}, None', 've.get("hechas", 0)}, None'),
    ("la compra fuerte no termina el paso empezado", '"hechas": ve["hechas"] if ve["fase"] == "fuerte" else 0}, None', '"hechas": ve["hechas"] if ve["fase"] == "fuerte" else 0}, paso'),
    ("tras la compra fuerte con bolsa barata sigue el paso", '{"comprada": True} if senal else {})}, {"dir": "sube", "van": PARTES} if sit == "bolsa barata" else None', '{"comprada": True} if senal else {})}, None'),
    ("con la compra fuerte sin terminar cuenta también el ECY", 'not r["vende"] and not r["fuerte"] and ve["fase"] == "normal"', 'not r["vende"] and ve["fase"] not in _VENDIDO'),
    ("con compra fuerte la aportación va a ANTIFRÁGIL", 'r["entra"] = bool(r["fuerte"]) or senal or sit', 'r["entra"] = sit'),
    ("vuelve en dos meses", 'if k == VUELTA:  ', 'if k == 2:  '),
    ("con bolsa cara vuelve todo", 'de = "ANTIFRÁGIL" if sit == "bolsa barata" else "lo que vendiste por el aviso"', 'de = "ANTIFRÁGIL"'),
    ("tras la vuelta sigue dando pasos", 've, paso = {"fase": "normal"}, {"dir": "sube", "van": PARTES} if sit == "bolsa barata" else None', 've, paso = {"fase": "normal"}, None'),
    ("el ECY cuenta mientras se espera la vuelta", 'and ve["fase"] == "normal" and not r["vuelta"]', 'and not r["vuelta"]'),
    ("el ECY cuenta el último mes de la vuelta", 'and ve["fase"] == "normal" and not r["vuelta"]', 'and ve["fase"] == "normal"'),
    ("durante la vuelta la aportación no va a la indexación", '(r["cuenta"] or bool(r["vuelta"]))', 'r["cuenta"]'),
    ("aportación siempre a la indexación", '"indexación" if r["entra"] else "ANTIFRÁGIL", est["debe"] - 1', '"indexación", est["debe"] - 1'),
    ("saca indexación con el suelo completo", '"baja" if sit == "bolsa muy cara" and not freno else None', '"baja" if sit == "bolsa muy cara" else None'),
    ("siete pasos", 'if paso["van"] < PARTES:', 'if paso["van"] <= PARTES:'),
    ("no empieza otra serie", 'paso if paso and paso["dir"] == d else', 'paso if paso else'),
    ("la serie completa no se cierra", 'paso = None                                                  # la serie terminó', 'pass                                                         # la serie terminó'),
    ("mira dos veces el mismo mes", 'sale = None if m and m["mes"] == mes else', 'sale = None if m and m["viernes"] == hoy else'),
    ("orden perdida al cambiar de mes el sábado", 'm["mes"] == f"{hoy:%Y-%m}" or v == m["viernes"])', 'm["mes"] == f"{hoy:%Y-%m}")'),
    ("aportación en abril", 'sum(x.month in MESES for x in sin_mirar)', 'sum(x.month in (4, 10) for x in sin_mirar)'),
    ("pierde la aportación si falta un dato todo el mes", 'sum(x.month in MESES for x in sin_mirar)', '(v.month in MESES)'),
    ("decide con lo primero que salga aunque falte un dato", 'return x[0] if x and all(y == x[0] for y in x) else None', 'return x[0] if x else None'),
    ("no prueba la bolsa muy cara cuando falta el ECY", 'for z in ((*SITUACIONES, _MUY_BARATA) if ecy is None', 'for z in ((*SITUACIONES[:2], _MUY_BARATA) if ecy is None'),
    ("no avisa de que falta un dato", 'if ordena[t]:\n', 'if False:\n'),
    ("la libreta antigua no se pone al día", 'if lib.get("version") == VERSION:', 'if True:'),
    ("tope de Tercio al revés", "'a la indexación' if m['entra'] else 'a ANTIFRÁGIL'}.\"", "'a ANTIFRÁGIL' if m['entra'] else 'a la indexación'}.\""),
    ("tope de Tercio cada semana", 'reciente = (hoy - d).days <= 7', 'reciente = True'),
    ("Tercio se vende hasta el 10 % y no hasta el 15", 'TOPE_TERCIO = 15, 5, 20', 'TOPE_TERCIO = 10, 5, 20'),
    ("tope de Tercio al 18 %", 'TOPE_TERCIO = 15, 5, 20', 'TOPE_TERCIO = 15, 5, 18'),
    ("libreta dañada dada por buena", 'raise ValueError("las órdenes apuntadas no salen de sus datos")', 'pass'),
    ("barata desde 2,0", 'ECY_BARATA, ECY_MUY_CARA = 2.5, 1.5', 'ECY_BARATA, ECY_MUY_CARA = 2.0, 1.5'),
    ("muy cara desde 2,0", 'ECY_BARATA, ECY_MUY_CARA = 2.5, 1.5', 'ECY_BARATA, ECY_MUY_CARA = 2.5, 2.0'),
]


def averias():
    """Cada avería tiene que hacer fallar las pruebas. Devuelve (cuántas, las que no se detectan)."""
    with open(os.path.join(os.path.dirname(AQUI), "reglas.py"), encoding="utf-8") as f:
        src = f.read()
    libres = []
    for que, a, b in AVERIAS:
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
