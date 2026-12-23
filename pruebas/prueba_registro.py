"""¿EL REGISTRO DE ÓRDENES DICE LO QUE SE HA ORDENADO? Sin consultas. Uso: python pruebas/prueba_registro.py [historias]   (necesita node)

1. Cada semana, las órdenes que manda «Qué toca ahora» y las que se apuntan son las mismas. Pasada su semana, una orden ya no se manda: queda en el registro.
2. Nunca hay a la vez dos órdenes contrarias (meter y sacar dinero de la indexación): el fallo que encontró la revisión del 22-12-2026 (punto 2).
3. Si una orden del mes no se hizo, «¿sigue en pie?» dice lo mismo que el simulador, que se escribió aparte.
4. Lo apuntado no cambia aunque cambien las reglas; repetir la actualización no lo repite; un registro dañado no se pisa.
"""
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

FILA = {"venta1": "Venta por el aviso", "venta2": "Venta por el aviso", "recompra": "Recompra", "sube": "Paso de cada mes", "baja": "Paso de cada mes", "aportacion": "Aportación de 1.000 €",
        "adelanto": "Aportación de 1.000 €", "chollazo": "Gamma Global", "gamma": "Gamma Global"}
TIENE = dict(index=300000, tercio=50000, gamma=0, ga=100000, tendencia=100000, neutral=100000, oro=100000)


def manda(toca):
    """Las órdenes que hay que hacer: (fila, texto). El tope de Tercio es una comprobación, no una orden que se dé en una fecha."""
    return [(a, c) for a, b, c in toca if b == reglas.SI and a in FILA.values() or b == reglas.MIRA and a == "Gamma Global"]


def sentido(c):
    """¿Mete o saca dinero de la indexación?"""
    mete = re.search(r"\b[aA] la indexación", c) and "si no vendiste nada" not in c
    return "mete" if mete else "saca" if any(x in c for x in ("la indexación a ANTIFRÁGIL", "la indexación y pásala", "indexación que quede, a ANTIFRÁGIL", "pasa de la indexación")) else None


def historias(n):
    v, e, p, a = P.reales()
    yield "reales", v, e, p, a
    for s in range(n):
        yield (f"inventada {s}", *P.historia(random.Random(1000 + s), 260))


def prueba(n):
    mal, cuantas, lote = [], 0, []
    for nom, v, e, p, a in historias(n):
        est, reg, R = reglas.libreta_nueva()["estado"], [], random.Random(nom)
        for t in range(len(v)):
            c = p[t] >= 40
            est = reglas.avanzar(est, v[t], a[t], c, p[t], e[t], p[t])
            antes = json.dumps(reg)
            reg = registro.anotar(reg, est["historial"], v[t], e[t], p[t])
            nuevas = reg[len(json.loads(antes)):]
            if json.dumps(reg[:len(reg) - len(nuevas)]) != antes or registro.anotar(reg, est["historial"], v[t], e[t], p[t]) != reg and reg:
                mal.append(f"{nom} {v[t]}: el registro cambia lo ya apuntado o lo repite")
            for dias in (1, 4, 7):
                hoy = v[t] + dt.timedelta(days=dias)
                toca = P.web(reglas, est, v[t], e[t], p[t], p[t], c, a[t], dias=dias)
                m = manda(toca)
                if t and sorted(x for x, _ in m) != sorted(FILA[x["tipo"]] for x in nuevas) and not (hoy.month != v[t].month and hoy.day > 7):
                    mal.append(f"{nom}, {hoy}: manda {m} y se apunta {[x['orden'] for x in nuevas]}")
                s = {sentido(x) for _, x in m} - {None}
                if len(s) > 1:
                    mal.append(f"{nom}, {hoy}: órdenes contrarias a la vez: {m}")
                if any("hazlo ahora" in x[2] for x in toca):
                    mal.append(f"{nom}, {hoy}: manda hacer algo de otra semana")
            cuantas += len(nuevas)
            # ¿en pie? contra el simulador: una semana cualquiera, con lo del mes sin hacer
            viejas = [x for x in reg if x["tipo"] in ("sube", "baja") and x["dia"][:7] == f"{v[t]:%Y-%m}" and x["dia"] < f"{v[t]:%Y-%m-%d}"]
            if viejas and est["mes"]["mes"] == f"{v[t]:%Y-%m}" and (v[t] + dt.timedelta(days=1)).month == v[t].month and R.random() < 0.3:
                x = viejas[-1]
                k = registro.en_pie(x, reg, est, v[t], e[t], p[t], c, a[t])[0]
                M = simulador.datos(v[t] + dt.timedelta(days=1), v[t], e[t], p[t], p[t], c, a[t], "caro", est, [[P.fecha(v[t]), a[t], c, p[t], e[t], p[t]]], [])
                lote.append({"M": M, "nom": f"{nom} {v[t]} {x['orden']}", "k": k, "tipo": x["tipo"], "x": TIENE,
                             "r": {"mes": "no", "venta": "dos", "recompra": "1", "gamma": "ok", "debe": "no", "inicio": "no", "adelantada": "si", "paso_van": "0"}})
        for x in reg:
            if registro.en_pie(x, reg, est, v[-1], None, p[-1], None, None)[0] is not None and x["dia"] != f"{v[-1]:%Y-%m-%d}":
                mal.append("sin datos dice si una orden sigue en pie")
                break
    sal = S.node(simulador.MOTOR, """var D=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify(D.map(function(d){var R=SIM.calcula(d.M,{x:d.x,r:d.r});
      if(!R.movs)return {falta:R.preguntas.filter(function(q){return q.falta;}).map(function(q){return q.id;})};
      return R.movs.some(function(m){return m.por.indexOf(d.tipo==='sube'?'Bolsa barata: paso':'Bolsa muy cara: paso')===0;});})));""", lote)
    for d, x in zip(lote, sal):
        if x != d["k"]:
            mal.append(f"{d['nom']}: el registro dice {'en pie' if d['k'] else 'ya no'} y el simulador {x}")
    return mal, cuantas, len(lote), sum(1 for d in lote if not d["k"])


