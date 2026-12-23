"""¿SE VE BIEN LA PÁGINA? Abre en un navegador, en tamaño de móvil y de ordenador, todas las páginas de salida/ (las deja pruebas/escenarios.py; «hoy.html» es la que se va a publicar).

En cada una: sin errores del navegador, sin textos que se salgan de la pantalla, cada pestaña enseña lo suyo, las órdenes del día están a la vista y enteras,
los botones de información abren, y nada de lo prohibido (que salga en buscadores, el nombre del autor). El plan manual cabe en una hoja por las dos caras. Uso: python pruebas/paginas.py [página…]
"""
import glob
import io
import json
import os
import re
import sys

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VE = """() => {
  const visible = x => { const r = x.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(x).visibility !== 'hidden'; };
  const filas = [...document.querySelectorAll('table.toca-t tr')];
  return {ancho: document.documentElement.scrollWidth, ventana: document.documentElement.clientWidth,
          ordenes: filas.filter(visible).map(f => f.innerText.replace(/\\s+/g, ' ').trim()),
          fuera: filas.filter(f => visible(f) && [...f.children].some(c => c.scrollWidth > c.clientWidth + 2)).length,
          toca: [...document.querySelectorAll('.toca h2')].some(visible),
          alto: (document.querySelector('.toca') || {getBoundingClientRect: () => ({top: 9999})}).getBoundingClientRect().top + scrollY,
          abiertas: [...document.querySelectorAll('section.pest')].filter(visible).map(s => s.id)};
}"""


def revisa(pg, ruta, ancho, toca):
    mal, errores = [], []
    a1 = lambda x: errores.append(str(x)[:200])
    a2 = lambda m: errores.append(m.text[:200]) if m.type == "error" and "ERR_" not in m.text else None        # sin red: las imágenes y enlaces de fuera no cuentan
    pg.on("pageerror", a1), pg.on("console", a2)
    pg.set_viewport_size({"width": ancho, "height": 900})
    pg.goto("file://" + os.path.abspath(ruta))
    pg.wait_for_timeout(150)
    x = pg.evaluate(VE)
    if not x["toca"]:
        mal.append("no se ve «Qué toca ahora»")
    if toca is not None and len(x["ordenes"]) != len(toca):
        mal.append(f"se ven {len(x['ordenes'])} órdenes de {len(toca)}")
    for a, b, c in toca or ():
        if not any(o.startswith(a) and b in o and re.sub(r"\s+", " ", c)[-40:] in o for o in x["ordenes"]):
            mal.append(f"no se ve entera la orden «{a}: {b}»")
    if x["fuera"]:
        mal.append(f"{x['fuera']} órdenes no caben en su sitio")
    if x["alto"] > 1500:
        mal.append(f"las órdenes empiezan demasiado abajo ({x['alto']:.0f} px)")
    pest = pg.eval_on_selector_all("nav button[data-t]", "b => b.map(x => x.dataset.t)")
    if len(pest) < 2:
        mal.append("faltan las pestañas")
    for t in pest:
        pg.click(f'nav button[data-t="{t}"]')
        pg.wait_for_timeout(40)
        y = pg.evaluate(VE)
        if y["abiertas"] != [t]:
            mal.append(f"la pestaña {t} enseña {y['abiertas']}")
        if y["ancho"] > y["ventana"] + 1:
            mal.append(f"la pestaña {t} se sale de la pantalla ({y['ancho']} px en {y['ventana']})")
    if pest:
        pg.click(f'nav button[data-t="{pest[0]}"]')
    pg.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
    y = pg.evaluate(VE)
    if y["ancho"] > y["ventana"] + 1:
        mal.append(f"con todo desplegado se sale de la pantalla ({y['ancho']} px en {y['ventana']})")
    b = pg.query_selector("section.activa button.info, section#t1 button.info")
    if b:
        antes = pg.evaluate("document.body.innerText.length")
        b.click()
        pg.wait_for_timeout(80)
        if pg.evaluate("document.body.innerText.length") <= antes:
            mal.append("el botón de información no abre nada")
    pg.remove_listener("pageerror", a1), pg.remove_listener("console", a2)
    return mal + [f"error del navegador: {x}" for x in sorted(set(errores))]


def manual(nav, ruta):
    """El plan para imprimir: una hoja por las dos caras, con una letra del ancho de la de Windows, el iPhone o Android (la de esta máquina es más ancha)
    y con sitio para dos líneas más."""
    pg = nav.new_page()
    pg.goto("file://" + os.path.abspath(ruta))
    pg.add_style_tag(content='body{font-family:"Liberation Sans",Arial,sans-serif !important}')
    pg.evaluate("() => { for (let k = 0; k < 2; k++) document.body.insertAdjacentHTML('beforeend', '<p>x</p>'); }")
    n = len(PdfReader(io.BytesIO(pg.pdf(format="A4", print_background=True))).pages)
    pg.close()
    return [] if n <= 2 else [f"ocupa {n} páginas: tiene que caber en una hoja por las dos caras"]


def texto(ruta):
    t = open(ruta, encoding="utf-8").read()
    mal = []
    if not re.search(r'<meta name="robots" content="[^"]*noindex', t):
        mal.append("puede salir en buscadores (falta noindex)")
    if re.search(r"\bPablo\b", re.sub(r"(?i)pablojaca89", "", t)):
        mal.append("aparece el nombre del autor")
    return mal


if __name__ == "__main__":
    rutas = sys.argv[1:] or sorted(x for x in glob.glob(os.path.join(RAIZ, "salida", "*.html")) if not x.endswith("_manual.html"))
    if not rutas:
        sys.exit("No hay páginas en salida/: antes, python pruebas/escenarios.py situaciones")
    peor = 0
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pg = nav.new_page()
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:")) else r.abort())
        for ruta in rutas:
            j = ruta.replace(".html", ".json")
            toca = json.load(open(j, encoding="utf-8"))["toca"] if os.path.exists(j) else None
            mal = texto(ruta)
            for ancho in (390, 1100):
                try:
                    mal += [f"a {ancho} px: {x}" for x in revisa(pg, ruta, ancho, toca)]
                except Exception as ex:  # noqa
                    mal.append(f"a {ancho} px: {type(ex).__name__}: {str(ex)[:200]}")
            print(f"{'BIEN' if not mal else 'MAL '} {os.path.basename(ruta)}", flush=True)
            for x in mal[:8]:
                print("     ·", x, flush=True)
            peor += bool(mal)
        for ruta in sorted(glob.glob(os.path.join(RAIZ, "salida", "*_manual.html"))) if not sys.argv[1:] else ():
            mal = texto(ruta) + manual(nav, ruta)
            print(f"{'BIEN' if not mal else 'MAL '} {os.path.basename(ruta)}" + "".join(f"\n     · {x}" for x in mal), flush=True)
            peor += bool(mal)
        nav.close()
    print(f"{len(rutas)} páginas, {peor} con fallos")
    sys.exit(1 if peor else 0)
