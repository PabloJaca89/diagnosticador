"""¿SUMAN BIEN LOS PUNTOS Y SE MIDEN BIEN EL HUNDIMIENTO Y LA RECUPERACIÓN? Sin consultas y con precios inventados. Uso: python pruebas/prueba_puntos.py [historias]

1. La puntuación: todas las combinaciones de señales (sí, no y sin dato), en reglas.py y en verificacion.py, frente a la tabla aprobada por el autor el 24-12-2026, escrita aquí a mano.
2. Hundimiento y recuperación: los dos cálculos de la web, frente a una cuenta día a día hecha aquí; con días que faltan y con días aproximados, frente a probar todos los valores que podrían tener.
3. Capitulación a largo en alguna de las 13 últimas semanas: con lo que se sabía cada viernes.
4. Las pruebas sirven: con errores metidos a propósito, tienen que fallar.
"""
import datetime as dt
import itertools
import os
import random
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
os.chdir(os.path.dirname(AQUI))
import numpy as np  # noqa
import pandas as pd  # noqa
import diagnosticador as g  # noqa
import reglas  # noqa
import verificacion as V  # noqa

H, R, T, C = "Hundimiento de la bolsa", "Recuperación tras el hundimiento", "Tendencia (S&P 500 sobre su media de 40 semanas)", "Capitulación a largo"
OTRAS = {"Salidas de fondos (Fed)": 10, "Precio cerca de su media de 200 semanas": 5, "Estrés de crédito extremo": 5, "Crédito girando a la baja desde un pico": 5, "Liquidez": 5, "VIX vuelve a contango": 5}


def tabla(h, r, t, c, otras):
    """La tabla del autor: (puntos, sinergia con tendencia, sinergia con capitulación)."""
    p = (10 if h else 0) + r + (5 if t else 0) + (15 if c else 0) + sum(OTRAS[k] for k, x in otras.items() if x)
    a, b = h and r == 15 and t, h and r == 15 and c
    return (p + 10 * a + 10 * b, a, b) if a or b else (min(p, 39), False, False)


def puntuacion():
    mal, n = [], 0
    if set(reglas.PESOS) != {H, R, T, C, *OTRAS} or sum(reglas.PESOS.values()) + 20 != 100:
        mal.append("las señales no son las de la tabla o no suman 100")
    for h, r, t, c in itertools.product((True, False, None), (0, 5, 10, 15, None), (True, False, None), (True, False, None)):
        for techo in ((None,) if r is not None else (None, 5, 10, 15)):
            for k, xs in enumerate(itertools.product((True, False, None), repeat=len(OTRAS))):
                if k % 7 and not (h and r == 15):                    # todas las que pueden llegar a 40; de las demás, una de cada siete
                    continue
                n += 1
                o = dict(zip(OTRAS, xs))
                abre = lambda x: (True, False) if x is None else (x,)
                res = [tabla(h_, r_, t_, c_, {q: (x if x is not None else lado) for q, x in o.items()}) for lado in (True, False) for h_ in abre(h) for t_ in abre(t) for c_ in abre(c)
                       for r_ in ((r,) if r is not None else [z for z in (0, 5, 10, 15) if z <= (15 if techo is None else techo)])]
                debe = (min(x[0] for x in res), max(x[0] for x in res), *[z.pop() if len(z) == 1 else None for z in ({x[1] for x in res}, {x[2] for x in res})])
                s = {H: h, R: r, T: t, C: c, **o}
                a, b = reglas.puntuar(s, techo), V.puntuar(s, techo)
                a, b = (a["puntos"], a["maximo"], *a["sinergias"].values()), (b[0], b[1], *b[2].values())
                if a != debe or b != debe:
                    mal.append(f"{s}: tendría que dar {debe}; reglas.py da {a} y verificacion.py {b}")
                    if len(mal) > 3:
                        return mal, n
                if (debe[0] >= 40) != (True in debe[2:]) and None not in s.values():
                    mal.append(f"{s}: 40 puntos sin sinergia, o al revés")
    return mal, n


