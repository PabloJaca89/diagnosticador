"""¿SE MIDEN BIEN LA CORRECCIÓN, LA TENDENCIA BAJISTA, EL SUELO Y LA SEÑAL DE LA FED? Sin consultas y con datos inventados. Uso: python pruebas/prueba_suelo.py [historias]

1. La fase de cada semana (cerca del máximo, corrección, corrección superada, tendencia bajista, suelo, o suelo por las dos señales) en los tres cálculos: reglas.py, verificacion.py y simulacion.py, que está escrito a partir de las INSTRUCCIONES. Con semanas en las que no se sabe
   qué alarmas había o qué decía el panel: las fases que salen tienen que ser justo las que se dan probando todos los sí y los no.
2. Los límites, uno a uno, con la fase escrita aquí a mano.
3. ¿Qué alarmas estaban encendidas cada viernes de antes? Los dos cálculos de la web, frente a una cuenta hecha aquí con lo que se había publicado ese día; con meses que faltan.
4. La señal de la Fed: los dos cálculos, frente a una cuenta hecha aquí.
5. La web entera y el segundo cálculo entero, con las mismas series diarias inventadas: con días de amplitud que faltan y con otros que son de cálculo propio.
6. Las pruebas sirven: con errores metidos a propósito, tienen que fallar.
"""
import datetime as dt
import itertools
import os
import random
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
os.chdir(os.path.dirname(AQUI))
import pandas as pd  # noqa
import diagnosticador as g  # noqa
import reglas  # noqa
import simulacion as Z  # noqa
import tablero  # noqa
import verificacion as V  # noqa

SEMANA = dt.timedelta(weeks=1)


def bolsa(S, n=260):
    """Cierres semanales inventados, con rachas, desplomes y vueltas. La mitad de las veces son números enteros: así caen muchas veces justo en el 15 y en el 20 %."""
    p, sale, va, queda, entero = 100.0, [], 0.0, 0, S.random() < .5
    for _ in range(n):
        if not queda:
            va, queda = S.choice([.002, .004, .015, -.004, -.02, -.05]), S.randint(3, 40)
            queda = min(queda, 9) if va < -.01 else queda
        p, queda = max(20.0, p * (1 + va + S.gauss(0, .018))), queda - 1
        sale.append(float(round(p)) if entero else p)
    return sale


def alarmas(S, n):
    """Las tres alarmas de cada semana, a rachas."""
    a, sale = [False] * 3, []
    for _ in range(n):
        a = [not x if S.random() < (.12 if x else .025) else x for x in a]
        sale.append(tuple(a))
    return sale


def recuperaciones(S, p):
    """Lo que dice el panel cada semana: si hay hundimiento, la semana del último día de recuperación que cuenta (de las 8 últimas); si no, None. A rachas, y más cuando la bolsa ha caído y ya sube."""
    sale, dia, hay = [], None, False
    for k in range(len(p)):
        cae = p[k] < .9 * max(p[max(0, k - 52):k + 1])
        hay = S.random() < .97 if hay else cae and S.random() < .3
        if hay and k and p[k] > p[k - 1] and S.random() < .12:
            dia = k
        sale.append(dia if hay and dia is not None and k - dia <= 7 else None)
    return sale


cuantas = lambda a: [sum(x) for x in a]
panel_de = lambda r, sin=(): lambda k, m: None if k in sin else r[k] is not None and r[k] > m


def fases(historias):
    mal, vistas, con_dudas = [], {}, 0
    for _, p, si, _ in LIMITES:
        x = Z.fases(p, [int(k in si) for k in range(len(p))])
        vistas.update({y: 1 for y in zip(x, x[1:])})
    for s in range(historias):
        S = random.Random(s)
        p = bolsa(S)
        a, rec = alarmas(S, len(p)), recuperaciones(S, p)
        debe, uno = Z.fases(p, cuantas(a), rec), reglas.fases(p, a, panel_de(rec))
        vistas.update({x: 1 for x in zip(debe, debe[1:])})
        if any(len(x) != 1 for x in uno) or [next(iter(x))[0] for x in uno] != debe:
            k = next(k for k, x in enumerate(uno) if {e[0] for e in x} != {debe[k]})
            mal.append(f"historia {s}, semana {k}: tendría que dar «{debe[k]}» y reglas.py da {sorted(e[0] for e in uno[k])}")
        cifras = lambda e: (e[0], p[e[4] if e[0] in ("bajista", "suelo", "confirmado") else e[2]], None if e[3] is None else p[e[3]])
        for k in S.sample(range(len(p)), 25) + [len(p) - 1]:
            dos = V.fase_de_la_bolsa(p[:k + 1], lambda q: list(a[q]), panel_de(rec))
            if dos != {cifras(e) for e in uno[k]} or {x[0] for x in dos} != {debe[k]}:
                mal.append(f"historia {s}, semana {k}: tendría que dar «{debe[k]}»; reglas.py da {[cifras(e) for e in uno[k]]} y verificacion.py {dos}")
        # y si de algunas semanas no se sabe: donde importa. Las alarmas, con una caída de entre el 15 y el 20 % o cuando el panel puede hacer suelo; el panel, con tendencia bajista o con suelo
        cae = [k for k in range(len(p)) if .15 <= 1 - p[k] / max(p[max(0, k - 100):k + 1]) < .2]
        abajo = [k for k in range(39, len(p)) if debe[k] in ("bajista", "suelo", "confirmado") and p[k] > sum(p[k - 39:k + 1]) / 40]
        si_panel = [k for k in abajo if rec[k] is not None]
        faltan = sorted({(k, j) for k in S.sample(cae, min(len(cae), 2)) + S.sample(si_panel, min(len(si_panel), 2)) for j in S.sample(range(3), S.choice([1, 1, 2]))})[:5]
        sin = S.sample(abajo, min(len(abajo), S.choice([0, 1, 2, 3])))
        b = [tuple(None if (k, j) in faltan else x for j, x in enumerate(y)) for k, y in enumerate(a)]
        todas = []
        for xs in itertools.product((0, 1), repeat=len(faltan)):
            n = [sum(x is True for x in y) + sum(z for (q, _), z in zip(faltan, xs) if q == k) for k, y in enumerate(b)]
            for ys in itertools.product((False, True), repeat=len(sin)):
                r = list(rec)
                for k, y in zip(sin, ys):
                    r[k] = k if y else None
                todas.append(Z.fases(p, n, r))
        debe = [{x[k] for x in todas} for k in range(len(p))]
        con_dudas += any(len(x) > 1 for x in debe)
        uno = [{e[0] for e in x} for x in reglas.fases(p, b, panel_de(rec, sin))]
        if uno != debe:
            k = next(k for k in range(len(p)) if uno[k] != debe[k])
            mal.append(f"historia {s}, sin saber {faltan} ni el panel {sin}, semana {k}: tendría que dar {debe[k]} y reglas.py da {uno[k]}")
        for k in S.sample(range(len(p)), 8) + S.sample([k for k in range(len(p)) if len(debe[k]) > 1] or [0], 1):
            dos = {x[0] for x in V.fase_de_la_bolsa(p[:k + 1], lambda q: list(b[q]), panel_de(rec, sin))}
            if dos != debe[k]:
                mal.append(f"historia {s}, sin saber {faltan} ni el panel {sin}, semana {k}: tendría que dar {debe[k]} y verificacion.py da {dos}")
        if len(mal) > 3:
            break
    falta = {("normal", "correccion"), ("correccion", "superada"), ("superada", "correccion"), ("superada", "normal"), ("superada", "bajista"), ("correccion", "bajista"),
             ("normal", "bajista"), ("bajista", "suelo"), ("suelo", "bajista"), ("suelo", "normal"), ("suelo", "correccion"), ("suelo", "confirmado"), ("bajista", "confirmado"),
             ("confirmado", "bajista"), ("confirmado", "normal")} - set(vistas)
    return mal, [f"no se ha probado el paso de {x} a {y}" for x, y in falta] + ([] if con_dudas else ["no se ha probado ninguna fase dudosa"])


