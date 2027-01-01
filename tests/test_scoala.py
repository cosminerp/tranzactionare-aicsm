"""1.01.2027. Școala: butonul care oprește tot ce se antrenează pe calculator (fabrica, straturile, lecția geometriei, lucrările de antrenare), carnetul de note și examenele care urmează, ecranul desenat în node.
Fără rețea, cu ceas fals și dosare temporare. Rulare: python tests/test_scoala.py (sub un minut)."""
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

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
TMP = Path(tempfile.mkdtemp(prefix="scoala_"))
os.environ.setdefault("PARIUAI_DATA", str(TMP / "date_nefolosite"))
os.environ.setdefault("AITRADING_LUCRU", str(TMP / "lucru_nefolosit"))
from pariuai import scoala as Sc  # noqa: E402
from pariuai.antrenare import pornita  # noqa: E402
from pariuai.company import lucrari as L  # noqa: E402
from pariuai.oracol.unelte import fus_ro  # noqa: E402


def dosar(nume) -> Path:
    d = TMP / nume
    d.mkdir(parents=True)
    return d


def butonul(date, v):
    f = Path(date) / "dirijor" / "comenzi.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"creiere": {"pornit": v}}), encoding="utf-8")


def test_butonul():
    d = dosar("buton")
    assert pornita(d), "fără fișier, pornit"
    for v, asteptat in ((True, True), (False, False), (None, True)):
        butonul(d, v)
        assert pornita(d) is asteptat, v
    for stricat in ("", "{", "[]", '{"creiere": null}', '{"creiere": []}', '{"altceva": 1}'):
        (d / "dirijor" / "comenzi.json").write_text(stricat, encoding="utf-8")
        assert pornita(d), stricat


def test_straturile_asculta():
    """Noaptea, butonul pus pe „nu” oprește procesul; pus la loc, pornește altul."""
    from pariuai.straturi import comun as K, crestere as Cr
    ro = lambda ora: (lambda t: t - fus_ro(t))(K.t_utc(f"2027-01-05 {ora}"))
    d = dosar("straturi")
    (d / "STRATURI").write_text("1", encoding="utf-8")
    butonul(d / "date", True)

    class Proces:
        returncode = None

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = 0

        kill = terminate

        def wait(self, timeout=None):
            return self.returncode

    ceas, pornite, stare, gata = {"t": ro("01:00")}, [], {}, threading.Event()
    vii = lambda: sum(p.returncode is None for p in pornite)
    pasi = [(ro("01:30"), lambda: stare.update(merge=vii())), (ro("02:00"), lambda: butonul(d / "date", False)), (ro("02:10"), lambda: stare.update(oprit=vii())), (ro("03:00"), lambda: stare.update(tot_oprit=(vii(), len(pornite)))),
            (ro("03:10"), lambda: butonul(d / "date", True)), (ro("03:20"), lambda: stare.update(reluat=(vii(), len(pornite)))), (ro("03:30"), gata.set)]

    class Oprire:
        is_set = gata.is_set

        def wait(self, _s):
            ceas["t"] += 60
            while pasi and ceas["t"] >= pasi[0][0]:
                pasi.pop(0)[1]()
    import pariuai.straturi as St
    vechi, St.opreste_copil = St.opreste_copil, lambda p, _s=0: p is not None and p.terminate()
    try:
        Cr.supravegheaza(d, d / "date" / "straturi", Oprire(), print, lambda r, s, c: (pornite.append(Proces()), pornite[-1])[1], acum=lambda: ceas["t"], dupa_pornire=60)
    finally:
        St.opreste_copil = vechi
    assert stare == {"merge": 1, "oprit": 0, "tot_oprit": (0, 1), "reluat": (1, 2)}, stare


