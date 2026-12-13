/* Logica paginii M22 cu DOM simulat și datele istorice locale (fără rețea). */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path')
const root=path.join(__dirname,'..','pariuai','static')
const src=fs.readFileSync(path.join(root,'m22.html'),'utf8').split('<script>')[1].split('</script>')[0]
const data=JSON.parse(fs.readFileSync(path.join(root,'m22_istoric.json'),'utf8'))
const els={};const element=id=>els[id]??={checked:false,value:id==='dur'?24:(id==='sort'?'win':''),clientWidth:360,style:{},textContent:'',innerHTML:'',querySelectorAll:()=>[],classList:{toggle(){}},scrollIntoView(){}}
const fetch=async u=>({json:async()=>u.includes('m22/istoric')?data:(u.includes('episoade')?{rows:[],days:[],exc:[]}:(u.includes('sume_mici')?{profil_m15_efectiv_activ:true,pozitii_m15:{risc_la_stop_mediu_usd:1.2},limitari_pe_categorie:{lot:5}}:{zile:[]}))})
const ctx=vm.createContext({document:{getElementById:element,querySelectorAll:()=>[]},window:{addEventListener(){}},fetch,innerWidth:1200,assert,console,setTimeout})
vm.runInContext(src,ctx)
setTimeout(()=>{vm.runInContext(`
const count=()=>(el('list').innerHTML.match(/<tr/g)||[]).length
const kpis=()=>el('kpi').innerHTML.replace(/<[^>]*>/g,' ').replace(/\\s/g,'')
assert.equal(count(),287)
assert(kpis().includes('3.818,56')||kpis().includes('3818,56'))
el('omit').checked=true;render();assert(kpis().includes('-354,21'))
el('omit').checked=false;el('dur').value=6;render();assert(kpis().includes('185,18'))
el('sort').value='miss';render();assert.equal(count(),57)
el('sort').value='back';render();assert.equal(count(),51)
incarca('prospectiv').then(()=>{assert(el('kpi').innerHTML.includes('Încă nicio predicție'));
 return incarca('exercitii')}).then(()=>{assert(el('ex').innerHTML.includes('lot'));console.log('Panou M22 OK')})
`,ctx)},50)