# (qué se prueba, cierres semanales, semanas con alguna alarma encendida, fase de la última semana)
N_, C_, U_, B_, S_, D_ = "normal", "correccion", "superada", "bajista", "suelo", "confirmado"
LIMITES = [
    ("cae justo un 20 %", [100, 80], (), B_), ("cae un 19,9 %", [100, 80.1], (), C_), ("cae justo un 15 % con alarma", [100, 85], (1,), B_), ("cae un 14,9 % con alarma", [100, 85.1], (1,), C_),
    ("cae un 15 % sin alarma", [100, 85], (), C_), ("cae un 15 % y la alarma fue la semana de antes", [100, 85], (0,), C_), ("la alarma se enciende con la caída ya hecha", [100, 85, 86, 85], (3,), B_),
    ("la alarma se enciende cuando ya ha subido", [100, 85, 86], (2,), C_), ("sigue la caída aunque la alarma se apague", [100, 85, 90], (1,), B_), ("una subida larga no hace suelo", [100, 91, 104, 130], (), N_),
    ("sube justo un 15 % desde el mínimo", [100, 80, 92], (), S_), ("sube un 14,9 %", [100, 80, 91.9], (), B_), ("el 15 % se cuenta desde el cierre más bajo", [100, 80, 70, 80.4], (), B_), ("desde el más bajo, justo", [100, 80, 70, 80.5], (), S_),
    ("el suelo no se apaga si la bolsa retrocede", [100, 80, 92, 82], (), S_), ("vuelve justo al mínimo: sigue el suelo", [100, 80, 92, 80], (), S_), ("lo pierde: el suelo era falso", [100, 80, 92, 79.9], (), B_),
    ("tras un suelo falso, el 15 % se cuenta desde el nuevo mínimo", [100, 80, 92, 78, 89.6], (), B_), ("y con el 15 %, suelo otra vez", [100, 80, 92, 78, 89.7], (), S_), ("recupera justo el máximo", [100, 80, 92, 100], (), N_),
    ("se queda un poco por debajo del máximo", [100, 80, 92, 99.9], (), S_), ("de una vez, del mínimo al máximo", [100, 80, 100], (), N_), ("tras un suelo falso, el máximo sigue siendo el de antes", [100, 80, 92, 79, 95], (), S_),
    ("51 semanas después del mínimo", [100, 80] + [92] * 51, (), S_), ("52 semanas después del mínimo", [100, 80] + [92] * 52, (), N_), ("52 semanas sin llegar al 15 %: sigue la caída", [100, 80] + [90] * 60, (), B_),
    ("sube el 15 % más de un año después del mínimo", [100, 80] + [90] * 60 + [92], (), N_), ("tras el suelo, la caída se cuenta desde lo que ha subido", [100, 60, 90, 72], (), B_), ("un poco menos", [100, 60, 90, 72.1], (), S_),
    ("un 15 % con alarma, con el suelo puesto", [100, 60, 90, 76.5], (3,), B_), ("la segunda caída tiene su propio máximo", [100, 60, 90, 72, 82.8, 90], (), N_), ("y su propio mínimo", [100, 60, 90, 72, 70], (), B_),
    ("pasado el año, el máximo de antes del suelo ya no cuenta", [100, 60] + [75] * 52 + [61], (), C_), ("y la caída se cuenta desde el suelo", [100, 60] + [75] * 52 + [60], (), B_),
    # corrección
    ("cae justo un 10 %", [100, 90], (), C_), ("cae un 9,9 %", [100, 90.1], (), N_), ("cae un 10 % con alarma", [100, 90], (1,), C_), ("recupera justo la mitad", [100, 88, 94], (), U_), ("un poco menos de la mitad", [100, 88, 93.9], (), C_),
    ("la mitad se cuenta desde el cierre más bajo", [100, 88, 84, 91.9], (), C_), ("desde el más bajo, justo", [100, 88, 84, 92], (), U_), ("superada, aguanta aunque retroceda", [100, 88, 94, 89], (), U_), ("vuelve justo al mínimo", [100, 88, 94, 88], (), U_),
    ("pierde el mínimo: otra vez corrección", [100, 88, 94, 87.9], (), C_), ("y tiene que recuperar la mitad desde el nuevo", [100, 88, 94, 86, 92.9], (), C_), ("y la recupera", [100, 88, 94, 86, 93], (), U_),
    ("recupera justo el máximo", [100, 88, 94, 100], (), N_), ("se queda un poco por debajo", [100, 88, 94, 99.9], (), U_), ("de una vez, del mínimo al máximo", [100, 88, 101], (), N_),
    ("sin recuperar el máximo no caduca", [100, 88] + [95] * 80, (), U_), ("un año entero de corrección", [100] + [88] * 60, (), C_), ("recupera el máximo y vuelve a caer un 10 % desde el nuevo", [100, 88, 100, 110, 99], (), C_),
    ("un poco menos", [100, 88, 100, 110, 99.1], (), N_), ("la nueva corrección tiene su propio mínimo", [100, 88, 100, 110, 99, 104.4], (), C_), ("y su propia mitad", [100, 88, 100, 110, 99, 104.5], (), U_),
    ("de la corrección a la tendencia bajista", [100, 88, 80], (), B_), ("de superada a tendencia bajista, con alarma", [100, 88, 94, 85], (3,), B_), ("acabado el suelo, sin nueva caída", [100, 80, 92, 100, 95], (), N_),
    ("acabado el suelo, cae un 10 %", [100, 80, 92, 100, 90], (), C_), ("el suelo caduca con la bolsa un 10 % por debajo de lo que había subido", [100, 60] + [80] + [72] * 51, (), C_),
]