def fijo():
    """Lo apuntado no se toca."""
    mal, est, reg = [], reglas.libreta_nueva()["estado"], []
    for v, e, p, a in [("2027-02-05", 1.0, 0, False), ("2027-02-12", 1.0, 0, True), ("2027-02-19", 1.0, 0, False)]:
        est = reglas.avanzar(est, v, a, p >= 40, p, e, p)
        reg = registro.anotar(reg, est["historial"], v, e, p)
    fs = registro.filas(reg, est, "2027-02-19", 1.0, 0, False, False, None)
    dice = [(a, o, v, m) for a, o, _, _, _, v, m in fs]
    if dice != [("2027-02-12", "Vende la mitad de la indexación y pásala a ANTIFRÁGIL", False, "ya no hay aviso de venta"),
                ("2027-02-05", "Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)", False, "después saltó el aviso de venta: el ECY no cuenta")]:
        mal.append(f"caso del punto 2: {dice}")
    otra = [[d, t, o.upper(), q] for d, t, o, q in est["historial"]] + [["2027-02-12", "chollazo", "UNA QUE NUNCA SE DIO", "2027-02-12"]]       # como si hubieran cambiado las reglas
    if registro.anotar(reg, otra, "2027-02-19", 1.0, 0) != reg:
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
    viejas = registro.antes("2026-12-04")
    if len(viejas) < 40 or any(x["fecha"] > x["fin"] or x["fin"] >= "2026-12-04" for x in viejas):
        mal.append("la reconstrucción desde 1998 no sale")
    lib = {"entradas": [["2026-12-18", False, False, 0, 0.96, 0]], "inicio": {k: x for k, x in reglas.INICIO.items()}, "estado": {"de": "otra versión"}}
    with tempfile.TemporaryDirectory() as d:
        r = os.path.join(d, "estrategia.json")
        json.dump(lib, open(r, "w", encoding="utf-8"))
        l2, aviso = reglas.leer_libreta(r)
        if aviso or l2["entradas"] != lib["entradas"] or registro.anotar([], l2["estado"]["historial"], "2026-12-25", 1, 0)[0]["fecha"] != "2026-12-04":
            mal.append("la libreta de la versión anterior no se pone al día")
    return mal


# Errores metidos a propósito: (qué, archivo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("en pie con la indexación vendida", registro, 'if ve["fase"] != "normal":\n        return False', 'if False:\n        return False'),
    ("en pie aunque el ECY haya cambiado", registro, 'if t == "sube" and sit != "bolsa barata" or', 'if False or'),
    ("en pie con señal de compra", registro, 'if t in ("baja", "gamma") and compra:', "if False:"),
    ("la venta, en pie sin aviso", registro, 'return (True, "sigue el aviso de venta") if vende else', 'return (True, "sigue el aviso de venta") if True else'),
    ("una orden se manda más de una semana", reglas, "if (hoy - pd.Timestamp(d)).days <= 7:\n            return [SI", "if (hoy - pd.Timestamp(d)).days <= 40:\n            return [SI"),
    ("una orden no se apunta", reglas, 'apunta("venta2"', '(lambda *z: None)("venta2"'),
    ("vuelve a apuntar las viejas", registro, "if (d == v or not ordenes) and", "if"),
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
