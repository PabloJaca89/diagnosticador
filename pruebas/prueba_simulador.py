"""¿EL SIMULADOR DE LA PÁGINA HACE LO QUE DICEN LAS INSTRUCCIONES? Sin consultas. Uso: python pruebas/prueba_simulador.py [historias]   (necesita node)

1. Alguien que cada sábado rellena el simulador con lo que tiene y hace lo que sale tiene que acabar cada semana con la misma cartera que la simulación de
   referencia (simulacion.py): con las señales de 1998 a 2026 y con historias inventadas, con mucho y con poco dinero.
2. Unas cuantas situaciones, contadas una a una (CASOS): lo que la simulación de referencia no hace, como cumplir una orden tarde.
3. Las pruebas sirven: con errores metidos a propósito en las cuentas, tienen que fallar.
Cómo se ve, que no guarda ni envía nada y el PDF se prueban en paginas.py.
"""
import datetime as dt
import json
import os
import random
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import prueba_ordenes as P  # noqa
import reglas  # noqa
import simulacion as Z  # noqa
import simulador  # noqa

# El que lo usa: el sábado siguiente a la revisión hace lo que sale; los demás, contesta que ya está hecho
USUARIO = r"""
var fs=require('fs'),D=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),sal=[];
D.forEach(function(h){
 var x=Object.assign({},h.x0),mal=[],movs=0,preg={};
 for(var t=0;t<h.M.length&&mal.length<3;t++){
  if(t)SIM.TODO.forEach(function(k){x[k]*=1+h.r[t][k==='pias'?'index':k];});
  x.pias+=h.mensual[t];
  var M=h.M[t],resp={mes:M.mes&&!M.mes.previsto&&M.mes.fecha===M.v?'no':'si'},R=SIM.calcula(M,{x:x,r:resp,coste:0.001});
  if(!R.ahora){mal.push(M.v+': no contesta: '+JSON.stringify(R));break;}
  R.preguntas.forEach(function(q){preg[q.id]=1;if(q.falta)mal.push(M.v+': pregunta sin respuesta '+q.id);if(q.ops&&!q.ops.some(function(o){return o[0]===resp[q.id];}))mal.push(M.v+': la respuesta no está entre las opciones de '+q.id);});
  x=Object.assign({},R.ahora);movs+=R.movs.filter(function(z){return z.cuando==='ahora';}).length;
  if(h.centimos)SIM.TODO.forEach(function(k){x[k]=SIM.lee(SIM.cent(x[k]));});        // como quien copia los números del PDF
  var tot=0,dif=0;SIM.TODO.forEach(function(k,i){tot+=h.ref[t][i];dif=Math.max(dif,Math.abs(x[k]-h.ref[t][i]));});
  if(dif>1e-6*tot+(h.centimos?1:0)){mal.push(M.v+' ('+h.nombre+'): por las INSTRUCCIONES '+JSON.stringify(h.hechos[t])+', por el simulador '+JSON.stringify(R.movs.map(function(z){return [z.que,Math.round(z.imp)];}))+' | '+JSON.stringify(R.avisos));}
  if(dif>1e-6*tot)SIM.TODO.forEach(function(k,i){x[k]=h.ref[t][i];});}
 sal.push({nombre:h.nombre,movs:movs,mal:mal,preg:Object.keys(preg)});});
console.log(JSON.stringify(sal));
"""


