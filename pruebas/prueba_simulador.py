"""¿EL SIMULADOR DE LA PÁGINA HACE LO QUE DICEN LAS INSTRUCCIONES? Sin consultas. Uso: python pruebas/prueba_simulador.py [historias]   (necesita node)

1. Alguien que cada sábado rellena el simulador con lo que tiene, contesta con lo que apuntó la vez anterior («Para la próxima vez») y hace lo que sale,
   tiene que acabar cada semana con la misma cartera que la simulación de referencia (simulacion.py): con las señales de 1998 a 2026 y con historias inventadas,
   con mucho y con poco dinero (cuando no se llega al mínimo de 1.001 € y no se vende, el simulador tiene que separarse de las órdenes generales de la web).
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

# El que lo usa: contesta con sus notas. Regla de la ayuda: si dio los seis pasos y la bolsa salió de ese tramo, empieza de cero; lo ya hecho este mes, no se repite.
USUARIO = r"""
var fs=require('fs'),D=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),sal=[];
function respuestas(N,M){
 var m=M.mes,r={mes:!m.previsto&&m.fecha===M.v?'no':'si',venta:String(N.partes||0),vendido:N.vendido||0,paso_van:'0'};
 if(N.paso&&N.paso.dir===(m.ecy>2.5?'sube':'baja')){r.paso_van=String(N.paso.van);r.paso_base=N.paso.base;r.paso_pas=N.paso.pas;}
 return r;}
D.forEach(function(h){
 var x=Object.assign({},h.x0),N={},mal=[],movs=0,preg={};
 for(var t=0;t<h.M.length&&mal.length<3;t++){
  if(t)SIM.TODO.forEach(function(k){x[k]*=1+h.r[t][k==='pias'?'index':k];});
  x.pias+=h.mensual[t];
  var M=h.M[t],R=SIM.calcula(M,{x:x,r:respuestas(N,M),coste:0.001});
  if(!R.ahora){mal.push(M.v+': no contesta: '+JSON.stringify(R));break;}
  R.preguntas.forEach(function(q){preg[q.id]=1;if(q.falta)mal.push(M.v+': pregunta sin respuesta '+q.id);if(q.ops&&!q.ops.some(function(o){return o[0]===respuestas(N,M)[q.id];}))mal.push(M.v+': la respuesta no está entre las opciones de '+q.id);});
  x=Object.assign({},R.ahora);movs+=R.movs.filter(function(z){return z.cuando==='ahora';}).length;
  Object.assign(N,R.notas);
  if(N.tramo&&N.paso&&N.paso.van===6&&N.paso.dir!==N.tramo)N.paso=null;N.tramo=null;
  if(h.centimos){if(N.paso)['base','pas'].forEach(function(z){N.paso[z]=SIM.lee(SIM.cent(N.paso[z]));});N.vendido=SIM.lee(SIM.cent(N.vendido||0));}        // como quien copia los números del PDF
  var tot=0,dif=0;SIM.TODO.forEach(function(k,i){tot+=h.ref[t][i];dif=Math.max(dif,Math.abs(x[k]-h.ref[t][i]));});
  if(dif>1e-6*tot+(h.centimos?1:0)){mal.push(M.v+' ('+h.nombre+'): por las INSTRUCCIONES '+JSON.stringify(h.hechos[t])+', por el simulador '+JSON.stringify(R.movs.map(function(z){return [z.que,Math.round(z.imp)];}))+' | '+JSON.stringify(R.avisos));
   SIM.TODO.forEach(function(k,i){x[k]=h.ref[t][i];});}}
 sal.push({nombre:h.nombre,movs:movs,mal:mal,preg:Object.keys(preg)});});