def caidas(px):
    """Cada sesión, ¿está un 10 % o más por debajo del cierre más alto de 252 sesiones? None: no hay tantas."""
    return [None if k < 251 else p <= 0.9 * max(x for _, x in px[k - 251:k + 1]) + 1e-9 for k, (_, p) in enumerate(px)]


def dia_a_dia(m50, cae, viernes):
    """(¿hundimiento?, puntos de la recuperación), contado sesión a sesión con todos los datos. m50: [(día, valor)]; cae: lo de caidas(), de los mismos días."""
    ult, puntos = None, []
    hund = False
    for k, (d, m) in enumerate(m50):
        if cae[k] is None or d > viernes:
            continue
        if m <= 20 and cae[k]:
            ult, puntos = k, []
            hund = hund or d > viernes - dt.timedelta(weeks=26)
        elif ult is not None and k - ult <= 130 and d > viernes - dt.timedelta(weeks=8):
            puntos.append(15 if m >= 85 else 10 if m >= 80 else 5 if m >= 75 else 0)
    return hund, max(puntos or [0])


def bolsa(S, n=520):
    """Precio y amplitud inventados: rachas, caídas de golpe y recuperaciones."""
    d0 = dt.date(2020, 1, 1)
    dias = [x for x in (d0 + dt.timedelta(days=k) for k in range(n * 2)) if x.weekday() < 5][:n]
    p, m, a, b, meta = 100.0, 55.0, [], [], 55.0
    for d in dias:
        if S.random() < .06:
            meta = S.choice([8, 15, 19, 21, 40, 60, 74, 76, 79, 81, 84, 86, 92])
        m += (meta - m) * S.choice([.2, .5, .9]) + S.gauss(0, 1)
        m = min(99.0, max(1.0, m))
        p *= 1 + (m - 50) / 9000 + S.gauss(0, .011) - (.035 if m < 22 and S.random() < .3 else 0)
        a.append((d, round(m, 2))), b.append((d, p))
    return a, b


