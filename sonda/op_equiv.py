"""¿La web da, semana a semana, las mismas órdenes que la simulación? 1998-2026. 0 consultas. Solo fechas y órdenes, sin precios."""
import sys, re, collections, contextlib, io
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_sim as o
import pandas as pd, reglas as g
AV = o.AVISO0
DEST = lambda d: DD[d]
def web(ini):
    est = g.leer_estado("/no/existe"); out = {}
    i0 = int((o.semw >= pd.Timestamp(ini)).argmax())
    for t in range(i0, len(o.semw)):
        v = o.semw[t]; p = float(o.COMPRA[t]); ecy = float(o.ECY[t]); comp = p >= 40
        est = g.avanzar(est, v, bool(AV[t]), comp, p, ecy)
        out[v] = (g.que_toca(v + pd.Timedelta(days=1), v, ecy, p, p, comp, "", bool(AV[t]), "", "0,60", "1,0 % por debajo", "caro", est), est["venta"]["fase"])
    return out
def tipos(filas, v):
    r = set()
    for q, e_, x in filas:
        if e_ != g.SI: continue
        if q.startswith("Venta"): r.add("venta" if "la mitad de" in x and "otra mitad de" not in x else "venta 2.ª mitad")
        elif q == "Recompra": r.add("recompra")
        elif q == "Gamma Global": r.add("chollazo" if "la otra mitad, el" in x.lower() else "chollazo 2.ª")
        elif q == "Paso de cada mes" and f"{v:%d-%m-%Y}" in x: r.add("sexto a índice" if "ANTIFRÁGIL a la indexación" in x else "sexto a ANTIFRÁGIL")
        elif q.startswith("Aportación"): r.add("adelanto" if x.startswith("Adelanta") else "aportación " + ("I" if "a la indexación" in x else "A"))
    return r
for nombre, k in (("la web y la simulación cuentan igual una venta sin nada que vender", {"sin_indice": "cuenta"}), ("reglas publicadas (sin indexación no hay venta ni recompra)", {"sin_indice": "bloquea"})):
    for ini in ("1998-01-02", "2003-01-03", "2009-01-02"):
        DD = {}                                   # destino de cada aportación, tomado de la propia simulación
        o.AP = DD
        r = o.sim(ini, minimo=1.0, capital=100000.0, tope=False, **k); w = web(ini)
        S = collections.defaultdict(set)
        for d, q, imp in r["ops"]:
            if q in ("recupera Gamma",): continue
            if q == "aportación":
                if d.month in (3, 10): S[d].add("aportación " + ("I" if DEST(d) else "A")); continue
                q = "adelanto"
            S[d].add(q)
        falta, sobra = [], []
        for v, (filas, fase) in w.items():
            W = tipos(filas, v); W2 = W
            falta += [(v, x, fase) for x in S[v] - W2]; sobra += [(v, x, fase) for x in W2 - S[v]]
        # aportaciones: destino
        print(f"## {nombre} · desde {ini[:4]}: {len(w)} semanas, {sum(map(len, S.values()))} órdenes en la simulación; la web NO la da: {len(falta)}; la web da una que la simulación no: {len(sobra)}")
        for tit, l in (("  falta", falta), ("  sobra", sobra)):
            c = collections.Counter(x for _, x, _ in l)
            for q, n in c.items(): print(tit, q, n, "·", ", ".join(f"{v:%d-%m-%Y} [{f_}]" for v, x, f_ in l if x == q)[:260])