# El panel: (qué, cierres, {semana: cuántas alarmas}, {semana: la de la última recuperación que cuenta}, fase de la última semana). ANTES: 40 semanas para tener la media, con el máximo (100) en la última
ANTES = [60.0] * 39 + [100.0]                                       # el mínimo, en la semana 41: su media ronda 61; con 79 o más se está siempre por encima
PANEL = [
    ("sube menos del 15 % y lo confirma el panel", [90, 79, 85], {}, {42: 42}, S_), ("sin recuperación", [90, 79, 85], {}, {}, B_), ("la recuperación fue la misma semana del mínimo", [90, 79, 85], {}, {42: 41}, B_),
    ("con una alarma vale", [90, 79, 85], {42: 1}, {42: 42}, S_), ("con dos, no", [90, 79, 85], {42: 2}, {42: 42}, B_), ("con dos no, y a la semana siguiente, con una, sí", [90, 79, 85, 84], {42: 2, 43: 1}, {42: 42, 43: 42}, S_),
    ("dicho una vez, vale aunque la recuperación caduque", [90, 79, 85, 84], {}, {42: 42}, S_), ("y aunque se enciendan las tres alarmas", [90, 79, 85, 84], {43: 3}, {42: 42}, S_),
    ("pierde el mínimo: era falso, y el panel empieza de cero", [90, 79, 85, 78.9], {}, {42: 42, 43: 42}, B_), ("tras un suelo falso, hace falta otra recuperación", [90, 79, 85, 78.9, 80], {}, {42: 42, 43: 42, 44: 42}, B_),
    ("y con otra, suelo", [90, 79, 85, 78.9, 80], {}, {42: 42, 44: 44}, S_), ("primero el 15 % y después el panel: las dos señales", [90, 79, 91, 90], {}, {43: 43}, D_), ("primero el panel y después el 15 %", [90, 79, 85, 91], {}, {42: 42}, D_),
    ("las dos a la vez", [90, 79, 91], {}, {42: 42}, D_), ("solo el 15 %", [90, 79, 91], {}, {}, S_), ("el 15 % y el panel con dos alarmas: una señal", [90, 79, 91], {42: 2}, {42: 42}, S_), ("las dos, y retrocede sin perder el mínimo", [90, 79, 91, 80], {}, {42: 42}, D_),
    ("las dos, y pierde el mínimo", [90, 79, 91, 78], {}, {42: 42}, B_), ("con el nuevo mínimo, las dos señales empiezan de cero", [90, 79, 91, 78, 90], {}, {42: 42}, S_), ("las dos, y recupera el máximo", [90, 79, 91, 100], {}, {42: 42}, N_),
    ("las dos, 51 semanas después del mínimo", [90, 79, 91] + [95] * 50, {}, {42: 42}, D_), ("52 semanas después", [90, 79, 91] + [95] * 51, {}, {42: 42}, N_), ("otra caída del 20 % con las dos", [95, 60, 90, 72], {}, {42: 42}, B_),
    ("el suelo del panel también acaba al año", [90, 79] + [85] * 52, {}, {42: 42}, N_), ("sin tendencia bajista, el panel no hace nada", [89, 85, 91], {}, {41: 41, 42: 42}, C_),
]
PANEL = [(q, ANTES + p, al, rec, d) for q, p, al, rec, d in PANEL]
CASI = [100.0] * 2 + [79.0] * 30 + [80.0] * 6 + [70.0]              # con un último cierre de 80, la media de las 40 semanas es justo 80
PANEL += [("por encima de la media de 40 semanas, justo", CASI + [80.01], {}, {39: 39}, S_), ("justo en la media", CASI + [80.0], {}, {39: 39}, B_), ("por debajo de la media", CASI + [79.99], {}, {39: 39}, B_),
          ("con 39 semanas todavía no hay media", CASI[1:] + [80.01], {}, {38: 38}, B_)]


