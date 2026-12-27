"""Contul AI, actualizarea fără blocaj. Regula de acum e cea veche plus ce s-a adăugat; niciun .json livrat nu s-a schimbat; o versiune respinsă de supraveghetorul adevărat (run.py)
nu lasă contul oprit, iar una bună continuă registrul. Fără rețea."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); os.environ["EWT_SIMULARE"] = "1"      # supraveghetorul de probă nu trimite nimic pe telefon
os.environ.pop("PARIUAI_DATA", None)                      # el lucrează numai în dosarul lui, nu în cel moștenit de la cine rulează testul
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # jurnalul lui are diacritice
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai.cont import ALATURATE  # noqa: E402
from pariuai.cont_ai.fise import FISE  # noqa: E402
from pariuai.cont_ai.protocol import PROTOCOL  # noqa: E402
from pariuai.cont_ai.registru import Registru  # noqa: E402

citeste = lambda f: json.loads((M.DOSAR / f).read_text(encoding="utf-8")); T = Path(tempfile.mkdtemp(prefix="act_"))
# 1. nimic mutat: parametrii, sursele, părțile și mărimile versiunii 1 sunt aceleași; se adaugă numai oprirea contului și dovada refăcută a modelului 2
v1, v2 = citeste("protocol.json")["parametri"], PROTOCOL["parametri"]; assert {k: v2[k] for k in v1} == v1 and set(v2) - set(v1) == {"oprire_cont", "pereche_neutra", "doua_burse", "iesire_alaturate", "pozitie_min_usd", "marire", "parte_volum"} and v2["oprire_cont"] == [[26, -.05], [52, 0.0]]
s1, s2 = citeste("surse.json"), {**FISE, "surse": [x for x in FISE["surse"] if not x.get("alaturi")]}; assert {x["id"]: x["stare"] for x in FISE["surse"] if x.get("alaturi")} == {"pereche_neutra": "in_exercitiu", "doua_burse": "in_exercitiu"} and {x["id"] for x in FISE["surse"] if x.get("alaturi")} <= set(ALATURATE); assert [x["id"] for x in s1["surse"]] == [x["id"] for x in s2["surse"]] and all({k: v for k, v in a.items() if k != "dovada" and not (a["id"] == "formator" and k in ("nume", "reguli", "ce_face", "castiga_cand"))} == {k: b[k] for k in a if k != "dovada" and not (a["id"] == "formator" and k in ("nume", "reguli", "ce_face", "castiga_cand"))} and set(a) == set(b) for a, b in zip(s1["surse"], s2["surse"]))
assert [a["id"] for a, b in zip(s1["surse"], s2["surse"]) if a["dovada"] != b["dovada"]] == ["model2"] and {k: s2["cont"][k] for k in s1["cont"]} == s1["cont"]; dv = {x["id"]: x["dovada"] for x in s2["surse"]}["model2"]; assert dv["net_an_pct"] == 6.9 and dv["inchis_net_an_pct"] == 16.6
# 2. supraveghetorul salvează și dă înapoi numai .py și static/: un .json livrat nu se mai schimbă niciodată, iar tot ce se schimbă stă în .py
LIVRATE = {"amprenta.json": "e1b666e0c3d0a2bdb69fbee9b82199ff2759b8880e2233fe44a79c37593bc05d", "protocol.json": "2b2e1329fe1390cf21fbf7a78a2f22ab5d7bbb9a9cd76d109559b61a8aa20c2f",
           "surse.json": "f7e1e2d2bb07eff12958133b2209629ef86650513941e5f630515eef51331ebe", "istoric_surse.json": "5fbb1ba0f11608148a7affc56b186cc0d2d006033d1c355832e5f8361ada72ef",
           "surse/model2_parametri.json": "cb1e48f9ded90851cdfd4e9298cad99a41ec6c552088cea9749f8b418fbe4c86"}
for f, sha in LIVRATE.items():
    assert hashlib.sha256((M.DOSAR / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == sha, f"{f} e livrat deja: nu se schimbă. După o actualizare respinsă ar rămâne lângă codul vechi și contul nu ar mai porni. Pune schimbarea într-un .py"
assert {f.relative_to(M.DOSAR).as_posix() for f in M.DOSAR.rglob("*.json")} == set(LIVRATE), "datele noi ale contului stau în .py, nu în .json"
assert all(f.endswith(".py") or f in LIVRATE for f in M.INGHETATE) and M.amprenta() == M.inghetat.AMPRENTA and M.inghetat.AMPRENTA not in M.inghetat.CONTINUA and citeste("amprenta.json")["sha256"] in M.inghetat.CONTINUA, "registrul început cu versiunea 1 merge mai departe"
AMPRENTE_LIVRATE = {"c1450fd": "5f7358ab54e2212b890e806e044febfce0d6796839a5a27432c8498a33b186c9", "73c822b": "542c7c1e11b6fd4bafd65676165915d4ffccfc058ef5aade5b4d4a016023d5c5",
                    "daf13f3": "c7d862c4d24c90bd11c3cc559da11412e58642d5b85adfda39e7c307b7e82d8b", "32c551b": "8d03a384350d4ef2b0e0cc6f1f17b472ab023cc8679c1466390ba7502d804242", "28d9020": "2edb06548a775d441d6c8d9daadb679cc01be3e42de4a2a234c067802a371087"}
assert set(AMPRENTE_LIVRATE.values()) - {M.amprenta()} <= set(M.inghetat.CONTINUA), "un registru scris de oricare versiune livrată trebuie să meargă mai departe: ingheata.py --continua <amprenta>"
# 3. supraveghetorul adevărat, pe o copie a aplicației: versiunea nouă, în probă, nu atinge registrul; respinsă, codul de dinainte merge mai departe; bună, continuă și lasă o copie
A = T / "aplicatie"; D = A / "date"; shutil.copytree(R / "pariuai", A / "pariuai", ignore=shutil.ignore_patterns("__pycache__", "static")); shutil.copy(R / "run.py", A); D.mkdir()
cale = list(sys.path); sp = importlib.util.spec_from_file_location("run_de_proba", A / "run.py"); RU = importlib.util.module_from_spec(sp); sp.loader.exec_module(RU); sys.path[:] = cale; assert RU.ROOT == A.resolve() or RU.ROOT == A; assert RU.DATA == RU.ROOT / "date"
SUP = RU.Supervisor(1, False); SUP.start_child = lambda *a: None; SUP.stop_child = lambda: None
COPIL = """import json, sys
app, date, t, paza = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4] == "1"; sys.path.insert(0, app)
from pariuai import cont_ai as M
q = {f"PF_S{i}USD": {"bid": 99.9, "ask": 100.1, "bid_n": 1e9, "ask_n": 1e9, "ultim": 100.0, "ts_tranzactie": None, "ts": t, "rata": 0.0, "zi_pct": 0.0, "volum24": 1e8, "oprita": False} for i in range(12)}
if paza and M.in_proba(date, t - 60, t):
    print("asteapta")
