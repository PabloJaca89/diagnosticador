"""La tabla con sinergias en la estrategia completa: cuánto comprar con una y con dos. 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_nueva_tabla as N
import numpy as np, pandas as pd
T, Z, AV = N.T, N.Z, N.AV
t = open("pruebas/simulacion.py", encoding="utf-8").read()
def cambia(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a); t = t.replace(a, b)
cambia("*, sobre, fondo=None, pias=0.0, mensual=0.0):", "*, sobre, fondo=None, pias=0.0, mensual=0.0, parte=None, ecymin=1.5):")
# parte[t]: 0, 0,5 o 1 = qué parte de lo que había en ANTIFRÁGIL al empezar el episodio tiene que estar ya en la indexación
cambia("    acwi = 0.0                                              # la parte", "    episodio, hecho = None, 0.0\n    acwi = 0.0                                              # la parte")
cambia("            volviendo = False\n", """            volviendo = False
            if parte is not None:
                if parte[t] == 0 and episodio is not None:
                    episodio["sin"] += 1
                    if episodio["sin"] >= 6:
                        episodio = None
                if parte[t] > 0 and not aviso and e >= ecymin:
                    if episodio is None:
                        episodio = {"hecho": 0.0, "sin": 0}
                    episodio["sin"] = 0
                    if parte[t] > episodio["hecho"]:
                        f_ = 1.0 if parte[t] >= 1 else (parte[t] - episodio["hecho"]) / (1 - episodio["hecho"])
                        m = c.anti() * f_
                        if m >= MINIMO:
                            c.anti_a_index(m)
                            h.append((f"compra fuerte {100 * f_:.0f} %", m))
                        episodio["hecho"] = parte[t]
                        if parte[t] >= 1:
                            veces, fuera, meses_vuelta = 0, 0.0, 0
                            paso = {"dir": "sube", "base": 0.0, "van": 6, "pend": 0.0} if e > 2.5 else None
                        volviendo = True
""")
cambia("            elif veces:\n                # ---- 4. Vuelta", "            elif veces and not volviendo:\n                # ---- 4. Vuelta")
S3 = {}; exec(compile(t, "simu3", "exec"), S3)
P = pd.read_csv("sonda/puntos_sinergias.csv", parse_dates=["viernes"]).set_index("viernes"); assert list(P.index) == list(T.sem)
def corre(ini, punt, parte=None, k=0, ecymin=1.5, capital=10000.0):
    i = next(j for j, w in enumerate(T.sem) if w >= pd.Timestamp(ini)); n = len(T.sem) - k; v = [w.date() for w in T.sem[i:n]]; rend = [{q: T.RD[q][j + k] for q in T.RD} for j in range(i, n)]
    g = lambda s: None if s is None else s[i + k:n + k]
    r = S3["simular"](v, g(T.EC), g(punt), g(AV), rend, capital, 0.0, sobre=g(T.SO), fondo=g(T.FO), parte=g(parte), ecymin=ecymin); return Z.resultado(v, r), r, v
def linea(nom, *a, **k):
    uno = [corre(i, *a, **k)[0] for i in T.INI]; m4 = [np.mean([corre(i, *a, k=q, **k)[0]["anual"] for q in range(4)]) for i in T.INI]
    print(f"{nom:52s} " + " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in uno) + " || media 4 viernes " + " ".join(f"{x:.2f}" for x in m4), flush=True)
hoy, n1, ns = P.hoy.values, P.n1.values, P.ns.values
linea("HOY", hoy); linea("tabla con sinergias, sin comprar fuerte", n1)
linea("todo con una sinergia o más", n1, parte=(ns >= 1).astype(float))
linea("mitad con una, todo con dos", n1, parte=np.where(ns == 2, 1.0, np.where(ns == 1, .5, 0.0)))
linea("nada con una, todo con dos", n1, parte=(ns == 2).astype(float))
linea("mitad de 40 a 54, todo con 55", n1, parte=np.where(n1 >= 55, 1.0, np.where(n1 >= 40, .5, 0.0)))
linea("todo con 55 o más", n1, parte=(n1 >= 55).astype(float))
linea("tercio con una, todo con dos", n1, parte=np.where(ns == 2, 1.0, np.where(ns == 1, 1/3, 0.0)))
def movs(r): return [f"{v:%m-%Y} {q}" for v, h in zip(r[2], r[1]["hechos"]) for q, _ in h if "fuerte" in q or q in ("venta", "vuelta")]
print(movs(corre("1998-01-02", n1, parte=np.where(ns == 2, 1.0, np.where(ns == 1, .5, 0.0))))); print(movs(corre("1998-01-02", n1, parte=(ns >= 1).astype(float))))
