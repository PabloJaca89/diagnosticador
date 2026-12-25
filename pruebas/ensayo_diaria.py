"""ENSAYO DE LA ACTUALIZACIÓN DIARIA (0 consultas). Los .yml de GitHub funcionan en cuanto llegan a main, sin red: aquí se ejecutan antes, uno a uno, los pasos
de actualizar.yml tal como están escritos, en una copia del repositorio que no sale de esta máquina y con lo que descargó la última actualización.

  1. Un día normal: se publica, con la libreta de órdenes, usando el programa comprobado y sin subir nada privado.
  2. Con un cambio sin comprobar en main (aquí, roto a propósito): se usa el último comprobado y la web lo dice.
  3. Un día en que el programa se para entero: la web queda como estaba, con el aviso rojo arriba.
  4. La comprobación histórica que se lanza a mano (comprobacion.yml): cuenta las mismas semanas con cada señal, y con peligro, que senales.csv.
"""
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


def semanas(d):
    """Las semanas con cada señal (hasta 3 años antes del último dato, que son las que se pueden evaluar), frente a las de la simulación."""
    with open(os.path.join(RAIZ, "pruebas", "senales.csv"), encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    hasta = f"{dt.date.fromisoformat(d['datos_hasta']) - dt.timedelta(weeks=156)}"
    cuenta = {n: k for k, n in escenarios.SENAL.items()}
    mal = [] if len([x for x in d["senales"] if x["nombre"] in cuenta]) == len(cuenta) else ["faltan señales en la comprobación histórica"]
    for x in d["senales"]:
        k = cuenta.get(x["nombre"])
        n = sum(int(y[k]) > 0 for y in filas if f"{x['desde']}-01-01" <= y["viernes"] <= hasta) if k else 0
        if k and hasta <= filas[-1]["viernes"] and n != x["semanas"]:
            mal.append(f"{x['nombre']}: la comprobación histórica cuenta {x['semanas']} semanas y la simulación {n}")
    n = sum(simulacion.peligro(prueba_ordenes.del_dia(y)) for y in filas if y["viernes"] <= "2026-12-04")
    if d["semanas_peligro"] != n:
        mal.append(f"peligro: la comprobación histórica cuenta {d['semanas_peligro']} semanas y la simulación {n}")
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
                mal += semanas(json.loads(g("git show origin/main:docs/comprobacion.json")))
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
