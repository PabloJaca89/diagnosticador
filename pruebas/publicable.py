"""Último paso antes de publicar un cambio del programa (comprobar-y-publicar.yml), cuando ya ha pasado todas las pruebas.

  python pruebas/publicable.py aprobar COMMIT    apunta en comprobado.json que ese es el programa bueno: la actualización diaria solo usa ese
  python pruebas/publicable.py ordenes           error si las órdenes de hoy cambian y el cambio no lo dice («[cambia órdenes]» en su mensaje)
  python pruebas/publicable.py pierde            error si la web rehecha pierde algo que la publicada tenía (entonces sale con la próxima actualización diaria)
  python pruebas/publicable.py fallo             apunta que las pruebas semanales han fallado (la web lo dice en el detector de fallos)
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys

FICHA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "comprobado.json")
git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True).stdout
publicado = lambda: git("show", "HEAD:docs/resumen.txt")


def rehecho():
    with open("docs/resumen.txt", encoding="utf-8") as f:
        return f.read()


def fallos(t):
    m = re.search(r"^DETECTOR DE FALLOS: (.*)$", t, re.M)
    if not m:
        return None
    return set() if m.group(1).startswith("todo en orden") else {re.sub(r"\d+", "N", x.split(": ")[0].strip()) for x in m.group(1).split(". ", 1)[1].split("; ")}


def ordenes(t):
    """{orden: qué manda}: el estado y la primera frase, sin las cifras que cambian solas."""
    b = re.search(r"QUÉ TOCA AHORA.*?(?=\nLO QUE DECIDE|\nPUNTUACIÓN)", t, re.S)
    out = {}
    for x in re.findall(r"^  · ([^:\n]+): ([^\n]*)$", b.group(0) if b else "", re.M):
        estado, _, resto = x[1].partition(". ")
        out[x[0]] = estado if estado == "NO" else f"{estado}. {resto.split('. ')[0]}"
    return out


def leer():
    try:
        with open(FICHA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa
        return {}


def escribir(d):
    with open(FICHA, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def hoy():
    from zoneinfo import ZoneInfo
    return f"{dt.datetime.now(ZoneInfo('Europe/Madrid')):%d-%m-%Y}"


if __name__ == "__main__":
    que = sys.argv[1]
    if que == "aprobar":
        escribir({"commit": sys.argv[2], "fecha": hoy()})
        print("Programa comprobado:", sys.argv[2])
    elif que == "fallo":
        escribir({**leer(), "fallo": hoy()})
    elif que == "ordenes":
        a, b = ordenes(publicado()), ordenes(rehecho())
        dif = [f"{k}: «{a.get(k, 'no salía')}» → «{b.get(k, 'ya no sale')}»" for k in dict.fromkeys([*a, *b]) if a.get(k) != b.get(k)]
        dicho = "[cambia órdenes]" in (git("log", "--format=%B", f"{leer().get('commit', 'no')}..HEAD") or git("log", "-1", "--format=%B"))      # desde el último programa comprobado
        print("Las órdenes de hoy no cambian." if not dif else "Cambian las órdenes de hoy:\n  · " + "\n  · ".join(dif))
        if dif and not dicho:
            sys.exit("El cambio no lo dice: si es a propósito, su mensaje tiene que llevar «[cambia órdenes]».")
        if not b:
            sys.exit("La web rehecha no tiene órdenes.")
    elif que == "pierde":
        a, b = fallos(publicado()), fallos(rehecho())
        if a is None or b is None or b - a:
            sys.exit(f"Se perdería: {sorted((b or set()) - (a or set())) or 'no se puede comprobar'}")
        print("La web rehecha no pierde nada.")
