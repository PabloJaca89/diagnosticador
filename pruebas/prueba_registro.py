"""¿EL REGISTRO DE ÓRDENES DICE LO QUE SE HA ORDENADO? Sin consultas. Uso: python pruebas/prueba_registro.py [historias]   (necesita node)

1. Cada semana, las órdenes que manda «Qué toca ahora» y las que se apuntan son las mismas. Pasada su semana, una orden ya no se manda: queda en el registro.
2. Nunca hay a la vez dos órdenes contrarias (meter y sacar dinero de la indexación): el fallo que encontró la revisión del 22-12-2026 (punto 2).
3. Si una orden del mes no se hizo, «¿sigue en pie?» dice lo mismo que el simulador, que se escribió aparte.
4. Lo apuntado no cambia aunque cambien las reglas; repetir la actualización no lo repite; un registro dañado no se pisa.
"""
import csv
import datetime as dt
import json
import os
import random
import re
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import prueba_ordenes as P  # noqa
import prueba_simulador as S  # noqa
import reglas  # noqa
import registro  # noqa
import simulador  # noqa

FILA = {"peligro1": "Orden del mes", "peligro2": "Orden del mes", "burbuja": "Orden del mes", "muycara": "Orden del mes", "compra": "Orden del mes", "aportacion": "Aportación de 1.000 €"}
TIENE = dict(index=300000, tercio=50000, gamma=0, ga=100000, tendencia=100000, neutral=100000, oro=100000)


def manda(toca):
    """Las órdenes que hay que hacer: (fila, texto). El tope de Tercio es una comprobación, no una orden que se dé en una fecha."""
    return [(a, c) for a, b, c in toca if b == reglas.SI and a in FILA.values()]


def sentido(c):
    """¿Mete o saca dinero de la indexación?"""
    return "mete" if re.search(r"\b[aA] la indexación", c) else "saca" if re.match(r"(Vende|Pasa) .*ANTIFRÁGIL", c) else None


def historias(n):
    yield ("reales", *P.reales())
    for s in range(n):
        yield (f"inventada {s}", *P.historia(random.Random(1000 + s), 260))


