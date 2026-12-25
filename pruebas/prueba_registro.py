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

FILA = {"venta1": "Venta por el aviso", "venta2": "Venta por el aviso", "fuerte": "Compra fuerte", "vuelta": "Vuelta a la indexación", "sube": "Paso de cada mes", "baja": "Paso de cada mes", "aportacion": "Aportación de 1.000 €"}
TIENE = dict(index=300000, tercio=50000, gamma=0, ga=100000, tendencia=100000, neutral=100000, oro=100000)


def manda(toca):
    """Las órdenes que hay que hacer: (fila, texto). El tope de Tercio es una comprobación, no una orden que se dé en una fecha."""
    return [(a, c) for a, b, c in toca if b == reglas.SI and a in FILA.values()]


def sentido(c):
    """¿Mete o saca dinero de la indexación?"""
    mete = re.search(r"\b[aA] la indexación", c) and "si no vendiste nada" not in c
    return "mete" if mete else "saca" if any(x in c for x in ("la indexación a ANTIFRÁGIL", "la indexación y pása", "indexación que quede, a ANTIFRÁGIL")) else None


def historias(n):
    yield ("reales", *P.reales())
    for s in range(n):
        yield (f"inventada {s}", *P.historia(random.Random(1000 + s), 260))


def prueba(n):
    mal, cuantas, lote = [], 0, []
    for nom, v, e, p, a, so in historias(n):
        est, reg, R = reglas.libreta_nueva()["estado"], [], random.Random(nom)
        for t in range(len(v)):
            c = P.suelo(e[t], p[t])
            est = reglas.avanzar(est, v[t], a[t], c, p[t], e[t], p[t], so[t])
            antes = json.dumps(reg)
            reg = registro.anotar(reg, est["historial"], v[t], e[t], p[t])
            nuevas = reg[len(json.loads(antes)):]
            if json.dumps(reg[:len(reg) - len(nuevas)]) != antes or registro.anotar(reg, est["historial"], v[t], e[t], p[t]) != reg and reg:
                mal.append(f"{nom} {v[t]}: el registro cambia lo ya apuntado o lo repite")
            for dias in (1, 4, 7):
                hoy = v[t] + dt.timedelta(days=dias)
                toca = P.web(reglas, est, v[t], e[t], p[t], p[t], c, a[t], so[t], dias=dias)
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
            viejas = [x for x in reg if x["tipo"] in ("sube", "baja", "venta1", "venta2", "vuelta", "fuerte") and x["dia"][:7] == f"{v[t]:%Y-%m}" and x["dia"] < f"{v[t]:%Y-%m-%d}"]
            if viejas and est["mes"]["mes"] == f"{v[t]:%Y-%m}" and (v[t] + dt.timedelta(days=1)).month == v[t].month and R.random() < 0.3:
                x = viejas[-1]
                k = registro.en_pie(x, reg, est, v[t], e[t], p[t], c, a[t], so[t])[0]
                M = simulador.datos(v[t] + dt.timedelta(days=1), v[t], e[t], p[t], p[t], c, a[t], "caro", est, [], so[t])
                lote.append({"M": M, "nom": f"{nom} {v[t]} {x['orden']}", "k": k, "tipo": x["tipo"], "x": TIENE,
                             "r": {"mes": "no", "venta": str(est["mes"]["previa"].get("partes", 0)), "vendido": 90000, "paso_van": "0"}})
        for x in reg:
            if registro.en_pie(x, reg, est, v[-1], None, p[-1], None, None, None)[0] is not None and x["dia"] != f"{v[-1]:%Y-%m-%d}":
                mal.append("sin datos dice si una orden sigue en pie")
                break
    sal = S.node(simulador.MOTOR, """var D=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify(D.map(function(d){var R=SIM.calcula(d.M,{x:d.x,r:d.r});
      if(!R.movs)return {falta:R.preguntas.filter(function(q){return q.falta;}).map(function(q){return q.id;})};
      var q={sube:/^Bolsa barata: paso/,baja:/^Bolsa muy cara: paso/,venta1:/aviso de venta/,venta2:/aviso de venta/,vuelta:/^Vuelta tras el aviso/,fuerte:/^Compra fuerte/}[d.tipo];
      return R.movs.some(function(m){return q.test(m.por)&&(d.tipo.indexOf('venta')<0||m.que.indexOf('Vende')===0);});})));""", lote)
    for d, x in zip(lote, sal):
        if x != d["k"]:
            mal.append(f"{d['nom']}: el registro dice {'en pie' if d['k'] else 'ya no'} y el simulador {x}")
    return mal, cuantas, len(lote), sum(1 for d in lote if not d["k"])


