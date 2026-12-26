// Funcțiile originale din fișierul paginii, DOM înlocuit cu o ieșire text.
const fs=require('node:fs')
const l=fs.readFileSync('pariuai/static/ai/ai.js','utf8').split('\n')
const portiune=(a,b)=>l.slice(a-1,b).join('\n')
const S={ecran:'acasa',cont:'curajos',er:false}, $=id=>id,pune=(el,txt)=>console.log(txt),ora=t=>String(t)
const now=1798509600000
Date.now=()=>now
eval([portiune(9,10),portiune(154,157),portiune(170,176),portiune(1164,1171),
'for(const t of [now-120000,now+600000,undefined]){primeste("curajos",{stare:"merge",scris_la:t ? t/1000:undefined});stareJos()}'].join('\n'))
