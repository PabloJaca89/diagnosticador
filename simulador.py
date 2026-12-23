"""EL SIMULADOR: el autor escribe en la página lo que tiene en ese momento y sale lo que le toca, en euros, con un PDF para guardar.

Todo pasa en su navegador: lo que escribe no se guarda, no se envía y no lo ve la web. La página solo lleva los datos de mercado y las órdenes que ya son
públicas (datos()). Las cuentas (MOTOR) siguen las INSTRUCCIONES y se comprueban semana a semana contra pruebas/simulacion.py (pruebas/prueba_simulador.py).
"""
import json

import pandas as pd

import reglas


def datos(hoy, viernes, ecy, punt, punt_max, compra, aviso, dolar, est, entradas, toca):
    """Lo que el simulador necesita saber del mercado. est: el «estado» de la libreta, ya avanzado; entradas: sus viernes; toca: lo que da reglas.que_toca."""
    hoy, v = pd.Timestamp(hoy).normalize(), f"{pd.Timestamp(viernes):%Y-%m-%d}"
    d = lambda x: f"{pd.Timestamp(x):%Y-%m-%d}"
    base = {"hoy": d(hoy), "v": v, "falta": [f"{a}: {c}" for a, b, c in toca if b == reglas.FALTA],
            "min": reglas.MINIMO, "aporte": reglas.APORTACION, "tercio": reglas.FIJO, "gamma5": reglas.FIJO_GAMMA, "tope": reglas.TOPE_TERCIO, "partes": reglas.PARTES,
            "barata": reglas.ECY_BARATA, "muycara": reglas.ECY_MUY_CARA, "g": reglas.ECY_GAMMA, "espera": reglas.ESPERA, "senal": reglas.COMPRA,
            "fondo": {"caro": reglas.FONDO_ACWI, "barato": reglas.FONDO_SP}.get(dolar)}
    if est is None or base["falta"]:
        return {**base, "falta": base["falta"] or ["No se han podido preparar las órdenes de hoy."]}
    m, pv = est["mes"], reglas.primer_viernes(hoy.year, hoy.month)
    hecho = bool(m) and (m["mes"] == f"{hoy:%Y-%m}" or v in (m["viernes"], *m["fechas"].values()))        # como en reglas.que_toca
    fut = est if hecho else reglas.avanzar(est, pv, aviso, compra, punt, ecy, punt_max)                   # antes del primer viernes: lo que saldría con los datos de hoy
    m = fut["mes"]
    fecha = max([m["viernes"], *m["fechas"].values()])
    ve = est["venta"]
    desde = ve.get("primera") or v
    return {**base, "ecy": ecy, "punt": punt, "compra": bool(compra), "vende": bool(aviso and compra is False), "dolar": dolar,
            "venta": ve, "gamma": est["gamma"], "adelantada": (fut if m["aportacion"] == "adelanto" else est)["adelantada"],
            "viernes": [[x[0], bool(x[1] and x[2] is False)] for x in entradas if desde <= x[0] <= v],     # desde la primera venta: ¿había aviso cada viernes?
            "mes": {"previsto": not hecho, "fecha": fecha, "ecy": m["ecy"], "compra": bool(m["compra"]), "aviso": m["aviso"], "cuenta": m["cuenta"], "aportacion": m["aportacion"],
                    "van": m.get("van"), "gamma": m["gamma"]},
            "prox": d(reglas.proxima_revision(hoy)) if hecho else d(pv), "prox_apor": d(reglas.proxima_aportacion(hoy, despues=hecho))}