def amplitud(historias):
    mal, n, vistos = [], 0, set()
    ser = lambda l: pd.Series({pd.Timestamp(d): x for d, x in l}, dtype=float)
    for s in range(historias):
        S = random.Random(s)
        m50, px = bolsa(S)
        cae = caidas(px)
        v = m50[-1][0] - dt.timedelta(days=(m50[-1][0].weekday() - 4) % 7)
        for w in (v, v - dt.timedelta(weeks=S.randint(1, 9))):
            n += 1
            debe = dia_a_dia(m50, cae, w)
            a, b = g.senales_amplitud(ser(m50), set(), ser(px), pd.Timestamp(w)), V.hundimiento_y_recuperacion(m50, set(), px, w)
            vistos.add(debe)
            if (a["hundimiento"], a["recuperacion"], a["techo"]) != (*debe, debe[1]) or b != (debe[0], (debe[1], debe[1])):
                mal.append(f"historia {s}, {w}: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
            # con tres días que faltan o son aproximados entre los últimos: lo que salga probando sus valores posibles
            u = [k for k, (d, _) in enumerate(m50) if d <= w]
            tres = sorted(S.sample(u[-(12 if S.random() < .5 else 175):], 3))
            propios = {m50[k][0] for k in tres if S.random() < .5}
            op = [[m50[k][1] + z for z in (-1.5, 0, 1.5)] + [q for q in (20, 75, 80, 85) if abs(q - m50[k][1]) <= 1.5] if m50[k][0] in propios else [0, 20, 50, 75, 80, 85, 100] for k in tres]
            res = set()
            for xs in itertools.product(*op):
                otra = list(m50)
                for k, x in zip(tres, xs):
                    otra[k] = (m50[k][0], x)
                res.add(dia_a_dia(otra, cae, w))
            quedan = [(d, x) for k, (d, x) in enumerate(m50) if k not in tres or d in propios]
            hs, rs = {x[0] for x in res}, {x[1] for x in res}
            debe = (hs.pop() if len(hs) == 1 else None, min(rs), max(rs))
            a, b = g.senales_amplitud(ser(quedan), {pd.Timestamp(x) for x in propios}, ser(px), pd.Timestamp(w)), V.hundimiento_y_recuperacion(quedan, propios, px, w)
            vistos.add((debe[0] is None, debe[1] != debe[2]))
            if (a["hundimiento"], a["techo"]) != (debe[0], debe[2]) or a["recuperacion"] != (debe[1] if debe[1] == debe[2] else None) or b != (debe[0], debe[1:]):
                mal.append(f"historia {s}, {w}, con días dudosos {[str(m50[k][0]) for k in tres]}: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
            if len(mal) > 3:
                return mal, n, vistos
    return mal, n, vistos


def bordes():
    """Los límites, uno a uno: (qué, sesión del hundimiento, precio ese día, % de empresas, sesión de la recuperación, %, ¿cálculo propio?, sesión del precio más alto) -> (hundimiento, puntos, techo).
    Las sesiones, contadas desde el final: la 1 es el viernes con el que se decide."""
    dias, x = [], dt.date(2026, 12, 4)
    while len(dias) < 520:
        dias, x = ([x] + dias if x.weekday() < 5 else dias), x - dt.timedelta(days=1)
    casos = [((20, 90, 20, 5, 85, False, 60), (True, 15, 15)), ((20, 90, 20, 5, 84.99, False, 60), (True, 10, 10)), ((20, 90, 20, 5, 80, False, 60), (True, 10, 10)), ((20, 90, 20, 5, 79.99, False, 60), (True, 5, 5)),
             ((20, 90, 20, 5, 75, False, 60), (True, 5, 5)), ((20, 90, 20, 5, 74.99, False, 60), (True, 0, 0)), ((20, 90.01, 20, 5, 85, False, 60), (False, 0, 0)), ((20, 90, 20.01, 5, 85, False, 60), (False, 0, 0)),
             ((130, 90, 20, 5, 85, False, 170), (True, 15, 15)), ((131, 90, 20, 5, 85, False, 170), (False, 15, 15)), ((131, 90, 20, 1, 85, False, 170), (False, 15, 15)), ((132, 90, 20, 1, 85, False, 170), (False, 0, 0)),
             ((60, 90, 20, 40, 85, False, 100), (True, 15, 15)), ((60, 90, 20, 41, 85, False, 100), (True, 0, 0)), ((20, 90, 20, 5, 86.5, True, 60), (True, 15, 15)), ((20, 90, 20, 5, 86.4, True, 60), (True, 10, 15)),
             ((20, 90, 20, 5, 83.5, True, 60), (True, 10, 15)), ((20, 90, 20, 5, 83.4, True, 60), (True, 10, 10)), ((20, 90, 20, 5, None, False, 60), (True, 0, 15)), ((20, 90, None, 5, 85, False, 60), (None, 0, 15)),
             ((20, 90, 20, 5, 85, False, 271), (True, 15, 15)), ((20, 90, 20, 5, 85, False, 272), (False, 0, 0))]
    mal = []
    for (sh, ph, mh, sr, mr, propio, sm), debe in casos:
        px, am = [92.0] * 520, [50.0] * 520
        px[-sm], px[-sh], am[-sh], am[-sr] = 100.0, ph, mh, mr
        am, pr = [(d, m) for d, m in zip(dias, am) if m is not None], {dias[-sr]} if propio else set()
        s = lambda l: pd.Series({pd.Timestamp(d): x for d, x in l}, dtype=float)
        a, b = g.senales_amplitud(s(am), {pd.Timestamp(d) for d in pr}, s(zip(dias, px)), pd.Timestamp(dias[-1])), V.hundimiento_y_recuperacion(am, pr, list(zip(dias, px)), dias[-1])
        a = (a["hundimiento"], a["recuperacion"] if a["recuperacion"] is not None else "?", a["techo"])
        if a != (debe[0], debe[1] if debe[1] == debe[2] else "?", debe[2]) or b != (debe[0], debe[1:]):
            mal.append(f"límite {(sh, ph, mh, sr, mr, propio, sm)}: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
    # capitulación: un susto en la semana 13 cuenta; en la 14, no
    sem = pd.date_range("2000-01-07", periods=420, freq="W-FRI")
    px = pd.Series([100 + k / 4 for k in range(380)] + [193.0 - 1.8 * k for k in range(40)], sem)
    mes = pd.date_range("2000-01-01", sem[-1], freq="MS")[:-2]
    ecy = pd.Series([1 + k / 40 for k in range(len(mes))], mes)
    for k, debe in ((13, True), (14, False)):
        vix = pd.Series([20 - q / 60 for q in range(420)], sem)
        vix.iloc[-k] = 45.0
        a, b = min(x for _, x in g.capitulacion_reciente(ecy, vix, px)) < 20, V.calcular(sem[-1], px, vix, None, None, ecy)["senales"][C]
        if (a, b) != (debe, debe):
            mal.append(f"capitulación hace {k} semanas: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
    return mal


def capitulacion(historias):
    mal, cta = [], [0, 0]
    for s in range(historias):
        S = random.Random(s)
        sem = pd.date_range("2000-01-07", periods=420, freq="W-FRI")
        px = pd.Series(100 * np.exp(np.cumsum([S.gauss(.001, .03) for _ in sem])), sem)
        vix = pd.Series([max(9, 20 + 12 * np.sin(k / 23 + s) + S.gauss(0, 4)) for k in range(len(sem))], sem)
        mes = pd.date_range("2000-01-01", sem[-1], freq="MS")[:-2]
        ecy = pd.Series([3 + 1.8 * np.sin(k / 9 + s) for k in range(len(mes))], mes)
        w = sem[-1]
        a = g.capitulacion_reciente(ecy, vix, px)
        r = V.calcular(w, px, vix, None, None, ecy)
        # a mano: el % de valores iguales o menores, con lo publicado cada viernes
        val = []
        for q in range(13):
            f = sem[-1 - q]
            es = [x for m, x in ecy.items() if q == 0 or m + pd.offsets.MonthEnd(1) + pd.Timedelta(days=31) <= f]
            ps, vs = [x for d, x in px.items() if d <= f], [x for d, x in vix.items() if d <= f]
            ds = [ps[k] / (sum(ps[k - 199:k + 1]) / 200) - 1 for k in range(199, len(ps))]
            pc = lambda xs: 100 * sum(y <= xs[-1] + 1e-15 for y in xs) / len(xs)
            val.append((100 - pc(es) + 100 - pc(vs) + pc(ds)) / 3)
        cta[min(val) < 20] += 1
        if abs(min(x for _, x in a) - min(val)) > 1e-6 or abs(r["minimo"] - min(val)) > 1e-6 or r["senales"][C] != (min(val) < 20) or abs(a[0][1] - val[0]) > 1e-6:
            mal.append(f"capitulación {s}: tendría que dar {min(val):.3f}; la web {min(x for _, x in a):.3f} y el segundo cálculo {r['minimo']}")
    return mal, cta


# Errores metidos a propósito: (qué, módulo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("no hay tope de 39", reglas, 's if any(sin.values()) else min(s, COMPRA - 1)', 's'),
    ("la sinergia vale con el 80 %", reglas, 'all(pts[q] == PESOS[q] for q in qs)', 'all(pts[q] >= PESOS[q] * .6 for q in qs)'),
    ("las dos sinergias suman como una", reglas, 'SINERGIA * sum(sin.values())', 'SINERGIA * any(sin.values())'),
    ("lo que falta cuenta como que no", reglas, 'con(lambda k: tope if k == RECUPERACION else True)', 'con(lambda k: 0)'),
    ("la recuperación empieza en el 70 %", reglas, 'ESCALONES = ((75, 5)', 'ESCALONES = ((70, 5)'),
    ("la capitulación vale 9", reglas, 'CAPITULACION: 15,', 'CAPITULACION: 9,'),
    ("el hundimiento cuenta 25 semanas", reglas, 'HUND_SEMANAS, RECUP_SESIONES, RECUP_SEMANAS, CAP_SEMANAS = 26,', 'HUND_SEMANAS, RECUP_SESIONES, RECUP_SEMANAS, CAP_SEMANAS = 25,'),
    ("la recuperación puede llegar 131 sesiones después", reglas, '= 26, 130, 8, 13', '= 26, 131, 8, 13'),
    ("la recuperación cuenta 9 semanas", reglas, '= 26, 130, 8, 13', '= 26, 130, 9, 13'),
    ("la capitulación cuenta 12 semanas", reglas, '= 26, 130, 8, 13', '= 26, 130, 8, 12'),
    ("otro hundimiento no anula la recuperación", g, 'vale = (k > fijo) &', 'vale = (k > -1) &'),
    ("sin hundimiento también hay recuperación", g, '& (k - previo <= reglas.RECUP_SESIONES)', ''),
    ("un día que falta no se tiene en cuenta", g, '.fillna(0.0), (d["m50"] + dif).fillna(100.0)', '.fillna(50.0), (d["m50"] + dif).fillna(50.0)'),
    ("el cálculo propio se da por exacto", g, 'AMPLITUD_MARGEN if f in propias else 0.0', '0.0'),
    ("la caída, desde el máximo de 200 sesiones", g, 'c.rolling(252).max()', 'c.rolling(200).max()'),
    ("la capitulación, con el ECY de hoy todas las semanas", g, 'ecy_m if q == 0 else ecy_m[sale <= w]', 'ecy_m'),
    ("segundo cálculo: 40 puntos sin sinergia", V, '(p if any(dos) else min(p, 39))', 'p'),
    ("segundo cálculo: otro hundimiento no anula", V, 'if not seguros or k >= seguros[-1]]', ']'),
    ("segundo cálculo: la capitulación, 12 semanas", V, 'for k in range(MEMORIA):', 'for k in range(12):'),
]


def todo(historias, corto=False):
    mal = bordes()
    if corto and mal:
        return mal
    mal += amplitud(historias)[0]
    if corto and mal:
        return mal
    mal += capitulacion(max(6, historias // 10))[0]
    return mal if corto and mal else mal + puntuacion()[0]


def averias():
    libres = []
    for que, mod, a, b in AVERIAS:
        src = open(mod.__file__, encoding="utf-8").read()
        if src.count(a) != 1:
            libres.append(f"{que} (el texto de la avería ya no está: hay que ponerla al día)")
            continue
        bueno = dict(mod.__dict__)
        try:
            if mod is g:                                             # el programa principal es largo: solo las funciones que cambian
                ini = max(src.rfind("\ndef ", 0, src.index(a)), 0)
                fin = src.find("\n\n\n", src.index(a))
                src2 = src[ini:fin].replace(a, b)
                exec(compile(src2, mod.__file__, "exec"), mod.__dict__)
            else:
                exec(compile(src.replace(a, b), mod.__file__, "exec"), mod.__dict__)
            if not todo(12, corto=True):
                libres.append(que)
        except Exception:  # noqa
            pass
        finally:
            mod.__dict__.clear()
            mod.__dict__.update(bueno)
    return libres


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    m1, n1 = puntuacion()
    m2, n2, vistos = amplitud(N)
    m3, cta = capitulacion(max(12, N // 8))
    mal = m1 + m2 + m3 + bordes()
    falta = {(h, r) for h in (True, False) for r in (0, 5, 10, 15)} | {(True, True), (True, False), (False, True)}
    mal += [f"no se ha probado {x}" for x in falta - vistos if x != (False, 15)] + ([] if min(cta) else ["la capitulación no se ha probado en los dos sentidos"])
    print(f"Puntuación: {n1} combinaciones; amplitud: {n2} viernes de {N} historias; capitulación: {sum(cta)}; fallos: {len(mal)}")
    for x in mal[:8]:
        print("  ·", x[:700])
    libres = averias()
    print(f"Averías metidas a propósito: {len(AVERIAS)}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
