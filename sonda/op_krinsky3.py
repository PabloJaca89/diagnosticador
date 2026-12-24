import sys, io, contextlib, base64, lzma
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
with contextlib.redirect_stdout(io.StringIO()): import op_datos as o
import op_nueva as N, pandas as pd, numpy as np
C = N.C; adj = o.adj
r12 = (adj.shift(-52)/adj-1).reindex(C.index); r36 = (adj.shift(-156)/adj-1).reindex(C.index)
dd = (pd.Series([adj.iloc[i+1:i+53].min() if i+52 < len(adj) else np.nan for i in range(len(adj))], index=adj.index)/adj-1).reindex(C.index)
ideal = pd.Series(np.where(r36.notna(), ((r12>0)&(r36>0)&(dd>-.10)).astype(float), np.nan), C.index)
print("semanas mismo día", int(N.DIA.sum()), "misma semana", int(N.SEM.sum()), "distintas", [f"{x:%d-%m-%Y}" for x in C.index[N.DIA != N.SEM]])
for nom, s in (("DIA", N.DIA), ("SEM", N.SEM)):
    q = ideal.dropna(); z = s.reindex(q.index)
    for a, b in (("1998", "2026"), ("1998", "2011"), ("2012", "2026")): print(nom, a, b, "eficacia", round(100*(q[a:b][z[a:b]].mean()-q[a:b].mean()), 2), int(z[a:b].sum()), "ideal", round(100*q[a:b][z[a:b]].mean(), 1), round(100*q[a:b].mean(), 1))
    print("   a 12 m", round(100*r12[s].mean(), 1), "frente a", round(100*r12.mean(), 1), "negativos", round(100*(r12[s].dropna()<0).mean(), 1), "cae otro 10 %", round(100*(dd[s].dropna()<-.10).mean(), 1), "a 3 años", round(100*r36[s].mean(), 1), round(100*r36.mean(), 1))
for nom, p in (("HOY", C.puntos.values), ("DIA", N.puntos(N.DIA)), ("SEM", N.puntos(N.SEM))):
    p = pd.Series(p, C.index); print(nom, "máximo", int(p.max()), [f"{x:%d-%m-%Y}" for x in p.index[p == p.max()]][:3], "40 o más", int((p >= 40).sum()))
    for lo, hi in ((0, 1), (0, 20), (20, 30), (30, 40), (40, 60), (60, 999)):
        q = (p >= lo) & (p < hi); m = q & r12.notna(); i = q & ideal.notna()
        print(f"   {lo}-{hi}: semanas {int(m.sum())} (con 3 años {int(i.sum())}) ideal {100*ideal[i].mean():.1f} a12 {100*r12[m].mean():.2f} neg {100*(r12[m]<0).mean():.1f} c10 {100*(dd[m]<-.10).mean():.1f} a36 {100*r36[i].mean():.1f}")
out = pd.DataFrame({"amplitud": N.DIA.astype(int), "sem": N.SEM.astype(int)}, index=C.index)
print("CSV", base64.b64encode(lzma.compress(out.to_csv().encode())).decode())
import op_tabla_k  # noqa
