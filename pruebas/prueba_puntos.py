"""¿SUMAN BIEN LOS PUNTOS Y SE MIDEN BIEN EL HUNDIMIENTO Y LA RECUPERACIÓN? Sin consultas y con precios inventados. Uso: python pruebas/prueba_puntos.py [historias]

1. La puntuación: todas las combinaciones de señales (sí, no y sin dato), en reglas.py y en verificacion.py, frente a la tabla aprobada por el autor el 25-12-2026, escrita aquí a mano. Ni los puntos ni el suelo completo deciden ya nada (26-12-2026): la fase de la bolsa se prueba en prueba_suelo.py.
2. Hundimiento y recuperación: los dos cálculos de la web, frente a una cuenta día a día hecha aquí; con días que faltan y con días aproximados, frente a probar todos los valores que podrían tener.
3. Capitulación a largo en alguna de las 13 últimas semanas: con lo que se sabía cada viernes.
4. La señal de Zweig (solo consulta): frente a una cuenta hecha aquí desde el principio cada día, con días que faltan; y la lectura de la página de EODData.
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
import numpy as np  # noqa
import pandas as pd  # noqa
import diagnosticador as g  # noqa
import reglas  # noqa
import verificacion as V  # noqa

H, R, T, C = "Hundimiento de la bolsa", "Recuperación tras el hundimiento", "Tendencia (S&P 500 sobre su media de 40 semanas)", "Capitulación a largo"
OTRAS = ("Salidas de fondos (Fed)", "Precio cerca de su media de 200 semanas", "Estrés de crédito extremo", "Crédito girando a la baja desde un pico", "Liquidez", "VIX vuelve a contango")
ECYS = {-1.0: 0, 1.49: 0, 1.5: 10, 2.5: 10, 2.51: 15, 5.0: 15, 5.01: 50, 9.0: 50}              # ECY -> puntos


def tabla(v, h, r, t, c):
    """La tabla del autor, con los puntos del ECY ya puestos: (puntos, ¿suelo completo?)."""
    p = v + (15 if h else 0) + r + (20 if t or c else 0)
    if h and r == 15 and (t or c):
        return p, True
    return min(p, 59 if v == 50 else 49), False


def puntuacion():
    mal, n = [], 0
    if set(reglas.SUELO) != {H, R, T, C} or set(reglas.CONSULTA) != set(OTRAS) or sum(reglas.PESOS.values()) != 100:
        mal.append("las señales no son las de la tabla o no suman 100")
    abre = lambda x: (True, False) if x is None else (x,)
    for e, h, r, t, c in itertools.product((*ECYS, None), (True, False, None), (0, 15, None), (True, False, None), (True, False, None)):
        for techo in ((None,) if r is not None else (None, 0, 15)):
            res = [tabla(v, h_, r_, t_, c_) for v in ((ECYS[e],) if e is not None else (0, 10, 15, 50)) for h_ in abre(h) for t_ in abre(t) for c_ in abre(c)
                   for r_ in ((r,) if r is not None else [z for z in (0, 15) if z <= (15 if techo is None else techo)])]
            suelo = {x[1] for x in res}
            debe = (min(x[0] for x in res), max(x[0] for x in res), suelo.pop() if len(suelo) == 1 else None)
            for otras in (True, False, None):                       # las de consulta no cambian nada
                n += 1
                s = {H: h, R: r, T: t, C: c, **dict.fromkeys(OTRAS, otras)}
                a, b = reglas.puntuar(s, e, techo), V.puntuar(s, e, techo)
                a = (a["puntos"], a["maximo"], a["suelo"])
                if a != debe or b != debe:
                    mal.append(f"ECY {e}, {s}: tendría que dar {debe}; reglas.py da {a} y verificacion.py {b}")
                    if len(mal) > 3:
                        return mal, n
    return mal, n


def caidas(px):
    """Cada sesión, ¿está un 10 % o más por debajo del cierre más alto de 252 sesiones? None: no hay tantas."""
    return [None if k < 251 else p <= 0.9 * max(x for _, x in px[k - 251:k + 1]) + 1e-9 for k, (_, p) in enumerate(px)]


def dia_a_dia(m50, cae, viernes, desde=dt.date(1900, 1, 1)):
    """(¿hundimiento?, puntos de la recuperación), contado sesión a sesión con todos los datos. m50: [(día, valor)]; cae: lo de caidas(), de los mismos días. desde: solo cuentan las recuperaciones de después de ese día."""
    ult, puntos = None, []
    hund = False
    for k, (d, m) in enumerate(m50):
        if cae[k] is None or d > viernes:
            continue
        if m <= 20 and cae[k]:
            ult, puntos = k, []
            hund = hund or d > viernes - dt.timedelta(weeks=26)
        elif ult is not None and k - ult <= 130 and d > viernes - dt.timedelta(weeks=8) and d > desde:
            puntos.append(15 if m >= 85 else 0)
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
            # el panel, que confirma un suelo: la recuperación tiene que ser de después del viernes del cierre más bajo, y solo cuenta si es seguro
            m = w - dt.timedelta(weeks=S.randint(1, 10))
            debe = dia_a_dia(m50, cae, w, m) == (True, 15)
            x = g.panel_por_semana(ser(m50), set(), ser(px), [pd.Timestamp(m), pd.Timestamp(w)])
            a, b = (x(1, 0), bool(x.dudas)), V.hundimiento_y_recuperacion(m50, set(), px, w, m)
            vistos.add(("panel", debe))
            if a != (debe, False) or (b[0] is True and b[1][0] == 15) != debe:
                mal.append(f"historia {s}, panel del {w} con el mínimo el {m}: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
            # con tres días que faltan o son aproximados entre los últimos: lo que salga probando sus valores posibles
            u = [k for k, (d, _) in enumerate(m50) if d <= w]
            tres = sorted(S.sample(u[-(12 if S.random() < .5 else 175):], 3))
            propios = {m50[k][0] for k in tres if S.random() < .5}
            op = [[m50[k][1] + z for z in (-1.5, 0, 1.5)] + [q for q in (20, 85) if abs(q - m50[k][1]) <= 1.5] if m50[k][0] in propios else [0, 20, 50, 85, 100] for k in tres]
            res, confirma = set(), set()
            for xs in itertools.product(*op):
                otra = list(m50)
                for k, x in zip(tres, xs):
                    otra[k] = (m50[k][0], x)
                res.add(dia_a_dia(otra, cae, w))
                confirma.add(dia_a_dia(otra, cae, w, m) == (True, 15))
            quedan = [(d, x) for k, (d, x) in enumerate(m50) if k not in tres or d in propios]
            hs, rs = {x[0] for x in res}, {x[1] for x in res}
            debe = (hs.pop() if len(hs) == 1 else None, min(rs), max(rs))
            a, b = g.senales_amplitud(ser(quedan), {pd.Timestamp(x) for x in propios}, ser(px), pd.Timestamp(w)), V.hundimiento_y_recuperacion(quedan, propios, px, w)
            vistos.add((debe[0] is None, debe[1] != debe[2]))
            if (a["hundimiento"], a["techo"]) != (debe[0], debe[2]) or a["recuperacion"] != (debe[1] if debe[1] == debe[2] else None) or b != (debe[0], debe[1:]):
                mal.append(f"historia {s}, {w}, con días dudosos {[str(m50[k][0]) for k in tres]}: tendría que dar {debe}; la web da {a} y el segundo cálculo {b}")
            x = g.panel_por_semana(ser(quedan), {pd.Timestamp(x) for x in propios}, ser(px), [pd.Timestamp(m), pd.Timestamp(w)])
            a, b = x(1, 0), V.hundimiento_y_recuperacion(quedan, propios, px, w, m)
            vistos.add(("panel dudoso", len(confirma) > 1))
            if a != (confirma == {True}) or (b[0] is True and b[1][0] == 15) != a or len(confirma) > 1 and not x.dudas or confirma == {True} and x.dudas:
                mal.append(f"historia {s}, panel del {w} con el mínimo el {m} y días dudosos {[str(m50[k][0]) for k in tres]}: puede ser {confirma}; la web da {a} (dudas: {x.dudas}) y el segundo cálculo {b}")
            if len(mal) > 3:
                return mal, n, vistos
    return mal, n, vistos


def bordes():
    """Los límites, uno a uno: (qué, sesión del hundimiento, precio ese día, % de empresas, sesión de la recuperación, %, ¿cálculo propio?, sesión del precio más alto) -> (hundimiento, puntos, techo).
    Las sesiones, contadas desde el final: la 1 es el viernes con el que se decide."""
    dias, x = [], dt.date(2026, 12, 4)
    while len(dias) < 520:
        dias, x = ([x] + dias if x.weekday() < 5 else dias), x - dt.timedelta(days=1)
    casos = [((20, 90, 20, 5, 85, False, 60), (True, 15, 15)), ((20, 90, 20, 5, 84.99, False, 60), (True, 0, 0)), ((20, 90, 20, 5, 80, False, 60), (True, 0, 0)),
             ((20, 90.01, 20, 5, 85, False, 60), (False, 0, 0)), ((20, 90, 20.01, 5, 85, False, 60), (False, 0, 0)),
             ((130, 90, 20, 5, 85, False, 170), (True, 15, 15)), ((131, 90, 20, 5, 85, False, 170), (False, 15, 15)), ((131, 90, 20, 1, 85, False, 170), (False, 15, 15)), ((132, 90, 20, 1, 85, False, 170), (False, 0, 0)),
             ((60, 90, 20, 40, 85, False, 100), (True, 15, 15)), ((60, 90, 20, 41, 85, False, 100), (True, 0, 0)), ((20, 90, 20, 5, 86.5, True, 60), (True, 15, 15)), ((20, 90, 20, 5, 86.4, True, 60), (True, 0, 15)),
             ((20, 90, 20, 5, 83.5, True, 60), (True, 0, 15)), ((20, 90, 20, 5, 83.4, True, 60), (True, 0, 0)), ((20, 90, 20, 5, None, False, 60), (True, 0, 15)), ((20, 90, None, 5, 85, False, 60), (None, 0, 15)),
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


def zweig_a_mano(suben, dias, semilla):
    """(media, sesiones desde que saltó, sesiones que quedan) el último de los días, o None. suben: {día: %}. Cada tramo sin huecos, por su cuenta; un salto vale aunque después falte un día."""
    tramos, saltos, med = [], [], {}
    for k, d in enumerate(dias):
        if d in suben:
            if not tramos or tramos[-1][-1] != k - 1:
                tramos.append([])
            tramos[-1].append(k)
    for ks in tramos:
        seg = [suben[dias[k]] for k in ks]
        k0 = next((j for j, k in enumerate(ks) if dias[k] == semilla[0]), None)
        med = {}
        for j in range(len(seg)):
            if k0 is not None and j >= k0:
                b, desde = semilla[1], k0
            elif j >= 29:
                b, desde = sum(seg[:10]) / 10, 9
            else:
                continue
            n = j - desde                                                               # la media exponencial, con su fórmula cerrada
            med[ks[j]] = b * (9 / 11) ** n + sum(2 / 11 * (9 / 11) ** (n - q) * seg[desde + q] for q in range(1, n + 1))
        ultimo = -1
        for k in sorted(med):
            libres = [j for j in med if ultimo < j < k and med[j] < 40]
            if med[k] > 61.5 and libres and k - max(libres) <= 10:
                saltos.append(k)
                ultimo = k
        bajos = [j for j in med if med[j] < 40 and j > ultimo]
    hoy = len(dias) - 1
    hace = hoy - saltos[-1] if saltos and hoy - saltos[-1] <= 63 else None
    if hoy not in med:
        return (None, hace, None) if hace is not None else None
    return med[hoy], hace, 10 - (hoy - max(bajos)) if bajos and hoy - max(bajos) < 10 else None


def zweig(historias):
    mal, vistos = [], set()
    for s in range(historias):
        S = random.Random(s)
        dias = list(pd.bdate_range("2026-12-11", periods=S.randint(45, 170)))
        x, meta = [], 45
        for _ in dias:
            if S.random() < .12:
                meta = S.choice([22, 30, 38, 50, 60, 66, 75])
            x.append(min(99.0, max(1.0, meta + S.gauss(0, 5))))
        suben = dict(zip(dias, x))
        for d in S.sample(dias[1:], S.choice([0, 0, 1, 2])):
            del suben[d]
        semilla = (dias[S.choice([0, 0, 3])], 44.4) if S.random() < .7 else (pd.Timestamp("2000-01-03"), 44.4)
        ser = pd.Series(suben, dtype=float)
        for n in range(1, len(dias) + 1):
            hasta = dias[:n]
            debe = zweig_a_mano({d: v for d, v in suben.items() if d <= hasta[-1]}, hasta, semilla)
            z = g.senal_zweig(ser, hasta, semilla)                                      # la serie entera: lo posterior no puede influir
            a = None if z is None else (z["media"], n - 1 - hasta.index(z["salto"]) if z["salto"] is not None else None, z["quedan"])
            vistos.add("nada" if debe is None else "salto, y luego falta un día" if debe[0] is None else ("salto" if debe[1] is not None else "sin salto", "plazo" if debe[2] is not None else "sin plazo"))
            if (a is None) != (debe is None) or a is not None and ((a[0] is None) != (debe[0] is None) or a[0] is not None and abs(a[0] - debe[0]) > 1e-9 or a[1:] != debe[1:]) or z is not None and z["fecha"] != hasta[-1]:
                mal.append(f"Zweig, historia {s}, día {n}: tendría que dar {debe}; la web da {a}")
                break
    falta = {"nada", "salto, y luego falta un día", ("salto", "sin plazo"), ("salto", "plazo"), ("sin salto", "plazo"), ("sin salto", "sin plazo")} - vistos
    return mal + ([f"Zweig: no se ha probado {falta}"] if historias >= 40 and falta else []) + zweig_bordes() + zweig_pagina()


def zweig_bordes():
    """Los límites justos: la media va por donde se pide (de cada media sale el % de acciones que suben ese día)."""
    mal = []
    for que, medias, debe in (("salta a las 10 sesiones", [39.9] + [50] * 9 + [61.6], True), ("a las 11, no", [39.9] + [50] * 10 + [61.6], False), ("sin bajar del 40 %, no", [40.1] + [50] * 3 + [61.6], False),
                              ("con 61,4 %, no", [39.9] + [50] * 3 + [61.4], False), ("se enseña 63 sesiones", [39.9, 61.6] + [55] * 63, True), ("a las 64, ya no", [39.9, 61.6] + [55] * 64, False)):
        dias = list(pd.bdate_range("2026-12-11", periods=len(medias) + 1))
        m = [44.4] + medias
        x = pd.Series([50.0] + [m[k - 1] + (m[k] - m[k - 1]) * 5.5 for k in range(1, len(m))], dias)
        z = g.senal_zweig(x, dias)
        if z is None or (z["salto"] is not None) != debe or abs(z["media"] - m[-1]) > 1e-9:
            mal.append(f"Zweig, {que}: da {z}")
    return mal


def zweig_pagina():
    """La página de EODData inventada, con miles, y las que no valen: tienen que dar error, no un número."""
    dias = list(pd.bdate_range("2026-12-11", "2026-12-24"))
    def pagina(vals):
        return "<table>" + "".join(f"<tr><td>{d:%d %b %y}</td><td>1</td><td>{v:,}</td><td>1</td><td>{v:,}</td><td>0</td></tr>" for d, v in zip(dias, vals)) + "</table>"
    sube, baja = [918, 568, 343, 938, 1485, 1288, 1191, 987, 1227, 1421], [888, 1255, 1475, 879, 350, 530, 624, 818, 585, 390]
    mal, antes = [], (g.get, g.SESION_CERRADA)
    def lee(a, b, ult):
        g.get = lambda url, **k: type("R", (), {"text": pagina(a if "ADVN" in url else b)})()
        return g.zweig_eoddata(ult)
    try:
        g.SESION_CERRADA = True
        x = lee(sube, baja, dias[-1])["suben"]
        if [round(100 * a / (a + b), 2) for a, b in zip(sube, baja)] != list(x) or list(x.index) != dias:
            mal.append(f"Zweig: la página da {list(x)}")
        z = g.senal_zweig(x, dias)
        if z is None or round(z["media"], 1) != 60.8 or z["salto"] is not None or z["quedan"] != 3:        # comprobado a mano el 28-12-2026
            mal.append(f"Zweig: el 24-12-2026 tendría que dar 60,8 %, sin saltar y con 3 sesiones; da {z}")
        for que, a, b, ult in (("desfasada", sube, baja, dias[-1] + pd.Timedelta(days=4)), ("vacía", [], [], dias[-1]), ("con pocas acciones", [90] * 10, baja[:4] + [50] * 6, dias[-1])):
            try:
                mal.append(f"Zweig: una página {que} da {lee(a, b, ult)}")
            except RuntimeError:
                pass
    finally:
        g.get, g.SESION_CERRADA = antes
    return mal


# Errores metidos a propósito: (qué, módulo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("no hay tope sin el suelo completo", reglas, "suma if suelo else min(suma, COMPRA - 1 if pts[VALORACION] == VALOR[3] else NO_VENDER - 1)", "suma"),
    ("sin el suelo completo se llega a 59 con cualquier ECY", reglas, "COMPRA - 1 if pts[VALORACION] == VALOR[3] else NO_VENDER - 1", "COMPRA - 1"),
    ("el suelo no pide recuperación", reglas, "for k in (HUNDIMIENTO, RECUPERACION, CONFIRMACION))", "for k in (HUNDIMIENTO, CONFIRMACION))"),
    ("la confirmación pide las dos cosas", reglas, "if v[TENDENCIA] or v[CAPITULACION] else 0", "if v[TENDENCIA] and v[CAPITULACION] else 0"),
    ("lo que falta cuenta como que no", reglas, "con(False), con(True)", "con(False), con(False)"),
    ("la recuperación empieza en el 80 %", reglas, "ESCALONES = ((85, 15),)", "ESCALONES = ((80, 15),)"),
    ("la confirmación vale 15", reglas, "CONFIRMACION: 20}", "CONFIRMACION: 15}"),
    ("la bolsa barata vale 10", reglas, "VALOR = (0, 10, 15, 50)", "VALOR = (0, 10, 10, 50)"),
    ("la valoración vale 50 desde 4,5", reglas, "ECY_NO_VENDER = 60, 50, 5 ", "ECY_NO_VENDER = 60, 50, 4.5 "),
    ("muy barata con 5 justo", reglas, "return VALOR[3] if ecy > ECY_NO_VENDER", "return VALOR[3] if ecy >= ECY_NO_VENDER"),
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
    ("el panel cuenta una recuperación anterior al mínimo", g, "semanas[i], semanas[m])", "semanas[i])"),
    ("lo dudoso del panel se da por bueno", g, 'bool(a["hundimiento"] and a["recuperacion"] == reglas.ESCALONES[0][1])', 'bool(a["hundimiento"] is not False and a["techo"])'),
    ("lo dudoso del panel no se apunta", g, "mira.dudas.add((i, m))", "pass"),
    ("Zweig: la media pesa como la de 9 sesiones", g, "(x - media) * 2 / 11", "(x - media) * 2 / 10"),
    ("Zweig: 11 sesiones de plazo", g, "k - abre <= ZWEIG_PLAZO", "k - abre <= ZWEIG_PLAZO + 1"),
    ("Zweig: salta sin haber bajado del 40 %", g, "abre is not None and k - abre", "k - (abre or 0)"),
    ("Zweig: un día que falta se pasa por alto", g, "media, van, primeros, abre = None, 0, [], None\n            continue", "continue"),
    ("Zweig: se fía de la media antes de tiempo", g, "media is None or van < ZWEIG_ARRANQUE:\n            continue", "media is None:\n            continue"),
    ("Zweig: una página con pocas acciones vale", g, "(total < 1000)", "(total < 0)"),
    ("Zweig: una página desfasada vale", g, "ult_sesion is not None and df.index[-1] < ult_sesion", "False"),
    ("segundo cálculo: el panel cuenta una recuperación anterior al mínimo", V, "and (desde is None or px[z[0]][0] > desde)]", "]"),
    ("segundo cálculo: sin tope", V, "59 if v == 50 else 49)", "100)"),
    ("segundo cálculo: basta el hundimiento y la confirmación", V, "if h and c and x == 15:", "if h and c:"),
    ("segundo cálculo: lo que falta es que no", V, "{s.get(HUNDIMIENTO)} if s.get(HUNDIMIENTO) is not None else {True, False}", "{bool(s.get(HUNDIMIENTO))}"),
    ("segundo cálculo: muy barata desde 4", V, "[50] if ecy > 5 else", "[50] if ecy > 4 else"),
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
    if corto and mal:
        return mal
    mal += puntuacion()[0]
    return mal if corto and mal else mal + zweig(40)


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
    mal = m1 + m2 + m3 + bordes() + zweig(max(60, N // 2))
    falta = {(h, r) for h in (True, False) for r in (0, 15)} | {(True, True), (True, False), (False, True)} | {(x, y) for x in ("panel", "panel dudoso") for y in (True, False)}
    mal += [f"no se ha probado {x}" for x in falta - vistos if x != (False, 15)] + ([] if min(cta) else ["la capitulación no se ha probado en los dos sentidos"])
    print(f"Puntuación: {n1} combinaciones; amplitud: {n2} viernes de {N} historias; capitulación: {sum(cta)}; fallos: {len(mal)}")
    for x in mal[:8]:
        print("  ·", x[:700])
    libres = averias()
    print(f"Averías metidas a propósito: {len(AVERIAS)}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
