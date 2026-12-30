"""¿SE VE BIEN LA PÁGINA? Abre en un navegador, en tamaño de móvil y de ordenador, todas las páginas de salida/ (las deja pruebas/escenarios.py; «hoy.html» es la que se va a publicar).

En cada una: sin errores del navegador, sin textos que se salgan de la pantalla, cada pestaña enseña lo suyo, la orden del mes y las demás del día están a la vista y enteras, y las tres tarjetas también,
cada marca de las tarjetas dice lo que es y su explicación se abre al pulsarla, la gráfica en base 100 sale en euros y con la letra legible, los botones de información abren, el simulador funciona, baja su PDF y no guarda ni envía nada, y nada de lo prohibido (que salga en buscadores, el nombre del autor). Uso: python pruebas/paginas.py [página…]
"""
import glob
import json
import math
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
          recuadro: [...document.querySelectorAll('.tb-o')].filter(visible).map(x => x.innerText.replace(/\\s+/g, ' ')).join(' '), sin: [...document.querySelectorAll('.toca')].filter(visible).map(x => x.innerText).join(' '),
          titular: Math.max(-1, ...[...document.querySelectorAll('.tb-t')].filter(visible).map(x => x.getBoundingClientRect().bottom + scrollY)),
          tarjetas: [...document.querySelectorAll('.tb-c')].filter(visible).map(x => x.querySelector('.tb-r').innerText.trim()),
          cortado: [...document.querySelectorAll('.tb-o *, .tb-c *')].filter(x => visible(x) && x.getBoundingClientRect().right > x.closest('.tb-o, .tb-c').getBoundingClientRect().right + 1).length,
          alto: (document.querySelector('.toca') || {getBoundingClientRect: () => ({top: 9999})}).getBoundingClientRect().top + scrollY,
          abiertas: [...document.querySelectorAll('section.pest')].filter(visible).map(s => s.id)};
}"""


def revisa(pg, ruta, ancho, toca, orden=None):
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
    junto = lambda t: re.sub(r"\s+", " ", t)
    if orden:                                                              # la del mes, en el recuadro grande; las demás, en la tabla de debajo
        mal += [f"en el recuadro no se lee «{z}»" for z in (orden["titular"], orden["porque"], orden["detalle"], orden["aclara"], (orden["luego"] or {}).get("aclara", ""), *((orden["hecha"]["orden"], orden["hecha"]["fecha"]) if orden["hecha"] else ()), *((orden["luego"]["fecha"],) if orden["luego"] else ()))
                if junto(z).strip().lower() not in x["recuadro"].lower()]
        if not 0 < x["titular"] < 800:
            mal.append(f"la orden del mes no se ve al abrir la página ({x['titular']:.0f} px)")
        if "hoy no se pueden enseñar" in pg.inner_text("body"):              # si fallan, se dice y no sale ninguna a medias
            if x["tarjetas"]:
                mal.append("dice que las tarjetas no se pueden enseñar y sale alguna")
        elif len(x["tarjetas"]) != 3 or not all(x["tarjetas"]):
            mal.append(f"no se ven las tres tarjetas: {x['tarjetas']}")
        toca = toca[1:]
    elif toca is not None:
        if "NO SE PUEDE DECIDIR HOY" not in x["sin"]:
            mal.append("no hay orden y la página no dice que hoy no se puede decidir")
        toca = []
    if x["cortado"]:
        mal.append(f"{x['cortado']} textos se salen de su tarjeta")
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


MARCAS = {"bien": ("✓", "bien"), "alarma": ("!", "ALARMA"), "bajo": ("✘", ""), "si": ("✓", ""), "no": ("✘", ""), "nd": ("?", "sin dato")}


def tarjetas(pg, ruta, caso):
    """Las marcas (petición del autor, 27-12-2026): una alarma apagada, ✓ «bien»; encendida, «ALARMA»; el S&P 500 bajo su media, ✘; sin dato, «?». Y cada línea de «¿Hay peligro?» se abre al pulsarla."""
    pg.goto("file://" + os.path.abspath(ruta))
    if "hoy no se pueden enseñar" in pg.inner_text("body") or not pg.query_selector(".tb-c"):
        return []
    mal = []
    for li in pg.query_selector_all(".tb-l > li"):
        clase, que, letra = li.get_attribute("class"), li.query_selector("b").text_content(), li.query_selector("i").text_content()
        palabra = li.query_selector("em").text_content() if li.query_selector("em") else ""
        if MARCAS.get(clase) != (letra, palabra):
            mal.append(f"«{que}» sale con {letra!r} {palabra!r}")
        buenas = ({"bajo", "nd"} if que.startswith("S&P 500 bajo") else {"bien"} if que.startswith("S&P 500 sobre") else {"bien", "alarma", "nd"} if que.startswith("Alarma d") else
                  {"no"} if que.startswith(("No se ha", "Hay alguna", "La Fed no")) else {"nd"} if que.startswith("¿") else {"si"})
        if clase not in buenas:
            mal.append(f"«{que}» lleva la marca de «{clase}»")
        if palabra == "ALARMA" and "0 de 3" in pg.inner_text(".tb-pie"):
            mal.append("una alarma sale encendida y la cuenta dice 0 de 3")
    if (caso or "").startswith("errores"):
        return mal
    lineas = pg.query_selector_all(".tb-c:nth-child(2) .tb-l > li")
    if len(lineas) != 4:
        mal.append(f"«¿Hay peligro?» tiene {len(lineas)} líneas y son 4")
    for li in lineas:
        que = li.query_selector("b").text_content()
        s = li.query_selector("summary")
        if s:
            s.click()
        if not s or len(li.query_selector(".tb-mas").inner_text()) < (60 if "nd" not in li.get_attribute("class") else 20):
            mal.append(f"al pulsar «{que}» no sale su explicación")
    for t in ("Qué miden y qué se ha comprobado", "Qué se ha comprobado", "Qué es cada situación y qué se ha comprobado"):
        if not any(x.text_content() == t for x in pg.query_selector_all(".tb-plega > summary")):
            mal.append(f"falta «{t}»")
    if "Fed" not in " ".join(x.text_content() for x in pg.query_selector_all(".tb-c:nth-child(3) summary")):
        mal.append("no sale la señal de la Fed")
    if "Dólar (DXY)" not in pg.text_content(".panel-s"):
        mal.append("no sale el dólar debajo de las tarjetas")
    y = pg.evaluate(VE)
    if y["cortado"] or y["ancho"] > y["ventana"] + 1:
        mal.append("una explicación se sale de su tarjeta")
    return mal


def base100(pg, ruta):
    """De entrada, en euros (si los hay), y la letra de la gráfica se lee: 11 px o más tal como se ve, sin salirse."""
    pg.goto("file://" + os.path.abspath(ruta))
    if not pg.query_selector(".b100-graf svg"):
        return []
    mal = []
    if pg.query_selector('input[name="b100-mon"]') and not (pg.is_checked('input[name="b100-mon"][value="eur"]') and pg.is_visible("#b100-nota-eur") and not pg.is_visible("#b100-nota-usd") and "en euros" in pg.inner_text(".b100-rank")):
        mal.append("la gráfica en base 100 no sale en euros de entrada")
    pg.evaluate("document.querySelectorAll('.fm').forEach(c => { c.checked = true; c.dispatchEvent(new Event('change')); })")
    pg.wait_for_timeout(80)
    letra, fuera = pg.evaluate("""() => { const s = document.querySelector('.b100-graf svg'), R = s.getBoundingClientRect(), k = R.width / s.viewBox.baseVal.width, t = [...s.querySelectorAll('text')];
      return [Math.min(...t.map(x => parseFloat(getComputedStyle(x).fontSize) * k)), t.filter(x => { const r = x.getBoundingClientRect(); return r.right > R.right + 1 || r.left < R.left - 1; }).map(x => x.textContent)]; }""")
    if letra < 11:
        mal.append(f"la letra de la gráfica en base 100 se ve a {letra:.1f} px")
    if fuera:
        mal.append(f"nombres cortados en la gráfica en base 100: {fuera[:4]}")
    return mal


def _pearson(a, b):
    """Escrita aparte: variaciones de cada semana en que los dos tienen dato esa semana y la anterior."""
    x = [(a[i] / a[i - 1], b[i] / b[i - 1]) for i in range(1, len(a)) if None not in (a[i], a[i - 1], b[i], b[i - 1])]
    n = len(x)
    if n < 20:
        return None
    ma, mb = sum(p for p, _ in x) / n, sum(q for _, q in x) / n
    return sum((p - ma) * (q - mb) for p, q in x) / math.sqrt(sum((p - ma) ** 2 for p, _ in x) * sum((q - mb) ** 2 for _, q in x))


def _redondeo(a, b):
    """Lo que puede separar la correlación de la web, hecha con los precios sin redondear, de la de aquí, hecha con los dos decimales de la gráfica (30-12-2026): cuatro veces lo normal, más el redondeo de la propia cifra.
    Con pocas semanas y un fondo que casi no se mueve pasaba de 0,012 aunque la web estuviera bien. Las cifras exactas se comprueban en escenarios.py (revisa_correlacion_exacta)."""
    r, suma = _pearson(a, b), 0
    for v in (a, b):
        for i, x in enumerate(v):
            if x is not None:
                v[i] = x + 0.005
                suma += (_pearson(a, b) - r) ** 2
                v[i] = x
    return 0.005 + 4 * math.sqrt(suma / 3)                             # un error de redondeo va de −0,005 a 0,005: su desviación típica es 0,005 / √3


def toda_la_historia(pg, D):
    """«Desde que hay datos»: solo se ofrece si los hay; cada rentabilidad es la de su primer a su último dato, se dice desde cuándo y el color la compara con la liquidez en esas fechas."""
    hay = bool(pg.query_selector('#b100-per option[value="todo"]'))
    if hay != bool(D.get("l")):
        return ["«Desde que hay datos» no corresponde a los datos"]
    mal = []
    for mon, ref in (("usd", D["ref"]), ("eur", D["refe"])) if hay else ():
        L = D["l"][mon]
        if not L["f"]:
            continue
        pg.check(f'input[name="b100-mon"][value="{mon}"]')
        pg.select_option("#b100-per", "todo")
        pg.wait_for_timeout(40)
        filas = pg.eval_on_selector_all(".b100-rank li", "l => l.map(x => [x.querySelector('b').textContent, x.querySelector('.v').textContent, x.querySelector('.v').className, (x.querySelector('.desde') || {}).textContent || ''])")
        if len(filas) != len(L["s"]) or not pg.query_selector(".b100-graf svg") or "NaN" in pg.inner_html(".b100-graf"):
            mal.append(f"toda la historia, {mon}: {len(filas)} filas para {len(L['s'])} series, o la gráfica está mal")
        for t, v, clase, desde in filas:
            con = [i for i, x in enumerate(L["s"][t]) if x is not None]
            gana, i0 = L["s"][t][con[-1]] / L["s"][t][con[0]], con[0]
            if abs(float(v.replace("−", "-").replace("%", "").replace("\u00a0", "").replace(",", ".")) - (gana - 1) * 100) > 0.06:
                mal.append(f"toda la historia, {mon}, {t}: dice {v} y sale {(gana - 1) * 100:.1f} %")
            a, m, d = L["f"][i0].split("-")
            if (desde != "") != (i0 > 0) or i0 and f"{d}-{m}-{a}" not in desde:
                mal.append(f"toda la historia, {mon}, {t}: no dice bien desde cuándo ({desde!r})")
            R = L["s"][ref]
            if t != ref and R[i0] is not None and ("mas" in clase) != (gana >= [x for x in R if x is not None][-1] / R[i0]):
                mal.append(f"toda la historia, {mon}, {t}: el color no es el de compararlo con la liquidez")
    return mal


PRESTADA = ({"DBMFE", "DBMF"}, "2025-04-28")        # DBMFE lleva la historia de DBMF antes de esa fecha: entre los dos solo cuenta lo de después (27-12-2026)


def correlaciones(pg, ruta):
    """La tabla de correlaciones dice lo mismo que se calcula aquí con lo que dibuja la gráfica, en cada periodo y moneda, y cabe en su sitio."""
    pg.goto("file://" + os.path.abspath(ruta))
    D = json.loads(pg.eval_on_selector("#b100-datos", "x => x.textContent") if pg.query_selector("#b100-datos") else "null")
    if not D or not pg.query_selector("#b100"):
        return []
    if not D.get("k"):
        return [] if "Sin dato hoy" in pg.inner_text(".b100-cor") else ["sin correlaciones y no lo dice"]
    mal, vistas = [], 0
    pg.evaluate("document.querySelectorAll('.fm').forEach(c => { c.checked = true; c.dispatchEvent(new Event('change')); })")
    for mon, serie in (("usd", D["s"]), ("eur", D["se"])):
        if not serie:
            continue
        pg.check(f'input[name="b100-mon"][value="{mon}"]')
        for per in ("24", "52", "156", "260"):
            pg.select_option("#b100-per", per)
            pg.wait_for_timeout(40)
            fin = -1 if D["prov"] else None                            # la semana en curso no cuenta
            corta = {t: v[:fin][-(int(per) + 1):] for t, v in serie.items()}
            celdas = pg.eval_on_selector_all(".b100-cor td[data-a]", "l => l.map(x => [x.dataset.a, x.dataset.b, x.textContent])")
            esperadas = len([t for t in serie if t not in (D["ref"], D["refe"]) and not (mon == "eur" and t == "FXE")])
            if len(celdas) != esperadas * (esperadas - 1):
                mal.append(f"correlaciones {mon} {per}: {len(celdas)} casillas para {esperadas} activos")
            for a, b, x in celdas:
                va, vb = corta[a], corta[b]
                if {a, b} == PRESTADA[0]:
                    n = sum(f >= PRESTADA[1] for f in D["f"][:fin][-(int(per) + 1):])
                    va, vb = va[-n:], vb[-n:]
                r = _pearson(va, vb)
                v = None if x == "—" else float(x.replace("−", "-").replace(",", "."))
                fino = min(y for t in (a, b) for y in corta[t] if y is not None) > 20      # con cifras muy pequeñas pesa el redondeo de la gráfica
                if (r is None) != (v is None) or r is not None and (abs(r - v) > (0.012 if fino else 0.05) and abs(r - v) > _redondeo(va, vb) or abs(v) > 1):
                    mal.append(f"correlación {mon} {per} semanas, {a} y {b}: la web dice {x} y sale {r}")
                vistas += 1
        if D.get("l") and D["l"][mon]["f"]:                            # toda la historia: la gráfica no lleva todas las semanas; aquí, que se pinta lo calculado (la cuenta, en escenarios.py)
            q = (D["k"].get(mon) or {}).get("todo")
            pg.select_option("#b100-per", "todo")
            pg.wait_for_timeout(40)
            celdas = pg.eval_on_selector_all(".b100-cor td[data-a]", "l => l.map(x => [x.dataset.a, x.dataset.b, x.textContent])")
            if not q or len(celdas) != len(q["m"]) * (len(q["m"]) - 1):
                mal.append(f"correlaciones {mon}, toda la historia: {len(celdas)} casillas")
            for a, b, x in celdas if q else ():
                r = q["m"][a].get(b, q["m"][b].get(a))
                if x != ("—" if r is None else f"{'+' if r > 0 else '−' if r < 0 else ''}{abs(r):.2f}".replace(".", ",")) or r is not None and abs(r) > 1:
                    mal.append(f"correlación {mon}, toda la historia, {a} y {b}: la web dice {x} y es {r}")
    if not vistas:
        mal.append("no se ve ninguna correlación")
    mal += toda_la_historia(pg, D)
    y = pg.evaluate(VE)
    if y["ancho"] > y["ventana"] + 1:
        mal.append("la tabla de correlaciones se sale de la pantalla")
    pg.evaluate("localStorage.clear()")
    return mal


def registro(pg, ruta, toca):
    """El registro de órdenes se abre, tiene sus filas, cabe en la pantalla y lleva la orden de esta semana."""
    pg.goto("file://" + os.path.abspath(ruta))
    if not pg.query_selector("#registro"):
        return [] if "hoy no se puede enseñar" in pg.inner_text("body") else ["no está el registro de órdenes ni lo dice"]
    pg.evaluate("document.querySelectorAll('#registro, #registro details').forEach(d => { d.open = true; })")
    t = re.sub(r"\s+", " ", pg.inner_text("#registro"))
    filas = len(pg.query_selector_all("#registro .reg-hoy tr"))
    mal = [f"el registro tiene {x!r}" for x in ("undefined", "nan", "None", "NaT") if x in t]
    if not filas and "Todavía ninguna" not in t:
        mal.append("el registro está vacío y no lo dice")
    if len(pg.query_selector_all("#registro .reg-antes tr")) == 1:
        mal.append("la reconstrucción está vacía")
    if toca and any(b == "SÍ" and a == "Orden del mes" for a, b, _ in toca) and "es la de esta semana" not in t:
        mal.append("la orden de esta semana no está en el registro")
    y = pg.evaluate(VE)
    if y["ancho"] > y["ventana"] + 1 or pg.evaluate("[...document.querySelectorAll('#registro .reg-caja')].some(x => x.scrollWidth > x.clientWidth + 1)"):
        mal.append("el registro no cabe en la pantalla")
    return mal


GUARDADO = """async () => ({local: Object.keys(localStorage).filter(k => k !== 'tema'), sesion: Object.keys(sessionStorage), galletas: document.cookie,
  bases: (indexedDB.databases ? (await indexedDB.databases()).map(d => d.name) : []), caches: (self.caches ? await caches.keys() : []), url: location.href})"""
LLENO = {"index": "20.000", "tercio": "30000", "gamma": "4.000,50", "ga": "9000", "tendencia": "8.000", "neutral": "12.000", "oro": "0"}


def simulador(pg, ruta, toca, vuelta):
    """Se rellena, contesta a lo que salga (vuelta 0: la primera opción; 1: la última), y se mira el resultado, el PDF y que no queda rastro."""
    mal, pide = [], []
    pg.goto("file://" + os.path.abspath(ruta))
    if not pg.query_selector("#sim"):
        return ["no está el simulador"]
    pg.click("#sim > summary")
    if toca and any(b == "NO SE PUEDE DECIDIR HOY" for _, b, _ in toca):
        return [] if "Hoy no se puede calcular" in pg.inner_text("#sim") and not pg.query_selector("#sim-ver") else ["faltan datos y el simulador calcula igual"]
    antes = pg.evaluate(GUARDADO)
    a3 = lambda q: pide.append(q.url[:80]) if not q.url.startswith(("blob:", "data:")) else None
    pg.on("request", a3)
    pg.click("#sim-ver")
    if "Escribe primero" not in pg.inner_text("#sim-e"):
        mal.append("vacío, no pide las cantidades")
    pg.fill("#sim-index", "12 mil")
    pg.click("#sim-ver")
    if "no entiendo" not in pg.inner_text("#sim-e") or pg.inner_text("#sim-r").strip():
        mal.append("calcula con una cantidad que no se entiende")
    for k, v in LLENO.items():
        pg.fill(f"#sim-{k}", v)
    pg.click("#sim-ver")
    if pg.query_selector("#sim-q select") and "Falta contestar" not in pg.inner_text("#sim-e"):
        mal.append("calcula sin contestar a las preguntas")
    contestado = []
    for _ in range(14):
        libres = pg.eval_on_selector_all("#sim-q select, #sim-q input", "l => l.filter(x => !x.value).map(x => [x.id, x.tagName, [...(x.options || [])].map(o => o.value).filter(Boolean)])")
        if not libres:
            break
        for i, que, ops in libres:
            if que == "SELECT":
                pg.select_option("#" + i, ops[-1 if vuelta else 0])
            else:
                pg.fill("#" + i, "18.000" if i.endswith("base") else "3.000")
            contestado.append(i)
    pg.click("#sim-ver")
    r = re.sub(r"\s+", " ", pg.inner_text("#sim-r"))
    if pg.inner_text("#sim-e").strip() or not all(x in r for x in ("Qué te toca ahora", "Cómo queda", "83.001 €", "Próxima revisión mensual")) or re.search("undefined|NaN|null|Infinity", r):
        return mal + [f"el simulador no da un resultado completo ({contestado}): {pg.inner_text('#sim-e')} {r[:200]}"]
    y = pg.evaluate(VE)
    if y["ancho"] > y["ventana"] + 1 or pg.evaluate("[...document.querySelectorAll('#sim *')].some(x => x.getBoundingClientRect().right > document.querySelector('#sim').getBoundingClientRect().right + 1)"):
        mal.append("el resultado del simulador se sale de su sitio")
    with pg.expect_download() as d:
        pg.click("#sim-pdf")
    if not re.fullmatch(r"simulador \d\d-\d\d-\d{4}\.pdf", d.value.suggested_filename):
        mal.append(f"el PDF se llama {d.value.suggested_filename}")
    pdf = PdfReader(d.value.path(), strict=True)
    plano = lambda t: re.sub(r"[\s\u00a0]+", "", t).replace("−", "-")
    t = plano("".join(p.extract_text() for p in pdf.pages))
    for x in pg.eval_on_selector_all("#sim-r li, #sim-r td, #sim-r h4", "l => l.map(x => x.textContent)"):
        trozos = re.split(r"(?<=\.) ", x)
        if any(plano(z) not in re.sub(r"\d+de\d+(?=\D|$)", "", t) and plano(z) not in t for z in trozos):
            mal.append(f"en el PDF falta «{x[:80]}»")
    if len(pdf.pages) > 3:
        mal.append(f"el PDF ocupa {len(pdf.pages)} páginas")
    pg.wait_for_timeout(100)
    if pg.evaluate(GUARDADO) != antes or antes["local"] or antes["sesion"] or antes["galletas"] or antes["bases"]:
        mal.append(f"el simulador deja algo guardado: {pg.evaluate(GUARDADO)}")
    if pide:
        mal.append(f"el simulador se conecta a {pide[:3]}")
    pg.fill("#sim-oro", "1")
    if pg.inner_text("#sim-r").strip():
        mal.append("al cambiar una cantidad se queda el resultado anterior")
    pg.remove_listener("request", a3)
    pg.reload()
    if any(pg.eval_on_selector_all("#sim input, #sim select", "l => l.map(x => x.value)")):
        mal.append("al recargar sigue lo escrito")
    return mal


def texto(ruta):
    t = open(ruta, encoding="utf-8").read()
    mal = []
    if not re.search(r'<meta name="robots" content="[^"]*noindex', t):
        mal.append("puede salir en buscadores (falta noindex)")
    if re.search(r"\bPablo\b", re.sub(r"(?i)pablojaca89", "", t)):
        mal.append("aparece el nombre del autor")
    if re.search(r"(?i)manual\.html|plan manual|diagnosticador#readme|guía para continuar", t):
        mal.append("enlaza el plan manual o la guía del proyecto: el autor no los quiere en la web")
    if "indexacion" in t.split('id="sim-datos"')[-1].split("</script>")[0]:
        mal.append("la página dice si el autor tiene indexación")
    prohibido = re.findall(r"localStorage|sessionStorage|indexedDB|cookie|fetch\(|XMLHttpRequest|sendBeacon|WebSocket|new Image", t.split('id="sim-datos"')[-1].split("</script>")[1] if 'id="sim-datos"' in t else "")
    if prohibido:
        mal.append(f"el simulador puede guardar o enviar: {sorted(set(prohibido))}")
    return mal


if __name__ == "__main__":
    rutas = sys.argv[1:] or sorted(x for x in glob.glob(os.path.join(RAIZ, "salida", "*.html")))
    if not rutas:
        sys.exit("No hay páginas en salida/: antes, python pruebas/escenarios.py situaciones")
    peor = 0
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pg = nav.new_page()
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:")) else r.abort())
        for ruta in rutas:
            j = ruta.replace(".html", ".json")
            hizo = json.load(open(j, encoding="utf-8")) if os.path.exists(j) else {}
            toca, orden = hizo.get("toca"), hizo.get("orden") if hizo.get("caso") != "errores_orden" else None
            mal = texto(ruta)
            for ancho in (390, 1100):
                try:
                    mal += [f"a {ancho} px: {x}" for x in revisa(pg, ruta, ancho, toca, orden)]
                    mal += [f"a {ancho} px: {x}" for x in tarjetas(pg, ruta, hizo.get("caso"))]
                    mal += [f"a {ancho} px: {x}" for x in base100(pg, ruta)]
                    mal += [f"a {ancho} px: {x}" for x in correlaciones(pg, ruta)]
                    mal += [f"a {ancho} px: {x}" for x in registro(pg, ruta, toca)]
                    mal += [f"a {ancho} px, simulador: {x}" for x in simulador(pg, ruta, toca, ancho > 1000)]
                except Exception as ex:  # noqa
                    mal.append(f"a {ancho} px: {type(ex).__name__}: {str(ex)[:200]}")
            print(f"{'BIEN' if not mal else 'MAL '} {os.path.basename(ruta)}", flush=True)
            for x in mal[:8]:
                print("     ·", x, flush=True)
            peor += bool(mal)
        nav.close()
    print(f"{len(rutas)} páginas, {peor} con fallos")
    sys.exit(1 if peor else 0)
