const fs=require('fs');
const vm=require('vm');
const assert=require('assert');
function makeData(){
  const start=new Date('2026-12-08T18:00:00Z');
  const t=(i)=> new Date(start.getTime()+ (i%174)*86400000).toISOString();
  const make=(i,insuff=false)=>({id:'fixture'+i,local:'Local '+i,visita:'Visitante '+i,liga:'Liga A',pais:'México',fecha:t(i),probabilidades:{local:48,empate:30,visita:22},confianza:'media',advertencias:[],marcadores:[],forma:{local:[],visita:[]},h2h:[],fuentes:[],cuotas:{},noticias:{},muestra:{},rival:{},validacion:{},motivo:'No favorito',detalle:'-',goles_esperados:{local:1,visita:1}});
  return {inicio:'2026-12-08',actualizado:'2026-12-09T03:00:00Z',estado:'ok',mensaje:'Real',cobertura:{ligas_con_datos:10,partidos_programados:1953},partidos:Array.from({length:1184},(_,i)=>make(i)),datos_insuficientes:Array.from({length:769},(_,i)=>make(i+1184,true))};
}
const nodes=new Map();
function node(id){if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',style:{},scrollLeft:0,offsetLeft:0,clientWidth:300,offsetWidth:50,classList:{toggle(){},remove(){},add(){}},addEventListener(){},setAttribute(){},dataset:{},disabled:false});return nodes.get(id);}
let calls=0;
const src=fs.readFileSync(process.argv[2],'utf8');
const events={};
const doc={addEventListener(){},querySelector(sel){return sel==='#days .day.active'?null:node(sel)},querySelectorAll(){return []}};
const specialNode={...node('search'),addEventListener(type,callback){events['search:'+type]=callback;}};
nodes.set('#search',specialNode);
const dataset=makeData();
class FixedDate extends Date {
  constructor(...args){super(...(args.length?args:['2026-12-08T20:00:00Z']));}
  static now(){return Date.parse('2026-12-08T20:00:00Z');}
}
const ctx={document:doc,navigator:{},location:{protocol:'file:'},URL,Date:FixedDate,Intl,console,localStorage:{getItem(){return null;}},fetch:async()=>({ok:true,json:async()=>dataset}),setTimeout,clearTimeout};
const time=process.hrtime.bigint();
vm.runInNewContext(src,ctx);
setTimeout(()=>{
  const elapsed=Number(process.hrtime.bigint()-time)/1e6;
  console.log('render load ms',elapsed.toFixed(2),'calendar buttons', (node('#days').innerHTML.match(/data-date/g)||[]).length,'fixtures', (node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,'count',node('#totalCount').textContent);
  assert.equal(Number(node('#totalCount').textContent),49);
  assert.equal((node('#days').innerHTML.match(/data-date/g)||[]).length,7);
  assert.equal((node('#fixtures').innerHTML.match(/class="fixture"/g)||[]).length,7);
},50);