# Situaciones contadas una a una: (qué es, [(viernes, lo que se sabe)], día en que se mira, lo que tiene, lo que contesta, [(qué movimiento, euros[, en qué entra[, cuándo]])], lo que avisa)
_NO, _B4, _B120 = {"mes": "no"}, dict(ga=5000, tendencia=5000, neutral=5000, oro=5000), dict(ga=30000, tendencia=30000, neutral=30000, oro=30000)
D = P.d
BURBUJA, MUY, INTER = D(1.0, 38), D(1.0, 28), D(2.0, 28)
BARATA, COMPRA = D(3.0, 25, "inflacion"), D(3.0, 25, "suelo")                    # con una alarma y sin suelo se espera; con suelo se compra
LAS_DOS = D(3.0, 25, "confirmado")                                                # suelo con las dos señales: en 2 meses
PEL = D(1.0, 38, "bajo", "paro")
F, MZ, AB, MY = "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07"
CASOS = [
    # ---- peligro
    ("el ejemplo de las INSTRUCCIONES: la mitad de los 80.000 €", [(F, PEL)], "2027-02-06", dict(index=60000, **_B4), _NO, [("Vende 40.000 € de tus fondos de indexación y pásalos a ANTIFRÁGIL", 40000)], ""),
    ("y el segundo mes, el resto con el PIAS", [(F, PEL), (MZ, INTER), (AB, D(2.0, 28, "bajo", "paro", "curva"))], "2027-04-03", dict(index=20000, pias=3000, **_B120), _NO, [("Vende toda tu indexación, con el PIAS, y pásala a ANTIFRÁGIL", 23000)], ""),
    ("peligro con la mitad o menos en la indexación: toda", [(F, PEL)], "2027-02-06", dict(index=9000, pias=1000, **_B4), _NO, [("Vende toda tu indexación, con el PIAS, y pásala a ANTIFRÁGIL", 10000)], ""),
    ("peligro con casi todo en el PIAS: solo los fondos", [(F, PEL)], "2027-02-06", dict(index=10000, pias=60000, **_B4), _NO, [("Vende 10.000 € de tus fondos de indexación", 10000)], ""),
    ("peligro sin indexación", [(F, PEL)], "2027-02-06", _B4, _NO, [], "No tienes indexación que vender"),
    ("peligro, y no llega al mínimo", [(F, PEL)], "2027-02-06", dict(index=1000, **_B4), _NO, [], "No llega a 1.001 €"),
    ("peligro, y llega justo", [(F, PEL)], "2027-02-06", dict(index=1001, **_B4), _NO, [("Vende toda tu indexación", 1001)], ""),
    ("tercer mes de peligro: nada nuevo", [(F, PEL), (MZ, PEL), (AB, PEL)], "2027-04-03", dict(index=5000, **_B4), _NO, [], "Las dos ventas ya se ordenaron"),
    ("bolsa barata con una sola alarma: no se vende", [(F, D(3.0, 25, "bajo", "paro"))], "2027-02-06", dict(index=60000, **_B4), _NO, [], "Se espera"),
    ("bolsa barata, sin suelo y con dos alarmas: se vende la mitad", [(F, D(3.0, 25, "bajo", "paro", "curva"))], "2027-02-06", dict(index=60000, **_B4), _NO, [("Vende 40.000 € de tus fondos de indexación", 40000)], ""),
    ("bolsa barata y con suelo: con las mismas alarmas no se vende, se compra", [(F, D(3.0, 25, "bajo", "paro", "curva", "suelo"))], "2027-02-06", dict(index=60000, **_B4), _NO, [("Pasa 6.667 € de ANTIFRÁGIL", 20000 / 3)], ""),
    ("vendida la mitad, llega el suelo: el resto no se vende y se empieza a comprar", [(F, D(3.0, 25, "bajo", "paro", "curva")), (MZ, D(3.0, 25, "bajo", "paro", "curva", "suelo"))], "2027-03-06", dict(index=20000, **_B120), _NO,
     [("Aportación de 1.000 €, a la indexación", 1000), ("Pasa 40.000 € de ANTIFRÁGIL", 40000)], ""),
    ("la venta se hace tarde y ya hay suelo: no se vende", [(F, D(3.0, 25, "bajo", "paro", "curva")), ("2027-02-19", D(3.0, 25, "bajo", "paro", "curva", "suelo"))], "2027-02-20", dict(index=60000, **_B4), _NO, [], "ya no se hace: ahora toca comprar"),
    ("un peligro a mitad de mes no cuenta", [(F, INTER), ("2027-02-12", PEL)], "2027-02-13", dict(index=9000, **_B4), {"mes": "si"}, [], "ya está hecho"),
    ("el ejemplo del punto 8 de las INSTRUCCIONES", [(F, PEL)], "2027-02-06", dict(index=2000, oro=3100, ga=1800, tendencia=2500, neutral=2600), _NO, [("Vende toda tu indexación", 2000, dict(ga=1200, tendencia=500, neutral=300))], ""),
    ("la venta se hace tarde y sigue el peligro", [(F, PEL), ("2027-02-19", PEL)], "2027-02-20", dict(index=60000, **_B4), _NO, [("Vende 40.000 €", 40000)], ""),
    ("la venta se hace tarde y ya no hay peligro", [(F, PEL), ("2027-02-19", D(1.0, 38, "paro"))], "2027-02-20", dict(index=60000, **_B4), _NO, [], "ya no se hace: ahora la bolsa está en burbuja"),
    ("la venta se hace tarde y hoy falta el dato", [(F, PEL), ("2027-02-19", {**PEL, "paro": None})], "2027-02-20", dict(index=60000, **_B4), _NO, [], "no se hace hoy: hoy falta el paro"),
    # ---- burbuja
    ("primer sexto: el PIAS no se toca", [(F, BURBUJA)], "2027-02-06", dict(index=30000, pias=6000), _NO, [("Pasa 5.000 € de tus fondos de indexación a ANTIFRÁGIL", 5000)], "El PIAS no se toca este mes"),
    ("segundo mes: un quinto", [(F, BURBUJA), (MZ, INTER), (AB, BURBUJA)], "2027-04-03", dict(index=25000), _NO, [("Pasa 5.000 € de tus fondos", 5000)], ""),
    ("un sexto pequeño espera", [(F, BURBUJA)], "2027-02-06", dict(index=4800), _NO, [], "son 800 €. No llega a 1.001 €"),
    ("burbuja sin indexación", [(F, BURBUJA)], "2027-02-06", _B4, _NO, [], "No tienes indexación"),
    ("sexto mes: todo, con el PIAS", [(f"2027-{k:02d}-{z:02d}", BURBUJA) for k, z in ((1, 1), (2, 5), (3, 5), (4, 2), (5, 7), (6, 4))], "2027-06-05", dict(index=5000, pias=6000), _NO, [("Pasa toda tu indexación, con el PIAS, a ANTIFRÁGIL", 11000)], ""),
    ("lo de este mes ya está hecho", [(F, BURBUJA), ("2027-02-19", BURBUJA)], "2027-02-20", dict(index=30000), {"mes": "si"}, [], "ya está hecho"),
    ("se hace tarde y la bolsa ya no está en burbuja", [(F, BURBUJA), ("2027-02-19", INTER)], "2027-02-20", dict(index=30000), _NO, [], "ya no se hace: la bolsa ya no está en burbuja"),
    # ---- muy cara
    ("el ejemplo del punto 5 de las INSTRUCCIONES", [(F, MUY)], "2027-02-06", dict(index=60000, ga=7500, tendencia=7500, neutral=7500, oro=7500), _NO, [("Pasa 7.500 € de tus fondos de indexación a ANTIFRÁGIL", 7500)], ""),
    ("muy cara, con un tercio o menos: nada", [(F, MUY)], "2027-02-06", dict(index=10000, **_B4), _NO, [], "no sobra nada"),
    ("muy cara, cuarto mes: todo lo que sobra", [(F, MUY), (MZ, MUY), (AB, MUY), (MY, MUY)], "2027-05-08", dict(index=40000, **_B4), _NO, [("Pasa 20.000 €", 20000)], ""),
    ("muy cara, ya ordenados los cuatro", [(F, MUY), (MZ, MUY), (AB, MUY), (MY, MUY), ("2027-06-04", MUY)], "2027-06-05", dict(index=40000, **_B4), _NO, [], "se queda el tercio"),
    ("muy cara después de vender por peligro: nada", [(F, PEL), (MZ, INTER), (AB, MUY)], "2027-04-03", dict(index=40000, **_B4), _NO, [], "ya se vendió por peligro"),
    # ---- compra
    ("compra: un tercio", [(F, COMPRA)], "2027-02-06", dict(index=9000, **_B120), _NO, [("Pasa 40.000 € de ANTIFRÁGIL a la indexación", 40000)], ""),
    ("compra, segundo mes: la mitad de lo que queda, y la aportación también", [(F, COMPRA), (MZ, COMPRA)], "2027-03-06", dict(**_B4), _NO, [("Aportación de 1.000 €, a la indexación", 1000), ("Pasa 10.000 € de ANTIFRÁGIL", 10000)], ""),
    ("compra, tercer mes: todo", [(F, COMPRA), (MZ, COMPRA), (AB, COMPRA)], "2027-04-03", dict(**_B4), _NO, [("Pasa todo lo que tienes en ANTIFRÁGIL a la indexación", 20000, dict(index=20000))], ""),
    ("compra con las dos señales: la mitad", [(F, LAS_DOS)], "2027-02-06", dict(index=9000, **_B120), _NO, [("Pasa 60.000 € de ANTIFRÁGIL a la indexación", 60000)], ""),
    ("compra con las dos señales, segundo mes: todo", [(F, LAS_DOS), (MZ, LAS_DOS)], "2027-03-06", dict(**_B4), _NO,
     [("Aportación de 1.000 €, a la indexación", 1000), ("Pasa todo lo que tienes en ANTIFRÁGIL a la indexación", 20000)], ""),
    ("ya iba un tercio y llega la otra señal: todo", [("2027-01-01", COMPRA), (F, LAS_DOS)], "2027-02-06", dict(**_B4), _NO, [("Pasa todo lo que tienes en ANTIFRÁGIL a la indexación", 20000)], ""),
    ("ya iban dos tercios y llega la otra señal: el tercer mes, todo", [("2026-12-04", COMPRA), ("2027-01-01", COMPRA), (F, LAS_DOS)], "2027-02-06", dict(**_B4), _NO, [("Pasa todo lo que tienes en ANTIFRÁGIL a la indexación", 20000)], ""),
    ("la compra de 2 meses ya está hecha: solo lo que quedara", [(F, LAS_DOS), (MZ, LAS_DOS), (AB, LAS_DOS)], "2027-04-03", dict(index=20000, oro=5000), _NO, [("Pasa todo lo que tienes en ANTIFRÁGIL a la indexación", 5000)], ""),
    ("y si no queda nada, nada", [(F, LAS_DOS), (MZ, LAS_DOS), (AB, LAS_DOS)], "2027-04-03", dict(index=20000), _NO, [], "No tienes nada en ANTIFRÁGIL"),
    ("la compra de 2 meses se hace tarde y sigue", [(F, LAS_DOS), ("2027-02-19", LAS_DOS)], "2027-02-20", dict(**_B4), _NO, [("Pasa 10.000 €", 10000)], ""),
    ("barata, sin suelo y sin alarmas: el primer tercio", [(F, D(3.0, 25))], "2027-02-06", dict(**_B4), _NO, [("Pasa 6.667 € de ANTIFRÁGIL", 20000 / 3)], ""),
    ("y el segundo espera al suelo", [(F, D(3.0, 25)), (MZ, D(3.0, 25))], "2027-03-06", dict(**_B4), _NO, [("Aportación de 1.000 €, a Global Allocation", 1000)], "Este mes se espera: hay tendencia bajista y todavía no hay suelo"),
    ("barata, sin suelo y con una alarma, pero la Fed da su señal: el primer tercio", [(F, D(3.0, 25, "paro", "fed"))], "2027-02-06", dict(**_B4), _NO, [("Pasa 6.667 € de ANTIFRÁGIL", 20000 / 3)], ""),
    ("barata, sin tendencia bajista y sin alarmas: también el segundo", [(F, D(3.0, 25, "normal")), (MZ, D(2.0, 28, "normal"))], "2027-03-06", dict(**_B4), _NO,
     [("Aportación de 1.000 €, a la indexación", 1000), ("Pasa 10.000 € de ANTIFRÁGIL", 10000)], ""),
    ("barata, sin tendencia bajista y con una alarma: se espera", [(F, D(3.0, 25, "normal", "paro"))], "2027-02-06", dict(**_B4), _NO, [], "Se espera"),
    ("compra sin nada en ANTIFRÁGIL", [(F, COMPRA)], "2027-02-06", dict(index=9000), _NO, [], "No tienes nada en ANTIFRÁGIL"),
    ("compra que no llega al mínimo", [(F, COMPRA)], "2027-02-06", dict(index=9000, oro=3000), _NO, [], "No llega a 1.001 €"),
    ("la compra se hace tarde y sigue", [(F, COMPRA), ("2027-02-19", COMPRA)], "2027-02-20", dict(**_B4), _NO, [("Pasa 6.667 €", 20000 / 3)], ""),
    ("la compra se hace tarde y ya no hay suelo", [(F, COMPRA), ("2027-02-19", BARATA)], "2027-02-20", dict(**_B4), _NO, [], "ya no se cumple lo que hace falta para comprar"),
    # ---- aportación
    ("aportación con la bolsa en burbuja: al bloque que menos pesa, y después el sexto", [(MZ, BURBUJA)], "2027-03-06", dict(index=30000, ga=5000, tendencia=5000, neutral=4000, oro=5000), _NO,
     [("Aportación de 1.000 €, a Market neutral", 1000), ("Pasa 5.000 €", 5000)], ""),
    ("aportación hecha tarde: adonde iría hoy", [(MZ, COMPRA), ("2027-03-19", BURBUJA)], "2027-03-20", dict(**_B4), _NO, [("Aportación de 1.000 €, a Global Allocation", 1000)], "ya no se hace"),
    ("aportación tarde, y hoy no se sabe adónde", [(MZ, COMPRA), ("2027-03-19", {**BARATA, "fase": None})], "2027-03-20", dict(**_B4, index=5000), _NO, [], "falta un dato para saber adónde va"),
    # ---- tope de Tercio
    ("tope de Tercio", [(F, INTER)], "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), _NO, [("Vende 5.000 € de Tercio y pásalos a ANTIFRÁGIL", 5000)], ""),
    ("tope de Tercio con compra: a la indexación", [(F, COMPRA)], "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), _NO,
     [("Pasa 6.667 € de ANTIFRÁGIL", 20000 / 3), ("Vende 5.000 € de Tercio y pásalos a la indexación", 5000)], ""),
    ("Tercio muy por encima del tope: de una vez", [(F, MUY)], "2027-02-06", dict(tercio=60000, **_B4), _NO, [("Vende 48.000 € de Tercio y pásalos a ANTIFRÁGIL", 48000)], ""),
    ("Tercio por debajo del tope", [(F, INTER)], "2027-02-06", dict(tercio=19900, gamma=5000, index=55100, **_B4), _NO, [], ""),
    ("Tercio por debajo del 15 %: ni se vende ni se completa", [(F, INTER)], "2027-02-06", dict(tercio=4000, gamma=5000, index=71000, **_B4), _NO, [], ""),
    # ---- antes del primer viernes
    ("antes del primer viernes sale lo que saldría", [(F, INTER), ("2027-02-26", BURBUJA)], "2027-03-02", dict(index=30000), {}, [("Aportación de 1.000 €, a Global Allocation", 1000, None, MZ), ("Pasa 5.000 €", 5000, None, MZ)], ""),
    ("antes del primer viernes, y no saldría nada", [("2027-01-01", INTER), ("2027-01-29", INTER)], "2027-02-02", dict(index=30000), {}, [], "no tendrías que mover nada"),
]


def casos(motor):
    mal, lote = [], []
    for que, sem, hoy, x, r, movs, avisa in CASOS:
        est = reglas.libreta_nueva()["estado"]
        for v, d in sem:
            est = reglas.avanzar(est, v, d)
        lote.append({"M": simulador.datos(hoy, v, d, "caro", est, reglas.que_toca(hoy, v, d, est, "caro")), "U": {"x": x, "r": r}})
    lote.append({"M": simulador.datos("2027-02-06", F, {**INTER, "ecy": None}, "caro", est, [("Orden del mes", reglas.FALTA, "Falta el ECY de Shiller.")]), "U": {"x": x, "r": {}}})
    sal = node(motor, "var D=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify({c:D.map(function(d){return SIM.calcula(d.M,d.U);}),"
                      "l:['','12.345,67','12345,6','12345.67','12.345','1.000.000 €','1,5','12.34.5','-5','abc','1.23.456','1,234.50'].map(SIM.lee)}));", lote)
    for (que, _, _, x, r, movs, avisa), R in zip(CASOS, sal["c"]):
        if "movs" not in R:
            mal.append(f"caso «{que}»: pregunta {[q['t'] for q in R['preguntas'] if q.get('falta')]}")
            continue
        hay = [(m["que"], m["imp"], dict(m["a"]), m["cuando"]) for m in R["movs"]]
        bien = len(hay) == len(movs) and all(h[0].startswith(w[0]) and abs(h[1] - w[1]) < 0.01 and h[3] == (w[3] if len(w) > 3 else "ahora")
                                             and (len(w) < 3 or not w[2] or h[2] == w[2]) for h, w in zip(hay, movs)) and avisa in " | ".join(R["avisos"])
        antes, despues = sum(R["antes"].values()), sum(R["x"].values())
        bien = bien and abs(despues - antes - sum(m[1] for m in hay if "portación" in m[0])) < 0.01                     # no aparece ni desaparece dinero
        if any(len(w) > 3 for w in movs):
            bien = bien and R["ahora"] == R["antes"]                                                                    # lo que aún no ha llegado no cuenta como hecho
        if any("undefined" in t or "NaN" in t or "null" in t or ".." in t for t in [*R["avisos"], *(m["que"] + m["por"] for m in R["movs"])]):
            bien = False
        if not bien:
            mal.append(f"caso «{que}»: {hay} {R['avisos']}")
    if "movs" in sal["c"][-1] or not sal["c"][-1].get("falta"):
        mal.append("sin el ECY da órdenes")
    for d, dice in ((D(3.0, 25, "bajo", "paro", "curva", "suelo"), "No hay peligro (con la bolsa barata y con suelo no se vende): alarmas encendidas, el paro y la curva de tipos. Hay suelo."),
                    (D(3.0, 25, "bajo", "paro", "curva"), "Hay peligro: alarmas encendidas, el paro y la curva de tipos. Hay tendencia bajista y todavía no hay suelo.")):
        m = simulador.datos("2027-02-06", F, d, "caro", reglas.avanzar(reglas.libreta_nueva()["estado"], F, d), [])["mercado"]
        if dice not in m:
            mal.append(f"cómo está el mercado: dice «{m}»")
    if sal["l"] != [0, 12345.67, 12345.6, 12345.67, 12345, 1000000, 1.5] + [None] * 5:
        mal.append(f"no lee bien las cantidades: {sal['l']}")
    return mal


# Errores metidos a propósito en las cuentas: (qué, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("vende sin mirar el mínimo", "if(hay<M.min){poco(hay);return;}", ""),
    ("el primer mes vende todo", "if(van===2||hay<=mueve/2){", "if(true){"),
    ("el segundo mes vende otra mitad", "if(van===2||hay<=mueve/2){", "if(hay<=mueve/2){"),
    ("con la mitad o menos no lo vende todo", "if(van===2||hay<=mueve/2){", "if(van===2){"),
    ("la mitad de los fondos, no del dinero que se mueve", "imp=Math.min(fondos,mueve/2);", "imp=fondos/2;"),
    ("sigue vendiendo el tercer mes de peligro", "if(que==='peligro'){                                            // 3\n    if(van>de){avisos.push(porque);return;}", "if(que==='peligro'){"),
    ("burbuja: siempre un sexto de lo que queda", "imp=van>=de?hay:fondos/(de+1-van);", "imp=van>=de?hay:fondos/de;"),
    ("burbuja: cuenta el PIAS desde el principio", "imp=van>=de?hay:fondos/(de+1-van);", "imp=van>=de?hay:hay/(de+1-van);"),
    ("burbuja: el último mes se olvida del PIAS", "imp=van>=de?hay:fondos/(de+1-van);", "imp=van>=de?fondos:fondos/(de+1-van);"),
    ("burbuja sin mirar el mínimo", "if(imp<M.min){if(imp>0)poco(imp);return;}", ""),
    ("burbuja: el PIAS sale el primer mes", "porque+mes,imp,van>=de);return;}", "porque+mes,imp,true);return;}"),
    ("muy cara: de una vez", "imp=Math.min(fondos,sobra/(de+1-van));", "imp=Math.min(fondos,sobra);"),
    ("muy cara: hasta la mitad", "sobra=hay-mueve/M.queda;", "sobra=hay-mueve/2;"),
    ("muy cara: se vende aunque no sobre", "if(sobra<=0){", "if(false){"),
    ("compra de una vez", "imp=van>=de?tengo:tengo/(de+1-van);", "imp=tengo;"),
    ("compra: siempre 1/3 de lo que queda", "imp=van>=de?tengo:tengo/(de+1-van);", "imp=tengo/de;"),
    ("la compra, siempre en 3 meses", "orden(m.que,m.van,m.de,m.porque)", "orden(m.que,m.van,m.que==='compra'?3:m.de,m.porque)"),
    ("la compra, siempre en 2 meses", "orden(m.que,m.van,m.de,m.porque)", "orden(m.que,m.van,m.que==='compra'?2:m.de,m.porque)"),
    ("la aportación entra después de la orden", "else if(m.entra)mov(", "else if(!m.entra)mov("),
    ("aportación al bloque que más pesa", "return c(q)<c(p)?q:p;", "return c(q)>c(p)?q:p;"),
    ("tope de Tercio al revés", "if(comprar)x.index+=sob*(1-C);else entra", "if(!comprar)x.index+=sob*(1-C);else entra"),
    ("tope de Tercio en el 25 %", "x.tercio>=0.01*M.tope*total()", "x.tercio>=0.25*total()"),
    ("reparto a partes iguales", "sort(function(a,b){return c(a)-c(b);})", "sort(function(a,b){return c(b)-c(a);})"),
    ("se hace tarde aunque todo haya cambiado", "else if(m.vale!==true)avisos", "else if(false)avisos"),
    ("se hace tarde sin saber si sigue", "else if(m.vale!==true)avisos", "else if(m.vale===false)avisos"),
    ("lo que aún no ha llegado cuenta como hecho", "ahora:prev?ya:Object.assign({},x)", "ahora:Object.assign({},x)"),
    ("lo de este mes se repite", "if(a==='si'){avisos.push('Lo de este mes ya está hecho.');return;}", ""),
    ("sigue sin datos", "if(M.falta.length)return {falta:M.falta,preguntas:[]};", ""),
]