def test_geometria_asteapta():
    """Cu antrenarea oprită, ora geometriei se face ca de obicei, numai lecția așteaptă; cum e repornită, o dă la ora următoare."""
    from test_geometrie import ORE, Net, panou_mic
    from pariuai.atelier.panou import INCEPUT
    from pariuai.geometrie import lucru as U
    d = dosar("geometrie")
    S = panou_mic(d)
    ceas = [(ORE + 2 + INCEPUT) * 3600 + 80]
    vechi, fer = (U.MINIM, U.TRIMESTRE), U.fereastra
    U.MINIM, U.TRIMESTRE, U.fereastra = (1500, 60), 3, (lambda t=None: False)
    stare = lambda: json.loads((d / "geometrie" / "stare.json").read_text("utf-8"))
    try:
        butonul(d, False)
        U.Geometru(d / "geometrie", Net(S), ceas=lambda: ceas[0], fus=lambda t: 7200).lucreaza()
        s = stare()
        assert s["stare"] == "merge" and s["ora_facuta"] == ORE + 2 + INCEPUT and not s.get("examen") and not s.get("noaptea") and not (d / "geometrie" / "model.npz").exists(), s.get("examen")
        butonul(d, True)
        ceas[0] += 3600
        U.Geometru(d / "geometrie", Net(S), ceas=lambda: ceas[0], fus=lambda t: 7200).lucreaza()
        assert stare()["examen"] and (d / "geometrie" / "model.npz").is_file()
    finally:
        (U.MINIM, U.TRIMESTRE), U.fereastra = vechi, fer


def test_lucrarile_asculta():
    """O lucrare de antrenare se oprește și se întoarce în coadă; celelalte nu sunt atinse; repornit butonul, pornește din nou singură."""
    r = dosar("lucru")
    (r / "modele").mkdir()
    (r / "modele" / "sta.py").write_text("import sys, time\nprint('merg', sys.argv[1], flush=True)\ntime.sleep(20)\n", encoding="utf-8")
    coada, inl = L._d(r, "coada"), L._d(r, "in_lucru")
    J = {"script": "sta.py", "python": "sistem", "timeout_min": 5, "descriere": "probă"}
    (coada / "lunga.json").write_text(json.dumps({**J, "id": "lunga", "args": ["a"], "resursa": "gpu", "antrenament": True}), encoding="utf-8")
    (coada / "serviciu.json").write_text(json.dumps({**J, "id": "serviciu", "args": ["b"], "resursa": "altceva"}), encoding="utf-8")
    vechi, L.REZERVA_GB = L.REZERVA_GB, 0.0
    try:
        x = L.pas(r, antreneaza=True)
        assert sorted(x["lucrari"]) == ["lunga", "serviciu"], x
        for _ in range(100):
            if (L._d(r, "jurnal") / "lunga.log").exists():
                break
            time.sleep(.05)
        pid = L._citeste(inl / "serviciu.json")["pid"]
        assert L.pas(r, antreneaza=False)["ocupate"] == {"altceva": "serviciu"}
        j = L._citeste(coada / "lunga.json")
        assert j["args"] == ["a"] and j["antrenament"] and not {"pid", "pornit_la", "comanda"} & set(j) and not (inl / "lunga.json").exists() and not (L._d(r, "gata") / "lunga.json").exists(), j
        L.pas(r, antreneaza=False)
        assert (coada / "lunga.json").exists() and L._citeste(inl / "serviciu.json")["pid"] == pid, "oprită, lucrarea așteaptă; cealaltă merge neatinsă"
        assert L.pas(r, antreneaza=True)["lucrari"] == ["lunga"] and not (coada / "lunga.json").exists()
    finally:
        L.REZERVA_GB = vechi
        for f in inl.glob("*.json"):
            L._opreste(L._citeste(f).get("pid"))
    assert L._se_antreneaza() in (True, False)


