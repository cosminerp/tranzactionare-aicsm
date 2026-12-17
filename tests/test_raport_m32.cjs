// Test de contract fără rețea sau server. Execută scriptul raportului într-un DOM minim.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("rapoarte/TAI_receptie_M32.html","utf8");
const [data,js]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
const nodes={};
for(const [,id] of html.matchAll(/ id="([^"]+)"/g))nodes[id]={value:"",innerHTML:"",addEventListener(_,fn){this.update=fn}};
nodes.date.textContent=data;
nodes.interval.value="28";nodes.cohorta.value="selectiv";nodes.versiune.value="M32";
vm.runInNewContext(js,{document:{getElementById:id=>nodes[id]}},{timeout:2000});
let n=0;
for(const z of ["1","3","14","28"]){
 for(const k of ["M31","M32","Prag","Aleator","Refuz","Numerar","Marime","Iesire"]){
  nodes.interval.value=z;nodes.versiune.value=k;nodes.cohorta.value="selectiv";nodes.interval.update();
  assert(nodes.rez.innerHTML.includes("<svg") && nodes.rez.innerHTML.includes("Ce am ales?"));
  assert(!/NaN|undefined|Infinity/.test(nodes.rez.innerHTML));n++;
  for(const name of ["Impuse","Explorări","Avantaj","Acoperire BTC","Spot"]){
   nodes.cohorta.value=name;nodes.cohorta.update();
   assert(nodes.rez.innerHTML.includes("Lipsește exportul") && !nodes.rez.innerHTML.includes("USD"));n++;
  }
 }
}
for(const k of ["audit","viteza","blocaje","costuri","subsol"]){
 assert(nodes[k].innerHTML.length>25&&!/undefined|NaN|Infinity/.test(nodes[k].innerHTML));
}
console.log("OK",n,"combinații • filtre, lipsă date, grafic și tabele");
