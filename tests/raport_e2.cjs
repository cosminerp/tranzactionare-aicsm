// Contractul raportului offline, fără browser, rețea sau acces la servicii.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("rapoarte/E2/TAI_receptie_E2.html","utf8");
const [data,js]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
const nodes={};
for(const [,id] of html.matchAll(/ id="([^"]+)"/g))nodes[id]={value:"",innerHTML:"",addEventListener(_,fn){this.update=fn}};
nodes.date.textContent=data;
nodes.interval.value="14";nodes.cohorta.value=nodes.rezultat.value="toate";nodes.sursa.value="e2";
vm.runInNewContext(js,{document:{getElementById:id=>nodes[id]}},{timeout:2000});
const check=()=>{for(const n of Object.values(nodes))assert(!/NaN|undefined|Infinity|Invalid Date/.test(n.innerHTML))};
check();
for(const k of ["1","3","7","14"]){
 nodes.interval.value=k;nodes.interval.update();check();
 assert(nodes.politici.innerHTML.includes("Numerar"));
}
assert(nodes.total.innerHTML.startsWith("29 poziții"));
nodes.rezultat.value="plus";nodes.rezultat.update();
assert(nodes.total.innerHTML.startsWith("5 poziții"));
nodes.sursa.value="jurnal";nodes.sursa.update();
assert(nodes.total.innerHTML.startsWith("466 poziții"));
nodes.urmator.update();assert(nodes.pagina.textContent.startsWith("Pagina 2 din"));
nodes.anterior.update();assert(nodes.anterior.disabled);
nodes.cohorta.value="avantaj";nodes.cohorta.update();assert(nodes.total.innerHTML.startsWith("31 poziții"));
for(const ch of ["avantaj","impus","exercitiu","explorare","neatribuit","toate"]){
 for(const f of ["toate","plus","minus","lipsa"]){
  nodes.cohorta.value=ch;nodes.rezultat.value=f;nodes.rezultat.update();check();
 }
}
assert(nodes.total.innerHTML.startsWith("44 poziții"));
nodes.cauta.value="simbol inexistent";nodes.cauta.update();
assert(nodes.total.innerHTML.startsWith("0 poziții"));check();
console.log("OK • 4 ferestre, 2 surse, 24 filtre, paginare, verificare și căutare");