def test_carnetul():
    d = dosar("carnet")
    de_acasa = Sc.carnetul(d)
    assert len(de_acasa) >= 10 and [x["data"] for x in de_acasa] == sorted((x["data"] for x in de_acasa), reverse=True)
    text = " ".join(str(v) for x in de_acasa for v in x.values())
    assert {x["verdict"] for x in de_acasa} <= set(Sc.VERDICTE) and not any(k in text for k in ("ş", "ţ", "ghici", "Sharpe", "D:\\")), "vorbe pe înțelesul omului"
    assert next(x for x in de_acasa if x["agent"] == "Strategul")["verdict"] == "promovat" and next(x for x in de_acasa if x["agent"] == "Agentul pe companii")["verdict"] == "picat"
    # o notă nouă, scrisă lângă date: se adaugă, iar una cu aceeași zi și același nume o înlocuiește; rândurile stricate se sar
    (d / "scoala").mkdir()
    (d / "scoala" / "carnet.json").write_text(json.dumps({"carnet": [{"data": "2027-02-01", "agent": "Nou", "nota": "bine", "verdict": "promovat"}, {"data": "2026-12-31", "agent": "Strategul", "nota": "alta", "verdict": "picat", "spune": "x" * 900},
        {"data": "ieri", "agent": "a", "nota": "b", "verdict": "picat"}, {"data": "2027-02-02", "agent": "a", "nota": "b", "verdict": "altfel"}, {"data": "2027-02-02", "agent": "", "nota": "b", "verdict": "picat"}, 7, None], "urmeaza": [{"data": "2027-02-10", "cine": "Nou", "ce": "Ceva."}, {"data": "2027-02-11", "cine": 5, "ce": "Ceva."}]}), encoding="utf-8")
    C = Sc.carnetul(d)
    assert len(C) == len(de_acasa) + 1 and C[0]["agent"] == "Nou" and C[0]["pe"] == "" and [x["nota"] for x in C if x["agent"] == "Strategul"] == ["alta"] and max(len(x["spune"]) for x in C) == Sc.TEXT_MAX
    assert [x["cine"] for x in Sc.urmeaza(d, 1_800_000_000)].count("Nou") == 1
    (d / "scoala" / "carnet.json").write_text("{stricat", encoding="utf-8")
    assert Sc.carnetul(d) == de_acasa


def test_urmeaza():
    d = dosar("urmeaza")
    azi = 1_798_800_000                                      # 1 ianuarie 2027, 12:40 în România
    fixe = Sc.urmeaza(d, azi)
    assert [x["data"] for x in fixe] == ["2027-01-22", "2027-03-24", "2027-04-01", "2027-07-01", "2027-07-01"] and Sc.urmeaza(d, azi + 400 * 86400) == []
    assert [x["data"] for x in Sc.urmeaza(d, azi + 21 * 86400)][0] == "2027-01-22" and [x["data"] for x in Sc.urmeaza(d, azi + 22 * 86400)][0] == "2027-03-24", "ziua examenului se vede până la miezul nopții"
    for n in ("dirijor", "curajos"):
        (d / n).mkdir()
    pune = lambda e, c: ((d / "dirijor" / "stare.json").write_text(json.dumps({"elev": e}), encoding="utf-8"), (d / "curajos" / "stare.json").write_text(json.dumps({"jucatori": [{"id": "plasa"}, {"id": "claude", "hartie": c}]}), encoding="utf-8"))
    pune({"treapta": 3, "hartie": {"n": 42, "zile": 4.6}}, {"n": 1, "zile": .7, "trebuie": 40, "zile_trebuie": 7})
    X = {x["cine"]: x for x in Sc.urmeaza(d, azi)}
    assert X["Elevul lui Claude"]["data"] == "2027-01-04" and "are deja 42 de tranzacții" in X["Elevul lui Claude"]["ce"] and X["Claude"]["data"] == "2027-01-29" and "are una." in X["Claude"]["ce"], X
    pune({"treapta": 3, "hartie": {"n": 20, "zile": 5}}, {"n": 0, "zile": 1})
    X = {x["cine"]: x for x in Sc.urmeaza(d, azi)}
    assert X["Elevul lui Claude"]["data"] == "2027-01-06" and "are 20." in X["Elevul lui Claude"]["ce"] and "Claude" not in X, X
    pune({"treapta": 4, "hartie": {"n": 90, "zile": 20}}, {"n": 1, "zile": 30})
    assert [x["data"] for x in Sc.urmeaza(d, azi)] == [x["data"] for x in fixe], "cine are deja bani, sau ar avea nevoie de ani, nu e în calendar"
    s = Sc.stare(d, azi)
    assert s["antrenare"] is True and json.loads(json.dumps(s)) == s


