"""Încearcă o actualizare a Contului AI pe o COPIE a registrului adevărat, înainte de instalare. Originalul se citește o singură dată, nu se scrie.
python3 proba_continua.py <cont_ai.db> <dosarul aplicației cu codul care rulează acum>
1. lanțul SHA-256 e întreg și tot ce știe codul vechi despre cont știe la fel și cel nou, la ultima zecimală (câmpurile noi se numără separat); 2. codul nou, în proba supraveghetorului, nu atinge registrul, iar codul vechi merge mai departe;
3. după probă codul nou adaugă rândul `versiune`, iar pozițiile, banii și valoarea rămân; 4. drumul înapoi: codul vechi cu copia făcută de codul nou."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NOU = Path(__file__).resolve().parents[3]
COPIL = r"""import json, sys
app, date, ce = sys.argv[1:4]; sys.path.insert(0, app)
from pathlib import Path
from pariuai import cont_ai as M
from pariuai.cont_ai.cont import Cont
from pariuai.cont_ai.registru import Registru
try:
    R = Registru(Path(date) / "cont_ai" / "cont_ai.db").citeste(); c = Cont(R); t = R[-1][1] / 1000 + 45
except Exception as ex:                                       # codul vechi nu cunoaște rândurile celui nou: și acesta e un refuz
    if ce != "merge":
        raise
    print(json.dumps({"refuza": f"{type(ex).__name__}: {ex}"}, ensure_ascii=False)); sys.exit()
def spune(c, **k):
    v = {x: y for x, y in vars(c).items() if x != "alegere_fara_ordine"}
    v["randamente"] = {str(q): c.randamente(q) for q in [None, *c.umbra]}; print(json.dumps({"stare": v, "valoare": c.valoare(), "nr": c.nr, "poz": {s: z["u"] for s, z in c.poz.items()}, "ordine": len(c.ordine), **k}, ensure_ascii=False, sort_keys=True))
if ce == "stare":
    spune(c); sys.exit()
if ce == "proba" and M.in_proba(date, t, t + 1):
    print(json.dumps({"asteapta": True})); sys.exit()
q = {s: {"bid": p * (1 - 1e-5), "ask": p * (1 + 1e-5), "bid_n": 1e9, "ask_n": 1e9, "ultim": p, "ts_tranzactie": None, "ts": t, "rata": 0.0, "zi_pct": 0.0, "volum24": 1e8, "oprita": False} for s, p in c.pret.items()}
q.update({f"PF_PROBA{i}USD": {**next(iter(q.values()))} for i in range(12)} if q else {f"PF_PROBA{i}USD": {"bid": 1.0, "ask": 1.001, "bid_n": 1e9, "ask_n": 1e9, "ultim": 1.0, "ts_tranzactie": None, "ts": t, "rata": 0.0, "zi_pct": 0.0, "volum24": 1e8, "oprita": False} for i in range(12)})
class Fals:
    def stare(s, la): return None
    def opreste(s): pass
try:
    s = M.Serviciu(date, setari=dict, cotatii=lambda: (q, t), porneste=lambda *a, **k: Fals(), rate_istorice=lambda x: {}, ceas=lambda: t, dormi=lambda x: None); s.pas(); s.cont.verifica(1e-4); R2 = s.reg.citeste(); spune(s.cont, noi=[x[2] for x in R2[len(R):]])
except RuntimeError as ex:
    print(json.dumps({"refuza": str(ex)}, ensure_ascii=False))
"""


def copil(app, date, ce):
    f = Path(date).parent / "copil.py"; f.write_text(COPIL, encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(f), str(app), str(date), ce], cwd=str(app), capture_output=True, text=True, encoding="utf-8", timeout=600)
    if r.returncode:
        raise SystemExit(f"{ce} cu {app}: {r.stderr[-1500:]}")
    return json.loads(r.stdout)


def cuprinde(a, b, cale="") -> tuple:
    """(primul loc în care cel nou nu spune la fel ca cel vechi sau None, câmpurile în plus)"""
    if isinstance(a, dict) and isinstance(b, dict):
        plus = {f"{cale}.{k}" for k in b if k not in a} if cale.count(".") < 2 else set()
        for k in a:
            if k not in b:
                return f"{cale}.{k} lipsește", plus
            r, p = cuprinde(a[k], b[k], f"{cale}.{k}"); plus |= p
            if r:
                return r, plus
        return None, plus
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            r, _ = cuprinde(x, y, f"{cale}[{i}]")
            if r:
                return r, set()
        return None, set()
    return (None if a == b else f"{cale}: {str(a)[:60]} față de {str(b)[:60]}"), set()


def main(db, vechi):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    T = Path(tempfile.mkdtemp(prefix="continua_")); bune = 0

    def dosar(n, fisier=db, stare=None):
        d = T / n; (d / "cont_ai").mkdir(parents=True); shutil.copy(fisier, d / "cont_ai" / "cont_ai.db")
        if stare:
            (d / "supraveghetor.json").write_text(json.dumps(stare), encoding="utf-8")
        return d

    def ok(ce, bun, detaliu=""):
        nonlocal bune
        print("bine:" if bun else "GREȘIT:", ce, detaliu); bune += bool(bun)
        if not bun:
            raise SystemExit(1)
    a, b = copil(vechi, dosar("a"), "stare"), copil(NOU, dosar("b"), "stare")
    dif, plus = cuprinde(a, b); ok("lanțul registrului e întreg, iar codul vechi și cel nou dau aceeași stare", dif is None, f"({a['nr']} rânduri, valoare {a['valoare']:.4f} USD, {len(a['poz'])} poziții, {a['ordine']} ordine; câmpuri noi: {len(plus)})" if dif is None else dif)
    p = dosar("c", stare={"cod": "nou", "versiune_buna": "2026-vechi"}); x = copil(NOU, p, "proba"); ok("în probă codul nou nu atinge registrul", x == {"asteapta": True} and copil(vechi, p, "stare") == a)
    x = copil(vechi, p, "merge"); ok("actualizare respinsă: codul vechi merge mai departe", "refuza" not in x and x["poz"].keys() == a["poz"].keys(), f"(rânduri noi: {x.get('noi', x)})")
    p = dosar("d", stare={"cod": "nou", "versiune_buna": "2026-nou"}); x = copil(NOU, p, "proba"); aceleasi = abs(x["valoare"] - a["valoare"]) < .01 and all(abs(x["poz"].get(s, 0) - u) < 1e-9 * max(abs(u), 1) for s, u in a["poz"].items()) and len(x["poz"]) == len(a["poz"])
    ok("după probă codul nou continuă același registru", x["noi"][:1] == ["versiune"] and x["noi"].count("versiune") == 1 and "umplere" not in x["noi"] and aceleasi, f"(rânduri noi: {x['noi']}, valoare {x['valoare']:.4f} USD)")
    cop = list((p / "cont_ai").glob("cont_ai_inainte_*.db")); ok("registrul de dinainte e păstrat întreg", len(cop) == 1 and copil(vechi, dosar("e", cop[0]), "stare") == a, f"({cop[0].name if cop else 'lipsește'})")
    x = copil(vechi, p, "merge"); ok("codul vechi refuză registrul atins de cel nou (de aceea se așteaptă proba)", "refuza" in x); x = copil(vechi, dosar("f", cop[0]), "merge"); ok("drumul înapoi, de mână: codul vechi cu copia", "refuza" not in x)
    shutil.rmtree(T, ignore_errors=True); print(f"toate cele {bune} probe au trecut")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