def prueba(n):
    mal, cuantas, lote = [], 0, []
    for nom, v, dias_ in historias(n):
        est, reg, R = reglas.libreta_nueva()["estado"], [], random.Random(nom)
        for t in range(len(v)):
            d = dias_[t]._asdict()
            est = reglas.avanzar(est, v[t], d)
            antes = json.dumps(reg)
            reg = registro.anotar(reg, est["historial"], v[t], d["ecy"], d["cape"], 0)
            nuevas = reg[len(json.loads(antes)):]
            if json.dumps(reg[:len(reg) - len(nuevas)]) != antes or registro.anotar(reg, est["historial"], v[t], d["ecy"], d["cape"], 0) != reg and reg:
                mal.append(f"{nom} {v[t]}: el registro cambia lo ya apuntado o lo repite")
            for dias in (1, 4, 7):
                hoy = v[t] + dt.timedelta(days=dias)
                m = manda(P.web(reglas, est, v[t], d, dias=dias))
                if t and sorted(x for x, _ in m) != sorted(FILA[x["tipo"]] for x in nuevas) and not (hoy.month != v[t].month and hoy.day > 7):
                    mal.append(f"{nom}, {hoy}: manda {m} y se apunta {[x['orden'] for x in nuevas]}")
                s = {sentido(x) for _, x in m} - {None}
                if len(s) > 1:
                    mal.append(f"{nom}, {hoy}: órdenes contrarias a la vez: {m}")
            cuantas += len(nuevas)
            # ¿en pie? contra el simulador: una semana cualquiera, con lo del mes sin hacer
            viejas = [x for x in reg if x["dia"][:7] == f"{v[t]:%Y-%m}" and x["dia"] < f"{v[t]:%Y-%m-%d}"]
            if viejas and est["mes"]["mes"] == f"{v[t]:%Y-%m}" and (v[t] + dt.timedelta(days=1)).month == v[t].month and R.random() < 0.3:
                M = simulador.datos(v[t] + dt.timedelta(days=1), v[t], d, "caro", est, [])
                for x in viejas:
                    k, por = registro.en_pie(x, est, v[t], d)
                    lote.append({"M": M, "nom": f"{nom} {v[t]} {x['orden']}", "k": por.split("hoy iría a ")[1] if x["tipo"] == "aportacion" else k, "tipo": x["tipo"], "x": TIENE, "r": {"mes": "no"}})
        nada = dict.fromkeys(reglas.DATOS)
        for x in reg:
            if x["fecha"] == est["mes"]["viernes"] and x["dia"] != f"{v[-1]:%Y-%m-%d}" and (registro.en_pie(x, est, v[-1], nada)[0] if x["tipo"] != "aportacion" else None) is not None:
                mal.append(f"{nom}: sin datos dice si una orden sigue en pie: {x['orden']}")
    sal = S.node(simulador.MOTOR, """var D=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify(D.map(function(d){var R=SIM.calcula(d.M,{x:d.x,r:d.r});
      if(!R.movs)return {falta:R.preguntas.filter(function(q){return q.falta;}).map(function(q){return q.id;})};
      if(d.tipo==='aportacion'){var a=R.movs.filter(function(m){return m.que.indexOf('Aportación')===0;})[0];return !a?null:/a la indexación$/.test(a.que)?'la indexación':'ANTIFRÁGIL';}
      return R.movs.some(function(m){return m.que.indexOf(d.tipo.indexOf('peligro')===0?'Vende':'Pasa')===0&&m.que.indexOf('Tercio')<0;});})));""", lote)
    for d, x in zip(lote, sal):
        if x != d["k"]:
            mal.append(f"{d['nom']}: el registro dice {d['k']} y el simulador {x}")
    return mal, cuantas, len(lote), sum(1 for d in lote if d["k"] is False)


