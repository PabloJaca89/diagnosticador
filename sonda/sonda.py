import re, requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
out = []
def P(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
t = requests.get("https://worldperatio.com/index/sp-500/", headers=UA, timeout=40).text
for m in re.finditer(r"([A-Za-z_0-9\[\]\"' ]{0,60})=\s*\[\[Date\.UTC\(", t):
    ini = m.end(); fin = t.find("]]", ini)
    trozo = t[ini - 12: fin + 2]
    pts = re.findall(r"Date\.UTC\((\d{4}),\s*(\d{1,2}),\s*(\d{1,2})\)\s*,\s*(-?[\d.]+)", trozo)
    P("VAR", repr(m.group(1).strip()), "n", len(pts), "prim", pts[:1], "ult", pts[-4:])
for kw in ["Shiller", "CAPE", "cape", "Cyclically", "10-year", "10 year", "detailPE_data", "updated", "Updated", "Last update"]:
    for mm in list(re.finditer(kw, t))[:3]:
        P(kw, "::", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t[max(0, mm.start()-250): mm.start()+250]))[:500])
open("sonda_resultado.txt", "w").write("\n".join(out))
