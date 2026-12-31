"""ENSAYO DE LA ACTUALIZACIÓN DIARIA (0 consultas). Los .yml de GitHub funcionan en cuanto llegan a main, sin red: aquí se ejecutan antes, uno a uno, los pasos
de actualizar.yml tal como están escritos, en una copia del repositorio que no sale de esta máquina y con lo que descargó la última actualización.

  1. Un día normal: se publica, con la libreta de órdenes, usando el programa comprobado y sin subir nada privado.
  2. Con un cambio sin comprobar en main (aquí, roto a propósito): se usa el último comprobado y la web lo dice.
  3. Un día en que el programa se para entero: la web queda como estaba, con el aviso rojo arriba.
  4. La comprobación histórica que se lanza a mano (comprobacion.yml): cuenta las mismas semanas con cada señal, y con peligro, que senales.csv. Las dos señales de
     consulta cuya fuente rehace cifras ya publicadas (RETOQUE, en escenarios.py), las mismas que el segundo cálculo con los datos de hoy.
"""
import copy
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import yaml

import escenarios
import prueba_ordenes
import simulacion

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sh(orden, cwd, env=None):
    return subprocess.run(["bash", "-e", "-o", "pipefail", "-c", orden], cwd=cwd, env=env, capture_output=True, text=True)


class Trabajo:
    """Lo justo de GitHub Actions para ejecutar los pasos «run» de un trabajo."""
    def __init__(self, pasos, cwd, entorno):
        self.pasos, self.cwd, self.entorno, self.mal, self.hechos, self.salidas, self.log = pasos, cwd, entorno, False, {}, {}, []

    def valor(self, expr):
        x = re.sub(r"steps\.(\w+)\.outputs\.(\w+)", lambda m: repr(self.salidas.get(m.group(1), {}).get(m.group(2), "")), expr)
        x = re.sub(r"steps\.(\w+)\.outcome", lambda m: repr(self.hechos.get(m.group(1), "skipped")), x)
        x = re.sub(r"github\.event\.inputs\.\w+", "''", x)
        x = re.sub(r"secrets\.\w+", "'sin-consultas'", x)
        x = x.replace("github.event_name", "'schedule'").replace("github.ref_name", "'main'").replace("github.run_id", "'1'")
        x = x.replace("failure()", str(self.mal)).replace("cancelled()", "False").replace("&&", " and ").replace("||", " or ")
        return eval(x, {"hashFiles": lambda p: "x" if os.path.exists(os.path.join(self.cwd, p)) else ""})  # noqa

    def texto(self, t):
        return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda m: str(self.valor(m.group(1))), str(t))

    def corre(self):
        for k, s in enumerate(self.pasos):
            nombre, cond = s.get("name", s.get("uses", str(k))), s.get("if", "")
            toca = bool(self.valor(cond)) if cond else True
            if not toca or self.mal and "failure()" not in cond:
                continue
            if "run" not in s:
                continue
            fout = os.path.join(self.cwd, "..", "salida_paso")
            open(fout, "w").close()
            env = {**self.entorno, **{a: self.texto(b) for a, b in (s.get("env") or {}).items()}, "GITHUB_OUTPUT": fout, "GRABAR": "0", "REHACER": "1"}
            r = sh(self.texto(s["run"]), self.cwd, env)
            self.log.append(f"{'bien' if r.returncode == 0 else 'MAL '} {nombre}")
            if r.returncode:
                self.log.append((r.stdout + r.stderr)[-900:])
            if s.get("id"):
                self.salidas[s["id"]] = dict(x.split("=", 1) for x in open(fout, encoding="utf-8").read().splitlines() if "=" in x)
                self.hechos[s["id"]] = "success" if r.returncode == 0 else "failure"
            if r.returncode and not s.get("continue-on-error"):
                self.mal = True


