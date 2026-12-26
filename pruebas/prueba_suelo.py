"""¿SE MIDEN BIEN LA CORRECCIÓN, LA TENDENCIA BAJISTA, EL SUELO Y LA SEÑAL DE LA FED? Sin consultas y con datos inventados. Uso: python pruebas/prueba_suelo.py [historias]

1. La fase de cada semana (cerca del máximo, corrección, corrección superada, tendencia bajista o suelo) en los tres cálculos: reglas.py, verificacion.py y simulacion.py, que está escrito a partir de las INSTRUCCIONES. Con semanas en las que no se sabe
   si había alguna alarma: las fases que salen tienen que ser justo las que se dan probando todos los sí y los no.
2. Los límites, uno a uno, con la fase escrita aquí a mano.
3. ¿Había alguna alarma encendida cada viernes de antes? Los dos cálculos de la web, frente a una cuenta hecha aquí con lo que se había publicado ese día; con meses que faltan.
4. La señal de la Fed: los dos cálculos, frente a una cuenta hecha aquí.
5. Las pruebas sirven: con errores metidos a propósito, tienen que fallar.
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
    """¿Alguna alarma encendida cada semana?, a rachas."""
    a, sale = False, []
    for _ in range(n):
        a = not a if S.random() < .04 else a
        sale.append(a)
    return sale


def fases(historias):
    mal, vistas, con_dudas = [], {}, 0
    for _, p, si, _ in LIMITES:
        x = Z.fases(p, [k in si for k in range(len(p))])
        vistas.update({y: 1 for y in zip(x, x[1:])})
    for s in range(historias):
        S = random.Random(s)
        p = bolsa(S)
        a = alarmas(S, len(p))
        debe, uno = Z.fases(p, a), reglas.fases(p, a)
        vistas.update({x: 1 for x in zip(debe, debe[1:])})
        if any(len(x) != 1 for x in uno) or [next(iter(x))[0] for x in uno] != debe:
            k = next(k for k, x in enumerate(uno) if {e[0] for e in x} != {debe[k]})
            mal.append(f"historia {s}, semana {k}: tendría que dar «{debe[k]}» y reglas.py da {sorted(e[0] for e in uno[k])}")
        cifras = lambda e: (e[0], p[e[4] if e[0] in ("bajista", "suelo") else e[2]], None if e[3] is None else p[e[3]])
        for k in S.sample(range(len(p)), 25) + [len(p) - 1]:
            dos = V.fase_de_la_bolsa(p[:k + 1], lambda q: a[q])
            if dos != {cifras(e) for e in uno[k]} or {x[0] for x in dos} != {debe[k]}:
                mal.append(f"historia {s}, semana {k}: tendría que dar «{debe[k]}»; reglas.py da {[cifras(e) for e in uno[k]]} y verificacion.py {dos}")
        # y si de algunas semanas no se sabe: donde importa, entre el 15 y el 20 % de caída
        donde = [k for k in range(len(p)) if .15 <= 1 - p[k] / max(p[max(0, k - 100):k + 1]) < .2] or [0]
        faltan = sorted(S.sample(donde, min(len(donde), 6)))
        b = [None if k in faltan else x for k, x in enumerate(a)]
        todas = [Z.fases(p, [dict(zip(faltan, xs)).get(k, x) for k, x in enumerate(a)]) for xs in itertools.product((True, False), repeat=len(faltan))]
        debe = [{x[k] for x in todas} for k in range(len(p))]
        con_dudas += any(len(x) > 1 for x in debe)
        uno = [{e[0] for e in x} for x in reglas.fases(p, b)]
        if uno != debe:
            k = next(k for k in range(len(p)) if uno[k] != debe[k])
            mal.append(f"historia {s}, sin saber las semanas {faltan}, semana {k}: tendría que dar {debe[k]} y reglas.py da {uno[k]}")
        for k in S.sample(range(len(p)), 8) + S.sample([k for k in range(len(p)) if len(debe[k]) > 1] or [0], 1):
            dos = {x[0] for x in V.fase_de_la_bolsa(p[:k + 1], lambda q: b[q])}
            if dos != debe[k]:
                mal.append(f"historia {s}, sin saber las semanas {faltan}, semana {k}: tendría que dar {debe[k]} y verificacion.py da {dos}")
        if len(mal) > 3:
            break
    falta = {("normal", "correccion"), ("correccion", "superada"), ("superada", "correccion"), ("superada", "normal"), ("superada", "bajista"), ("correccion", "bajista"),
             ("normal", "bajista"), ("bajista", "suelo"), ("suelo", "bajista"), ("suelo", "normal"), ("suelo", "correccion")} - set(vistas)
    return mal, [f"no se ha probado el paso de {x} a {y}" for x, y in falta] + ([] if con_dudas else ["no se ha probado ninguna fase dudosa"])


# (qué se prueba, cierres semanales, semanas con alguna alarma encendida, fase de la última semana)
N_, C_, U_, B_, S_ = "normal", "correccion", "superada", "bajista", "suelo"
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


def bordes():
    mal = []
    for que, p, si, debe in LIMITES:
        a = [k in si for k in range(len(p))]
        tres = ({e[0] for e in reglas.fases(p, a)[-1]}, {x[0] for x in V.fase_de_la_bolsa(p, lambda k: a[k])}, {Z.fases(p, a)[-1]})
        if any(x != {debe} for x in tres):
            mal.append(f"{que}: tendría que ser «{debe}»; reglas.py, verificacion.py y simulacion.py dan {tres}")
    # con la web: hacen falta 208 semanas de historia; y lo que dice de la fase
    sem = pd.date_range(end="2026-12-04", periods=240, freq="W-FRI")
    s = pd.Series([50.0] * 210 + [100.0, 98, 80, 79, 88, 91] + [92.0] * 24, sem)
    r, corta = g.fase_del_sp(s, [False] * 240), g.fase_del_sp(s[-207:], [False] * 207)
    if corta is not None or g.fase_del_sp(None, []) is not None or r != {"fase": S_, "desde": sem[215], "maximo": sem[210], "minimo": sem[213], "caida": r["caida"], "subida": r["subida"]} or abs(r["caida"] + 8) > 1e-9 or abs(r["subida"] - 100 * (92 / 79 - 1)) > 1e-9:
        mal.append(f"lo que dice la web de un suelo: {r}, {corta}")
    r = g.fase_del_sp(s[:213], [False] * 212 + [None])                # un 20 %: da igual la alarma
    if r["fase"] != B_ or r["subida"] != 0 or r["minimo"] != sem[212]:
        mal.append(f"lo que dice la web de una tendencia bajista: {r}")
    s.iloc[212] = 84.0
    r = g.fase_del_sp(s[:213], [False] * 212 + [None])
    if r["fase"] is not None or r["caida"] is not None:
        mal.append(f"sin saber la alarma, la web dice {r}")
    r = g.fase_del_sp(s[:213], [False] * 213)
    if r["fase"] != C_ or r["maximo"] != sem[210] or r["minimo"] != sem[212] or abs(r["caida"] + 16) > 1e-9 or r["subida"] != 0:
        mal.append(f"lo que dice la web de una corrección: {r}")
    return mal


def primer_viernes_despues(d, dia=1):
    """El primer viernes que cae en ese día del mes siguiente, o después."""
    x = dt.date(d.year + (d.month == 12), d.month % 12 + 1, dia)
    while x.weekday() != 4:
        x += dt.timedelta(days=1)
    return x


def alarma_a_mano(v, sahm, ipc, letras, bono):
    """¿Alguna alarma encendida ese viernes?, con lo publicado hasta entonces. sahm e ipc: {día 1 del mes: valor}; letras: {día: curva del día}; bono: {día 1 del mes: valor}."""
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
    return True if True in (paro, infla, curva) else None if None in (paro, infla, curva) else False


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
            debe, dos = alarma_a_mano(v[k], sahm, ipc, letras, bono), V.alarma_de_entonces(v[k], lista(sahm), lista(ipc), c)
            vistas[debe] = vistas.get(debe, 0) + 1
            if uno[k] is not debe or dos is not debe:
                mal.append(f"alarmas {s}, {v[k]:%d-%m-%Y}: tendría que dar {debe}; la web da {uno[k]} y el segundo cálculo {dos}")
        if len(mal) > 3:
            break
    # cerca del límite, el paro de la segunda fuente no dice ni sí ni no; y sin una serie, solo se sabe si otra alarma está encendida
    v, no = pd.DatetimeIndex(["2020-06-05"]), {dt.date(2016 + k // 12, k % 12 + 1, 1): 100 + k / 10 for k in range(60)}
    recta = serie({d: 1.0 for d in no})
    for x, margen, debe in ((.5, 0, True), (.49, 0, False), (.6, .13, None), (.4, .13, None), (.64, .13, True), (.36, .13, False)):
        for ip, debe2 in ((serie(no), debe), (None, debe if debe else None)):
            r = g.alarmas_por_semana(v, serie({d: x for d in no}), ip, recta, recta * 3, margen)
            if r != [debe2]:
                mal.append(f"paro en {x} con margen {margen}, {'con' if ip is not None else 'sin'} IPC: tendría que dar {debe2} y da {r}")
    return mal, [f"no se ha probado una alarma que da {x}" for x in (True, False, None) if x not in vistas]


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


def entera(historias):
    """La fase de la web y la del segundo cálculo completo, con las mismas series inventadas: también cuando falta alguna."""
    mal = []
    for s in range(historias):
        S = random.Random(1000 + s)
        v = pd.date_range(end="2026-12-04", periods=260, freq="W-FRI")
        p = bolsa(S)
        if s % 2:                                                   # la mitad de las veces acaba entre un 15 y un 20 % por debajo de su máximo: ahí manda la alarma de hoy
            q = .83 * (max(p[-80:]) + 60) - 60
            p[-12:] = [p[-13] + (q - p[-13]) * k / 12 for k in range(1, 13)]
        spy = pd.Series([x + 60 for x in p], v)
        if spy.pct_change().abs().max() > .15:
            continue
        mes = pd.date_range("2018-01-01", "2026-11-01", freq="MS")
        sahm, ipc = pd.Series([S.choice([0, .1, .6]) if k % 9 else 0.0 for k in range(len(mes))], mes), pd.Series([240 * 1.002 ** k for k in range(len(mes))], mes)
        t10, bono = pd.Series([1.0 + S.gauss(0, .2) for _ in mes], mes), pd.Series(3.5, mes)
        if S.random() < .2:
            ipc = ipc[:0]
        sahm[pd.Timestamp("2026-12-01")] = S.choice([.1, .6])       # el paro que acaba de salir: cuenta hoy, pero no las semanas de antes
        a = g.alarmas_por_semana(v, sahm, ipc, t10, bono)
        q = V.calcular(v[-1], spy=spy, fred={"SAHMREALTIME": sahm, "CPIAUCSL": ipc, "T10Y3M": t10}, gs10=bono)
        a[-1] = reglas.alguna(q["decide"][k] for k in reglas.ALARMAS)
        r = g.fase_del_sp(spy, a)
        if q["dudosos"] or r["fase"] != q["decide"]["fase"] or any((r[k] is None) != (q[k] is None) or r[k] is not None and abs(r[k] - q[k]) > 1e-9 for k in ("caida", "subida")):
            mal.append(f"entera {s}: la web da {r} y el segundo cálculo {q['decide']['fase'], q['caida'], q['subida']}, {q['dudosos']}")
    return mal


# Errores metidos a propósito: (qué, módulo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("tendencia bajista desde el 19 %", reglas, "CAIDA, CAIDA_ALARMA = 20, 15", "CAIDA, CAIDA_ALARMA = 19, 15"),
    ("con alarma, desde el 16 %", reglas, "CAIDA, CAIDA_ALARMA = 20, 15", "CAIDA, CAIDA_ALARMA = 20, 16"),
    ("el suelo, con el 14 %", reglas, "REBOTE, REBOTE_SEMANAS = 15, 52", "REBOTE, REBOTE_SEMANAS = 14, 52"),
    ("el suelo dura 51 semanas", reglas, "REBOTE, REBOTE_SEMANAS = 15, 52", "REBOTE, REBOTE_SEMANAS = 15, 51"),
    ("el 15 % vale sin alarma", reglas, "cae >= CAIDA_ALARMA / 100 - e and alarmas[i]:", "cae >= CAIDA_ALARMA / 100 - e:"),
    ("la alarma que no se sabe cuenta como que no", reglas, "- e and alarmas[i] is None:", "- e and False:"),
    ("el suelo no se pierde nunca", reglas, 'if fase in ("bajista", "suelo") and x < p[minimo]:', 'if fase == "bajista" and x < p[minimo]:'),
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
    ("basta con 100 semanas de historia", g, "len(x) < FASE_SEMANAS", "len(x) < 100"),
    ("el balance de la Fed, aunque sea viejo", g, "(ULTIMO_VIERNES - b.index[-1]).days > 7", "False"),
    ("segundo cálculo: el suelo, con el 14 %", V, "p[k] < 1.15 * p[m] - 1e-9", "p[k] < 1.14 * p[m] - 1e-9"),
    ("segundo cálculo: tendencia bajista desde el 21 %", V, "True if cae >= 20 - 1e-7", "True if cae >= 21 - 1e-7"),
    ("segundo cálculo: el suelo dura 53 semanas", V, "max(k, suelo + 52)", "max(k, suelo + 53)"),
    ("segundo cálculo: el suelo no se pierde", V, "and k <= acaba and p[k] < p[suelo]", "and False"),
    ("segundo cálculo: corrección desde el 11 %", V, "/ techo >= 10 - 1e-7", "/ techo >= 11 - 1e-7"),
    ("segundo cálculo: superada, no se pierde nunca", V, "if p[j] < bajo), None)", "if False), None)"),
    ("segundo cálculo: el paro cuenta un mes tarde", V, "dt.timedelta(days=(4 - sig(d).weekday()) % 7) <= viernes", "dt.timedelta(days=(4 - sig(d).weekday()) % 7 + 28) <= viernes"),
    ("segundo cálculo: los precios, desde el día 1", V, "sig(d) + dt.timedelta(days=9) <= viernes", "sig(d) <= viernes"),
    ("segundo cálculo: el balance, en 5 semanas", V, "u - dt.timedelta(weeks=4)] - 1)", "u - dt.timedelta(weeks=5)] - 1)"),
    ("segundo cálculo: la alarma de hoy no cuenta", V, "if k == len(px) - 1 else alarma_de_entonces", "if False else alarma_de_entonces"),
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
    mal = m1 + f1 + bordes() + m2 + f2 + fed(N * 3) + entera(N)
    print(f"Fase de la bolsa: {N} historias y {len(LIMITES)} límites; alarmas de antes: {max(12, N // 3)}; Fed: {N * 3}; fallos: {len(mal)}")
    for x in mal[:8]:
        print("  ·", x[:700])
    libres = averias()
    print(f"Averías metidas a propósito: {len(AVERIAS)}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
