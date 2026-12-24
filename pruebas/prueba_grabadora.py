"""¿REHACER LA WEB PARTE DE LO MISMO QUE LA ACTUALIZACIÓN GRABADA? Sin consultas.

El 23-12-2026 la actualización creó un archivo nuevo en datos/ (el histórico de Tercio). Al rehacer la web, ese archivo seguía allí, el programa creía que ya lo tenía
de antes, pedía otra cosa que no estaba grabada y perdía el dato. Rehacer tiene que empezar con datos/, copias/ y privado/ exactamente como estaban al empezar a grabar.
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETAS = ("datos", "copias", "privado")


def corre(d, codigo, **entorno):
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {RAIZ!r})\nimport os, grabadora\n{codigo}"], cwd=d, capture_output=True, text=True,
                       env={**{k: v for k, v in os.environ.items() if k not in ("GRABAR", "REHACER")}, **entorno})
    if r.returncode:
        sys.exit("MAL: " + r.stderr[-600:])


def contenido(d):
    return {os.path.relpath(os.path.join(a, f), d): open(os.path.join(a, f), encoding="utf-8").read() for c in CARPETAS for a, _, fs in os.walk(os.path.join(d, c)) for f in fs}


with tempfile.TemporaryDirectory() as d:
    for c in CARPETAS:
        os.makedirs(os.path.join(d, c))
        with open(os.path.join(d, c, "viejo.csv"), "w", encoding="utf-8") as f:
            f.write("antes")
    inicio = contenido(d)
    corre(d, "\n".join(f"open('{c}/viejo.csv', 'w').write('cambiado'); open('{c}/nuevo.csv', 'w').write('creado hoy')" for c in CARPETAS)
          + "\nimport pandas as pd\ngrabadora.cerrar(pd.Timestamp.now(tz='UTC'))", GRABAR="1")
    if contenido(d) == inicio:
        sys.exit("MAL: la prueba no cambia nada")
    corre(d, "", REHACER="1")
    fin = contenido(d)
    if fin != inicio:
        sys.exit(f"MAL: al rehacer no se parte de lo mismo: {sorted(set(fin.items()) ^ set(inicio.items()))}")
print("Rehacer la web parte de lo mismo que la actualización grabada.")