else:
    try:
        s = M.Serviciu(date, setari=dict, cotatii=lambda: (q, t), porneste=None, rate_istorice=lambda x: {}, ceas=lambda: t, dormi=lambda x: None); s.pas(); print("merge")
    except RuntimeError as ex:
        print("refuza altă regulă" if "altă regulă" in str(ex) else ex)
"""
t0 = [1_798_200_000.0]; (T / "copil.py").write_text(COPIL, encoding="utf-8")
def copil(date=D, paza=True):
    t0[0] += 60; r = subprocess.run([sys.executable, "-X", "utf8", str(T / "copil.py"), str(A), str(date), str(t0[0]), "1" if paza else "0"], cwd=str(A), capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]; return r.stdout.strip()


reg = lambda d=D: Registru(d / "cont_ai" / "cont_ai.db"); G = A / "pariuai" / "cont_ai"; h0 = RU.code_hash(); tag0 = f"20261225-010000-{h0}"
SUP.state.update(cod=h0, versiune_buna=tag0); SUP.backup(tag0); SUP._save(); assert copil() == "merge" and [x[2] for x in reg().citeste()] == ["start", "evaluare"] and copil() == "merge"; n0 = reg().ultimul(); a0 = reg().ultima_amprenta(); assert a0 == M.amprenta()
p = G / "protocol.py"; x = p.read_text(encoding="utf-8"); assert x.count('"versiune": "cont-ai-3"') == 1; p.write_text(x.replace('"versiune": "cont-ai-3"', '"versiune": "cont-ai-4"'), encoding="utf-8", newline="\n")      # o regulă nouă oarecare
a1 = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); from pariuai import cont_ai as M; print(M.amprenta())", str(A)], cwd=str(A), capture_output=True, text=True, timeout=300).stdout.strip(); assert len(a1) == 64 and a1 != a0
g = G / "inghetat.py"; x = g.read_text(encoding="utf-8"); g.write_text(re.sub(r"(?ms)^CONTINUA = \(.*?\)$", f'CONTINUA = ("{a0}",)', re.sub(r"(?m)^AMPRENTA = .*$", f'AMPRENTA = "{a1}"', x)), encoding="utf-8", newline="\n"); NOU = {f: f.read_bytes() for f in (p, g)}
h1 = RU.code_hash(); assert h1 != h0; SUP.state["cod"] = h1; SUP._save(); assert copil() == "asteapta", "pornită pe codul nou, înainte ca proba să fie scrisă"
SUP.state.update(proba_pana_la=time.time() + 600, versiune_noua=h1); SUP._save(); assert copil() == "asteapta" and reg().ultimul() == n0 and not list((D / "cont_ai").glob("cont_ai_inainte_*")), "în probă registrul nu se atinge"
F = T / "fara_paza"; shutil.copytree(D, F); assert copil(F, paza=False) == "merge" and reg(F).ultima_amprenta() == a1
SUP.rollback(tag0, "de probă"); assert RU.code_hash() == h0 and copil() == "merge" and reg().ultima_amprenta() == a0 and copil(F, paza=False) == "refuza altă regulă", "fără așteptare, o versiune respinsă ar fi lăsat contul oprit"
n0 = reg().ultimul(); v0 = reg().citeste()
for f, b in NOU.items(): f.write_bytes(b)
SUP.state.update(cod=h1, proba_pana_la=1.0, versiune_noua=h1); SUP._save(); assert copil() == "asteapta"; SUP.state.pop("proba_pana_la"); tag1 = f"20261225-030000-{h1}"; SUP.backup(tag1); SUP.state["versiune_buna"] = tag1; SUP._save()
assert copil() == "merge" and reg().ultima_amprenta() == a1 and reg().citeste()[:n0] == v0 and reg().citeste()[n0][2:] == ("versiune", {"amprenta": a1}); cop = D / "cont_ai" / f"cont_ai_inainte_{a0[:8]}.db"; assert Registru(cop).citeste() == v0 and copil() == "merge" and Registru(cop).ultimul() == n0
SUP.restore(tag0); assert RU.code_hash() == h0 and copil() == "refuza altă regulă"; (D / "cont_ai" / "cont_ai.db").unlink(); shutil.copy(cop, D / "cont_ai" / "cont_ai.db"); assert copil() == "merge", "drumul înapoi, făcut de mână: codul vechi și copia registrului"
# 3b. un .pyc rămas de la un fișier la fel de lung, scris în aceeași secundă, arată amprenta veche: contul pornește totuși, după textul fișierului; o amprentă nedeclarată nicăieri tot nu trece
a_, k_ = M.inghetat.AMPRENTA, M.inghetat.CONTINUA; M.inghetat.AMPRENTA, M.inghetat.CONTINUA = "0" * 64, ("1" * 64,); assert M.declarata("AMPRENTA", M.amprenta()) and all(M.declarata("CONTINUA", x) for x in AMPRENTE_LIVRATE.values()) and not M.declarata("CONTINUA", M.amprenta()) and not M.declarata("AMPRENTA", k_[0]) and not M.declarata("CONTINUA", "2" * 64); M.inghetat.AMPRENTA, M.inghetat.CONTINUA = a_, k_
# 4. când se așteaptă: numai la un registru cu altă regulă; fără starea supraveghetorului 15 minute; niciodată mai mult de o oră
B = T / "asteptare"; (B / "cont_ai").mkdir(parents=True); assert not M.in_proba(B, 0, 1); Registru(B / "cont_ai" / "cont_ai.db").scrie(1, [("start", {"amprenta": M.amprenta()})]); assert not M.in_proba(B, 0, 1)
B = T / "asteptare2"; (B / "cont_ai").mkdir(parents=True); Registru(B / "cont_ai" / "cont_ai.db").scrie(1, [("start", {"amprenta": M.amprenta()}), ("versiune", {"amprenta": "veche"})]); f = B / "supraveghetor.json"
assert M.in_proba(B, 0, 899) and not M.in_proba(B, 0, 901)
for x, y in (("{stricat", True), ("[]", True), ('{"cod": "b"}', True), ('{"cod": "b", "versiune_buna": "2026-a"}', True), ('{"cod": "b", "versiune_buna": "2026-b", "proba_pana_la": 5}', True), ('{"cod": "b", "versiune_buna": "2026-b"}', False)):
    f.write_text(x, encoding="utf-8"); assert M.in_proba(B, 0, 60) == y and not M.in_proba(B, 0, 3601), x
f.write_text('{"cod": "b", "versiune_buna": "2026-a"}', encoding="utf-8"); assert M.in_proba(B, 0, 3000)
# 5. firul din motor: în probă spune pe pagină ce așteaptă și nu pornește contul; după probă îl pornește
from pariuai import config as CFG  # noqa: E402
pornite = []; f.write_text('{"cod": "b", "versiune_buna": "2026-a"}', encoding="utf-8")
class Serviciu_fals:
    stricat = False
    def __init__(s, *a, **k): pornite.append(M.raspuns(B).get("mesaj"))
    def pas(s): return 1.0
    def inchide(s): pornite.append("închis")
class Ceas(threading.Event):
    n = 0
    def wait(s, t=None):
        s.n += 1; assert s.n > 3 or not pornite and M.raspuns(B)["mesaj"] == M.MESAJ_PROBA and M.raspuns(B)["stare"] == "ruleaza"
        if s.n == 3: f.write_text('{"cod": "b", "versiune_buna": "2026-b"}', encoding="utf-8")
        return s.set() if s.n >= 5 else None
class Motor:
    def __init__(s): s.store, s.j = s, []
    def log(s, m, n): s.j.append(m)
M.scrie_atomic(B / "cont_ai" / "stare.json", {"stare": "ruleaza", "mesaj": "Rulează cu bani virtuali.", "la": 1}); rad, S0, m = CFG.ROOT, M.Serviciu, Motor(); CFG.ROOT = T; (T / "CONT_AI").write_text("1", encoding="utf-8"); M.Serviciu = Serviciu_fals; M.ruleaza(m, B, Ceas()); M.Serviciu, CFG.ROOT = S0, rad
assert pornite == [M.MESAJ_PROBA, "închis"] and not m.j; shutil.rmtree(T, ignore_errors=True)
print("OK contul AI: actualizarea")