# Las cuentas. Sin nada de la página: así se pueden probar solas (node). calcula(M, U): M, lo que da datos(); U = {x: euros en cada sitio, r: respuestas,
# coste: solo para las pruebas}. Va preguntando lo que necesita: si falta una respuesta, devuelve las preguntas; si no, el resultado.
MOTOR = r"""
var SIM=(function(){
 var B=['ga','tendencia','neutral','oro'],TODO=['index','tercio','gamma'].concat(B);
 var NOM={index:'Indexación',tercio:'Tercio Capital',gamma:'Gamma Global',ga:'Global Allocation',tendencia:'DBMFE',neutral:'Market neutral (GEAR y AQR)',oro:'Oro'};
 function f(d){return d.slice(8,10)+'-'+d.slice(5,7)+'-'+d.slice(0,4);}
 function mas(d,s){var x=new Date(d+'T12:00:00Z');x.setUTCDate(x.getUTCDate()+7*s);return x.toISOString().slice(0,10);}
 function n(x){var s=String(Math.round(Math.abs(x))).replace(/\B(?=(\d{3})+(?!\d))/g,'.');return (Math.round(x)<0?'-':'')+s;}
 function eur(x){return n(x)+' €';}
 function cent(x){var c=Math.round(100*x),d=c%100;return n(Math.floor(c/100))+(d?','+(d<10?'0':'')+d:'')+' €';}      // lo que hay que volver a escribir, con céntimos
 function lee(t){t=String(t).replace(/[\s€\u00a0]/g,'');if(t==='')return 0;
  if(/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t)||/^\d+(,\d{1,2})?$/.test(t))return parseFloat(t.replace(/\./g,'').replace(',','.'));
  if(/^\d+\.\d{1,2}$/.test(t))return parseFloat(t);return NaN;}
 function calcula(M,U){
  var x={},r=U.r||{},C=U.coste||0,P=[],movs=[],avisos=[],notas={},fase='ahora';
  TODO.forEach(function(k){x[k]=+U.x[k]||0;});
  var antes=Object.assign({},x);
  function Falta(){}
  function pide(q){P.push(q);if(r[q.id]===undefined||r[q.id]===''||r[q.id]===null)q.falta=true;return r[q.id];}
  function para(){if(P.some(function(q){return q.falta;}))throw new Falta();}
  function c(k){return x[k]<0.01?0:Math.round(1e4*x[k]);}                     // en empate (dos bloques vacíos), el orden de siempre
  function anti(){return B.reduce(function(a,b){return a+x[b];},0);}
  function total(){return TODO.reduce(function(a,b){return a+x[b];},0);}
  function mov(que,por,imp,hace){var a=Object.assign({},x);hace();var de=[],a_=[];
   TODO.forEach(function(k){var d=x[k]-a[k];if(d<-0.005)de.push([k,-d]);if(d>0.005)a_.push([k,d]);});movs.push({que:que,por:por,imp:imp,de:de,a:a_,cuando:fase});}
  // punto 6: reparto dentro de ANTIFRÁGIL
  function entra(d){var meta=(anti()+d)/4;B.slice().sort(function(a,b){return c(a)-c(b);}).forEach(function(b){var m=Math.min(Math.max(0,meta-x[b]),d);x[b]+=m;d-=m;});B.forEach(function(b){x[b]+=d/4;});}
  function sale(d){d=Math.min(d,anti());var meta=(anti()-d)/4,q=d;B.slice().sort(function(a,b){return c(b)-c(a);}).forEach(function(b){var m=Math.min(Math.max(0,x[b]-meta),q);x[b]-=m;q-=m;});
   var a=anti();if(q>1e-9&&a>0)B.forEach(function(b){x[b]-=x[b]*q/a;});return d;}
  function aIndex(que,por,m){mov(que,por,m,function(){x.index+=sale(m)*(1-C);});}
  function aAnti(que,por,m){                                      // punto 8: lo que sale de la indexación completa primero Gamma Global, si le falta de un chollazo
   mov(que,por+(debe&&0.01*M.gamma5*total()-x.gamma>=1?' Antes se completa Gamma Global.':''),m,function(){x.index-=m;m*=1-C;
    if(debe){var g=Math.min(Math.max(0,0.01*M.gamma5*(total()+m)-x.gamma),m);x.gamma+=g;m-=g;}entra(m);});
   if(debe&&0.01*M.gamma5*total()-x.gamma<1){debe=false;notas.gamma='ok';}}
  function sexto(nom,hay,que){                                    // punto 2: un sexto de lo que había al empezar; el sexto mes, todo; por debajo del mínimo se acumula
   var van=+pide({id:nom+'_van',t:que.t,ay:que.ay,ops:que.ops});para();var base=hay,pas=0;
   if(van>0&&van<M.partes){base=pide({id:nom+'_base',t:que.base,eur:1});pas=pide({id:nom+'_pas',t:que.pas,ay:que.ayp,eur:1});para();base=+base;pas=+pas;}
   return cuenta6(van,base,pas,hay);}
  function cuenta6(van,base,pas,hay){var k=Math.min(M.partes,van+1);if(base<1){base=hay;pas=base*(k-1)/M.partes;}
   var imp=k===M.partes?hay:Math.min(base*k/M.partes-pas,hay),va=imp>=M.min;
   return {van:k,imp:va?imp:0,junta:va?0:imp,nota:{van:k,base:base,pas:va?base*k/M.partes:pas}};}
  var debe=false,vendio=true,ve=M.venta,ga=M.gamma,mitad;
  try{
   if(M.falta.length)return {falta:M.falta,preguntas:[]};
   // ---- 3. Venta por el aviso
   if(ve.fase==='vendida'){
    var a=pide({id:'venta',t:'Hubo aviso de venta el '+f(ve.primera)+'. ¿Qué has vendido ya de la indexación por ese aviso?',
     ops:[['nada','Nada (no tenía, no llegaba al mínimo o aún no lo he hecho)'],['una','La primera mitad'],['dos','Las dos mitades, o la segunda ya no tocaba']]});para();
    if(a==='nada'){
     mitad=x.index/2;vendio=false;
     deGamma();
     if(M.vende&&mitad>=M.min){vendio=true;notas.venta='una';notas.venta_fecha=M.v;notas.paso=null;
      aAnti('Vende la mitad de la indexación y pásala a ANTIFRÁGIL','Hay aviso de venta. La otra mitad, el '+f(mas(M.v,M.espera))+', si ese viernes sigue el aviso.',mitad);}
     else avisos.push(x.index<=0?'Aviso de venta: no tienes indexación que vender.':M.vende?'Aviso de venta: la mitad de tu indexación no llega a '+eur(M.min)+', así que no se vende.':'Ya no hay aviso de venta: no se vende nada.');
    }else if(a==='una'){
     var fs=M.viernes.filter(function(z){return z[1];}),d1=ve.primera;
     if(fs.length>1){d1=pide({id:'venta_fecha',t:'¿Con el cierre de qué viernes salió esa venta?',sel:1,ops:fs.map(function(z){return [z[0],f(z[0])+(z[0]===ve.primera?' (el primero con aviso)':'')];})});para();}
     deGamma();
     var d2=mas(d1,M.espera),h=M.viernes.filter(function(z){return z[0]>=d2;})[0];
     if(!h)avisos.push('La otra mitad de la indexación se mira el '+f(d2)+': se vende solo si ese viernes sigue el aviso.');
     else{notas.venta='dos';
      if(h[1]&&M.vende&&x.index>=M.min)aAnti('Vende la otra mitad de la indexación y pásala a ANTIFRÁGIL','El aviso sigue '+M.espera+' semanas después.',x.index);
      else avisos.push(x.index>0&&x.index<M.min?'Lo que queda en la indexación no llega a '+eur(M.min)+': no se vende.':'La otra mitad no se vende: a las '+M.espera+' semanas ya no había aviso, o ahora no lo hay.');}
    }else deGamma();
    if(vendio)avisos.push('Hasta la recompra (primera semana con '+M.senal+' puntos o más; ahora '+M.punt+'), el ECY no cuenta para ti.');
   }else if(ve.fase==='recompra'||ve.fin&&mas(ve.fin,5)>M.v){
    // ---- 4. Recompra
    var hechos=ve.fase==='recompra'?ve.hechos:3,ops=[['no','No vendí nada'],['0','Vendí, y no he recomprado nada'],['1','Vendí, y he recomprado un tercio'],['2','Vendí, y he recomprado dos tercios'],['3','Vendí, y ya he recomprado todo']];
    a=pide({id:'recompra',t:'Tras el último aviso de venta toca recomprar en tres tercios. ¿Cómo vas?',ay:'Cuenta también los tercios que no se hicieron por no llegar al mínimo.',ops:ops.slice(0,hechos+2)});para();
    deGamma();
    if(a==='no')vendio=false;
    else{var k=+a,deb=hechos-k;
     if(deb>0){mitad=anti()*deb/(3-k);k=hechos;
      if(mitad>=M.min)aIndex(k===3?'Pasa el resto de ANTIFRÁGIL a la indexación':'Pasa '+eur(mitad)+' de ANTIFRÁGIL a la indexación','Recompra: con este van '+k+' tercios de 3.',mitad);
      else avisos.push('Recompra: este tercio no llega a '+eur(M.min)+'; no se mueve.');
      if(k===3)notas.paso={dir:'sube',van:M.partes,base:0,pas:0};}
     notas.recompra=String(k);
     if(k<3)avisos.push('El siguiente tercio de la recompra, el '+f(ve.tramos[k])+'. Hasta terminar, el ECY no cuenta para ti.');}
   }else deGamma();
   // ---- 8. Chollazo
   if(ga.fase!=='normal'||M.mes&&M.mes.gamma){
    a=r.gamma;                                                     // ya se ha preguntado (deGamma)
    if(ga.fase==='mitad'){
     mitad=x.gamma/2;
     if(a==='nada'||a==='antes'){
      if(ga.primera!==M.v&&!(M.ecy>M.barata&&M.compra))avisos.push('Chollazo del '+f(ga.primera)+': ya ha pasado; no se mueve nada.');
      else if(mitad>=M.min){mov('Pasa la mitad de Gamma Global a la indexación','Chollazo. La otra mitad, el '+f(ga.segunda)+', si el ECY sigue por encima de '+dec(M.barata)+' con '+M.senal+' puntos o más.',mitad,function(){x.gamma-=mitad;x.index+=mitad*(1-C);});
       notas.gamma='mitad';debe=true;}
      else{notas.gamma=a==='antes'?'antesmin':'nomin';avisos.push('Chollazo: la mitad de Gamma Global no llega a '+eur(M.min)+'; no se mueve hasta la segunda fecha.');}
      if(ga.primera===M.v){notas.rec=null;notas.quita_baja=1;}
     }else avisos.push('La otra mitad de Gamma Global se mira el '+f(ga.segunda)+'.');
    }else if(ga.fase==='vendida'&&ga.hecha===M.v&&a!=='toda'){
     mitad=x.gamma;
     if(mitad>=M.min){mov('Pasa lo que queda de Gamma Global a la indexación','Chollazo: segunda mitad.',mitad,function(){x.gamma=0;x.index+=mitad*(1-C);});notas.gamma='toda';debe=true;}
     else{notas.gamma=debe?'toda':'nomin';if(mitad>0)avisos.push('Chollazo: lo que queda en Gamma Global no llega a '+eur(M.min)+'; no se mueve.');}
    }
   }
   // ---- Lo de cada mes. Antes del primer viernes es solo un adelanto de lo que saldría: no cuenta como hecho
   var ya=Object.assign({},x),nya=Object.assign({},notas);
   delMes();
   var prev=fase!=='ahora';
   return {preguntas:P,movs:movs,avisos:avisos,notas:prev?nya:notas,antes:antes,ahora:prev?ya:Object.assign({},x),x:x,previsto:prev?fase:null};
  }catch(e){if(e instanceof Falta)return {preguntas:P};throw e;}

  function dec(z){return String(z).replace('.',',');}
  function deGamma(){                                             // se pregunta antes de mover nada: decide a dónde va lo que sale de la indexación
   if(ga.fase==='normal'&&!(M.mes&&M.mes.gamma))return;
   if(ga.fase!=='mitad'&&ga.hecha!==M.v){           // el chollazo ya pasó: solo importa si aún le falta
    debe=pide({id:'debe',t:'Tras el último chollazo'+(ga.primera?' ('+f(ga.primera)+')':'')+', ¿le falta todavía a Gamma Global algo de lo que pasaste a la indexación?',ops:[['si','Sí'],['no','No, o no llegué a pasar nada']]})==='si';para();return;}
   var o=[['nada','Nada todavía'],['nomin','Nada: no llegaba al mínimo'],['mitad','La mitad'],['toda','Toda'],['ok','La vendí y ya la he vuelto a completar']];
   if(ga.previo)o.splice(2,0,['antes','Nada todavía, y me falta por completar la del chollazo anterior'],['antesmin','Nada: no llegaba al mínimo, y me falta por completar la del chollazo anterior']);
   var a=pide({id:'gamma',t:(ga.primera?'Chollazo del '+f(ga.primera):'Último chollazo')+': ¿qué parte de Gamma Global has pasado a la indexación?',ops:o});para();
   debe=a==='mitad'||a==='toda'||a==='antes'||a==='antesmin';}
  function delMes(){
   var m=M.mes;if(!m){avisos.push('Falta un dato para saber qué saldrá el próximo primer viernes de mes.');return;}
   if(m.previsto)fase=m.fecha;
   else{var h=pide({id:'mes',t:'¿Has hecho ya lo de este mes (lo que salió con el cierre del '+f(m.fecha)+')?',ops:[['no','No'],['si','Sí']]});para();
    if(h==='si'){avisos.push('Lo de este mes ya está hecho.');return;}}
   var tarde=!m.previsto&&m.fecha<M.v,barata=m.ecy>M.barata,muycara=m.ecy<M.muycara,antesDe=movs.length;
   var cuenta=vendio?m.cuenta:!m.aviso,sigue=true;
   if(tarde){var igual=barata?M.ecy>M.barata:muycara?M.ecy<M.muycara:M.ecy>=M.muycara&&M.ecy<=M.barata;
    sigue=igual&&!M.vende&&!(muycara&&M.compra);if(vendio&&ve.fase!=='normal')cuenta=false;
    if(!sigue){cuenta=false;avisos.push('Lo del '+f(m.fecha)+' ya no se hace: desde entonces '+(M.vende?'hay aviso de venta.':igual?'hay señal de compra.':'el ECY ha cambiado de tramo.'));}}
   var ent=cuenta&&barata;
   if(notas.paso&&!tarde&&!barata)notas.paso=null;                  // la recompra acaba de terminar y la bolsa no está barata: esa serie queda cerrada
   // 5. Aportación
   var raro=ve.fase!=='normal'||!!ve.fin,ap=m.aportacion,toca=ap==='indexación'||ap==='ANTIFRÁGIL'||ap==='ya',hecha=false;
   var siguiente=toca?m.fecha:(ap==='adelanto'?M.adelantada:M.prox_apor);
   if(ap==='ya'||toca&&raro||ent&&m.compra&&!toca&&raro&&(ap==='adelanto'||!M.adelantada)){
    hecha=pide({id:'adelantada',t:'¿Ya has adelantado la aportación '+(toca?'de este mes':'del '+f(siguiente))+'?',ops:[['no','No'],['si','Sí']]})==='si';para();}
   else if(!toca&&ap!=='adelanto')hecha=true;
   if(toca){if(!hecha)aporta('Aportación de '+eur(M.aporte));else avisos.push('La aportación de este mes ya la adelantaste.');notas.adelantada='no';}
   else if(ent&&m.compra&&!hecha){aporta('Adelanta la aportación del '+f(siguiente)+': '+eur(M.aporte));notas.adelantada='si';}
   function aporta(que){if(ent)mov(que+', a la indexación','Bolsa barata'+(toca?'.':' y señal de compra.'),M.aporte,function(){x.index+=M.aporte*(1-C);});
    else{var b=B.reduce(function(p,q){return c(q)<c(p)?q:p;});mov(que+', a '+NOM[b],'Es el bloque de ANTIFRÁGIL que menos pesa.',M.aporte,function(){x[b]+=M.aporte;});}}
   // 2. Paso de cada mes
   var OP=[['0','Ninguno: empiezo ahora'],['1','Uno'],['2','Dos'],['3','Tres'],['4','Cuatro'],['5','Cinco'],['6','Los seis']],s;
   function pregunta(de,a){return {t:'Paso de '+de+' a '+a+': ¿cuántos meses de 6 llevas ya, sin contar este?',ops:OP,
     ay:'Cuenta también los meses en que no se movió nada por no llegar al mínimo.'+(m.van?' Quien sigue las órdenes desde el principio lleva '+(m.van-1)+'.':'')+' Si diste los seis y después la bolsa salió de ese tramo, empieza de cero.',
     base:'¿Cuánto había en '+de+' cuando empezaste ese paso?',pas:'¿Cuánto has pasado ya en ese paso?',ayp:'Los dos números están en tu último PDF.'};}
   function resto(s,de){if(s.junta>0)avisos.push('Paso de este mes: '+(s.van===M.partes?'lo que queda en '+de+' ('+eur(s.junta)+')':eur(s.junta))+' no llega a '+eur(M.min)+'. No se mueve y se suma al del mes que viene.');}
   if(cuenta&&barata){
    notas.rec=null;
    if(anti()>=1){s=sexto('paso',anti(),pregunta('ANTIFRÁGIL','la indexación'));}
    else s=cuenta6(+(r.paso_van||0),+(r.paso_base||0),+(r.paso_pas||0),anti());
    notas.paso={dir:'sube',van:s.nota.van,base:s.nota.base,pas:s.nota.pas};
    if(s.imp)aIndex((s.van===M.partes?'Pasa todo lo que queda en ANTIFRÁGIL':'Pasa '+eur(s.imp)+' de ANTIFRÁGIL')+' a la indexación','Bolsa barata: paso '+s.van+' de 6.',s.imp);
    else resto(s,'ANTIFRÁGIL');
   }else if(cuenta&&muycara&&!m.compra){
    if(x.index>=1)s=sexto('paso',x.index,pregunta('la indexación','ANTIFRÁGIL'));
    else{s=cuenta6(+(r.paso_van||0),+(r.paso_base||0),+(r.paso_pas||0),x.index);avisos.push('Bolsa muy cara: no tienes indexación que pasar a ANTIFRÁGIL.');}
    notas.paso={dir:'baja',van:s.nota.van,base:s.nota.base,pas:s.nota.pas};
    if(s.imp)aAnti((s.van===M.partes?'Pasa toda la indexación que queda':'Pasa '+eur(s.imp)+' de la indexación')+' a ANTIFRÁGIL','Bolsa muy cara: paso '+s.van+' de 6.',s.imp);
    else resto(s,'la indexación');
   }else if(sigue)avisos.push(!cuenta?'El ECY no cuenta este mes para ti.':muycara?'Bolsa muy cara, pero con señal de compra no se vende indexación.':'Bolsa cara: entre la indexación y ANTIFRÁGIL no se mueve nada.');
   // 8. Recuperar Gamma Global
   var g=0.01*M.gamma5,falta=Math.max(0,g*total()-x.gamma);
   if(debe&&ga.fase!=='mitad'&&cuenta&&m.ecy<M.g&&!m.compra&&!(tarde&&(M.compra||!(M.ecy<M.g)))){
    if(x.index>=M.min)s=sexto('rec',falta,{t:'Recuperar Gamma Global: ¿cuántos meses de 6 llevas ya, sin contar este?',ops:OP.slice(0,6),ay:'Cuenta también los meses en que no se movió nada por no llegar al mínimo.',
      base:'¿Cuánto le faltaba a Gamma Global cuando empezaste a recuperarla?',pas:'¿Cuánto le has pasado ya?',ayp:'Los dos números están en tu último PDF.'});
    else s=cuenta6(+(r.rec_van||0),+(r.rec_base||0),+(r.rec_pas||0),falta);
    var imp=Math.min(s.imp,x.index);
    if(imp>=M.min)mov('Pasa '+eur(imp)+' de la indexación a Gamma Global','Recuperarla tras el chollazo: paso '+s.van+' de 6.',imp,function(){x.index-=imp;x.gamma+=imp*(1-C);});
    else if(falta>=1)avisos.push('Recuperar Gamma Global: este mes no llega a '+eur(M.min)+'; no se mueve.');
    notas.rec=s.nota;if(s.van===M.partes){notas.gamma='ok';notas.rec=null;}
   }
   // 8. Tercio: el sobrante del principio, o el tope
   var t10=0.01*M.tercio,sob=x.tercio-t10*total();
   if(sob<M.min){if(x.tercio>=0.01*M.tope*total()&&total()>0)avisos.push('Tercio ha llegado al '+M.tope+' %, pero lo que sobra no llega a '+eur(M.min)+'; no se mueve.');}
   else{
    a=pide({id:'inicio',t:'Tercio pesa más del '+M.tercio+' % ('+dec(Math.round(1000*x.tercio/total())/10)+' %). ¿Estás pasando todavía lo que te sobraba al empezar la estrategia?',ops:[['si','Sí, o empiezo ahora'],['no','No: eso ya terminó']]});para();
    if(a==='si'){
     var van=+pide({id:'ini_van',t:'Sobrante de Tercio a ANTIFRÁGIL: ¿cuántos meses de 6 llevas ya, sin contar este?',ops:OP.slice(0,6)});para();
     if(van===0){imp=Math.min(sob,Math.max(0,g*total()-x.gamma));
      if(imp>=M.min){mov('Pasa '+eur(imp)+' de Tercio a Gamma Global','Lo que sobra de Tercio al empezar completa primero el '+M.gamma5+' % de Gamma Global.',imp,function(){x.tercio-=imp;x.gamma+=imp*(1-C);});sob-=imp;}
      else if(imp>=1)avisos.push('A Gamma Global le faltan '+eur(imp)+' para su '+M.gamma5+' %, pero no llega a '+eur(M.min)+': no se mueve.');
      s=cuenta6(0,sob,0,sob);}
     else{var ba=pide({id:'ini_base',t:'¿Cuánto Tercio sobraba para ANTIFRÁGIL cuando empezaste?',eur:1}),pa=pide({id:'ini_pas',t:'¿Cuánto de eso has pasado ya a ANTIFRÁGIL?',ay:'Los dos números están en tu último PDF.',eur:1});para();s=cuenta6(van,+ba,+pa,sob);}
     if(s.imp)mov((s.van===M.partes?'Pasa todo el Tercio que sobra, '+eur(s.imp)+',':'Pasa '+eur(s.imp)+' de Tercio')+' a ANTIFRÁGIL','Sobrante del principio: paso '+s.van+' de 6.',s.imp,function(){x.tercio-=s.imp;entra(s.imp*(1-C));});
     else if(s.junta>0)avisos.push('Sobrante de Tercio: '+eur(s.junta)+' no llega a '+eur(M.min)+'. No se mueve y se suma al del mes que viene.');
     notas.ini=s.nota;
    }else if(x.tercio>=0.01*M.tope*total())
     mov('Vende '+eur(sob)+' de Tercio y pásalos a '+(ent?'la indexación':'ANTIFRÁGIL'),'Ha llegado al '+M.tope+' % del total: vuelve al '+M.tercio+' %.',sob,function(){x.tercio-=sob;if(ent)x.index+=sob*(1-C);else entra(sob*(1-C));});
   }
   if(movs.length===antesDe&&m.previsto)avisos.push('El '+f(m.fecha)+', con los datos de hoy, no tendrías que mover nada.');
  }
 }
 return {calcula:calcula,lee:lee,eur:eur,cent:cent,f:f,mas:mas,NOM:NOM,B:B,TODO:TODO};
})();
"""