def bordes():
    mal = []
    for que, p, al, rec, debe in PANEL:
        n, r = [al.get(k, 0) for k in range(len(p))], [rec.get(k) for k in range(len(p))]
        for vuelta in (0, 1, 2):                                    # da igual cuál de las tres alarmas sea
            a = [tuple((j + vuelta) % 3 < x for j in range(3)) for x in n]
            tres = ({e[0] for e in reglas.fases(p, a, panel_de(r))[-1]}, {x[0] for x in V.fase_de_la_bolsa(p, lambda k: list(a[k]), panel_de(r))}, {Z.fases(p, n, r)[-1]})
            if any(x != {debe} for x in tres):
                mal.append(f"panel, {que}: tendría que ser «{debe}»; reglas.py, verificacion.py y simulacion.py dan {tres}")
                break
    for que, p, si, debe in LIMITES:
        a, n = [(k in si, False, False) for k in range(len(p))], [int(k in si) for k in range(len(p))]
        tres = ({e[0] for e in reglas.fases(p, a)[-1]}, {x[0] for x in V.fase_de_la_bolsa(p, lambda k: list(a[k]))}, {Z.fases(p, n)[-1]})
        if any(x != {debe} for x in tres):
            mal.append(f"{que}: tendría que ser «{debe}»; reglas.py, verificacion.py y simulacion.py dan {tres}")
    # con la web: hacen falta 208 semanas de historia; y lo que dice de la fase
    sem = pd.date_range(end="2026-12-04", periods=240, freq="W-FRI")
    s = pd.Series([50.0] * 210 + [100.0, 98, 80, 79, 88, 91] + [92.0] * 24, sem)
    nada, duda_ = [(False,) * 3] * 240, [(None, False, False)]
    r, corta = g.fase_del_sp(s, nada), g.fase_del_sp(s[-207:], nada[-207:])
    sale = {"fase": S_, "desde": sem[215], "maximo": sem[210], "minimo": sem[213], "caida": r["caida"], "subida": r["subida"], "tope": r["subida"], "confirma": False, "duda": False, "record": True}
    if corta is not None or g.fase_del_sp(None, []) is not None or r != sale or abs(r["caida"] + 8) > 1e-9 or abs(r["subida"] - 100 * (92 / 79 - 1)) > 1e-9:
        mal.append(f"lo que dice la web de un suelo: {r}, {corta}")

    def panel(k, m):
        return k >= 214 and m == 213
    panel.dudas = {(214, 213)}
    r = g.fase_del_sp(s, nada, panel)
    if r != {**sale, "fase": D_, "desde": sem[214], "confirma": sem[214], "duda": True}:
        mal.append(f"lo que dice la web de un suelo por las dos señales: {r}")
    panel.dudas = {(200, 150)}                                      # una duda de otra caída no cuenta
    r = g.fase_del_sp(s[:215], nada[:215], panel)
    if r["fase"] != S_ or r["confirma"] != sem[214] or r["duda"] or abs(r["tope"] - 100 * (88 / 79 - 1)) > 1e-9:
        mal.append(f"lo que dice la web de un suelo del panel: {r}")
    r = g.fase_del_sp(s, nada, lambda k, m: None)                   # sin poder mirar el panel, no se sabe si es suelo o si lo confirman las dos
    if r["fase"] is not None:
        mal.append(f"sin poder mirar el panel, la web dice {r}")
    r = g.fase_del_sp(s[:213], nada[:212] + duda_)                  # un 20 %: da igual la alarma
    if r["fase"] != B_ or r["subida"] != 0 or r["minimo"] != sem[212]:
        mal.append(f"lo que dice la web de una tendencia bajista: {r}")
    s.iloc[212] = 84.0
    r = g.fase_del_sp(s[:213], nada[:212] + duda_)
    if r["fase"] is not None or r["caida"] is not None:
        mal.append(f"sin saber la alarma, la web dice {r}")
    r = g.fase_del_sp(s[:213], nada[:213])
    if r["fase"] != C_ or r["maximo"] != sem[210] or r["minimo"] != sem[212] or abs(r["caida"] + 16) > 1e-9 or r["subida"] != 0:
        mal.append(f"lo que dice la web de una corrección: {r}")
    # El cierre más alto se cuenta desde el último suelo: si antes hubo otro más alto (como en 2006 el de 2000), la web lo tiene que decir. No puede llamarlo «su cierre más alto» a secas
    s = pd.Series([90.0] * 160 + [100.0, 60, 70] + [75.0] * 75 + [80.0, 80], sem)
    for que, fin, fase, debe in (("alcista, bajo el máximo de antes", (80, 80), N_, True), ("alcista, un poco por debajo", (80, 78), N_, True), ("corrección", (80, 71), C_, True), ("superada", (71, 76), U_, True), ("bajista", (80, 63), B_, True),
                                 ("alcista, con el máximo de siempre", (80, 101), N_, False), ("corrección desde el máximo de siempre", (101, 90), C_, False), ("bajista desde el máximo de siempre", (101, 80), B_, False)):
        s.iloc[-3:] = [80.0, *map(float, fin)]
        r = g.fase_del_sp(s, nada)
        txt = tablero.explica_fase({"fase": r["fase"], "bajo": False, "paro": False, "inflacion": False, "curva": False, "ecy": 2.0, "cape": 20.0, "fed": False}, {"fase": r})
        if r["fase"] != fase or "más alto" not in txt or ("más alto desde el último suelo" in txt) != debe or r["record"] is debe:
            mal.append(f"el cierre más alto, {que}: {r['fase']}, «{txt}»")
    return mal


