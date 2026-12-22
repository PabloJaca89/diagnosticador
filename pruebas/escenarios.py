"""LA WEB ENTERA, CON LOS DATOS GRABADOS DE LA ÚLTIMA ACTUALIZACIÓN (0 consultas), en situaciones distintas de la de hoy.

  python pruebas/escenarios.py situaciones      hace la web con los datos cambiados (aviso de venta, chollazo, datos que faltan, errores…)
  python pruebas/escenarios.py historia         hace la web «como si fuera» un sábado del pasado y compara lo que decide con pruebas/senales.csv
  python pruebas/escenarios.py CASO             uno solo
Las páginas quedan en salida/ para revisarlas con pruebas/paginas.py. Necesita la grabación (grabacion/) y REHACER=1.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
V_VENDIDA = {"fase": "vendida", "primera": -28, "segunda": 0, "hecha": None, "anulada": False}
# Los cambios se hacen en los datos de partida, así que pasan por los dos cálculos. «espera»: lo que la web tiene que decidir
C40 = {"flujos": -250, "liquidez": 1}                    # 29 + 12 puntos: siempre 40 o más
SITUACIONES = {
    "hoy": {},
    "aviso": {"sahm": 0.6, "spy": 0.8, "flujos": 100, "liquidez": 0, "espera": {"aviso": True}},
    "aviso_anulado": {"sahm": 0.6, "spy": 0.8, **C40, "espera": {"aviso": True, "compra": True}},
    "aviso_barata": {"sahm": 0.6, "spy": 0.8, "ecy": 3.0, "flujos": 100, "liquidez": 0, "espera": {"aviso": True, "ecy": 3.0}},
    "barata": {"ecy": 3.0, "sahm": 0.1, "espera": {"aviso": False, "ecy": 3.0}},
    "barata_compra": {"ecy": 3.0, "sahm": 0.1, **C40, "espera": {"compra": True, "ecy": 3.0}},
    "chollazo": {"ecy": 3.0, "sahm": 0.1, "credito": 1, **C40, "espera": {"compra": True, "chollazo": True}},
    "cara": {"ecy": 1.8, "sahm": 0.1, "espera": {"ecy": 1.8}},
    "sin_ecy": {"sin": "shiller,ecy_github,ecy_propio", "sahm": 0.1, "espera": {"ecy": None}},
    "sin_sahm": {"sin": "sahm", "spy": 0.8, "espera": {"aviso": None}},
    "sin_precio": {"sin": "precio spy", "sahm": 0.6, "espera": {"aviso": None}},
    "sin_dolar": {"sin": "dxy (índice", "espera": {"dolar": None}},
    "sin_flujos": {"sin": "fed z.1", "liquidez": 1, "spy": 0.8, "sahm": 0.6, "espera": {"aviso": True}},
    "vendida": {"sahm": 0.6, "spy": 0.8, "flujos": 100, "liquidez": 0, "venta": V_VENDIDA, "espera": {"aviso": True}},
    "vendida_compra": {"sahm": 0.1, **C40, "venta": V_VENDIDA, "espera": {"compra": True}},
    "recompra": {"ecy": 1.8, "sahm": 0.1, "venta": {"fase": "recompra", "tramos": [-28, 0, 28], "hechos": 1, "ultimo": -28}, "espera": {"ecy": 1.8}},
    "libreta_danada": {"libreta": "mala", "espera": {"sin_ordenes": True}},
    "libreta_copia": {"libreta": "copia", "espera": {"avisa": "Libreta de órdenes"}},
    "no_coincide": {"cambia_segundo": True, "espera": {"aviso": None, "avisa": "Aviso de venta"}},
    "sin_segundo": {"rompe": ["verificacion.calcular"], "espera": {"aviso": None, "ecy": None, "dolar": None, "avisa": "Segundo cálculo"}},
    "dato_imposible": {"vix": 450.0, "espera": {"avisa": "VIX: valor imposible"}},
    "errores": {"rompe": ["reglas.que_toca", "svg_medidor", "bloques.b_credito", "resumen_amplitud", "bloques.estado_html"], "espera": {"sin_ordenes": True}},
    "errores_2": {"rompe": ["detector_fallos", "reglas.leer_libreta", "estacionalidad", "dxy_regla", "puerta_comun"], "espera": {"sin_ordenes": True}},
}
# Sábados del pasado: crisis, suelos, avisos, recompras y años tranquilos
FECHAS = ["2003-01-03", "2003-04-04", "2006-06-02", "2008-05-09", "2008-06-20", "2008-10-10", "2009-04-17", "2009-06-26", "2010-05-21", "2011-08-05", "2013-06-07", "2016-02-12",
          "2018-12-21", "2020-03-13", "2020-05-15", "2020-06-12", "2022-06-17", "2022-10-14", "2025-04-04", "2026-11-27"]
SENAL = {"salidas": "Salidas de fondos (Fed)", "estres_extremo": "Estrés de crédito extremo", "media200": "Precio cerca de su media de 200 semanas", "credito_giro": "Crédito girando a la baja desde un pico",
         "liquidez": "Liquidez", "cap_largo": "Capitulación a largo", "vix_contango": "VIX vuelve a contango", "confirmacion": "Confirmación (S&P 500 sobre su media de 40 sem.)"}


def prepara(caso):
    """Carga el programa con los datos cambiados. Devuelve (programa, lo que se espera)."""
    fecha = caso if re.fullmatch(r"\d{4}-\d\d-\d\d", caso) else None
    C = {} if fecha else SITUACIONES[caso]
    if C.get("sin"):
        os.environ["PRUEBA_SIN"], os.environ["PRUEBA_SIN_COPIA"], os.environ["PRUEBA_SIN_SEGUNDA"] = C["sin"], "1", "" if "ecy_" in C["sin"] else "1"
    os.chdir(RAIZ)
    sys.path.insert(0, RAIZ)
    import pandas as pd
    import grabadora
    D = pd.Timestamp(fecha) if fecha else None
    if D is not None:
        grabadora.ahora = lambda: (D + pd.Timedelta(days=1, hours=8)).tz_localize("Europe/Madrid").tz_convert("UTC")
    import diagnosticador as g
    import reglas
    import verificacion

    def corta(nombre, a, x):
        """Lo que se sabía ese día: cada dato, desde que se publica."""
        if not isinstance(getattr(x, "index", None), pd.DatetimeIndex) or a[:1] == ("CPIAUCSL",):      # el IPC solo pasa el umbral de 2018 a dinero de cada fecha
            return x
        s = x.sort_index()
        i = s.index
        sale = (i + pd.offsets.QuarterEnd(0) + pd.Timedelta(days=72) if "Z.1" in nombre else i + pd.Timedelta(days=38) if a[:1] == ("SAHMREALTIME",) else
                i + pd.offsets.MonthEnd(0) + pd.Timedelta(days=31) if "Shiller" in nombre else i)
        s = s[sale <= D]
        return s if len(s) else None

    def cambia(nombre, a, x):
        if x is None or D is not None:
            return x
        sid = a[0] if a and isinstance(a[0], str) else ""
        if sid == "SAHMREALTIME" and "sahm" in C:
            x = x.copy()
            x.iloc[-1] = C["sahm"]
        if sid in ("BOGZ1FA653064100Q", "BOGZ1FA563064100Q") and "flujos" in C:
            x = x.copy()
            x.iloc[-1] = C["flujos"] * 2000
        if sid == "NFCI" and "liquidez" in C:
            x = x.copy()
            x.iloc[-1] = x.iloc[-20:].min() - 0.5 if C["liquidez"] else x.iloc[-20:].max() + 0.5
        if sid == "WALCL" and "liquidez" in C:
            x = x.copy()
            x.iloc[-3:] = x.iloc[-3:] * (1.3 if C["liquidez"] else 0.75)
        if sid == "BAA10Y" and C.get("credito"):                    # sube de golpe y empieza a bajar
            x = x.copy()
            f, base = x.index[-1], float(x.iloc[-300:].median())
            for k, m in ((70, 1.3), (63, 1.6), (56, 1.9), (49, 2.0), (42, 1.95), (35, 1.8), (28, 1.6), (21, 1.5), (14, 1.4), (7, 1.35)):
                x[x.index > f - pd.Timedelta(days=k)] = base * m
        if "Shiller" in nombre and "ecy" in C:
            x = x.copy()
            x.loc[x["ECY"].dropna().index[-1], "ECY"] = C["ecy"]
        if sid == "VIX" and "vix" in C:
            x = x.copy()
            x.iloc[-8:] = C["vix"]
        if nombre.startswith("Precio SPY") and "spy" in C:
            x = x.copy()
            x[x.index > x.index[-1] - pd.Timedelta(days=9)] *= C["spy"]
        return x
    _seguro = g.seguro

    def seguro(nombre, fn, *a, **k):
        x = _seguro(nombre, fn, *a, **k)
        return corta(nombre, a, x) if D is not None and x is not None else cambia(nombre, a, x)
    g.seguro = seguro

    class Precios(dict):                                            # los cierres sin ajustar de cada fondo
        def __setitem__(self, t, s):
            super().__setitem__(t, s[s.index <= D] if D is not None else s)
    g.BRUTO = Precios()
    if "precio" in C.get("sin", ""):                                # tampoco la copia de los precios
        _copia = g.copia_precios_leer
        g.copia_precios_leer = lambda: {t: x for t, x in _copia().items() if t != "SPY"}
    if D is not None:
        g.al_archivo = lambda k, n, s: s                            # el archivo propio llega hasta hoy
    for r_ in C.get("rompe", ()):
        def _roto(*a, _n=r_, **k):
            raise ValueError("fallo provocado en " + _n)
        m_, n_ = r_.split(".") if "." in r_ else (None, r_)
        setattr(getattr(g, m_) if m_ else g, n_, _roto)
    if C.get("cambia_segundo"):
        _cal = verificacion.calcular

        def otro(*a, **k):
            r = _cal(*a, **k)
            r["aviso"] = not r["aviso"]
            return r
        verificacion.calcular = otro
    ruta = "datos/estrategia.json"
    os.makedirs("datos", exist_ok=True)
    for x in (ruta, ruta.replace(".json", "_copia.json")):
        if os.path.exists(x):
            os.remove(x)
    v = g.ULTIMO_VIERNES
    if "venta" in C or C.get("libreta") == "copia":
        d = lambda x: f"{v + pd.Timedelta(days=x):%Y-%m-%d}"
        ve = {k: d(x) if isinstance(x, int) and not isinstance(x, bool) and k != "hechos" else [d(y) for y in x] if isinstance(x, list) else x for k, x in C.get("venta", {"fase": "normal"}).items()}
        lib = reglas.libreta_nueva(True)
        lib["inicio"] = lib["estado"] = {**lib["estado"], "semana": d(-7), "venta": ve}
        reglas.guardar_libreta(ruta if "venta" in C else ruta.replace(".json", "_copia.json"), lib)
    if C.get("libreta"):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write('{"entradas": [["2026-12-18", false, fal')
    return g, C.get("espera", {}), fecha


def revisa(g, caso, espera, fecha):
    """Lo que ha decidido la web, frente a lo que se espera y frente a las reglas aplicadas aparte. Devuelve los fallos."""
    import reglas
    R, mal = g.RESULTADO, []
    idx, txt = open("docs/index.html", encoding="utf-8").read(), open("docs/resumen.txt", encoding="utf-8").read()
    import html
    plano = html.unescape(re.sub(r"<[^>]+>", "", idx))
    for a, b, c in R["toca"]:                                         # las órdenes están en la página y en el texto, enteras
        if c not in plano or f"{a}: {b}" not in txt or c not in txt:
            mal.append(f"la orden «{a}: {b}» no está entera en la página o en el texto")
    if espera.get("sin_ordenes"):
        if any(b != reglas.FALTA for _, b, _ in R["toca"]):
            mal.append(f"tendría que decir que no se puede decidir y dice {R['toca']}")
    else:                                                             # las mismas órdenes que salen de aplicar las reglas al segundo cálculo
        V = R["verif"]
        if caso not in ("no_coincide", "sin_segundo"):
            for k, a, b in (("ECY", R["ecy"], V.get("ecy")), ("aviso", R["aviso"], V.get("aviso")), ("puntos", R["punt"], V.get("puntos")), ("puntos máximos", R["punt_max"], V.get("puntos_max")),
                            ("dólar", R["dolar"], V.get("dolar"))):
                if a != b and not (isinstance(a, float) and b is not None and abs(a - b) < 1e-6):
                    mal.append(f"{k}: la web da {a} y el segundo cálculo {b}")
            if g.NO_COINCIDE and "avisa" not in espera:
                mal.append(f"no coinciden los dos cálculos: {g.NO_COINCIDE}")
        toca = reglas.que_toca(R["hoy"], R["viernes"], R["ecy"], R["punt"], R["punt_max"], R["compra"], R["falta_c"], R["aviso"], R["falta_av"], R["sahm"], R["dist"], R["dolar"], R["estado"], R["corto"])
        if toca != R["toca"]:
            mal.append("las órdenes de la página no son las de las reglas")
    for k, x in espera.items():
        if k == "avisa":
            if x not in txt.split("DETECTOR DE FALLOS", 1)[-1]:
                mal.append(f"el detector de fallos no avisa de «{x}»")
        elif k == "chollazo":
            if not any(a == "Gamma Global" and b == "SÍ" for a, b, _ in R["toca"]):
                mal.append("no da la orden del chollazo")
        elif k != "sin_ordenes" and R.get(k) != x:
            mal.append(f"{k}: se esperaba {x} y la web decide {R.get(k)}")
    if fecha:
        with open(os.path.join(AQUI, "senales.csv"), encoding="utf-8") as f:
            s = next(x for x in csv.DictReader(f) if x["viernes"] == fecha)
        av = float(s["sahm"]) >= 0.5 and s["bajo40"] == "1"
        for k, a, b in [("aviso", R["aviso"], av), ("puntos", R["punt"], int(s["puntos"])), ("ECY", round(R["ecy"] or -99, 4), float(s["ecy"]))] + [(n, R["senales"].get(n), s[k] == "1") for k, n in SENAL.items()]:
            if a is None and b is False:                             # esa serie aún no existía
                continue
            if a != b:
                mal.append(f"{k}: la web decide {a} y la simulación {b}")
    if not espera.get("sin_ordenes") and caso not in ("sin_segundo",) and [x for x in g.PARTES_ROTAS] and not fecha:
        mal.append(f"partes con error: {g.PARTES_ROTAS[:3]}")
    if re.search(r"\bnan\b|\bNone\b|\bNaT\b", re.sub(r"<(script|style)\b.*?</\1>", " ", idx, flags=re.S)):
        mal.append("la página enseña un dato vacío (nan o None)")
    return mal


def uno(caso):
    g, espera, fecha = prepara(caso)
    g.main()
    try:
        g.grabadora.cerrar(g._INI)
    except BaseException:  # noqa
        pass
    mal = revisa(g, caso, espera, fecha)
    os.makedirs("salida", exist_ok=True)
    if not fecha:
        for a, b in (("index.html", ".html"), ("resumen.txt", ".txt"), ("manual.html", "_manual.html")):
            shutil.copy(f"docs/{a}", f"salida/{caso}{b}")
    json.dump({"caso": caso, "mal": mal, "toca": g.RESULTADO.get("toca")}, open(f"salida/{caso}.json", "w", encoding="utf-8"), ensure_ascii=False)


def en_su_carpeta(caso):
    """Cada caso, en una copia del programa: se escriben docs/ y datos/."""
    with tempfile.TemporaryDirectory() as d:
        w = os.path.join(d, "w")
        shutil.copytree(RAIZ, w, ignore=shutil.ignore_patterns(".git", "grabacion", "salida", "__pycache__"))
        os.symlink(os.path.join(RAIZ, "grabacion"), os.path.join(w, "grabacion"))
        r = subprocess.run([sys.executable, "pruebas/escenarios.py", caso], capture_output=True, text=True, cwd=w, env={**os.environ, "PYTHONHASHSEED": "0"})
        try:
            with open(os.path.join(w, "salida", caso + ".json"), encoding="utf-8") as f:
                mal = json.load(f)["mal"]
            for x in os.listdir(os.path.join(w, "salida")):
                shutil.copy(os.path.join(w, "salida", x), os.path.join(RAIZ, "salida", x))
        except Exception:  # noqa
            mal = ["la web no se ha podido hacer: " + (r.stderr or r.stdout)[-700:]]
        if r.returncode and not mal:
            mal = [f"el programa ha acabado con error ({r.returncode}): " + r.stderr[-500:]]
        falta = os.path.join(w, "rehacer_faltan.txt")
        return caso, mal, len(set(open(falta, encoding="utf-8"))) if os.path.exists(falta) else 0


def varios(casos):
    os.makedirs(os.path.join(RAIZ, "salida"), exist_ok=True)
    peor = 0
    with ThreadPoolExecutor(max_workers=int(os.environ.get("A_LA_VEZ", "3"))) as ex:
        for c, mal, falta in ex.map(en_su_carpeta, casos):
            print(f"{'BIEN' if not mal else 'MAL '} {c}" + (f" ({falta} descargas que no estaban grabadas)" if falta else ""), flush=True)
            for x in mal[:8]:
                print("     ·", x[:600], flush=True)
            peor += bool(mal)
    print(f"{len(casos)} casos, {peor} con fallos")
    return peor


if __name__ == "__main__":
    que = sys.argv[1]
    if que in ("situaciones", "historia"):
        shutil.rmtree(os.path.join(RAIZ, "salida"), ignore_errors=True)
        sys.exit(1 if varios(list(SITUACIONES) if que == "situaciones" else FECHAS) else 0)
    uno(que)
