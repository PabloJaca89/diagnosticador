"""Inflación interanual (CPIAUCSL, dato público del BLS), tal como se conocía cada viernes. 0 consultas."""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
    import op_datos as o
import pandas as pd
ip = o.FR["CPIAUCSL"].dropna().asfreq("MS").interpolate(limit_area="inside"); s = ((ip / ip.shift(12) - 1) * 100).dropna()["1997-06":]
x = [f"{d:%Y%m}:{v:.3f}" for d, v in s.items()]
for k in range(0, len(x), 24): print("NIVEL", " ".join(x[k:k + 24]))