def fijo():
    """Lo apuntado no se toca."""
    mal, est, reg = [], reglas.libreta_nueva()["estado"], []
    for v, e, p, a, so in [("2027-02-05", 1.0, 0, False, True), ("2027-03-05", 1.0, 0, True, False), ("2027-03-12", 1.0, 0, False, True)]:
        est = reglas.avanzar(est, v, a, P.suelo(e, p), p, e, p, so)
        reg = registro.anotar(reg, est["historial"], v, e, p)
    fs = registro.filas(reg, est, "2027-03-12", 1.0, 0, False, False, True, None)
    dice = [(a, o, v, m) for a, o, _, _, _, v, m in fs]
    if dice != [("2027-03-05", "Aportación de 1.000 €: al bloque de ANTIFRÁGIL que menos pese", True, "es dinero nuevo; hoy iría a ANTIFRÁGIL"),
                ("2027-03-05", "Aviso de venta: vende la mitad de la indexación y pasa el dinero a ANTIFRÁGIL", False, "ya no hay aviso de venta"),
                ("2027-02-05", "Bolsa muy cara: 1/6 de la indexación a ANTIFRÁGIL (1.º de 6)", False, "después hubo una venta por el aviso: el ECY no cuenta")]:
        mal.append(f"caso del punto 2: {dice}")
    est2, reg2 = reglas.libreta_nueva()["estado"], []
    for v, e, p in [("2027-02-05", 2.0, 60), ("2027-03-05", 2.0, 10), ("2027-03-12", 1.0, 0)]:      # a mitad de la compra, la bolsa pasa a muy cara
        est2 = reglas.avanzar(est2, v, False, P.suelo(e, p), p, e, p, True)
        reg2 = registro.anotar(reg2, est2["historial"], v, e, p)
    ult = [x for x in reg2 if x["tipo"] == "fuerte"][-1]
    for e, bien in [(1.0, (False, "ahora la bolsa está muy cara")), (2.0, (True, "la compra sigue"))]:
        if ult["fecha"] != "2027-03-05" or registro.en_pie(ult, reg2, est2, "2027-03-12", e, 0, False, False, True) != bien:
            mal.append(f"compra fuerte a medias con ECY {e}: {ult}, {registro.en_pie(ult, reg2, est2, '2027-03-12', e, 0, False, False, True)}")
    otra = [[d, t, o.upper(), q] for d, t, o, q in est["historial"]] + [["2027-03-05", "vuelta", "UNA QUE NUNCA SE DIO", "2027-03-05"]]       # como si hubieran cambiado las reglas
    if registro.anotar(reg, otra, "2027-03-12", 1.0, 0) != reg:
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
    if len(viejas) < 15 or any(x["fecha"] > x["fin"] or x["fin"] >= "2026-12-04" for x in viejas):
        mal.append("la reconstrucción desde 1998 no sale")
    lib = {"entradas": [["2026-12-18", False, False, 0, 0.96, 0]], "inicio": {**reglas.INICIO, "gamma": {"fase": "normal"}, "adelantada": None}, "estado": {"de": "otra versión"}}
    with tempfile.TemporaryDirectory() as d:
        r = os.path.join(d, "estrategia.json")
        json.dump(lib, open(r, "w", encoding="utf-8"))
        l2, aviso = reglas.leer_libreta(r)
        if aviso or l2["entradas"] != [[*x, None] for x in lib["entradas"]] or registro.anotar([], l2["estado"]["historial"], "2026-12-25", 1, 0)[0]["fecha"] != "2026-12-04":
            mal.append("la libreta de la versión anterior no se pone al día")
    return mal


# Errores metidos a propósito: (qué, archivo, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("en pie con aviso de venta", registro, 'if vende:\n        return False, "ahora', 'if False:\n        return False, "ahora'),
    ("en pie aunque el ECY haya cambiado", registro, 'if sit != {"sube"', 'if False and sit != {"sube"'),
    ("en pie con el suelo completo", registro, 'if t == "baja" and freno:', "if False:"),
    ("la venta, en pie sin aviso", registro, '(True, "sigue el aviso de venta") if vende else', '(True, "sigue el aviso de venta") if True else'),
    ("la vuelta, en pie sin la media", registro, 'or not sobre:', 'or False:'),
    ("la compra fuerte, en pie sin señal", registro, 'if est["mes"]["fuerte"] == 1:', "if False:"),
    ("la compra fuerte, en pie con bolsa muy cara", registro, 'if sit == "bolsa muy cara":\n            return False, "ahora la bolsa', 'if False:\n            return False, "ahora la bolsa'),
    ("la compra fuerte sigue, en pie sin la media", registro, 'return (True, "la compra sigue") if sobre else', 'return (True, "la compra sigue") if True else'),
    ("la compra fuerte no se apunta", reglas, 'apunta("fuerte", ', '(lambda *z: None)("fuerte", '),
    ("una orden se manda más de una semana", reglas, "reciente = (hoy - d).days <= 7", "reciente = (hoy - d).days <= 40"),
    ("una orden no se apunta", reglas, 'apunta("vuelta", ', '(lambda *z: None)("vuelta", '),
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
