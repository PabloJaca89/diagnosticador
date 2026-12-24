"""¿Es firme la diferencia de rentabilidad/volatilidad entre la propuesta y las demás? 0 consultas; solo resultados agregados."""
import sys, io, contextlib
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()):
    import op_riesgo as R
import numpy as np, pandas as pd
I, T, sem, Z, X, Si = R.I, R.T, R.sem, R.Z, R.X, R.Si; S3 = Si.S3; W = pd.DatetimeIndex(sem)
S3["APORTE"] = 1000.0; S3["Cartera"] = I.Q.Completa
def quita(p, *tramos):
    p = p.copy()
    for a, b in tramos: p[(W >= a) & (W <= b)] = np.minimum(p[(W >= a) & (W <= b)], 39)
    return p
h = R.hoy; sin26 = quita(h, ("2025-12-01", "2026-12-31")); sin09 = quita(h, ("2009-02-01", "2009-04-15")); sin2 = quita(sin26, ("2009-02-01", "2009-04-15"))
print("semanas de hoy con 40+ quitadas:", [f"{w:%d-%m-%Y}" for w in W[(h >= 40) & (sin2 < 40)]])
V = {"PROPUESTA": R.integ(R.n1), "Reglas de hoy": R.base(h), "Hoy + fuerte": R.integ(h), "Hoy + fuerte sin 01-2026": R.integ(sin26), "Hoy + fuerte sin 03-2009": R.integ(sin09), "Hoy + fuerte sin las dos": R.integ(sin2), "Propuesta + tercio": R.integ(R.n1, "siempre"), "Mitad y resto": R.mitades}
def rets(s, fl, v):
    f = {}
    for d, a in fl[1:]: f[d] = f.get(d, 0) + a
    return np.array([(s[j] - f.get(v[j], 0)) / s[j - 1] - 1 for j in range(1, len(s))])
S = {}
for nom, f in V.items():
    z = np.array([np.mean([R.mide(*f(i, k), i, k) for k in range(4)], axis=0) for i in T.INI]); print(f"{nom:28s}", " | ".join(f"{a[0]:.2f} {a[1]:.2f} {a[2]:.3f}" for a in z), f"|| media {z[:,2].mean():.3f}"); S[nom] = rets(*f("1998-01-02", 0))
rng = np.random.default_rng(3); n = len(S["PROPUESTA"]); B = 26; m = 5000; ra = lambda x: (np.exp(np.log1p(x).mean(axis=-1) * 52.18) - 1) / (x.std(axis=-1, ddof=1) * 52 ** .5)
ix = (rng.integers(0, n, (m, n // B + 1))[:, :, None] + np.arange(B)).reshape(m, -1)[:, :n] % n
for nom in V:
    if nom != "PROPUESTA": d = ra(S["PROPUESTA"][ix]) - ra(S[nom][ix]); print(f"propuesta menos {nom:28s}: {ra(S['PROPUESTA']) - ra(S[nom]):+.3f}, intervalo 90 % {np.percentile(d, 5):+.3f} a {np.percentile(d, 95):+.3f}, propuesta mejor en el {100*(d > 0).mean():.0f} % de los sorteos")
r = V["Hoy + fuerte"]; x = X.uno(*[a for a in (lambda t: (t[2], t[4](R.EC), t[4](h), t[4](R.AV), t[3], 10000.0, 0.0))(R.trozo("1998-01-02", 0))], sobre=R.trozo("1998-01-02", 0)[4](R.SO), fondo=R.trozo("1998-01-02", 0)[4](T.FO)); print([f"{sem[j]:%m-%Y}" for j, q in enumerate(x["hechos"]) for a, _ in q if a == "compra fuerte"])