# Un PDF escrito a mano, sin bibliotecas de fuera: letra Helvetica, que traen todos los lectores. hazPDF(titulo, bloques) devuelve sus bytes.
PDF = r"""
var hazPDF=(function(){
 var W=[278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584],
  N=[278,333,474,556,556,889,722,238,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,333,333,584,584,584,611,975,722,722,722,722,667,611,778,722,278,556,722,611,833,722,778,667,778,722,667,611,722,667,944,667,667,611,333,278,333,584,556,333,556,611,556,611,556,333,611,611,278,278,556,278,889,611,611,611,611,389,556,333,611,556,778,556,556,500,389,280,389,584],
  RARAS={'€':0x80,'…':0x85,'‘':0x91,'’':0x92,'“':0x93,'”':0x94,'•':0x95,'–':0x96,'—':0x97};
 function limpia(t){return String(t).replace(/\u2212/g,'-').replace(/≥/g,'>=').replace(/≤/g,'<=').replace(/[\u00a0\u202f]/g,' ');}
 function bytes(t){return limpia(t).split('').map(function(c){var k=c.charCodeAt(0);return RARAS[c]?String.fromCharCode(RARAS[c]):k<256?c:'?';}).join('').replace(/[\\()]/g,'\\$&');}
 function ancho(t,tam,neg){var a=0;limpia(t).normalize('NFD').split('').forEach(function(c){var k=c.charCodeAt(0);if(k>=0x300&&k<0x370)return;a+=k>=32&&k<127?(neg?N:W)[k-32]:556;});return a*tam/1000;}
 function parte(t,tam,neg,max){var l=[],y='';limpia(t).split(' ').forEach(function(p){var q=y?y+' '+p:p;if(y&&ancho(q,tam,neg)>max){l.push(y);y=p;}else y=q;});l.push(y);return l;}
 return function(titulo,bloques){                                 // bloques: {t, tam, neg, x, gris, sep} o {fila:[…], neg}
  var IZ=54,AN=487,pag=[],y=0,c='';
  function nueva(){if(c)pag.push(c);c='';y=800;}
  function pon(t,x,tam,neg,gris){c+='BT /F'+(neg?2:1)+' '+tam+' Tf '+(gris?'0.36 0.42 0.5':'0.1 0.16 0.24')+' rg '+x.toFixed(1)+' '+y.toFixed(1)+' Td ('+bytes(t)+') Tj ET\n';}
  nueva();
  bloques.forEach(function(b){
   if(b.fila){if(y<70)nueva();y-=16;b.fila.forEach(function(t,i){var x=i?IZ+260+i*75-ancho(t,10,b.neg):IZ;pon(t,x,10,b.neg);});c+='0.8 0.85 0.9 RG 0.5 w '+IZ+' '+(y-4.5).toFixed(1)+' m '+(IZ+471)+' '+(y-4.5).toFixed(1)+' l S\n';return;}
   var tam=b.tam||10.5,x=IZ+(b.x||0),l=parte(b.t,tam,b.neg,AN-(b.x||0));y-=b.sep||0;
   if(b.junto&&y<130)nueva();
   l.forEach(function(t){if(y<48)nueva();y-=tam*1.36;pon(t,x,tam,b.neg,b.gris);});});
  nueva();
  var o=[],num=pag.length;                                        // 1 catálogo, 2 páginas, 3 y 4 letras, 5 título; después, cada página y su contenido
  o.push('<</Type/Catalog/Pages 2 0 R/Lang(es)>>','<</Type/Pages/Count '+num+'/Kids['+pag.map(function(_,i){return (6+2*i)+' 0 R';}).join(' ')+']>>',
   '<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>','<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>','<</Title('+bytes(titulo)+')>>');
  pag.forEach(function(p,i){if(num>1){y=26;c='';pon((i+1)+' de '+num,IZ+AN-30,9,false,true);p+=c;}
   o.push('<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R/F2 4 0 R>>>>/Contents '+(7+2*i)+' 0 R>>','<</Length '+p.length+'>>\nstream\n'+p+'\nendstream');});
  var s='%PDF-1.4\n%\u00e2\u00e3\u00cf\u00d3\n',pos=[];
  o.forEach(function(z,i){pos.push(s.length);s+=(i+1)+' 0 obj\n'+z+'\nendobj\n';});
  var x=s.length;s+='xref\n0 '+(o.length+1)+'\n0000000000 65535 f \n'+pos.map(function(q){return ('0000000000'+q).slice(-10)+' 00000 n \n';}).join('')+'trailer\n<</Size '+(o.length+1)+'/Root 1 0 R/Info 5 0 R>>\nstartxref\n'+x+'\n%%EOF\n';
  var u=new Uint8Array(s.length);for(var i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u;};
})();
"""

