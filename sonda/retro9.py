"""Sonda 9: ¿qué historial de flujos semanales publica el ICI gratis?"""
import importlib.util, io, json, sys
import pandas as pd
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("dg", "diagnosticador.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
import os
os.makedirs("sonda/ici", exist_ok=True)
res = {}
for base in ["combined_flows_data", "flows_data", "etf_flows_data"]:
    for y in range(2006, 2027):
        url = f"https://www.ici.org/{base}_{y}.xls"
        try:
            r = dg.get(url, timeout=(10, 60))
            open(f"sonda/ici/{base}_{y}.xls", "wb").write(r.content)
            info = {"bytes": len(r.content)}
            try:
                x = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
                info["hojas"] = {k: [list(map(str, v.iloc[i, :8].tolist())) for i in range(min(12, len(v)))] for k, v in list(x.items())[:3]}
                info["filas"] = {k: len(v) for k, v in x.items()}
            except Exception as ex:
                info["lectura"] = str(ex)[:200]
            res[f"{base}_{y}"] = info
        except Exception as ex:
            res[f"{base}_{y}"] = f"error: {str(ex)[:120]}"
json.dump(res, open("sonda/retro9.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: (v if isinstance(v, str) else {"bytes": v.get("bytes"), "filas": v.get("filas")}) for k, v in res.items()}, indent=1))
