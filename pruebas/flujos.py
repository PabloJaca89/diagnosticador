"""¿Los trabajos automáticos de GitHub siguen siendo seguros? Se leen los .yml: si se rompe uno de estos puntos, el cambio no se aprueba."""
import glob
import os
import re
import sys

import yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mal, F = [], {}
for r in glob.glob(os.path.join(RAIZ, ".github", "workflows", "*.yml")):
    with open(r, encoding="utf-8") as f:
        t = f.read()
    try:
        F[os.path.basename(r)] = (yaml.safe_load(t), t)
    except Exception as ex:  # noqa
        mal.append(f"{os.path.basename(r)}: no se puede leer ({str(ex)[:100]})")
pasos = lambda y: [s for j in y["jobs"].values() for s in j["steps"]]
for n, (y, t) in F.items():
    for s in pasos(y):
        run = s.get("run", "")
        for x in re.findall(r"git add ([^\n;&|]*)", run):
            if x.strip() in ("-A", ".", "--all") or re.search(r"privado|grabacion|copias|\*", x):
                mal.append(f"{n}: «git add {x.strip()}» podría subir datos privados")
        if re.search(r"push .*(--force|-f\b)", run):
            mal.append(f"{n}: push forzado")
        if "upload-artifact" in str(s.get("uses", "")) and re.search(r"privado|grabacion|copias", str(s.get("with", ""))):
            mal.append(f"{n}: enseña datos privados")
    if "secrets." in t and n not in ("actualizar.yml", "comprobacion.yml"):
        mal.append(f"{n}: usa las claves de las fuentes")
d = F.get("actualizar.yml")
if not d:
    mal.append("no está actualizar.yml")
else:
    y, t = d
    nombres = [s.get("name", "") for s in pasos(y)]
    if y.get(True, y.get("on"))["schedule"] != [{"cron": "17 4-16 * * *"}]:
        mal.append("actualizar.yml: ha cambiado el horario")
    if y["concurrency"]["group"] != "actualizar":
        mal.append("actualizar.yml: ha cambiado la cola")
    try:
        if nombres.index("Traer el programa comprobado") > nombres.index("Ejecutar diagnosticador"):
            raise ValueError
    except ValueError:
        mal.append("actualizar.yml: no trae el programa comprobado antes de ejecutarlo")
    for s in pasos(y):
        for x in re.findall(r"^\s*(?:run: )?python3? (\S+\.py)", s.get("run", ""), re.M):
            if not x.startswith("../programa/"):
                mal.append(f"actualizar.yml: ejecuta {x}, que puede no estar comprobado")
p = F.get("comprobar-y-publicar.yml")
if not p or not {"ordenes", "web", "fallos"} <= set(p[0]["jobs"]["publicar"]["needs"]):
    mal.append("comprobar-y-publicar.yml: publicar no espera a todas las pruebas")
print("\n".join(f"  · {x}" for x in mal) or f"{len(F)} trabajos automáticos, sin problemas")
sys.exit(1 if mal else 0)