# Se ejecuta en la copia, con lo grabado: los viernes en que se cumple cada señal de RETOQUE según verificacion.py, con lo que se había publicado ese día, y los que no salen como en senales.csv pero estaban en el límite
SEGUNDA_CUENTA = """
import csv, datetime as dt, json, sys
sys.path[:0] = [".", "pruebas"]
import diagnosticador as g, escenarios as e
serie = lambda s: {d.date(): float(x) for d, x in g.fred(s).items()}
fred = {s: serie(s) for s in ("WALCL", "WTREGEN", "RRPONTSYD", "NFCI", "CPIAUCSL")}
fin = lambda d: dt.date(d.year + (d.month + 2) // 12, (d.month + 2) % 12 + 1, 1) - dt.timedelta(days=1)
z1 = [{d: (x, fin(d) + dt.timedelta(days=72)) for d, x in serie(s).items()} for s in ("BOGZ1FA563064100Q", "BOGZ1FA653064100Q")]
o = {k: {"si": [], "limite": []} for k in e.RETOQUE}
for y in csv.DictReader(open("pruebas/senales.csv", encoding="utf-8")):
    w = dt.date.fromisoformat(y["viernes"])
    etf, fondos = ({d: x for d, (x, sale) in s.items() if sale <= w} for s in z1)
    for k in o:
        q = dict(viernes=w, fred=fred, etf=etf, fondos=fondos)
        si = bool(e.segunda(k, **q))
        if si:
            o[k]["si"].append(y["viernes"])
        if si != (int(y[k]) > 0) and e.en_el_limite(k, **q):
            o[k]["limite"].append(y["viernes"])
print("CUENTA " + json.dumps(o))
"""


def segunda_cuenta(cwd, env):
    r = subprocess.run([sys.executable, "-c", SEGUNDA_CUENTA], cwd=cwd, env={**env, "GRABAR": "0", "REHACER": "1", "FRED_API_KEY": "sin-consultas"}, capture_output=True, text=True)
    m = re.search(r"^CUENTA (.*)$", r.stdout, re.M)
    if not m:
        raise RuntimeError("la segunda cuenta no ha salido: " + r.stderr[-400:])
    return json.loads(m.group(1))