CSS = """details.sim{margin:0 0 12px;font-size:.95em;border-left:5px solid var(--acento)}details.sim .sim-x{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:8px 14px;margin:8px 0}
details.sim label{display:block;font-size:.93em}details.sim label b{display:block;font-weight:600}
details.sim input,details.sim select{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:6px 8px;border:1px solid var(--b);border-radius:6px;background:#fff;color:#1b2a3a;margin-top:2px}
details.sim .sim-q{margin:9px 0;max-width:620px}details.sim .sim-ay{display:block;font-size:.86em;color:var(--s);margin-top:2px}details.sim .sim-mal input,details.sim .sim-mal select{border:2px solid #c0392b}
details.sim button{cursor:pointer;padding:8px 16px;border:1px solid var(--acento);border-radius:6px;background:rgba(47,111,219,.12);color:inherit;font:inherit;font-weight:600;margin:4px 8px 6px 0}
details.sim .sim-e{color:#c0392b;font-weight:600;margin:6px 0}details.sim #sim-r{border-top:1px solid var(--b);margin-top:8px;padding-top:4px}details.sim #sim-r:empty{display:none}
details.sim #sim-r li{margin:7px 0}details.sim #sim-r h4{margin:12px 0 4px}details.sim #sim-r table{display:table;width:100%;max-width:560px;font-size:.93em}details.sim #sim-r td,details.sim #sim-r th{padding:4px 5px;white-space:normal}details.sim #sim-r td+td,details.sim #sim-r th+th{text-align:right;white-space:nowrap}"""

