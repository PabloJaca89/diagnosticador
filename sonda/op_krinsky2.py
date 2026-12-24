"""Robustez de la señal «20 % o menos y caída de más del 10 %»: umbrales vecinos, qué fechas cambian y quién manda. 0 consultas."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
with contextlib.redirect_stdout(io.StringIO()):
    import op_krinsky as K
import numpy as np, pandas as pd
C, T, P, Aw, caida, AV = K.C, K.T, K.P, K.Aw, K.caida, K.AV
Q = {"salidas": 27, "estres_extremo": 13, "media200": 13, "credito_giro": 11, "liquidez": 11, "cap_largo": 9, "vix_contango": 4, "confirmacion": 4}
def est(p, aviso=AV): return " | ".join(f"{z['anual']:.2f} {z['caida']:.1f} m{z['mov']}" for z in (T.corre(i, punt=np.asarray(p, float), aviso=aviso)[0] for i in T.INI))
def sumar(q, s, w): return sum(C[k].values * v for k, v in q.items()) + w * np.asarray(s, float)
s0 = (Aw <= 20) & (caida <= -.10); N = sumar(Q, s0, 8); B = C.puntos.values
print("HOY           ", est(B)); print("PESOS EXACTOS (suman 100)", sum(Q.values()) + 8, est(N)); print("solo el cambio de pesos, sin la señal nueva", est(sumar(Q, s0, 0)))
Q6 = {**Q, "vix_contango": 5, "liquidez": 11, "credito_giro": 12}; s1 = Aw <= 20; print("sin exigir la caída, 6 puntos (suman", sum(Q6.values()) + 6, ")", est(sumar(Q6, s1, 6)))
for u in (15, 17, 18, 19, 20, 21, 22, 25): print("umbral", u, "semanas", int(((Aw <= u) & (caida <= -.10)).sum()), "eficacia", round(K.ef((Aw <= u) & (caida <= -.10), "1998", "2026")[0], 1), est(sumar(Q, (Aw <= u) & (caida <= -.10), 8)))
for c in (.08, .09, .10, .11, .12, .15): print("caída", c, "eficacia", round(K.ef((Aw <= 20) & (caida <= -c), "1998", "2026")[0], 1), est(sumar(Q, (Aw <= 20) & (caida <= -c), 8)))
for w in (4, 6, 8, 10, 12): print("puntos", w, est(sumar(Q, s0, w)))
a, b = B >= 40, N >= 40
print("SEMANAS que pasan a 40 o más:", [(f"{f:%d-%m-%Y}", int(x), int(y), f"{100*K.r12[f]:.0f}%") for f, x, y, q in zip(C.index, B, N, b & ~a) if q])
print("SEMANAS que dejan de tener 40 o más:", [(f"{f:%d-%m-%Y}", int(x), int(y), f"{100*K.r12[f]:.0f}%") for f, x, y, q in zip(C.index, B, N, a & ~b) if q])
o1, o2 = T.corre("1998-01-02", punt=B.astype(float), aviso=AV), T.corre("1998-01-02", punt=N.astype(float), aviso=AV)
g = lambda r: {(f"{x:%d-%m-%Y}", q) for x, h in zip(r[2], r[1]["hechos"]) for q, _ in h if not q.startswith("aportación")}
k = lambda z: (z[0][6:], z[0][3:5]); print("ÓRDENES que desaparecen", sorted(g(o1) - g(o2), key=k)); print("ÓRDENES nuevas", sorted(g(o2) - g(o1), key=k))
print("señal activa y aún por caer más de un 10 %:", " ".join(f"{f:%m-%Y}" for f in sorted({f.to_period('M').to_timestamp() for f in C.index[s0 & (K.dd < -.10)]})))
print("ÚLTIMAS SEMANAS"); print(pd.DataFrame({"min_amp": Aw.round(1), "caida": (100 * caida).round(1), "puntos": B, "nuevo": N.astype(int)}).tail(12).to_string())