def fijo():
    """Lo apuntado no se toca, y unas cuantas situaciones contadas."""
    BU, PEL, IN = P.d(1.0, 38), P.d(1.0, 38, "bajo", "paro"), P.d(2.0, 28)
    mal, est, reg = [], reglas.libreta_nueva()["estado"], []
    for v, d in [("2027-02-05", BU), ("2027-03-05", PEL), ("2027-03-12", BU)]:
        est = reglas.avanzar(est, v, d)
        reg = registro.anotar(reg, est["historial"], v, d["ecy"], d["cape"], 0)
    dice = [(a, o, v, m) for a, o, _, _, _, v, m in registro.filas(reg, est, "2027-03-12", BU, None)]
    if dice != [("2027-03-05", "Aportación de 1.000 €: al bloque de ANTIFRÁGIL que menos pese", True, "es dinero nuevo; hoy iría a ANTIFRÁGIL"),
                ("2027-03-05", "Peligro: vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL, y pásala a ANTIFRÁGIL; si tienes esa cantidad o menos, véndela toda, con el PIAS (1.º de 2)", False,
                 "ahora la bolsa está en burbuja"),
                ("2027-02-05", "Burbuja: pasa un sexto de tus fondos de indexación a ANTIFRÁGIL (mes 1 de 6)", False, "vale lo de la última revisión")]:
        mal.append(f"situación contada: {dice}")
    if registro.en_pie(reg[0], est, "2027-03-12", PEL) != (False, "vale lo de la última revisión") or registro.en_pie(reg[1], est, "2027-03-12", PEL) != (True, "sigue el peligro"):
        mal.append("en pie: no manda la última revisión")
    if registro.en_pie(reg[1], est, "2027-03-12", {**BU, "bajo": None, "paro": None}) != (None, "hoy falta el paro (regla de Sahm) y la distancia del S&P 500 a su media de 40 semanas"):
        mal.append(f"en pie sin un dato: {registro.en_pie(reg[1], est, '2027-03-12', {**BU, 'bajo': None, 'paro': None})}")
    # una venta por peligro con la bolsa barata deja de estar en pie en cuanto hay suelo
    BAR = P.d(3.0, 25, "bajo", "paro", "curva")
    e1 = reglas.avanzar(reglas.libreta_nueva()["estado"], "2027-02-05", BAR)
    r1 = registro.anotar([], e1["historial"], "2027-02-05", BAR["ecy"], BAR["cape"], 0)
    e2 = reglas.avanzar(e1, "2027-02-12", {**BAR, "fase": "suelo"})
    if registro.en_pie(r1[0], e2, "2027-02-12", BAR) != (True, "sigue el peligro") or registro.en_pie(r1[0], e2, "2027-02-12", {**BAR, "fase": "suelo"}) != (False, "ahora toca comprar"):
        mal.append(f"venta por peligro con la bolsa barata y con suelo: {registro.en_pie(r1[0], e2, '2027-02-12', {**BAR, 'fase': 'suelo'})}")
    # la primera orden de la web, del 04-12-2026, se apuntó con el nombre de entonces («baja»): sigue siendo el primer sexto de la burbuja
    vieja = {"dia": "2026-12-18", "tipo": "baja", "orden": "Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)", "fecha": "2026-12-04", "ecy": 0.96, "punt": 0}
    with tempfile.TemporaryDirectory() as t:
        r = os.path.join(t, "estrategia.json")
        json.dump(P.VIEJA, open(r, "w", encoding="utf-8"))
        e0 = reglas.leer_libreta(r)[0]["estado"]
        for v, d, bien in (("2026-12-25", BU, (True, "la bolsa sigue en burbuja")), ("2026-12-25", IN, (False, "la bolsa ya no está en burbuja")), ("2027-01-01", BU, (False, "vale lo de la última revisión"))):
            e1 = reglas.avanzar(e0, v, d)
            if registro.en_pie(vieja, e1, v, d) != bien:
                mal.append(f"la primera orden de la web, el {v}: {registro.en_pie(vieja, e1, v, d)}")
        r2 = os.path.join(t, "ordenes.json")
        registro.guardar([vieja, *reg], r2)                                       # con y sin la columna del CAPE
        if registro.leer(r2) != [vieja, *reg] or registro.filas([vieja], e0, "2026-12-25", BU, None)[0][3] is not None or "None" in registro.html_registro(registro.filas([vieja], e0, "2026-12-25", BU, None), [], None):
            mal.append("no se lee bien una orden de antes del 25-12-2026")
    otra = [[d, t, o.upper(), q] for d, t, o, q in est["historial"]] + [["2027-03-05", "compra", "UNA QUE NUNCA SE DIO", "2027-03-05"]]       # como si hubieran cambiado las reglas
    if registro.anotar(reg, otra, "2027-03-12", 1.0, 38, 0) != reg:
        mal.append("al cambiar las reglas cambia lo que ya se había ordenado")
    with tempfile.TemporaryDirectory() as d:
        r = os.path.join(d, "ordenes.json")
        registro.guardar(reg, r)
        if registro.leer(r) != reg:
            mal.append("no se lee lo que se guardó")
        for roto in ("{", '{"ordenes": [{"dia": "2027-02-05"}]}', json.dumps({"ordenes": reg[::-1]})):
            open(r, "w", encoding="utf-8").write(roto)
            try:
                registro.leer(r)
                mal.append(f"un registro dañado se da por bueno: {roto[:40]}")
            except Exception:  # noqa
                pass
    # la reconstrucción desde 1998: cada mes con orden sale una vez, en su serie
    viejas = registro.antes("2026-12-04")
    v, dias = P.reales()
    est = reglas.libreta_nueva()["estado"]
    for x, d in zip(v, dias):
        if f"{x}" < "2026-12-04":
            est = reglas.avanzar(est, x, d._asdict())
    if sum(x["van"] for x in viejas) != sum(t != "aportacion" for _, t, _, _ in est["historial"]) or any(x["fecha"] > x["fin"] or x["fin"] >= "2026-12-04" for x in viejas):
        mal.append("la reconstrucción desde 1998 no sale")
    # y si desde 2008 cada suelo lo hubieran dado las dos señales, las compras de entonces serían de 2 meses; las de antes, de 3
    with tempfile.TemporaryDirectory() as t:
        r = os.path.join(t, "senales.csv")
        with open(registro.SENALES, encoding="utf-8") as g, open(r, "w", encoding="utf-8", newline="") as s:
            f = csv.DictReader(g)
            w = csv.DictWriter(s, f.fieldnames)
            w.writeheader()
            w.writerows({**x, "fase": "confirmado" if x["fase"] == "suelo" and x["viernes"] > "2008" else x["fase"]} for x in f)
        de_dos = [(x["fecha"], x["fin"], x["orden"]) for x in registro.antes("2026-12-04", r) if x["tipo"] == "compra"]
    c = lambda k, n: f"Compra: de ANTIFRÁGIL a la indexación ({k} de {n} meses)"
    if de_dos != [("2002-12-06", "2003-02-07", c(3, 3)), ("2009-01-02", "2009-02-06", c(2, 2)), ("2009-04-03", "2009-05-01", c(2, 2)), ("2020-05-01", "2020-06-05", c(2, 2)), ("2022-07-01", "2022-09-02", c(2, 2)), ("2022-11-04", "2022-12-02", c(2, 2))]:
        mal.append(f"las compras de 2 meses, en la reconstrucción: {de_dos}")
    return mal