# La página: pinta el formulario, las preguntas y el resultado, y lo baja en PDF. No guarda ni envía nada: todo vive en variables que se pierden al cerrar.
PANTALLA = r"""
(function(){
 var M=JSON.parse(document.getElementById('sim-datos').textContent),$=function(i){return document.getElementById(i);},caja=$('sim'),E={},Q={},r={},ult=null;
 function el(t,c,x){var z=document.createElement(t);if(c)z.className=c;if(x!==undefined)z.textContent=x;return z;}
 function campo(){var i=el('input');i.type='text';i.inputMode='decimal';i.autocomplete='off';i.placeholder='0';i.setAttribute('data-lpignore','true');return i;}
 function dale(i){var v=SIM.lee(i.value);if(!isNaN(v)&&i.value.trim()!=='')i.value=SIM.cent(v).replace(' €','');}
 var ET={index:'Indexación (S&P 500 y ACWI)',tercio:'Tercio Capital',gamma:'Gamma Global',ga:'ANTIFRÁGIL: Global Allocation',tendencia:'ANTIFRÁGIL: DBMFE',neutral:'ANTIFRÁGIL: GEAR y AQR, juntos',oro:'ANTIFRÁGIL: oro'};
 SIM.TODO.forEach(function(k){var l=el('label'),i=campo();l.appendChild(el('b','',ET[k]+', €'));l.appendChild(i);i.id='sim-'+k;E[k]=i;$('sim-x').appendChild(l);
  i.addEventListener('input',cambia);i.addEventListener('blur',function(){dale(i);});});
 function euros(){var x={},mal=false,s=0;SIM.TODO.forEach(function(k){var v=SIM.lee(E[k].value),m=isNaN(v);E[k].parentNode.className=m?'sim-mal':'';if(m)mal=true;else{x[k]=v;s+=v;}});return {x:x,mal:mal,total:s};}
 function respuestas(){var o={};Object.keys(r).forEach(function(k){if(!Q[k])return;var v=r[k];if(Q[k].eur){v=SIM.lee(v);if(isNaN(v)||String(r[k]).trim()==='')return;}if(v!=='')o[k]=v;});return o;}
 function cuentas(){var e=euros(),R=null;                          // las preguntas salen según lo que se va contestando
  if(!e.mal&&e.total>0){for(var v=0;v<12;v++){R=SIM.calcula(M,{x:e.x,r:respuestas()});var ids=R.preguntas.map(function(q){return q.id;}),igual=ids.join()===Object.keys(Q).filter(function(k){return Q[k].on;}).join();pon(R.preguntas);if(igual)break;}}
  else pon([]);
  $('sim-t').textContent=e.total>0?'Total: '+SIM.eur(e.total)+' · ANTIFRÁGIL: '+SIM.eur(SIM.B.reduce(function(a,b){return a+(e.x[b]||0);},0)):'';
  return {e:e,R:R};}
 function pon(ps){var ids=ps.map(function(q){return q.id;});
  Object.keys(Q).forEach(function(k){if(ids.indexOf(k)<0){Q[k].n.remove();delete Q[k];}});
  ps.forEach(function(q){var firma=JSON.stringify([q.t,q.ay,q.ops]);if(Q[q.id]&&Q[q.id].firma===firma)return;
   if(Q[q.id]){Q[q.id].n.remove();delete r[q.id];}
   var l=el('label','sim-q'),c;l.appendChild(el('b','',q.t));
   if(q.eur){c=campo();c.placeholder='€';c.addEventListener('blur',function(){dale(c);r[q.id]=c.value;});}
   else{c=el('select');c.autocomplete='off';c.appendChild(new Option('— elige —',''));q.ops.forEach(function(o){c.appendChild(new Option(o[1],o[0]));});}
   c.id='sim-q-'+q.id;c.value=r[q.id]===undefined?'':r[q.id];c.addEventListener(q.eur?'input':'change',function(){r[q.id]=c.value;l.classList.remove('sim-mal');cambia();});
   l.appendChild(c);if(q.ay)l.appendChild(el('span','sim-ay',q.ay));Q[q.id]={n:l,c:c,firma:firma,eur:q.eur,t:q.t};});
  ps.forEach(function(q){Q[q.id].on=1;var z=$('sim-q'),i=ids.indexOf(q.id);if(z.children[i]!==Q[q.id].n)z.insertBefore(Q[q.id].n,z.children[i]||null);});}
 function cambia(){ult=null;$('sim-r').textContent='';$('sim-e').textContent='';cuentas();}
 function que(m){return m.que+'.';}
 function donde(l){return l.map(function(z){return SIM.NOM[z[0]]+' '+SIM.eur(z[1]);}).join(' · ');}
 function notas(N){var o=[],s=function(p,q,w){return q+': llevas '+(p.van===1?'1 mes':p.van+' meses')+' de 6; '+w+' '+SIM.cent(p.base)+'; has pasado '+SIM.cent(p.pas)+'.';};
  if(N.venta==='una')o.push('Aviso de venta: vendiste la primera mitad con el cierre del '+SIM.f(N.venta_fecha)+'.');if(N.venta==='dos')o.push('Aviso de venta: ya no queda segunda mitad que mirar.');
  if(N.recompra)o.push('Recompra: llevas '+N.recompra+' tercios de 3.');
  if(N.gamma)o.push('Chollazo: '+({mitad:'has pasado la mitad de Gamma Global.',toda:'has pasado toda Gamma Global.',nomin:'no se movió nada por no llegar al mínimo.',antesmin:'no se movió nada por no llegar al mínimo, y falta por completar la del anterior.',ok:'Gamma Global ya está completa otra vez.'})[N.gamma]);
  if(N.paso&&N.paso.base>=1)o.push(s(N.paso,N.paso.dir==='sube'?'Paso de ANTIFRÁGIL a la indexación':'Paso de la indexación a ANTIFRÁGIL','al empezar había'));
  if(N.rec&&N.rec.base>=1)o.push(s(N.rec,'Recuperar Gamma Global','al empezar le faltaba'));
  if(N.ini)o.push(s(N.ini,'Sobrante de Tercio a ANTIFRÁGIL','al empezar sobraba'));
  if(N.adelantada==='si')o.push('Has adelantado la siguiente aportación.');return o;}
 function mercado(){return 'Datos del cierre del '+SIM.f(M.v)+': ECY '+String(Math.round(100*M.ecy)/100).replace('.',',')+' (bolsa '+(M.ecy>M.barata?'barata':M.ecy<M.muycara?'muy cara':'cara')+'), '+M.punt+' puntos de compra, '+(M.vende?'con aviso de venta':'sin aviso de venta')+(M.dolar?', dólar '+M.dolar:'')+'.';}
 function calcula(){
  $('sim-r').textContent='';ult=null;var z=cuentas(),err=$('sim-e');
  if(z.e.mal){err.textContent='Hay una cantidad que no entiendo. Escribe, por ejemplo, 12.500 o 12.500,50.';return;}
  if(!z.e.total){err.textContent='Escribe primero lo que tienes.';return;}
  if(!z.R.movs){z.R.preguntas.forEach(function(q){if(q.falta)Q[q.id].n.classList.add('sim-mal');});err.textContent='Falta contestar lo marcado en rojo.';return;}
  err.textContent='';var R=z.R,D=$('sim-r'),L=[],a=function(t,o){L.push(Object.assign({t:t},o||{}));};
  var ahora=R.movs.filter(function(m){return m.cuando==='ahora';}),luego=R.movs.filter(function(m){return m.cuando!=='ahora';}),N=notas(R.notas),ya=new Date();
  function lista(tit,ms,vacio){D.appendChild(el('h4','',tit));a(tit,{tam:13,neg:1,sep:12,junto:1});if(!ms.length){D.appendChild(el('p','',vacio));a(vacio);return;}
   var ol=el('ol');ms.forEach(function(m,i){var li=el('li');li.appendChild(el('b','',que(m)));li.appendChild(document.createTextNode(' '+m.por));a((i+1)+'. '+que(m),{neg:1,sep:6,junto:1});a(m.por,{x:14});
    var fondo=m.a.some(function(q){return q[0]==='index';}),t='Sale de: '+(donde(m.de)||'tu cuenta')+'. Entra en: '+donde(m.a)+'.'+(fondo?' '+(M.fondo?'Fondo: '+M.fondo+'.':'El fondo, según la regla del dólar (hoy falta el dato).'):'');
    li.appendChild(el('span','sim-ay',t));a(t,{x:14,gris:1});ol.appendChild(li);});D.appendChild(ol);}
  lista('Qué te toca ahora',ahora,'Nada que mover.');
  if(R.previsto)lista('El '+SIM.f(R.previsto)+', si los datos siguen como hoy',luego,'Nada que mover.');
  if(R.avisos.length){var ul=el('ul');a('A tener en cuenta',{tam:13,neg:1,sep:12,junto:1});D.appendChild(el('h4','','A tener en cuenta'));R.avisos.forEach(function(t){ul.appendChild(el('li','',t));a('· '+t,{sep:2});});D.appendChild(ul);}
  D.appendChild(el('h4','','Cómo queda'));a('Cómo queda',{tam:13,neg:1,sep:12,junto:1});
  var tb=el('table'),fila=function(c,h){var tr=el('tr');c.forEach(function(t){tr.appendChild(el(h?'th':'td','',t));});tb.appendChild(tr);L.push({fila:c,neg:h});},t0=0,t1=0;
  SIM.TODO.forEach(function(k){t0+=R.antes[k];t1+=R.x[k];});
  fila(['','Antes','Después','Peso'],1);SIM.TODO.forEach(function(k){fila([SIM.NOM[k],SIM.eur(R.antes[k]),SIM.eur(R.x[k]),String(Math.round(1000*R.x[k]/t1)/10).replace('.',',')+' %']);});
  fila(['Total',SIM.eur(t0),SIM.eur(t1),''],1);D.appendChild(tb);
  if(N.length){D.appendChild(el('h4','','Para la próxima vez'));a('Para la próxima vez',{tam:13,neg:1,sep:14,junto:1});a('Contando con que haces lo de arriba. El simulador te lo preguntará.',{gris:1});
   var un=el('ul');N.forEach(function(t){un.appendChild(el('li','',t));a('· '+t,{sep:2});});D.appendChild(un);}
  var px=(R.previsto?'Esto último es un adelanto: rellénalo otra vez cuando salga el cierre del '+SIM.f(R.previsto)+'. ':'')+'Próxima revisión mensual: '+SIM.f(M.prox)+'. Próxima aportación: '+SIM.f(M.prox_apor)+'. El aviso de venta se mira cada viernes.';
  D.appendChild(el('p','nota',px));
  var dd=function(v){return (v<10?'0':'')+v;},hoy=dd(ya.getDate())+'-'+dd(ya.getMonth()+1)+'-'+ya.getFullYear();
  var cab=[{t:'Simulador de la cartera',tam:18,neg:1},{t:'Hecho el '+hoy+' a las '+dd(ya.getHours())+':'+dd(ya.getMinutes())+'.',gris:1},{t:mercado(),sep:4},{t:'Lo que has escrito',tam:13,neg:1,sep:12}];
  SIM.TODO.forEach(function(k){cab.push({t:'· '+ET[k]+': '+SIM.cent(z.e.x[k])});});
  R.preguntas.forEach(function(q){var v=Q[q.id].c;cab.push({t:'· '+q.t+' '+(q.eur?SIM.cent(SIM.lee(v.value)):v.options[v.selectedIndex].text+(/[.]$/.test(v.options[v.selectedIndex].text)?'':'.')),sep:2});});
  L.push({t:px,sep:12},{t:'Cuentas hechas en tu navegador con las reglas de la web; cantidades redondeadas al euro. La web no guarda este documento ni lo que has escrito.',gris:1,tam:9,sep:8});
  ult={n:'simulador '+hoy+'.pdf',b:cab.concat(L)};
  var b=el('button','','Descargar en PDF');b.type='button';b.id='sim-pdf';b.addEventListener('click',baja);D.appendChild(b);}
 function baja(){if(!ult)return;var u=URL.createObjectURL(new Blob([hazPDF('Simulador de la cartera',ult.b)],{type:'application/pdf'})),a=el('a');a.href=u;a.download=ult.n;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},60000);}
 function borra(){r={};SIM.TODO.forEach(function(k){E[k].value='';});cambia();}
 if(M.falta.length){$('sim-f').textContent='';$('sim-f').appendChild(el('p','sim-e','Hoy no se puede calcular: '+M.falta.join(' ')));return;}
 $('sim-m').textContent=mercado();$('sim-ver').addEventListener('click',calcula);$('sim-borra').addEventListener('click',borra);
 window.addEventListener('pageshow',borra);window.addEventListener('pagehide',borra);borra();
 if(Date.now()-new Date(M.v+'T00:00:00Z')>9*864e5)$('sim-e').textContent='Esta página tiene datos antiguos: recárgala antes de usarlo.';
})();
"""


def html(d):
    """El simulador entero, cerrado: se abre al pulsarlo."""
    j = json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")
    return ('<style>' + CSS + '</style><details class="instr sim" id="sim"><summary>SIMULADOR: escribe lo que tienes y te dice qué hacer</summary>'
            '<div id="sim-f"><p class="nota">Rellénalo antes de mover nada, solo con lo que sigue esta estrategia. Lo que quede en blanco cuenta como 0. Lo que escribas no se guarda ni se envía: se borra al cerrar o recargar la página.</p>'
            '<p class="nota" id="sim-m"></p><div class="sim-x" id="sim-x"></div><p class="nota" id="sim-t"></p><div id="sim-q"></div><p class="sim-e" id="sim-e" role="alert"></p>'
            '<button type="button" id="sim-ver">Ver qué me toca</button><button type="button" id="sim-borra">Borrar todo</button><div id="sim-r"></div></div></details>'
            f'<script id="sim-datos" type="application/json">{j}</script><script>(function(){{{MOTOR}{PDF}{PANTALLA}}})();</script>')
