"""Pagina principală și scripturile statice trebuie să se parseze: o singură eroare de sintaxă oprește tot panoul
(13.12: `const ind` declarat de două ori în același bloc — pagina fără capital, fără tranzacții)."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = r"""
const fs=require('fs'),vm=require('vm');let bad=0;
for(const f of process.argv.slice(1)){const s=fs.readFileSync(f,'utf8');
  const parts=f.endsWith('.js')?[s]:[...s.matchAll(/<script(?![^>]*src)[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
  parts.forEach((p,i)=>{try{new vm.Script(p)}catch(e){bad++;console.log(f+' #'+(i+1)+': '+e.message)}});}
process.exit(bad?1:0);
"""
node = shutil.which("node")
if not node:
    print("OK node lipsește: verificarea de sintaxă sare peste")
    sys.exit(0)
fis = [str(ROOT / "pariuai" / "static" / "index.html")] + [str(p) for p in sorted((ROOT / "pariuai" / "static").glob("*.js"))] \
      + [str(p) for p in sorted((ROOT / "pariuai" / "static").glob("*.html"))]
r = subprocess.run([node, "-e", JS, *fis], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout.strip() or "OK toate scripturile se parsează")
sys.exit(r.returncode)