def simuladas(d):
    """Las filas de senales.csv y hasta qué día se puede evaluar una señal: 3 años antes del último dato."""
    with open(os.path.join(RAIZ, "pruebas", "senales.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f)), f"{dt.date.fromisoformat(d['datos_hasta']) - dt.timedelta(weeks=156)}"


def semanas(d, otra):
    """Las semanas con cada señal, frente a las de la simulación. otra: segunda_cuenta."""
    filas, hasta = simuladas(d)
    cuenta = {n: k for k, n in escenarios.SENAL.items()}
    mal = [] if len([x for x in d["senales"] if x["nombre"] in cuenta]) == len(cuenta) else ["faltan señales en la comprobación histórica"]
    for x in d["senales"]:
        k = cuenta.get(x["nombre"])
        si = {y["viernes"] for y in filas if int(y[k]) > 0} if k else set()
        if k in otra:                         # su fuente rehace cifras ya publicadas: se cuenta con las de hoy, y de lo que dice senales.csv solo puede cambiar lo que estaba en el límite
            raras = sorted((set(otra[k]["si"]) ^ si) - set(otra[k]["limite"]))
            if raras:
                mal.append(f"{x['nombre']}: con los datos de hoy cambian semanas que no estaban en el límite: {raras[:5]}")
            si = set(otra[k]["si"])
        n = sum(f"{x['desde']}-01-01" <= v <= hasta for v in si)
        if k and hasta <= filas[-1]["viernes"] and n != x["semanas"]:
            mal.append(f"{x['nombre']}: la comprobación histórica cuenta {x['semanas']} semanas y {'el segundo cálculo' if k in otra else 'la simulación'} {n}")
    n = sum(simulacion.peligro(prueba_ordenes.del_dia(y)) for y in filas if y["viernes"] <= "2026-12-04")
    if d["semanas_peligro"] != n:
        mal.append(f"peligro: la comprobación histórica cuenta {d['semanas_peligro']} semanas y la simulación {n}")
    return mal


def revisa_semanas(d, otra):
    """semanas y, si todo cuadra, que se queja cuando tiene que hacerlo: con una semana de más en cada señal, y con una que cambia sin estar en el límite aunque las dos cuentas digan lo mismo."""
    mal, (filas, hasta) = semanas(d, otra), simuladas(d)
    if mal or hasta > filas[-1]["viernes"]:
        return mal
    for k, x in enumerate(d["senales"]):
        if x["nombre"] in escenarios.SENAL.values():
            z = copy.deepcopy(d)
            z["senales"][k]["semanas"] += 1
            if len(semanas(z, otra)) != 1:
                mal.append(f"la prueba no ve una semana de más en {x['nombre']}")
    for k in otra:
        z, o = copy.deepcopy(d), copy.deepcopy(otra)
        next(x for x in z["senales"] if x["nombre"] == escenarios.SENAL[k])["semanas"] -= 1
        o[k]["si"].remove(next(v for v in o[k]["si"] if v not in o[k]["limite"]))
        if len(semanas(z, o)) != 1:
            mal.append(f"la prueba no ve que en {escenarios.SENAL[k]} cambia una semana que no estaba en el límite")
    return mal


def dia(caso):
    """Ejecuta el día. Devuelve los fallos."""
    a_mano = caso == "comprobación histórica"
    with open(os.path.join(RAIZ, ".github", "workflows", "comprobacion.yml" if a_mano else "actualizar.yml"), encoding="utf-8") as f:
        pasos = next(iter(yaml.safe_load(f)["jobs"].values()))["steps"]
    mal = []
    with tempfile.TemporaryDirectory() as d:
        o, w = os.path.join(d, "origen.git"), os.path.join(d, "t", "repo")
        os.makedirs(os.path.join(d, "bin"))
        os.makedirs(w)
        with open(os.path.join(d, "bin", "date"), "w") as f:                 # siempre a las 07:30 de Madrid, sea cual sea la hora del ensayo
            f.write('#!/bin/bash\nexec /bin/date -d "$(/bin/date -u +%Y-%m-%d) 06:30 UTC" "$@"\n')
        os.chmod(os.path.join(d, "bin", "date"), 0o755)
        env = {**os.environ, "PATH": os.path.join(d, "bin") + ":" + os.environ["PATH"], "GIT_AUTHOR_NAME": "e", "GIT_AUTHOR_EMAIL": "e@e", "GIT_COMMITTER_NAME": "e", "GIT_COMMITTER_EMAIL": "e@e",
               "PYTHONHASHSEED": "0", "HOME": d}
        lista = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True).stdout.splitlines()
        for x in lista:
            if os.path.exists(os.path.join(RAIZ, x)):
                os.makedirs(os.path.dirname(os.path.join(w, x)) or w, exist_ok=True)
                shutil.copy(os.path.join(RAIZ, x), os.path.join(w, x))

        def g(orden):
            r = sh(orden, w, env)
            if r.returncode:
                raise RuntimeError(orden + ": " + r.stderr[-300:])
            return r.stdout.strip()
        g(f"git init -q --bare {o}; git -C {o} config uploadpack.allowAnySHA1InWant true; git init -q -b main; git remote add origin {o}")
        if caso == "programa que se para":
            with open(os.path.join(w, "diagnosticador.py"), "w", encoding="utf-8") as f:
                f.write("raise SystemExit(3)\n")
        with open(os.path.join(w, "docs", "programada.txt"), "w") as f:
            f.write("2000-01-01 hecha\n")
        with open(os.path.join(w, "docs", "comprobacion.json"), "w") as f:
            f.write('{"hecha": "2000-01-01 00:00"}')
        for x in ("estrategia.json", "estrategia_copia.json"):
            if os.path.exists(os.path.join(w, "datos", x)):
                os.remove(os.path.join(w, "datos", x))
        g("git add -A; git commit -qm programa")
        bueno = g("git rev-parse HEAD")
        with open(os.path.join(w, "pruebas", "comprobado.json"), "w") as f:
            json.dump({"commit": bueno, "fecha": "01-01-2027"}, f)
        if caso == "cambio sin comprobar":
            with open(os.path.join(w, "reglas.py"), "a") as f:
                f.write("\nCOMPRA = = 40\n")
        g("git add -A; git commit -qm main; git push -q -u origin main")
        antes = g("git show origin/main:docs/index.html | sha256sum")
        os.symlink(os.path.join(RAIZ, "grabacion"), os.path.join(w, "grabacion"))
        t = Trabajo(pasos, w, env)
        t.corre()
        g("git fetch -q origin")
        idx, txt, prog = (g(f"git show origin/main:docs/{x}") for x in ("index.html", "resumen.txt", "programada.txt"))
        subidos = g(f"git diff --name-only {bueno} origin/main").splitlines()
        if a_mano:
            hecha = json.loads(g("git show origin/main:docs/comprobacion.json"))["hecha"][:4]
            if t.mal or hecha == "2000":
                mal.append("no se ha hecho: " + " · ".join(t.log[-4:]))
            else:
                mal += revisa_semanas(json.loads(g("git show origin/main:docs/comprobacion.json")), segunda_cuenta(w, env))
            if [x for x in subidos if not x.startswith("docs/comprobacion.") and x != "pruebas/comprobado.json"]:
                mal.append(f"ha subido lo que no debía: {subidos}")
        elif caso == "programa que se para":
            if not t.mal:
                mal.append("el programa se ha parado y el trabajo dice que ha ido bien")
            if "HA FALLADO" not in idx or "HA FALLADO" not in txt:
                mal.append("la web no avisa de que la actualización ha fallado")
            if "intento" not in prog:
                mal.append("no queda apuntado el intento")
        else:
            if t.mal:
                mal.append("el trabajo ha fallado: " + " · ".join(t.log[-4:]))
            if "hecha" not in prog:
                mal.append("no queda apuntada como hecha")
            if "datos/estrategia.json" not in subidos:
                mal.append("no se ha guardado la libreta de órdenes")
            if "Qué toca ahora" not in idx or "HA FALLADO" in idx:
                mal.append("la web publicada no tiene las órdenes")
            if caso == "cambio sin comprobar" and "HAY UN CAMBIO POSTERIOR QUE NO LAS HA PASADO" not in txt:
                mal.append("la web no dice que hay un cambio sin comprobar")
            if caso == "día normal" and g("git show origin/main:docs/index.html | sha256sum") == antes:
                mal.append("la web no ha cambiado")
        raros = [x for x in subidos if not x.startswith(("docs/", "datos/")) and x not in ("pruebas/comprobado.json", "reglas.py")]
        raros += [x for x in subidos if re.search(r"privado/|grabacion|copias/|precios_tiingo|hy\.csv", x)]
        if raros:
            mal.append(f"ha subido lo que no debía: {raros[:6]}")
        if "reglas.py" in subidos and "COMPRA = = 40" not in g("git show origin/main:reglas.py"):
            mal.append("ha cambiado el programa de main")
        if os.environ.get("VER"):
            print("\n".join(t.log))
    return mal


if __name__ == "__main__":
    peor = 0
    for c in ("día normal", "cambio sin comprobar", "programa que se para", "comprobación histórica"):
        try:
            m = dia(c)
        except Exception as ex:  # noqa
            m = [f"{type(ex).__name__}: {str(ex)[:400]}"]
        print(f"{'BIEN' if not m else 'MAL '} {c}", flush=True)
        for x in m:
            print("     ·", x[:900], flush=True)
        peor += bool(m)
    sys.exit(1 if peor else 0)