# Errores metidos a propósito: (qué, archivo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("en pie lo de una revisión anterior", registro, 'if x["fecha"] != m["viernes"] or', "if"),
    ("en pie sin mirar los datos de hoy", registro, "return reglas.sigue(est, d)", 'return True, "sí"'),
    ("la aportación, siempre a ANTIFRÁGIL", registro, "if entra else 'ANTIFRÁGIL'", "if False else 'ANTIFRÁGIL'"),
    ("la primera orden de la web no se reconoce", registro, 'ANTIGUAS = {"baja": "burbuja"}', "ANTIGUAS = {}"),
    ("sin un dato dice que no", reglas, "if len(res) > 1:", "if False:"),
    ("una orden se manda más de una semana", reglas, '.days <= 7, prox', '.days <= 40, prox'),
    ("una orden no se apunta", reglas, "if hay_orden(m):\n        est[\"historial\"]", "if hay_orden(m) and m[\"que\"] != \"compra\":\n        est[\"historial\"]"),
    ("vuelve a apuntar las viejas", registro, "if (d == v or not ordenes) and", "if"),
    ("la reconstrucción pierde los meses de una serie", registro, 'u.update(fin=d, van=u["van"] + 1, de=_de(o))', 'u.update(fin=d, de=_de(o))'),
    ("la reconstrucción dice que todas las compras son de 3 meses", registro, 'x["van"], x["de"])', 'x["van"], 3)'),
]


def averias():
    libres = []
    for que, mod, a, b in AVERIAS:
        src = open(mod.__file__, encoding="utf-8").read()
        if src.count(a) != 1:
            libres.append(f"{que} (el texto de la avería ya no está: hay que ponerla al día)")
            continue
        bueno = dict(mod.__dict__)
        try:
            exec(compile(src.replace(a, b), mod.__file__, "exec"), mod.__dict__)
            if not prueba(12)[0] and not fijo():
                libres.append(que)
        except Exception:  # noqa
            pass
        finally:
            mod.__dict__.clear()
            mod.__dict__.update(bueno)
    return libres


if __name__ == "__main__":
    mal, n, s, no = prueba(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
    mal += fijo()
    print(f"Registro: {n} órdenes apuntadas y mandadas; {s} comparadas con el simulador ({no} ya no en pie); fallos: {len(mal)}")
    for x in mal[:10]:
        print("  ·", x[:500])
    libres = averias()
    print(f"Averías metidas a propósito: {len(AVERIAS)}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
