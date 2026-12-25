"""Series para el gráfico S&P 500 / reglas anteriores (commit 02c18ca) / reglas nuevas (62471ae), desde 1998. 0 consultas.
A la vista, solo resultados agregados; las series semanales salen cifradas (llave pública en sonda/grafico_pub.pem)."""
import sys, json, subprocess, base64, os, tempfile
sys.path.insert(0, "sonda"); sys.path.insert(0, "."); sys.path.insert(0, "pruebas")
t = open("sonda/op_tabla.py", encoding="utf-8").read()
i, j = t.index("; _d = [V.subida_inflacion("), t.index('; EC = S["ecy"].values'); t = t[:i] + t[j:]
exec(compile(t[:t.index("def corre(ini,")], "op_tabla", "exec"))
import anterior_simulacion as ZA, tramos_simulacion as ZT
v = [w.date() for w in sem]; n = len(sem); rend = [{q: RD[q][k] for q in RD} for k in range(n)]
def senales(f):
    q = pd.read_csv(f).set_index("viernes"); assert list(q.index) == [f"{w:%Y-%m-%d}" for w in sem]
    return dict(ecy=q["ecy"].values, p=q["puntos"].values, a=(((q["sahm"] >= .5) | (q["infla6"] >= 2.5) & (q["infla"] > 3)) & (q["bajo40"] == 1)).values, s=(q["bajo40"] == 0).values)
F = {"anterior": (ZA, senales("sonda/anterior_senales.csv")), "nueva": (ZT, senales("pruebas/senales.csv"))}
def nav(r):
    ap = {}
    for d, x in r["flujos"][1:]: ap[d] = ap.get(d, 0) + x
    ix = [1.0]
    for k in range(1, n): ix.append(ix[-1] * (r["serie"][k] - ap.get(v[k], 0)) / r["serie"][k - 1])
    return ix
PESO = {}
sal = {"fechas": [f"{d:%Y-%m-%d}" for d in v]}
for nom, (M, q) in F.items():
    for ap in (1000.0, 0.0):
        M.APORTE = ap
        r = M.simular(v, q["ecy"], q["p"], q["a"], rend, 10000.0, 0.0, (lambda t_, c_, h_: PESO.setdefault((nom, ap), []).append(c_.indexacion() / c_.total())), sobre=q["s"], fondo=FO); z = M.resultado(v, r)
        print("CONTROL", nom, "aportación", ap, {k: round(x, 3) for k, x in z.items()})
        c = "con" if ap else "sin"
        sal[f"{nom}_{c}"] = [round(x, 2) for x in r["serie"]]; sal[f"{nom}_{c}_nav"] = [round(x, 6) for x in nav(r)]
        sal[f"{nom}_{c}_ordenes"] = [(f"{d:%Y-%m-%d}", a) for d, h in zip(v, r["hechos"]) for a, _ in h if not a.startswith("aportación")]
        if ap: flu = dict()
        if ap:
            for d, x in r["flujos"][1:]: flu[d] = flu.get(d, 0) + x
            sal["flujos"] = [(f"{d:%Y-%m-%d}", x) for d, x in flu.items()]
d_ = np.abs(np.array(PESO["anterior", 1000.0]) - np.array(PESO["nueva", 1000.0])); an_ = np.array([w.year for w in v])
print("PESO en indexación: semanas con menos de 5 puntos de diferencia", round(100 * (d_ < .05).mean(), 1), "% | años con diferencia", {int(y): (int((d_[an_ == y] >= .05).sum()), round(100 * float(d_[an_ == y].max()))) for y in sorted(set(an_)) if (d_[an_ == y] >= .05).any()})
x = np.r_[1.0, 1 + RD["index"][1:]].cumprod(); sal["sp"] = [round(float(q), 6) for q in x]
an = (v[-1] - v[0]).days / 365.25; print("CONTROL S&P 500 sin vender", round(100 * (x[-1] ** (1 / an) - 1), 3), round(100 * float((x / np.maximum.accumulate(x) - 1).min()), 3), v[0], v[-1])
d = tempfile.mkdtemp(); open(d + "/a", "w").write(json.dumps(sal)); open(d + "/k", "w").write(os.urandom(32).hex())
subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-in", d + "/a", "-out", d + "/b", "-pass", "file:" + d + "/k"], check=True)
subprocess.run(["openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", "sonda/grafico_pub.pem", "-pkeyopt", "rsa_padding_mode:oaep", "-in", d + "/k", "-out", d + "/c"], check=True)
for nom in ("c", "b"):
    s = base64.b64encode(open(d + "/" + nom, "rb").read()).decode()
    for k in range(0, len(s), 6000): print(f"@@{nom}@@{s[k:k + 6000]}")