console.log(JSON.stringify(sal));
"""


# Situaciones contadas una a una: (qué es, [(viernes, ecy, puntos, aviso, sobre su media)], día en que se mira, lo que tiene, lo que contesta, [(qué movimiento, euros)], lo que avisa)
_NO, _B4 = {"mes": "no"}, dict(ga=5000, tendencia=5000, neutral=5000, oro=5000)
MUY, CARA, BARATA = [("2027-02-05", 1.0, 0, False, True)], [("2027-02-05", 2.0, 10, False, True)], [("2027-02-05", 3.0, 15, False, True)]
AVISO, AVISO4 = [("2027-02-05", 2.0, 10, True, False)], [("2027-04-02", 2.0, 10, True, False)]
FU1 = [("2027-02-05", 2.0, 60, False, True)]                      # el primer mes de una compra fuerte
CASOS = [
    ("tope de Tercio", CARA, "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), _NO, [("Vende 5.000 € de Tercio y pásalos a ANTIFRÁGIL", 5000)], ""),
    ("tope de Tercio con bolsa barata", BARATA, "2027-02-06", dict(tercio=20000, gamma=5000, index=75000), _NO, [("Vende 5.000 € de Tercio y pásalos a la indexación", 5000)], ""),
    ("tope de Tercio con aviso y bolsa barata: a ANTIFRÁGIL", [("2027-02-05", 3.0, 15, True, False)], "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), _NO,
     [("Vende la mitad de la indexación", 27500), ("Vende 5.000 € de Tercio y pásalos a ANTIFRÁGIL", 5000)], ""),
    ("Tercio muy por encima del tope: de una vez, sin preguntar nada", MUY, "2027-02-06", dict(tercio=60000, gamma=0, **_B4), _NO, [("Vende 48.000 € de Tercio y pásalos a ANTIFRÁGIL", 48000)], ""),
    ("Tercio por debajo del tope", CARA, "2027-02-06", dict(tercio=19900, gamma=5000, index=55100, **_B4), _NO, [], ""),
    ("Tercio por debajo del 15 %: ni se vende ni se completa", CARA, "2027-02-06", dict(tercio=4000, gamma=5000, index=71000, **_B4), _NO, [], ""),
    ("con aviso se vende la indexación y no Tercio", AVISO, "2027-02-06", dict(tercio=15000, gamma=5000, index=60000, **_B4), _NO, [("Vende la mitad de la indexación", 30000)], ""),
    ("el ejemplo del punto 6 de las INSTRUCCIONES", AVISO, "2027-02-06", dict(index=4000, oro=3100, ga=1800, tendencia=2500, neutral=2600), _NO,
     [("Vende la mitad de la indexación", 2000, dict(ga=1200, tendencia=500, neutral=300))], ""),
    ("aviso sin indexación", AVISO, "2027-02-06", _B4, _NO, [], "no tienes indexación que vender"),
    ("aviso, y la mitad no llega a 1.001 €: toda de una vez", AVISO, "2027-02-06", dict(index=2001, **_B4), _NO, [("Vende toda la indexación", 2001)], ""),
    ("aviso, y toda no llega", AVISO, "2027-02-06", dict(index=1000, **_B4), _NO, [], "no llega a 1.001 €"),
    ("aviso, y la mitad llega justo", AVISO, "2027-02-06", dict(index=2002, **_B4), _NO, [("Vende la mitad", 1001)], ""),
    ("segundo mes con aviso: el resto", [*AVISO4, ("2027-05-07", 2.0, 10, True, False)], "2027-05-08", dict(index=9000, ga=14000), {**_NO, "venta": "1", "vendido": 9000}, [("Vende toda la indexación", 9000)], ""),
    ("segundo mes con aviso, para quien la primera vez no tenía: la mitad", [*AVISO4, ("2027-05-07", 2.0, 10, True, False)], "2027-05-08", dict(index=9000, **_B4), {**_NO, "venta": "0"}, [("Vende la mitad de la indexación", 4500)], ""),
    ("un aviso a mitad de mes no cuenta", [*CARA, ("2027-02-12", 2.0, 10, True, False)], "2027-02-13", dict(index=9000, **_B4), {"mes": "si"}, [], "ya está hecho"),
    ("la vuelta con bolsa cara: 1/3 de lo vendido", [*AVISO4, ("2027-05-07", 2.0, 10, False, True)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "venta": "2", "vendido": 60000},
     [("Pasa 20.000 € de ANTIFRÁGIL a la indexación", 20000)], ""),
    ("la vuelta con bolsa barata: 1/3 de todo ANTIFRÁGIL", [*AVISO4, ("2027-05-07", 3.0, 15, False, True)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "venta": "2", "vendido": 60000},
     [("Pasa 40.000 € de ANTIFRÁGIL a la indexación", 40000)], ""),
    ("la vuelta con bolsa muy cara: nada", [*AVISO4, ("2027-05-07", 1.0, 50, False, True)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "venta": "2"}, [], "no se vuelve"),
    ("sin la media se espera, aunque haya 49 puntos", [*AVISO4, ("2027-05-07", 3.0, 49, False, False)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "venta": "2", "vendido": 60000}, [], "Este mes se espera"),
    ("compra fuerte con bolsa cara: 1/3 de ANTIFRÁGIL, sin preguntar nada", [("2027-02-05", 1.5, 60, False, True)], "2027-02-06", dict(index=9000, **_B4), _NO, [("Pasa 6.667 € de ANTIFRÁGIL a la indexación", 20000 / 3)], "el ECY no cuenta este mes"),
    ("compra fuerte después de una venta: 1/3 de todo, y sustituye a la vuelta", [*AVISO4, ("2027-05-07", 2.0, 60, True, False)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), _NO, [("Pasa 40.000 € de ANTIFRÁGIL a la indexación", 40000, dict(index=40000))], ""),
    ("compra fuerte, segundo mes: la mitad de lo que queda, sin 60 puntos", [*FU1, ("2027-03-05", 2.0, 10, False, True)], "2027-03-06", dict(index=9000, **_B4), _NO, [("Pasa 10.000 € de ANTIFRÁGIL a la indexación", 10000), ("Aportación de 1.000 €, a la indexación", 1000)], ""),
    ("compra fuerte, tercer mes: todo", [*FU1, ("2027-03-05", 2.0, 10, False, True), ("2027-04-02", 2.0, 10, False, True)], "2027-04-03", dict(index=9000, **_B4), _NO, [("Pasa todo lo que queda en ANTIFRÁGIL a la indexación", 20000, dict(index=20000))], ""),
    ("compra fuerte empezada: este mes se espera", [*FU1, ("2027-03-05", 3.0, 15, False, False)], "2027-03-06", dict(index=9000, **_B4), _NO, [("Aportación de 1.000 €, a Global Allocation", 1000)], "Este mes se espera: la compra fuerte sigue"),
    ("compra fuerte empezada, y salta el aviso: la mitad de la indexación, sin preguntar nada", [*FU1, ("2027-03-05", 2.0, 10, False, False), ("2027-04-02", 2.0, 10, True, False)], "2027-04-03", dict(index=9000, **_B4), _NO, [("Vende la mitad de la indexación", 4500)], ""),
    ("compra fuerte empezada, y bolsa muy cara: 1/6 a ANTIFRÁGIL", [*FU1, ("2027-03-05", 2.0, 10, False, False), ("2027-04-02", 1.0, 0, False, True)], "2027-04-03", dict(index=9000, **_B4), {**_NO, "paso_van": "0"}, [("Pasa 1.500 € de la indexación a ANTIFRÁGIL", 1500)], ""),
    ("compra fuerte, segundo mes, tarde y ya bajo la media", [*FU1, ("2027-03-05", 2.0, 10, False, False), ("2027-04-02", 2.0, 10, False, True), ("2027-04-16", 2.0, 10, False, False)], "2027-04-17", dict(index=9000, **_B4), _NO, [], "los datos han cambiado"),
    ("compra fuerte sin nada en ANTIFRÁGIL", [("2027-02-05", 3.0, 65, False, True)], "2027-02-06", dict(index=9000), _NO, [], "no tienes nada en ANTIFRÁGIL"),
    ("compra fuerte y ANTIFRÁGIL no llega", [("2027-02-05", 3.0, 65, False, True)], "2027-02-06", dict(index=9000, oro=3000), _NO, [], "no llega a 1.001 €, así que no se mueve y se suma"),
    ("con bolsa muy cara, el suelo completo no compran ni venden", [("2027-02-05", 1.49, 50, False, True)], "2027-02-06", dict(index=9000, **_B4), _NO, [], "con 50 puntos o más no se vende indexación"),
    ("compra fuerte y aportación con bolsa cara: las dos a la indexación", [("2027-03-05", 2.0, 60, False, True)], "2027-03-06", dict(index=9000, **_B4), _NO,
     [("Pasa 6.667 € de ANTIFRÁGIL a la indexación", 20000 / 3), ("Aportación de 1.000 €, a la indexación", 1000)], ""),
    ("tope de Tercio con compra fuerte: a la indexación", [("2027-02-05", 2.0, 60, False, True)], "2027-02-06", dict(tercio=20000, gamma=5000, index=55000, **_B4), _NO,
     [("Pasa 6.667 € de ANTIFRÁGIL a la indexación", 20000 / 3), ("Vende 5.000 € de Tercio y pásalos a la indexación", 5000)], ""),
    ("la compra fuerte se hace tarde y sigue la señal", [("2027-02-05", 2.0, 60, False, True), ("2027-02-19", 2.0, 60, False, True)], "2027-02-20", dict(index=9000, **_B4), _NO, [("Pasa 6.667 € de ANTIFRÁGIL a la indexación", 20000 / 3)], ""),
    ("la compra fuerte se hace tarde y ya no hay señal", [("2027-02-05", 2.0, 60, False, True), ("2027-02-19", 2.0, 45, False, True)], "2027-02-20", dict(index=9000, **_B4), _NO, [], "ahora no hay señal de compra"),
    ("la compra fuerte se hace tarde y la bolsa ya está muy cara", [("2027-02-05", 1.5, 60, False, True), ("2027-02-19", 1.4, 50, False, True)], "2027-02-20", dict(index=9000, **_B4), _NO, [], "ahora la bolsa está muy cara"),
    ("quien no vendió no espera: bolsa barata, 1/6", [*AVISO4, ("2027-05-07", 3.0, 49, False, False)], "2027-05-08", dict(ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "venta": "0", "paso_van": "0"},
     [("Pasa 20.000 € de ANTIFRÁGIL a la indexación", 20000)], ""),
    ("1/6 pequeño espera", MUY, "2027-02-06", dict(index=4800), {**_NO, "paso_van": "0"}, [], "800 € no llega a 1.001 €"),
    ("y al mes siguiente se suma", MUY, "2027-02-06", dict(index=4800), {**_NO, "paso_van": "1", "paso_base": 4800, "paso_pas": 0}, [("Pasa 1.600 € de la indexación", 1600)], ""),
    ("lo de este mes ya está hecho", MUY, "2027-02-20", dict(index=30000), {"mes": "si"}, [], "ya está hecho"),
    ("se hace tarde, con todo igual", [*MUY, ("2027-02-19", 1.1, 0, False, True)], "2027-02-20", dict(index=30000), {**_NO, "paso_van": "0"}, [("Pasa 5.000 € de la indexación", 5000)], ""),
    ("se hace tarde y el ECY ha cambiado de tramo", [*MUY, ("2027-02-19", 1.6, 10, False, True)], "2027-02-20", dict(index=30000), _NO, [], "ya no se hace"),
    ("la venta se hace tarde y ya no hay aviso", [*AVISO, ("2027-02-19", 2.0, 10, False, True)], "2027-02-20", dict(index=30000), _NO, [], "ya no se hace: ahora no hay aviso"),
    ("antes del primer viernes sale lo que saldría", [("2027-02-05", 2.0, 10, False, True), ("2027-02-26", 1.0, 0, False, True)], "2027-03-02", dict(index=30000), {"paso_van": "0"},
     [("Aportación de 1.000 €, a Global Allocation", 1000, None, "2027-03-05"), ("Pasa 5.000 € de la indexación", 5000, None, "2027-03-05")], ""),
    ("el PIAS no se toca con el primer 1/6", MUY, "2027-02-06", dict(index=30000, pias=6000), {**_NO, "paso_van": "0"}, [("Pasa 5.000 € de la indexación a ANTIFRÁGIL", 5000)], "El PIAS no se toca este mes"),
    ("solo PIAS, segundo mes: nada", MUY, "2027-02-06", dict(pias=6000, **_B4), {**_NO, "paso_van": "1"}, [], "este es el paso 2 de 6"),
    ("solo PIAS, sexto mes: entero", MUY, "2027-02-06", dict(pias=6000, **_B4), {**_NO, "paso_van": "5"}, [("Pasa toda la indexación que queda, con el PIAS entero, a ANTIFRÁGIL", 6000)], ""),
    ("último 1/6: los fondos y el PIAS entero", MUY, "2027-02-06", dict(index=5000, pias=6000), {**_NO, "paso_van": "5", "paso_base": 30000, "paso_pas": 25000}, [("Pasa toda la indexación que queda, con el PIAS entero", 11000)], ""),
    ("último 1/6, y entre los dos no llegan", MUY, "2027-02-06", dict(index=300, pias=700), {**_NO, "paso_van": "5", "paso_base": 1800, "paso_pas": 0}, [], "no llega a 1.001 €"),
    ("aviso: la mitad de los fondos; el PIAS, no", AVISO, "2027-02-06", dict(index=9000, pias=6000, **_B4), _NO, [("Vende la mitad de los fondos de indexación", 4500)], ""),
    ("segundo mes con aviso: el resto y el PIAS", [*AVISO4, ("2027-05-07", 2.0, 10, True, False)], "2027-05-08", dict(index=4500, pias=6000, ga=14000), {**_NO, "venta": "1", "vendido": 4500}, [("Vende toda la indexación que te queda, con el PIAS entero", 10500)], ""),
    ("aviso con solo PIAS: entero, de una vez", AVISO, "2027-02-06", dict(pias=6000, **_B4), _NO, [("Vende toda la indexación que te queda, con el PIAS entero", 6000)], ""),
    ("con bolsa barata el PIAS no recibe nada", BARATA, "2027-02-06", dict(pias=6000, ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "paso_van": "0"}, [("Pasa 20.000 € de ANTIFRÁGIL a la indexación", 20000, dict(index=20000))], ""),
    ("se hace tarde y ahora el suelo está completo", [*MUY, ("2027-02-19", 1.0, 50, False, True)], "2027-02-20", dict(index=30000), _NO, [], "hay 50 puntos, y con 50 o más no se vende"),
    ("con aviso y un ECY por encima de 5 no se vende: 1/6 a la indexación", [("2027-02-05", 5.1, 50, True, False)], "2027-02-06", dict(index=9000, ga=30000, tendencia=30000, neutral=30000, oro=30000), {**_NO, "paso_van": "0"}, [("Pasa 20.000 € de ANTIFRÁGIL a la indexación", 20000)], ""),
    ("con aviso y un ECY de 5 justo se vende", [("2027-02-05", 5.0, 15, True, False)], "2027-02-06", dict(index=9000, **_B4), _NO, [("Vende la mitad de la indexación", 4500)], ""),
    ("la venta se hace tarde y el ECY ya pasa de 5", [("2027-02-05", 4.9, 15, True, False), ("2027-02-19", 5.1, 50, True, False)], "2027-02-20", dict(index=30000), _NO, [], "ahora hay 50 puntos, y con 50 o más no se vende"),
]


def casos(motor):
    mal, lote = [], []
    for que, sem, hoy, x, r, movs, avisa in CASOS:
        est = reglas.libreta_nueva()["estado"]
        for v, e, p, a, so in sem:
            est = reglas.avanzar(est, v, a, P.suelo(e, p), p, e, p, so)
        M = simulador.datos(hoy, v, e, p, p, P.suelo(e, p), a, "caro", est, P.web(reglas, est, dt.date.fromisoformat(v), e, p, p, P.suelo(e, p), a, so, dias=(dt.date.fromisoformat(hoy) - dt.date.fromisoformat(v)).days), so)
        lote.append({"M": M, "U": {"x": x, "r": r}})
    est = reglas.libreta_nueva()["estado"]                          # el último mes de la vuelta con bolsa barata: en las notas, los seis pasos quedan dados
    for v, a, so in (("2027-04-02", True, False), ("2027-05-07", False, True), ("2027-06-04", False, True), ("2027-07-02", False, True)):
        est = reglas.avanzar(est, v, a, False, 15, 3.0, 15, so)
    lote.append({"M": simulador.datos("2027-07-03", v, 3.0, 0, 0, False, False, "caro", est, [], True), "U": {"x": dict(index=60000, ga=30000), "r": {"mes": "no", "venta": "1", "vendido": 0}}})
    lote.append({"M": simulador.datos("2027-02-06", "2027-02-05", None, 0, 0, False, False, "caro", est, [("Paso de cada mes", reglas.FALTA, "Falta el ECY de Shiller.")], None), "U": {"x": x, "r": {}}})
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
        if que.startswith("compra fuerte") and ", y " not in que and "empezada" not in que:                                                                              # no queda nada apuntado para la próxima vez
            bien = bien and [R["notas"].get(z, "nada") for z in ("partes", "vendido", "paso")] == [0, 0, None]
        if any(len(w) > 3 for w in movs):
            bien = bien and R["ahora"] == R["antes"] and not R["notas"]                                              # lo que aún no ha llegado no cuenta como hecho
        if not bien:
            mal.append(f"caso «{que}»: {hay} {R['avisos']}")
    R = sal["c"][-2]
    if [m["que"] for m in R.get("movs", [])] != ["Pasa todo lo que queda en ANTIFRÁGIL a la indexación"] or R["notas"]["paso"] != {"dir": "sube", "van": 6, "base": 0, "pas": 0} or R["notas"]["partes"]:
        mal.append(f"el último mes de la vuelta: {R}")
    if "movs" in sal["c"][-1] or not sal["c"][-1].get("falta"):
        mal.append("sin el ECY da órdenes")
    if sal["l"] != [0, 12345.67, 12345.6, 12345.67, 12345, 1000000, 1.5] + [None] * 5:
        mal.append(f"no lee bien las cantidades: {sal['l']}")
    return mal


# Errores metidos a propósito en las cuentas: (qué, texto, texto cambiado). Todos tienen que ser detectados
AVERIAS = [
    ("vende sin mirar el mínimo", "else if(tengo>=M.min){", "else if(tengo>0){"),
    ("vende la mitad aunque no llegue", "mitad=partes===0&&x.index/2>=M.min", "mitad=partes===0&&x.index>0"),
    ("vende sin aviso", "if(m.vende){                                                    // 3. Venta", "if(true){"),
    ("el segundo mes vende otra mitad", "mitad=partes===0&&x.index/2>=M.min", "mitad=x.index/2>=M.min"),
    ("el aviso no corta la vuelta", "if(hechas)partes=hechas=0;", ""),
    ("quien no vendió espera la vuelta", "&&!parada&&!partes&&!volviendo,", "&&!parada&&pr.fase==='normal'&&!volviendo,"),
    ("sin compra fuerte", "}else if(m.fuerte){", "}else if(false){"),
    ("compra fuerte sin mirar el mínimo", "if(q>=M.min)aIndex", "if(q>0)aIndex"),
    ("compra fuerte de una vez", "var q=anti()/(M.tramos-m.fuerte+1);", "var q=anti();"),
    ("compra fuerte: siempre 1/3 de lo que queda", "var q=anti()/(M.tramos-m.fuerte+1);", "var q=anti()/M.tramos;"),
    ("esperando la compra fuerte cuenta el ECY", "&&!parada&&", "&&"),
    ("compra fuerte tarde, sin mirar la media", "m.fuerte>1&&M.vuelve", "m.fuerte>1"),
    ("terminada la compra, la aportación va a ANTIFRÁGIL", "var ent=fuerte||senal||barata&&", "var ent=fuerte||barata&&"),
    ("la compra fuerte se hace tarde sin señal", "if(tarde&&!(!M.vende&&M.ecy>=M.muycara&&(M.suelo||m.fuerte>1&&M.vuelve)))avisos", "if(false)avisos"),
    ("con compra fuerte cuenta también el ECY", "!m.vende&&!m.fuerte&&!parada", "!m.vende&&!parada"),
    ("con compra fuerte la aportación va a ANTIFRÁGIL", "var ent=fuerte||senal||barata&&", "var ent=barata&&"),
    ("la compra fuerte deja la vuelta pendiente", "notas.paso=null;notas.partes=0;notas.vendido=0;", "notas.paso=null;"),
    ("la compra fuerte no termina el paso empezado", "notas.paso=null;notas.partes=0;notas.vendido=0;", "notas.partes=0;notas.vendido=0;"),
    ("vuelve con la bolsa muy cara", "if(muycara){avisos.push('Con la bolsa", "if(false){avisos.push('Con la bolsa"),
    ("vuelve sin esperar", "else if(m.vuelve){", "else if(true){"),
    ("con bolsa cara vuelve todo", "barata?anti():Math.min(vendido,anti())", "anti()"),
    ("la vuelta, un tercio de lo que queda", "todo/(M.vuelta-hechas)", "todo/M.vuelta"),
    ("no apunta lo que ha vuelto", "vendido=Math.max(0,vendido-parte);", ""),
    ("no suma lo vendido", "partes++;vendido+=imp;", "partes++;vendido=imp;"),
    ("tras la vuelta empiezan otros pasos", "notas.paso=barata?{dir:'sube',van:M.partes,base:0,pas:0}:null;", ""),
    ("el último 1/6 se olvida del PIAS", "hay+(fin||0):", "hay:"),
    ("el PIAS sale antes del último 1/6", ",s.imp,s.van===M.partes);", ",s.imp,true);"),
    ("con el aviso, la mitad cuenta también el PIAS", "x.index/2>=M.min,imp=mitad?x.index/2:tengo", "tengo/2>=M.min,imp=mitad?tengo/2:tengo"),
    ("con el aviso no se vende el PIAS", "var tengo=x.index+x.pias,", "var tengo=x.index,"),
    ("un sexto de lo que queda", "Math.min(base*k/M.partes-pas,hay)", "Math.min(hay/M.partes,hay)"),
    ("el sexto mes no lo pasa todo", "var imp=k===M.partes?hay+(fin||0):", "var imp="),
    ("con el suelo completo vende indexación", "else if(cuenta&&muycara&&!m.suelo){", "else if(cuenta&&muycara){"),
    ("aportación al bloque que más pesa", "return c(q)<c(p)?q:p;", "return c(q)>c(p)?q:p;"),
    ("durante la vuelta la aportación no va a la indexación", "barata&&(cuenta||volviendo||m.fuerte&&sigue);", "barata&&(cuenta||m.fuerte&&sigue);"),
    ("tope de Tercio al revés", "if(ent)x.index+=sob*(1-C);else entra", "if(!ent)x.index+=sob*(1-C);else entra"),
    ("reparto a partes iguales", "sort(function(a,b){return c(a)-c(b);})", "sort(function(a,b){return c(b)-c(a);})"),
    ("se hace tarde aunque todo haya cambiado", "sigue=!tarde||tramo&&!M.vende&&!(muycara&&M.suelo);", "sigue=true;"),
    ("la venta se hace tarde sin aviso", "if(tarde&&!M.vende)avisos", "if(false)avisos"),
    ("lo que aún no ha llegado cuenta como hecho", "ahora:prev?ya:Object.assign({},x)", "ahora:Object.assign({},x)"),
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


def semanas(v, e, p, a, so, hasta=None):
    """Lo que sabría el simulador cada sábado."""
    est, M = reglas.libreta_nueva()["estado"], []
    for t in range(hasta or len(v)):
        compl = P.suelo(e[t], p[t])
        est = reglas.avanzar(est, v[t], a[t], compl, p[t], e[t], p[t], so[t])
        M.append(simulador.datos(v[t] + dt.timedelta(days=1), v[t], e[t], p[t], p[t], compl, a[t], "caro", est, [], so[t]))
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
    v, e, p, a, so = P.reales()
    lote = [(f"desde {ini}", v[i:], e[i:], p[i:], a[i:], so[i:], ini, 1.0) for ini in ((1998, 2003, 2009, 2015) if not corto else ()) for i in [next(k for k, x in enumerate(v) if x.year >= ini and x.day <= 7)]]
    for s in range(cuantas):
        R = random.Random(s)
        lote.append((f"inventada {s}", *P.historia(R, 520), s, R.choice([1.0, 1.0, 1.6])))
    for j, (nom, v, e, p, a, so, s, viva) in enumerate(lote):
        pias = (0.0, 0.05, 0.2)[j % 3]                          # parte del capital en el PIAS; cada mes entra un 1 % de eso
        r, M = P.rentas(len(v), s, viva), semanas(v, e, p, a, so)
        for cap in ((1e6, 1e5, 3e4, 1e4) if not corto else (1e5, 1e4)):
            ref, hechos = [], []

            def dentro(t, c, h):
                ref.append([c.x[k] for k in ("index", "pias", "tercio", "gamma", *Z.BLOQUES)])
                hechos.append([(q, round(m)) for q, m in h])
            c = Z.Cartera(cap, pias=pias)
            x0 = dict(c.x)
            Z.simular(v, e, p, a, r, cap, 0.0, dentro, sobre=so, pias=pias, mensual=cap * pias / 100)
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
    mal += [f"la pregunta «{q}» no se ha probado" for q in {"mes", "venta", "vendido", "paso_van", "paso_base", "paso_pas"} ^ usadas]
    print(f"Simulador: {sum(h['movs'] for h in s)} movimientos en {len(s)} historias y {len(CASOS)} casos; fallos: {len(mal)}")
    for x in mal[:12]:
        print("  ·", x[:900])
    n, libres = averias()
    print(f"Averías metidas a propósito: {n}; sin detectar: {len(libres)}")
    for x in libres:
        print("  ·", x)
    sys.exit(1 if mal or libres else 0)