JS = r"""
const fs=require('fs'),vm=require('vm'),[A,F]=process.argv.slice(-2);const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8'),w);const c=w.contAI,G=JSON.parse(fs.readFileSync(F,'utf8')),d={stare:'ruleaza',surse:[],cont:{}},O={};c.S.d=d;
const cu=(x,b)=>{if(x)c.LUAT.scoala={t:Date.now(),d:x};else delete c.LUAT.scoala;c.MOD.dirijor=b==null?{}:{d:{claude:{},setari:{creiere_pornit:b,antrenare_cand:b===true?'mereu':b||'nu'}},la:Date.now()};return c.FA.scoala(d)};
O.gol=cu(null,null);O.pornit=cu(G,true);O.oprit=cu(G,false);O.inchisa=cu(G,'inchisa');O.rau=cu({carnet:[{data:'2027-01-01',agent:'<img src=x>',nota:'<b>',verdict:'altfel',spune:null}],urmeaza:[{data:'x',cine:'a',ce:'b'}]},true);O.creier=c.FA.creier(d);const t=Math.floor(Date.now()/1000),x={piata:'PF_STRKUSD',sens:'SHORT',ce:'închide',jucator:'directia',siguranta_pct:46.6,levier:1,risc_pct:6.11,de_ce:'x'};
c.MOD.curajos={d:{stare:'merge',scris_la:t,cont:{},pozitii:[],calibrare:[],jucatori:[],ultimele:[{...x,t:t-60,pret:.082,usd:31.58,net:-5.62},{...x,t:t-9e4,pret:.0756,usd:301.79,net:-30.88},{...x,t:t-120,siguranta_pct:51,pret:.08,usd:250,net:4}]},la:Date.now()};O.bucati=c.FA.creier(d);console.log(JSON.stringify(O));"""


def test_ecranul():
    node = shutil.which("node")
    if not node:
        return print("   (node lipsește: ecranul nu s-a verificat aici)")
    f = TMP / "scoala.json"
    f.write_text(json.dumps(Sc.stare(dosar("ecran"), 1_798_800_000)), encoding="utf-8")
    r = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js"), str(f)], input=JS, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    O = json.loads(r.stdout)
    assert not any(k in x for x in O.values() for k in ("undefined", "NaN", "[object", "Infinity", "Invalid")), "niciun câmp stricat pe ecran"
    assert "<h1>Școala</h1>" in O["gol"] and "Se citește carnetul" in O["gol"] and "s-carnet" not in O["gol"] and "comuta" not in O["gol"]
    for k in ("pornit", "oprit", "inchisa"):
        assert "Carnetul de note" in O[k] and re.search(r"(unul a|[0-9]+ (de )?au) trecut, (unul a|[0-9]+ (de )?au) picat", O[k]) and "Ce examene urmează" in O[k] and "22 ianuarie" in O[k] and all(f'data-v="antrenare_cand={v}"' in O[k] for v in ("nu", "inchisa", "mereu")), k
    ales = lambda h: re.findall(r'data-v="antrenare_cand=(\w+)"[^>]*aria-pressed="true"|aria-pressed="true"[^>]*data-v="antrenare_cand=(\w+)"', h)
    assert [["".join(x) for x in ales(O[k])] for k in ("pornit", "oprit", "inchisa")] == [["mereu"], ["nu"], ["inchisa"]], "se vede ce e ales"
    assert "Procesorul și placa video sunt ale tale" in O["oprit"] and "Pornește singură la trei minute după ce închizi" in O["inchisa"] and "și cât te uiți la pagină" in O["pornit"]
    assert "<img" not in O["rau"] and "&lt;img" in O["rau"], "textele din fișier nu ajung cod în pagină"
    assert all(x not in O["creier"] for x in ("s-catalog", "s-elev", "s-lectii", "s-analist")), "învățarea s-a mutat la Școală"
    # o poziție închisă pe bucăți e o singură poveste, cu toată suma și tot rezultatul ei; alta, pe aceeași piață, rămâne a ei
    assert "333" in O["bucati"] and "−36,50" in O["bucati"] and "nchisă din 2 bucăți, ultima la" in O["bucati"] and "<b>32" not in O["bucati"] and "<b>250" in O["bucati"], "pozițiile închise pe bucăți"


if __name__ == "__main__":
    for f in (test_butonul, test_straturile_asculta, test_geometria_asteapta, test_lucrarile_asculta, test_carnetul, test_urmeaza, test_ecranul):
        f()
        print("OK", f.__name__, flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
    print("Școala: trece")