def primer_viernes_despues(d, dia=1):
    """El primer viernes que cae en ese día del mes siguiente, o después."""
    x = dt.date(d.year + (d.month == 12), d.month % 12 + 1, dia)
    while x.weekday() != 4:
        x += dt.timedelta(days=1)
    return x


def alarmas_a_mano(v, sahm, ipc, letras, bono):
    """¿Encendidas ese viernes la del paro, la de la inflación y la de la curva?, con lo publicado hasta entonces. sahm e ipc: {día 1 del mes: valor}; letras: {día: curva del día}; bono: {día 1 del mes: valor}."""
    sab = [x for d, x in sorted(sahm.items()) if primer_viernes_despues(d) <= v]
    paro = sab[-1] >= .5 if sab else None
    pub = {d: x for d, x in ipc.items() if primer_viernes_despues(d, 10) <= v}
    infla, mes = None, lambda d, k: dt.date((12 * d.year + d.month - 1 - k) // 12, (12 * d.year + d.month - 1 - k) % 12 + 1, 1)
    if pub:
        u, valor = max(pub), {}
        for k in (0, 6, 12, 18):
            m = mes(u, k)
            if m in pub:
                valor[k] = pub[m]
            else:                                                    # un mes que falta: a medio camino, en proporción, entre sus vecinos
                a, b = next((j for j in range(1, 30) if mes(m, j) in pub), None), next((j for j in range(1, 30) if mes(m, -j) in pub), None)
                valor[k] = None if a is None or b is None else pub[mes(m, a)] + (pub[mes(m, -b)] - pub[mes(m, a)]) * a / (a + b)
        if None not in valor.values():
            ahora, antes = valor[0] / valor[12] - 1, valor[6] / valor[18] - 1
            infla = 100 * (ahora - antes) >= 2.5 and 100 * ahora > 3
    baja = []
    for k in range(52):
        w = v - k * SEMANA + dt.timedelta(days=1)                   # un mes que acaba el sábado ya ha acabado para la bolsa
        m = mes(w, 1)
        xs, bs = [x for d, x in letras.items() if (d.year, d.month) == (m.year, m.month)], [x for d, x in sorted(bono.items()) if d <= m]
        if not xs or not bs:
            baja.append(None)
            continue
        y = (bs[-1] - sum(xs) / len(xs)) / 100
        baja.append(bs[-1] - 100 * (360 / 91) * (1 - 1 / (1 + y * 91 / 365)) < 0)
    curva = None if None in baja else True in baja
    return paro, infla, curva


def de_antes(historias):
    mal, vistas = [], {}
    serie = lambda x: pd.Series({pd.Timestamp(d): y for d, y in x.items()}, dtype=float).sort_index()
    for s in range(historias):
        S = random.Random(s)
        meses = [dt.date(2015 + k // 12, k % 12 + 1, 1) for k in range(72)]
        r, sahm, ipc, bono, letras, precio, curva = 0.1, {}, {}, {}, {}, 100.0, 1.0
        sube = .002
        for m in meses:
            r = max(0.0, r + S.choice([-.1, 0, 0, .1, .2, -.2]))
            sube = S.choice([.0, .002, .006, .009]) if S.random() < .1 else sube
            precio *= 1 + sube + S.gauss(0, .001)
            curva += S.gauss(0, .25) - .1 * (curva - 1)
            sahm[m], ipc[m], bono[m] = round(r, 2), precio, 3 + S.random()
            for d in range(1, 28, 3):
                letras[m.replace(day=d)] = curva + S.gauss(0, .1)
        for x in (sahm, ipc, bono):                                 # meses que no se publicaron
            for m in S.sample(meses[1:], S.choice([0, 0, 1, 2])):
                x.pop(m, None)
        if S.random() < .3:
            m = S.choice(meses[15:])
            letras = {d: x for d, x in letras.items() if (d.year, d.month) != (m.year, m.month)}
        v = [dt.date(2016, 6, 3) + k * SEMANA for k in range(235)]
        uno = g.alarmas_por_semana(pd.DatetimeIndex(v), serie(sahm), serie(ipc), serie(letras), serie(bono))
        lista = lambda x: sorted(x.items())
        c = V.curva_por_meses(lista(letras), lista(bono))
        for k in S.sample(range(len(v)), 45):
            debe, dos = alarmas_a_mano(v[k], sahm, ipc, letras, bono), V.alarmas_de_entonces(v[k], lista(sahm), lista(ipc), c)
            vistas.update({x: 1 for x in enumerate(debe)})
            if uno[k] != debe or tuple(dos) != debe:
                mal.append(f"alarmas {s}, {v[k]:%d-%m-%Y}: tendría que dar {debe}; la web da {uno[k]} y el segundo cálculo {dos}")
        if len(mal) > 3:
            break
    # cerca del límite, el paro de la segunda fuente no dice ni sí ni no; y sin una serie, solo se sabe si otra alarma está encendida
    v, no = pd.DatetimeIndex(["2020-06-05"]), {dt.date(2016 + k // 12, k % 12 + 1, 1): 100 + k / 10 for k in range(60)}
    recta = serie({d: 1.0 for d in no})
    for x, margen, debe in ((.5, 0, True), (.49, 0, False), (.6, .13, None), (.4, .13, None), (.64, .13, True), (.36, .13, False)):
        for ip in (serie(no), None):
            r = g.alarmas_por_semana(v, serie({d: x for d in no}), ip, recta, recta * 3, margen)
            if r != [(debe, None if ip is None else False, False)]:
                mal.append(f"paro en {x} con margen {margen}, {'con' if ip is not None else 'sin'} IPC: tendría que dar {debe} y da {r}")
    return mal, [f"no se ha probado la alarma {k + 1} cuando da {x}" for k in range(3) for x in (True, False, None) if (k, x) not in vistas and (k, x) != (0, None)]       # el paro, None, justo encima


def fed(historias):
    mal, v = [], dt.date(2026, 12, 4)
    antes = g.ULTIMO_VIERNES
    g.ULTIMO_VIERNES = pd.Timestamp(v)
    try:
        for s in range(historias):
            S = random.Random(s)
            x, b = 8e6, {}                                       # millones de dólares
            for k in range(30, -1, -1):                             # se publica los miércoles; a veces falta alguno
                x *= 1 + S.choice([0, .001, .012, .03]) * S.choice([1, 1, -1])
                b[v - k * SEMANA - dt.timedelta(days=2)] = x
            for k in S.sample(range(31), S.choice([0, 1, 1, 3])):
                b.pop(v - k * SEMANA - dt.timedelta(days=2), None)
            for _ in range(S.choice([0, 0, 1, 2])):                 # y a veces los últimos aún no han salido
                b.pop(max(b))
            u = max(b)
            debe = 100 * (b[u] / b[u - 4 * SEMANA] - 1) if (v - u).days <= 9 and u - 4 * SEMANA in b else None
            uno, dos = g.balance_fed(pd.Series({pd.Timestamp(d): y for d, y in b.items()})), V.calcular(pd.Timestamp(v), fred={"WALCL": pd.Series({pd.Timestamp(d): y for d, y in b.items()})})["fed"]
            if any((x is None) != (debe is None) or debe is not None and abs(x - debe) > 1e-9 for x in (uno, dos)):
                mal.append(f"balance {s}: tendría que dar {debe}; la web da {uno} y el segundo cálculo {dos}")
    finally:
        g.ULTIMO_VIERNES = antes
    for a, b, debe in ((5, 2.9, True), (4.99, 2.9, False), (5, 3, False), (12, 5.3, False), (None, 3, False), (4, None, False), (None, 2, None), (6, None, None), (None, None, None)):
        if reglas.senal_fed(a, b) is not debe:
            mal.append(f"señal de la Fed con {a} % e inflación {b}: tendría que dar {debe} y da {reglas.senal_fed(a, b)}")
    if g.balance_fed(None) is not None:
        mal.append("sin el balance de la Fed, la web da un dato")
    return mal


def entera(historias, vistas=None):
    """La fase de la web y la del segundo cálculo completo, con las mismas series inventadas: también cuando falta alguna. La bolsa, día a día; la amplitud, según lo que haga."""
    mal, vistas = [], {} if vistas is None else vistas
    for s in range(historias):
        S = random.Random(1000 + s)
        v = pd.date_range(end="2026-12-04", periods=260, freq="W-FRI")
        p = bolsa(S)
        if s % 4 == 1:                                              # una de cada cuatro acaba entre un 15 y un 20 % por debajo de su máximo: ahí manda la alarma de hoy
            q = .83 * (max(p[-80:]) + 60) - 60
            p[-12:] = [p[-13] + (q - p[-13]) * k / 12 for k in range(1, 13)]
        elif s % 4 > 1:                                             # y la mitad, con un desplome y una vuelta en los últimos meses: ahí manda el panel
            larga, n, sube = S.choice([6, 45, 55]), S.randint(4, 24), S.uniform(1.06, 1.25)      # la caída, rápida o lenta, y un desplome al final; después, la vuelta
            alto = max(p[-90:]) + 60
            medio, bajo = alto * S.uniform(.84, .9), alto * S.uniform(.72, .79)
            tira = [alto - (alto - medio) * k / larga for k in range(larga)] + [medio - (medio - bajo) * k / 3 for k in range(4)] + [bajo * (1 + (sube - 1) * min(1, k / 7)) * (1 + S.gauss(0, .004)) for k in range(1, n + 1)]
            p[-len(tira):] = [x - 60 for x in tira]
        spy = pd.Series([x + 60 for x in p], v)
        if spy.pct_change().abs().max() > .15:
            continue
        dias = pd.bdate_range(v[0], v[-1])
        spy = spy.reindex(dias).interpolate()
        cambia = (100 * (spy / spy.rolling(50).mean() - 1)).fillna(0)
        m50 = (50 + 8 * cambia + pd.Series([S.gauss(0, 3) for _ in dias], dias)).clip(1, 99).round(2)       # las empresas sobre su media de 50 sesiones, según lo lejos que esté la bolsa de la suya
        propias = {d for d in dias[-S.choice([0, 0, 60, 250]):] if S.random() < .7} if S.random() < .6 else set()
        if s % 4 == 3:                                              # y con la recuperación de cálculo propio y cerca del 85 %: no es segura
            for d in m50.index[-60:][m50.iloc[-60:] > 83]:
                m50[d] = round(S.uniform(83.6, 86.4), 2)
                propias.add(d)
        if S.random() < .4:                                         # días que faltan
            m50 = m50.drop(S.sample(list(dias[-200:]), S.choice([1, 4, 12])))
        if S.random() < .05:
            m50 = None
        mes = pd.date_range("2018-01-01", "2026-11-01", freq="MS")
        sahm, ipc = pd.Series([S.choice([0, .1, .6]) if k % 9 else 0.0 for k in range(len(mes))], mes), pd.Series([240 * 1.002 ** k for k in range(len(mes))], mes)
        t10, bono = pd.Series([.6 + S.gauss(0, .1) for _ in mes], mes), pd.Series(3.5, mes)
        if S.random() < .5:                                         # un año entero con la curva invertida: así puede haber dos alarmas
            t10.iloc[S.randint(80, len(mes) - 1)] = -.3
        if S.random() < .2:
            ipc = ipc[:0]
        sahm[pd.Timestamp("2026-12-01")] = S.choice([.1, .6])       # el paro que acaba de salir: cuenta hoy, pero no las semanas de antes
        if s % 8 == 1:                                              # caída del 17 % y la única alarma, la del paro de hoy: tendencia bajista solo si cuenta
            sahm[:], t10[:] = 0.0, .6
            sahm.iloc[-1] = .6
        a = g.alarmas_por_semana(v, sahm, ipc, t10, bono)
        q = V.calcular(v[-1], spy=spy, fred={"SAHMREALTIME": sahm, "CPIAUCSL": ipc, "T10Y3M": t10}, gs10=bono, amplitud=m50, aproximados=propias)
        a[-1] = tuple(q["decide"][k] for k in reglas.ALARMAS)
        r = g.fase_del_sp(g.semanal(spy), a, g.panel_por_semana(m50, propias, spy, v))
        vistas[r["fase"]] = vistas.get(r["fase"], 0) + 1
        if r["duda"]:
            vistas["duda"] = 1
        if r["fase"] == "suelo" and r["tope"] < 15:
            vistas["solo el panel"] = 1
        if q["dudosos"] or r["fase"] != q["decide"]["fase"] or any((r[k] is None) != (q[k] is None) or r[k] is not None and abs(r[k] - q[k]) > 1e-9 for k in ("caida", "subida")):
            mal.append(f"entera {s}: la web da {r} y el segundo cálculo {q['decide']['fase'], q['caida'], q['subida']}, {q['dudosos']}")
    return mal


# Errores metidos a propósito: (qué, módulo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("tendencia bajista desde el 19 %", reglas, "CAIDA, CAIDA_ALARMA = 20, 15", "CAIDA, CAIDA_ALARMA = 19, 15"),
    ("con alarma, desde el 16 %", reglas, "CAIDA, CAIDA_ALARMA = 20, 15", "CAIDA, CAIDA_ALARMA = 20, 16"),
    ("el suelo, con el 14 %", reglas, "REBOTE, REBOTE_SEMANAS = 15, 52", "REBOTE, REBOTE_SEMANAS = 14, 52"),
    ("el suelo dura 51 semanas", reglas, "REBOTE, REBOTE_SEMANAS = 15, 52", "REBOTE, REBOTE_SEMANAS = 15, 51"),
    ("el 15 % vale sin alarma", reglas, "cae >= CAIDA_ALARMA / 100 - e and alguna_:", "cae >= CAIDA_ALARMA / 100 - e:"),
    ("la alarma que no se sabe cuenta como que no", reglas, "- e and alguna_ is None:", "- e and False:"),
    ("el suelo no se pierde nunca", reglas, 'if fase in ("bajista", *EN_SUELO) and x < p[minimo]:', 'if fase == "bajista" and x < p[minimo]:'),
    ("el panel vale con dos alarmas", reglas, "PANEL_ALARMAS = 1 ", "PANEL_ALARMAS = 2 "),
    ("el panel no vale con ninguna alarma encendida", reglas, "PANEL_ALARMAS = 1 ", "PANEL_ALARMAS = 0 "),
    ("la alarma que no se sabe no cuenta para el panel", reglas, "True if si + no_se <= PANEL_ALARMAS else None", "True"),
    ("el panel vale por debajo de la media", reglas, "i + 1 < MEDIA or p[i] <= sum(p[i + 1 - MEDIA:i + 1]) / MEDIA:", "i + 1 < MEDIA:"),
    ("el panel vale con media de menos semanas", reglas, "or i + 1 < MEDIA or p[i]", "or p[i]"),
    ("el panel no hace suelo por sí solo", reglas, 'if fase == "bajista" and (por_panel or x >=', 'if fase == "bajista" and (x >='),
    ("sin saber qué dice el panel, se da por que no", reglas, "for por_panel in (True, False) if lo_da is None else (lo_da,):", "for por_panel in (bool(lo_da),):"),
    ("las dos señales, solo si es a la vez", reglas, 'elif fase == "suelo" and (por_panel or sube(i) and not sube(i - 1)):', "elif False:"),
    ("la segunda señal, solo el panel", reglas, "(por_panel or sube(i) and not sube(i - 1)):", "por_panel:"),
    ("la segunda señal, solo la subida", reglas, "(por_panel or sube(i) and not sube(i - 1)):", "(sube(i) and not sube(i - 1)):"),
    ("las dos a la vez cuentan como una", reglas, '"confirmado" if por_panel and sube(i) else "suelo"', '"suelo"'),
    ("la segunda caída guarda el máximo de la primera", reglas, 'nueva = ("bajista", i, alto, i, alto)', 'nueva = ("bajista", i, alto, i, previo or alto)'),
    ("el suelo sigue aunque se recupere el máximo", reglas, " or x >= p[previo])", ")"),
    ("la caída se cuenta desde el máximo de antes del suelo", reglas, "max(range(minimo, i + 1), key=lambda k: p[k])", "previo"),
    ("corrección desde el 9 %", reglas, "CORRECCION = 10  ", "CORRECCION = 9  "),
    ("la corrección no acaba al recuperar el máximo", reglas, 'if fase in ("correccion", "superada") and x >= p[alto]:', "if False:"),
    ("superada con un tercio", reglas, "(p[alto] - p[minimo]) / 2 - e", "(p[alto] - p[minimo]) / 3 - e"),
    ("superada, no se pierde nunca", reglas, 'elif fase == "superada" and x < p[minimo]:', "elif False:"),
    ("la corrección no guarda el cierre más bajo", reglas, 'elif fase == "correccion" and x < p[minimo]:', "elif False:"),
    ("la Fed, con el 4 %", reglas, "FED, FED_SEMANAS, FED_INFLA = 5, 4, 3", "FED, FED_SEMANAS, FED_INFLA = 4, 4, 3"),
    ("la Fed, en 5 semanas", reglas, "FED, FED_SEMANAS, FED_INFLA = 5, 4, 3", "FED, FED_SEMANAS, FED_INFLA = 5, 5, 3"),
    ("la Fed, con cualquier inflación", reglas, "nivel_i < FED_INFLA", "True"),
    ("la Fed, sin saber la inflación", reglas, "None if nivel_i is None else nivel_i < FED_INFLA", "nivel_i is None or nivel_i < FED_INFLA"),
    ("el paro cuenta el mes en que se mide", g, "d in x.index + pd.offsets.MonthBegin(1)]", "d in x.index]"),
    ("la inflación, desde el día 1", g, "+ pd.DateOffset(months=1) + pd.Timedelta(days=9))", "+ pd.DateOffset(months=1))"),
    ("cerca del límite, el paro de la segunda fuente se da por bueno", g, "si.fillna(2.0)", "si.fillna(0.0)"),
    ("la curva que falta cuenta como que no", g, "curva[k] = np.nan if len(z) < 12", "curva[k] = 0.0 if len(z) < 12"),
    ("el cierre más alto desde el último suelo se da por el de siempre", g, "float(x.iloc[alto[0]]) >= float(x.iloc[:alto[0] + 1].max())", "True"),
    ("basta con 100 semanas de historia", g, "len(x) < FASE_SEMANAS", "len(x) < 100"),
    ("el balance de la Fed, aunque sea viejo", g, "(ULTIMO_VIERNES - b.index[-1]).days > 7", "False"),
    ("segundo cálculo: el suelo, con el 14 %", V, "ya = p[k] >= 1.15 * p[m] - 1e-9", "ya = p[k] >= 1.14 * p[m] - 1e-9"),
    ("segundo cálculo: tendencia bajista desde el 21 %", V, "True if cae >= 20 - 1e-7", "True if cae >= 21 - 1e-7"),
    ("segundo cálculo: el suelo dura 53 semanas", V, "max(k, suelo + 52)", "max(k, suelo + 53)"),
    ("segundo cálculo: el suelo no se pierde", V, "and k <= acaba and p[k] < p[suelo]", "and False"),
    ("segundo cálculo: corrección desde el 11 %", V, "/ techo >= 10 - 1e-7", "/ techo >= 11 - 1e-7"),
    ("segundo cálculo: superada, no se pierde nunca", V, "if p[j] < bajo), None)", "if False), None)"),
    ("segundo cálculo: el paro cuenta un mes tarde", V, "dt.timedelta(days=(4 - sig(d).weekday()) % 7) <= viernes", "dt.timedelta(days=(4 - sig(d).weekday()) % 7 + 28) <= viernes"),
    ("segundo cálculo: los precios, desde el día 1", V, "sig(d) + dt.timedelta(days=9) <= viernes", "sig(d) <= viernes"),
    ("segundo cálculo: el balance, en 5 semanas", V, "u - dt.timedelta(weeks=4)] - 1)", "u - dt.timedelta(weeks=5)] - 1)"),
    ("segundo cálculo: la alarma de hoy no cuenta", V, "if k == len(px) - 1 else alarmas_de_entonces", "if False else alarmas_de_entonces"),
    ("segundo cálculo: el panel vale con dos alarmas", V, "encendidas(k).count(True) > 1:", "encendidas(k).count(True) > 2:"),
    ("segundo cálculo: el panel vale por debajo de la media", V, "or 40 * p[k] <= sum(p[k - 39:k + 1])", ""),
    ("segundo cálculo: las dos señales cuentan como una", V, 'True: ["confirmado"]', 'True: ["suelo"]'),
    ("segundo cálculo: basta el panel para que sean dos", V, "dos = sube and alguna(", "dos = alguna("),
    ("segundo cálculo: lo dudoso del panel se da por bueno", V, "hay is True and menos == 15", "hay is not False and _ == 15"),
]


def todo(n, corto=False):
    mal = []
    for f in (bordes, lambda: fed(n * 3), lambda: fases(n)[0], lambda: de_antes(max(4, n // 4))[0], lambda: entera(n)):
        mal += f()
        if corto and mal:
            break
    return mal


def averias():
    libres = []
    for que, mod, a, b in AVERIAS:
        with open(mod.__file__, encoding="utf-8") as f:
            src = f.read()
        if src.count(a) != 1:
            libres.append(f"{que} (el texto de la avería ya no está: hay que ponerla al día)")
            continue
        bueno = dict(mod.__dict__)
        try:
            if mod is g:                                             # el programa principal es largo: solo la función que cambia
                ini = src.rfind("\ndef ", 0, src.index(a))
                src = src[ini:src.find("\n\n\n", src.index(a))]
            exec(compile(src.replace(a, b), mod.__file__, "exec"), mod.__dict__)
            if not todo(24, corto=True):
                libres.append(que)
        except Exception:  # noqa
            pass
        finally:
            mod.__dict__.clear()
            mod.__dict__.update(bueno)
    return libres


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    m1, f1 = fases(N)
    m2, f2 = de_antes(max(12, N // 3))
    v3 = {}
    m3 = entera(max(N, 60), v3)
    f3 = [f"la web entera no ha pasado por: {x}" for x in (N_, C_, U_, B_, S_, D_, "duda", "solo el panel") if x not in v3]
    mal = m1 + f1 + bordes() + m2 + f2 + fed(N * 3) + m3 + f3
    print(f"Fase de la bolsa: {N} historias y {len(LIMITES)} límites; alarmas de antes: {max(12, N // 3)}; Fed: {N * 3}; fallos: {len(mal)}")
    for x in mal[:8]:
        print("  ·", x[:700])
    libres = averias()
    print(f"Averías metidas a propósito: {len(AVERIAS)}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
