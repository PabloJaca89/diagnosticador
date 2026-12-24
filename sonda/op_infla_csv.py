"""Subida en 6 meses de la inflación interanual (CPIAUCSL, dato público del BLS), tal como se conocía cada viernes. 0 consultas."""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    sys.path.insert(0, "sonda"); sys.path.insert(0, ".")
    import op_datos as o
import pandas as pd
ip = o.FR["CPIAUCSL"].dropna().copy(); print("huecos", [f"{d:%m-%Y}" for d in pd.date_range(ip.index[0], ip.index[-1], freq="MS") if d not in ip.index], ip.index[0], ip.index[-1])
r = ip / ip.shift(1) - 1; print("mayor cambio mensual, desde 1947", round(100 * r.max(), 2), round(100 * r.min(), 2), "índice", ip.min(), ip.max())
ip = ip.asfreq("MS").interpolate(limit_area="inside"); y = (ip / ip.shift(12) - 1) * 100; s = (y - y.shift(6)).dropna()
s = s["1997-06":]
x = [f"{d:%Y%m}:{v:.3f}" for d, v in s.items()]
for k in range(0, len(x), 24): print("SUBIDA", " ".join(x[k:k + 24]))
print("SALTOS", [f"{d:%m-%Y}" for d, v in s.items() if v >= 2.5])
