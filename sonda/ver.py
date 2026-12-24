"""Enseña en el registro cómo quedan la página y el resumen en unas cuantas situaciones. 0 consultas; nada que no salga en la web."""
import base64, re, subprocess, sys, os
from playwright.sync_api import sync_playwright
os.makedirs("salida", exist_ok=True)
for c in ("hoy", "compra_barata", "tope_39", "recuperacion_dudosa"):
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0,'pruebas'); import escenarios as E; print(E.en_su_carpeta('{c}')[1])"], capture_output=True, text=True); print("CASO", c, r.stdout[-300:], r.stderr[-300:])
    t = open(f"salida/{c}.txt", encoding="utf-8").read(); i = t.index("QUÉ TOCA AHORA"); print(t[i:i + (9000 if c != "hoy" else 5200)]); print("----------")
with sync_playwright() as p:
    b = p.chromium.launch()
    for ancho in (390, 1200):
        for c in ("hoy", "compra_barata"):
            pg = b.new_page(viewport={"width": ancho, "height": 900}); pg.goto("file://" + os.path.abspath(f"salida/{c}.html")); pg.wait_for_timeout(500)
            for s, n in ((".hoy.toca", "toca"), (".panel-s", "panel")):
                x = pg.query_selector(s).screenshot(type="jpeg", quality=45); print(f"IMG {c}_{ancho}_{n} " + base64.b64encode(x).decode())
            if c == "hoy":
                k = pg.evaluate("[...document.querySelectorAll('.panel-s [data-i], .panel-s .i, .panel-s button')].length"); print("botones de ayuda", k)
                q = pg.query_selector(".p-punt .i") or pg.query_selector(".p-punt button")
                if q: q.click(); pg.wait_for_timeout(300); x = pg.screenshot(type="jpeg", quality=45); print(f"IMG {c}_{ancho}_ayuda " + base64.b64encode(x).decode())
    b.close()