def averias():
    libres = []
    for que, a, b in AVERIAS:
        if simulador.MOTOR.count(a) != 1:
            libres.append(f"{que} (el texto de la avería ya no está: hay que ponerla al día)")
            continue
        m = simulador.MOTOR.replace(a, b)
        try:
            mal = casos(m) or [x for h in contra_referencia(m, 14, corto=True) for x in h["mal"]]
        except Exception as ex:  # noqa
            mal = [str(ex)]
        if not mal:
            libres.append(que)
    return len(AVERIAS), libres


def node(motor, resto, datos):
    with tempfile.TemporaryDirectory() as d:
        js, dj = os.path.join(d, "s.js"), os.path.join(d, "d.json")
        open(js, "w", encoding="utf-8").write(motor + "\n" + resto)
        json.dump(datos, open(dj, "w", encoding="utf-8"))
        r = subprocess.run(["node", js, dj], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return json.loads(r.stdout)


def semanas(v, dias):
    """Lo que sabría el simulador cada sábado."""
    est, M = reglas.libreta_nueva()["estado"], []
    for x, d in zip(v, dias):
        d = d._asdict()
        est = reglas.avanzar(est, x, d)
        M.append(simulador.datos(x + dt.timedelta(days=1), x, d, "caro", est, []))
    return M


class Cartera(Z.Cartera):
    """Cuando dos bloques de ANTIFRÁGIL pesan lo mismo salvo restos de millonésimas (vacíos, por ejemplo), las INSTRUCCIONES no dicen cuál va antes: el orden de siempre."""
    def _iguala(self):
        for b in Z.BLOQUES:
            self.x[b] = 0.0 if self.x[b] < 0.01 else round(self.x[b], 4)

    def entra_en_anti(self, dinero):
        self._iguala()
        super().entra_en_anti(dinero)

    def sale_de_anti(self, dinero):
        self._iguala()
        return super().sale_de_anti(dinero)

    def al_bloque_menor(self, dinero):
        self._iguala()
        super().al_bloque_menor(dinero)


def historias(cuantas, corto=False):
    Z.Cartera = Cartera           # simular() la usa
    v, dias = P.reales()
    lote = [(f"desde {ini}", v[i:], dias[i:], ini, 1.0) for ini in ((1998, 2003, 2009, 2015) if not corto else ()) for i in [next(k for k, x in enumerate(v) if x.year >= ini and x.day <= 7)]]
    for s in range(cuantas):
        R = random.Random(s)
        lote.append((f"inventada {s}", *P.historia(R, 520), s, R.choice([1.0, 1.0, 1.6])))
    for j, (nom, v, dias, s, viva) in enumerate(lote):
        pias = (0.0, 0.05, 0.2)[j % 3]                          # parte del capital en el PIAS; cada mes entra un 1 % de eso
        r, M = P.rentas(len(v), s, viva), semanas(v, dias)
        for cap in ((1e6, 1e5, 3e4, 1e4) if not corto else (1e5, 1e4)):
            ref, hechos = [], []

            def dentro(t, c, h):
                ref.append([c.x[k] for k in ("index", "pias", "tercio", "gamma", *Z.BLOQUES)])
                hechos.append([(q, round(m)) for q, m in h])
            c = Z.Cartera(cap, pias=pias)
            x0 = dict(c.x)
            Z.simular(v, dias, r, cap, 0.0, dentro, pias=pias, mensual=cap * pias / 100)
            yield {"mensual": [cap * pias / 100 if Z.primer_viernes(z) else 0 for z in v], "nombre": f"{nom}, {cap:.0f} €, PIAS {pias:.0%}", "x0": x0, "M": M, "r": r, "ref": ref, "hechos": hechos, "centimos": cap == 3e4}


def _cache(cuantas, guardado={}):
    if cuantas not in guardado:
        guardado[cuantas] = list(historias(cuantas, True))
    return guardado[cuantas]


def contra_referencia(motor, cuantas, trozo=8, corto=False):
    todo, lote = [], []
    for h in _cache(cuantas) if corto else historias(cuantas):
        lote.append(h)
        if len(lote) == trozo:
            todo += node(motor, USUARIO, lote)
            lote = []
    return todo + (node(motor, USUARIO, lote) if lote else [])


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    s = contra_referencia(simulador.MOTOR, N)
    mal = [x for h in s for x in h["mal"]] + casos(simulador.MOTOR)
    usadas = {q for h in s for q in h["preg"]}
    mal += [f"la pregunta «{q}» no se ha probado" for q in {"mes"} ^ usadas]
    print(f"Simulador: {sum(h['movs'] for h in s)} movimientos en {len(s)} historias y {len(CASOS)} casos; fallos: {len(mal)}")
    for x in mal[:12]:
        print("  ·", x[:900])
    n, libres = averias()
    print(f"Averías metidas a propósito: {n}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
