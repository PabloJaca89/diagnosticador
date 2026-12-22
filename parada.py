"""Último recurso (22-12-2026): si la actualización del día se para entera, la web lo dice arriba del todo.

    python3 parada.py poner       pone el aviso en docs/index.html y docs/resumen.txt (los datos siguen siendo los de la última actualización)
    python3 parada.py conservar   al rehacer la web sin consultas: si la web publicada (la de git) lo llevaba, se vuelve a poner

Lo usan actualizar.yml y comprobar-y-publicar.yml. No necesita ninguna librería: funciona aunque falle la instalación. La siguiente actualización buena lo quita sola.
"""
import datetime as dt
import os
import re
import subprocess
import sys

WEB, TXT = os.path.join("docs", "index.html"), os.path.join("docs", "resumen.txt")
MARCA = "<!--PARADA-->"


def quitar(t):
    return re.sub(re.escape(MARCA) + r".*?" + re.escape(MARCA), "", t, flags=re.S)


def poner(aviso):
    with open(WEB, encoding="utf-8") as f:
        t = quitar(f.read())
    caja = f'{MARCA}<div style="background:#c0392b;color:#fff;padding:10px 14px;border-radius:8px;margin:0 0 10px"><b>✘ {aviso}</b></div>{MARCA}'
    n = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + caja, t, count=1)
    if n == t:
        raise SystemExit("No se encuentra dónde poner el aviso.")
    with open(WEB, "w", encoding="utf-8") as f:
        f.write(n)
    with open(TXT, encoding="utf-8") as f:
        r = re.sub(r"\A✘ [^\n]*\n", "", f.read())
    with open(TXT, "w", encoding="utf-8") as f:
        f.write(f"✘ {aviso}\n{r}")
    print(aviso)


def fecha_datos():
    with open(WEB, encoding="utf-8") as f:
        m = re.search(r'Actualizado <span class="fd">([^<]+)</span>', f.read())
    return m.group(1) if m else "la última actualización"


def hoy():
    try:
        from zoneinfo import ZoneInfo
        a = dt.datetime.now(ZoneInfo("Europe/Madrid"))
    except Exception:  # noqa
        a = dt.datetime.now(dt.timezone.utc)
    return f"{a:%d-%m-%Y}"


if __name__ == "__main__":
    if sys.argv[1] == "poner":
        poner(f"LA ACTUALIZACIÓN DEL {hoy()} HA FALLADO. Todo lo que ves es del {fecha_datos()}: no des ninguna orden con estos datos hasta que se actualice.")
    else:
        antes = subprocess.run(["git", "show", "HEAD:docs/resumen.txt"], capture_output=True, text=True).stdout
        m = re.match(r"✘ ([^\n]*)\n", antes)
        if m:
            poner(m.group(1))
