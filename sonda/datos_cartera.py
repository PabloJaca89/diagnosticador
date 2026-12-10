"""Descarga de datos para la comprobación «índice (fórmula) frente a cartera anti-indexación» (petición de Pablo, 10-12-2026).
Guarda en sonda/cartera/ todo lo necesario para hacer la comparación fuera de GitHub."""
import io, os, sys, json, traceback
import pandas as pd
sys.path.insert(0, ".")
OUT = "sonda/cartera"
os.makedirs(OUT, exist_ok=True)
LOG = []
def nota(x):
    print(x, flush=True); LOG.append(x)
# 1) Fórmula: se ejecuta la comprobación de la fórmula tal cual y se guardan sus series
ns = {"__name__": "retro_extra"}
codigo = open("sonda/retro_extra.py", encoding="utf-8").read()
exec(compile(codigo, "retro_extra.py", "exec"), ns)
sim, S, sem = ns["sim"], ns["S"], ns["sem"]
ser = {}
s, fl, ops, caja = sim("ecy", 2.5, True, True); ser["formula"] = s; nota("formula ops: " + json.dumps(ops, ensure_ascii=False))
s, fl, ops, caja = sim("dca", 0.0, False, False); ser["dca_sp"] = s
fl_f = pd.Series(0.0, index=sem)
_, fl, _, _ = sim("ecy", 2.5, True, True)
for d, c in fl: fl_f[d] += -c
ser["aporte_formula"] = fl_f
fl_d = pd.Series(0.0, index=sem)
_, fl, _, _ = sim("dca", 0.0, False, False)
for d, c in fl: fl_d[d] += -c
ser["aporte_dca"] = fl_d
ser["px_sp_eur"] = ns["PX"].reindex(sem); ser["eurusd"] = ns["EURW"].reindex(sem); ser["letras_semana"] = ns["RL"].reindex(sem)
ser["compra"] = S["compra"].reindex(sem); ser["aviso_venta"] = S["sahm_y_tendencia"].reindex(sem).astype(int); ser["ecy"] = ns["ECYS"].reindex(sem)
pd.DataFrame(ser).to_csv(f"{OUT}/formula_semanal.csv", index_label="fecha")
dg = ns["dg"]
# 2) FRED
for sid in ["DTB3", "IR3TIB01EZM156N", "GS10", "IRLTLT01DEM156N", "IRLTLT01JPM156N", "IRLTLT01GBM156N", "DEXJPUS", "DEXUSUK", "DEXSZUS",
            "DEXCAUS", "DEXUSAL", "WTISPLC", "PCOPPUSDM", "PWHEAMTUSDM", "PMAIZMTUSDM", "DFII10", "DEXUSEU", "EXGEUS", "CPIAUCSL", "GS30", "TB3MS",
            "IR3TIB01DEM156N", "IR3TIB01JPM156N", "IR3TIB01GBM156N", "PNGASUSUSDM", "PALUMUSDM"]:
    try:
        dg.fred(sid).to_csv(f"{OUT}/fred_{sid}.csv"); nota(f"FRED {sid}: ok")
    except Exception as e:
        nota(f"FRED {sid}: FALLO {e}")
# 3) Kenneth French
FR = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
for f in ["Europe_6_Portfolios_ME_BE-ME_CSV.zip", "6_Portfolios_2x3_CSV.zip", "Developed_5_Factors_CSV.zip", "Developed_Mom_Factor_CSV.zip",
          "F-F_Research_Data_5_Factors_2x3_CSV.zip", "F-F_Momentum_Factor_CSV.zip", "F-F_Research_Data_Factors_CSV.zip",
          "Europe_3_Factors_CSV.zip", "Japan_3_Factors_CSV.zip", "Asia_Pacific_ex_Japan_3_Factors_CSV.zip", "Emerging_5_Factors_CSV.zip",
          "Developed_ex_US_6_Portfolios_ME_BE-ME_CSV.zip", "Europe_5_Factors_CSV.zip", "Europe_Mom_Factor_CSV.zip"]:
    try:
        open(f"{OUT}/french_{f}", "wb").write(dg.get(FR + f, timeout=(10, 60)).content); nota(f"French {f}: ok")
    except Exception as e:
        nota(f"French {f}: FALLO {e}")
# 4) AQR (si deja descargar)
AQ = "https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/"
for f in ["Time-Series-Momentum-Factors-Monthly.xlsx", "Value-and-Momentum-Everywhere-Factors-Monthly.xlsx", "Century-of-Factor-Premia-Monthly.xlsx",
          "Quality-Minus-Junk-Factors-Monthly.xlsx", "Betting-Against-Beta-Equity-Factors-Monthly.xlsx"]:
    try:
        open(f"{OUT}/aqr_{f}", "wb").write(dg.get(AQ + f, timeout=(10, 90)).content); nota(f"AQR {f}: ok")
    except Exception as e:
        nota(f"AQR {f}: FALLO {e}")
# 5) Tiingo (diario, precios ajustados)
for t in ["LTPZ", "TIP", "DBMF", "QSPIX", "AQMIX", "QMNIX", "TLT", "GLD", "IEF", "VTV", "VGK", "EFV", "SPY"]:
    try:
        dg.tiingo(t, "daily").to_csv(f"{OUT}/tiingo_{t}.csv"); nota(f"Tiingo {t}: ok")
    except Exception as e:
        nota(f"Tiingo {t}: FALLO {e}")
open(f"{OUT}/descarga.log", "w").write("\n".join(LOG))
