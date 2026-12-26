"""Auditul din 26.12.2026, examenele, revenirea la versiunea bună, scrierile și ecranul: fiecare greșeală găsită atunci, întoarsă în probă. Date inventate, fără rețea, numai dosare temporare."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

os.environ.setdefault("EWT_SIMULARE", "1")
RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import run  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402
from pariuai.dirijor.baza import Baza  # noqa: E402
from pariuai.dirijor.elev import HARTIE_N, ZI, Elev  # noqa: E402
from pariuai.geometrie import invata as I, lucru as U  # noqa: E402
from pariuai.straturi.simturi import bare as B  # noqa: E402

_tmp = tempfile.TemporaryDirectory(prefix="audit_examene_", ignore_cleanup_errors=True)


def dosar():
    return Path(tempfile.mkdtemp(dir=_tmp.name))


def geometru():
    return U.Geometru(dosar(), None, ceas=lambda: 7200, fus=lambda _t: 0)


# ---------- 10–13, 19: geometria ----------
def panou(ore, n_noua):
    """Bitcoin cu toată seria și o piață nouă din care se știu `n_noua` ore."""
    z = np.random.default_rng(42)
    c = 100 * np.exp(np.cumsum(z.normal(0, .01, ore)))
    taie = lambda x: [x, x[:n_noua]]  # noqa: E731
    return SimpleNamespace(t0=[0, 0], c=taie(c), h=taie(c * 1.01), l=taie(c * .99), v=taie(np.ones(ore) * 5e6), clase=["monede"] * 2, S=["PF_XBTUSD", "PF_NOUUSD"], nr={"PF_XBTUSD": 0, "PF_NOUUSD": 1}, activ=[False] * 2,
                           ora_max=ore, zi={k: np.full((ore // 24 + 2, 2), np.nan) for k in ("fin_zi", "oi", "raport_long", "agresor")})


def test_10_viitorul_nu_schimba_trecutul():
    """O oră în plus la capătul unei piețe noi nu schimbă nimic din ce se văzuse înainte: nici la pragul de 60 de zile, nici mai târziu. Pe viu, aceeași condiție ca la învățat."""
    toate = {}
    for n in (1439, 1440, 1441, 1900, 2300):
        _x, A = geometru().cazurile(panou(2300, n), 2300)
        toate[n] = sorted(map(tuple, A[A[:, 0] <= 1440 + I.VECHIME * 0].round(6)))
    assert toate[1439] == toate[1440] == toate[1441]
    a, b = (geometru().cazurile(panou(2300, n), 2300)[1] for n in (1900, 2300))
    vechi = lambda A: sorted(tuple(x) for x in A.round(6) if x[0] <= 1900 - 24 * 41)  # noqa: E731
    assert len(a) and vechi(a) == vechi(b)
    P = panou(2300, 2300)
    for tf in I.TF:
        L = I.cazuri(P, 1, tf, I.btc(P), 0, U.CERE, I.lumea(P))[0]
        assert all(x[1] >= I.VECHIME for x in L), tf


def test_11_saltul_peste_stop_si_finantarea():
    P = SimpleNamespace(t0=[0], c=[np.array([100., 90.])], h=[np.array([100., 90.])], l=[np.array([100., 90.])], zi={"fin_zi": np.array([[.024]])})
    assert abs(I.rezultat(P, 0, 1, 1, 1., 5e6, 1)[0] + 10.22 + .1) < 1e-9      # la 98,50 nu s-a tranzacționat: iese la 90, minus costuri, minus o oră de finanțare
    P.zi["fin_zi"][0, 0] = -.024
    assert abs(I.rezultat(P, 0, 1, 1, 1., 5e6, 1)[0] + 10.22 - .1) < 1e-9
    Q = SimpleNamespace(t0=[0], c=[np.array([100., 110.])], h=[np.array([100., 110.])], l=[np.array([100., 110.])], zi={"fin_zi": np.array([[.024]])})
    assert abs(I.rezultat(Q, 0, 1, -1, 1., 5e6, 1)[0] + 10.22 - .1) < 1e-9     # SHORT: la fel în sus; aici primește finanțarea
    S = SimpleNamespace(t0=[0], c=[np.array([100., 99.])], h=[np.array([100., 100.])], l=[np.array([100., 98.])])
    assert abs(I.rezultat(S, 0, 1, 1, 1., 5e6, 1)[0] + 1.72) < 1e-9            # prețul a trecut prin stop: ca înainte, la stop


def test_12_examenul_cere_toate_trimestrele():
    """Același câștig, din ce în ce mai multe trimestre: numai seria întreagă trece și se numără; una incompletă nu șterge ce s-a numărat."""
    z, ora = np.random.default_rng(3), 24 * 91 * 14
    g = np.sort(z.integers(0, ora, 30000))
    y = np.where(np.arange(len(g)) % 2, .6, -.05).astype("f4")
    X, A, w = z.standard_normal((len(g), 63)).astype("f4"), np.column_stack([g, np.ones(len(g)), y, y]), np.ones(len(g), "f4")
    for n, trece in ((1, False), (11, False), (12, True)):
        G, T = geometru(), [(ora - 91 * 24 * k, 500, .3) for k in range(n, 0, -1)]
        G.stare["sir"] = {"n": 1, "prima": 5, "ultima": 5}
        with patch.object(G, "face", return_value={"medie": np.zeros(63), "abatere": np.ones(63), "retele": [[(np.zeros((63, 1)), np.ones(1))]]}):
            G.incheie(X, A, y, w, dict(U.RETETA), (np.flatnonzero(g >= T[0][0]), T), ora, "2026-01-01", 12, None, lambda m: None)
        e = G.stare["examene"][0]
        assert e["trecut"] is trece and e["intreg"] is (n == 12) and (e["nota"] >= 10) is trece and G.stare["sir"]["n"] == (2 if trece else 1), (n, e, G.stare["sir"])


def test_13_formele_recuperate_nu_sunt_alegeri_pe_viu():
    """Trei examene trecute și 199 de forme trimise la timp, pe plus. După o pauză de 49 de ore se recuperează zeci de forme deja încheiate: permisiunea de bani nu se schimbă. O formă nouă, trimisă la timp și încheiată, da."""
    import test_geometrie as test
    P = test.panou_mic(d := dosar(), piete=10)
    ora = test.ORE
    G = U.Geometru(d / "geometrie", test.Net(P), ceas=lambda: (ora + U.INCEPUT) * 3600 + 80, fus=lambda _t: 0)
    G.stare.update(sir=dict(n=3, prima=ora - 24 * 62, ultima=ora - 72), privit_pana=ora - 49, noaptea=time.strftime("%Y-%m-%d", time.gmtime((ora + U.INCEPUT) * 3600 + 80)))
    G.model = lambda: dict(medie=np.zeros(63), abatere=np.ones(63), retele=[[(np.zeros((63, 1)), np.ones(1))]], meta=dict(prag=.5))
    pune = lambda x, tip: G.c.execute("INSERT INTO forme(g,tf,piata,tip,sens,pret,atr,vol,nivel,puncte,scor,ales,trimis,r,net,cum) VALUES(?,1,'ex',?,1,100,1,2e6,100,'[]',1,1,1,1,2,'tinta')", (x, tip))  # noqa: E731
    for x in range(199):
        pune(ora - 500 + x, "W")
    G.c.commit()
    G.scrie(SimpleNamespace(nr={}), ora, 10, G.model())
    assert not G.stare["bani"]
    G.lucreaza()
    n = G.c.execute("SELECT COUNT(*), SUM(trimis) FROM forme WHERE piata!='ex' AND r IS NOT NULL").fetchone()
    assert n[0] >= 20 and not n[1] and not G.stare["bani"], (n, G.stare["bani"])
    assert G.c.execute("SELECT COUNT(*) FROM forme WHERE trimis=1 AND piata!='ex' AND g<?", (ora,)).fetchone()[0] == 0
    assert G.c.execute("SELECT COUNT(*) FROM forme WHERE trimis=1 AND g=?", (ora,)).fetchone()[0] <= U.PE_ORA
    pune(ora - 200, "M")
    G.scrie(SimpleNamespace(nr={}), ora, 10, G.model())
    assert G.stare["bani"]


def test_19_pragul_nu_ia_repetarea_drept_dovada():
    """120 de zile, bucăți de câte zece la +1,2% și −0,8%: pe zile t-ul trece de 2, pe bucăți nu. Iar pragul crește cu rețetele încercate."""
    ore, y = np.arange(120) * 24, np.repeat(np.tile([1.2, -.8], 6), 10)
    assert I.pe_zile(y, ore // 24)[1] > 2 > .75 > I.pe_zile(y, ore // U.BUCATA)[1] > .6
    from statistics import NormalDist
    assert max(U.T_TRECE, NormalDist().inv_cdf(1 - .025 / 12)) > 2.8


# ---------- 16: barele ----------
def test_16_doua_indreptari_opuse_se_vad():
    n, M, T = 30, 4, 1790000000 // 3600 * 3600
    a = {k: np.full((n, M), 100, "i8") for k in B._SEMNE}
    b = SimpleNamespace(t=T + 300 * np.arange(1 - n, 1))
    f = lambda: B._semnaturi(type("Q", (dict,), {"t": b.t})({k: v.copy() for k, v in a.items()}), [()] * M, None)  # noqa: E731
    s0 = f()
    assert f() == s0
    for (i, j), (k, m) in (((-3, 0), (-2, 0)), ((-3, 0), (-3, 1))):      # în două bare ale aceleiași ore; în aceeași bară, la două piețe
        for camp in ("oi", "v", "c"):
            a[camp][i, j] += 10000
            a[camp][k, m] -= 10000
            s = f()
            assert s[T][0] != s0[T][0] and all(s[h] == s0[h] for h in s if h < T), (camp, i, j, k, m)
            a[camp][i, j] -= 10000
            a[camp][k, m] += 10000


# ---------- 17: supraveghetorul ----------
def test_17_se_revine_la_versiunea_dovedita():
    """Versiunea 2 e în proba de 10 minute, cu alt model lângă ea; supraveghetorul repornește, apoi aplicația cade. Se revine la 1, și codul, și modelul."""
    class Gata(Exception):
        pass
    d = dosar()
    g = d / "pariuai" / "geometrie"
    g.mkdir(parents=True)
    py, npz = g / "lucru.py", g / "model.npz"
    py.write_text("v=1")
    npz.write_bytes(b"v1")
    with patch.multiple(run, ROOT=d, VERS=d / ".versiuni", DATA=d / "date"):
        sv = run.Supervisor(8765, False)
        sv.backup("20260101-000000-buna")
        h = run.code_hash()
        npz.write_bytes(b"v2")
        assert run.code_hash() != h                          # și un model schimbat e o versiune nouă
        py.write_text("v=2")
        sv.state.update(versiune_buna="20260101-000000-buna", cod=run.code_hash(), proba_pana_la=time.time() + 300)
        sv._save()
        sv = run.Supervisor(8765, False)

        def ruleaza(cade):
            def porneste(*_a):
                sv.child = SimpleNamespace(poll=lambda: 1 if cade else None, returncode=1)
            with patch.object(sv, "start_child", side_effect=porneste), patch.object(sv, "stop_child"), patch.object(run.time, "sleep", side_effect=[None, Gata()]):
                try:
                    sv.loop()
                except Gata:
                    pass
        ruleaza(False)
        assert py.read_text() == "v=2" and sv.state["versiune_buna"] == "20260101-000000-buna" and sv.state["proba_pana_la"] > time.time() + 500
        sv = run.Supervisor(8765, False)
        ruleaza(True)
        assert (py.read_text(), npz.read_bytes(), sv.state["versiune_buna"]) == ("v=1", b"v1", "20260101-000000-buna") and not sv.state.get("proba_pana_la")
        py.write_text("v=3")                                 # pornire obișnuită, fără probă: codul de acum e cel bun, ca înainte
        sv = run.Supervisor(8765, False)
        ruleaza(False)
        assert sv.state["versiune_buna"].endswith(run.code_hash())
        for i in range(8):                                   # copiile vechi se șterg, dar niciodată cea la care se revine
            sv.state["versiune_buna"] = "20260101-000000-buna"
            sv.backup(f"20270101-00000{i}-x")
        assert (d / ".versiuni" / "20260101-000000-buna").is_dir() and len(list((d / ".versiuni").iterdir())) <= 6


# ---------- 18: elevul ----------
def test_18_numai_perechi_incheiate():
    d = dosar()
    b = Baza(d)
    e, t = Elev(b, d), 1798510000
    with b:
        for i in range(150):                                 # cât trebuie ca să fie la treapta a treia
            v = 2 if i % 2 else -2
            b.pune("INSERT INTO elev_note(t,piata,nota,spus,x,pret,misca,dupa_24h) VALUES(?,?,?,?,?,100,1,0)", t - (15 - i // 30) * ZI, f"PF_M{i % 30}USD", v, v, json.dumps([0.] * 22))
    pune = lambda a, pf, sens, martor, fin=0.: b.pune("INSERT INTO elev_hartie(t,piata,sens,usd,pret,stop_pct,tinta_pct,pana,cost_pct,nota,martor,fin_pct) VALUES(?,?,?,1500,100,1,1.5,?,0.1,2,?,?)", a, pf, sens, a + ZI, martor, fin)  # noqa: E731
    with b:
        for i in range(HARTIE_N):
            a, pf = t - (HARTIE_N - i) * 18000 - (ZI if i == 0 else 0), f"PF_M{i}USD"
            pune(a, pf, 1, -1)
            if i < HARTIE_N - 1:
                e._pe_hartie({pf: 101.7 if i % 3 else 98.4}, a + 60)
        e._pe_hartie({f"PF_M{HARTIE_N - 1}USD": 98.95}, t)   # ultimul: elevul iese la stop, martorul lui e încă deschis (nu a ajuns la țintă)
        h = e.hartia(t)
        assert h["n"] == HARTIE_N - 1 and e.treapta(t)[0] == 3, h
        e._pe_hartie({f"PF_M{HARTIE_N - 1}USD": 98.4}, t + 60)
        h = e.hartia(t + 60)
        assert h["n"] == HARTIE_N and h["net"] > 0 > h["martor"] and h["t_martor"] > 1.3 and e.treapta(t + 60)[0] == 4, h
        b.c.execute("DELETE FROM elev_hartie")
        for i in range(HARTIE_N):                            # fără pricepere: jumătate bune, jumătate rele, martorul la fel; puțin noroc nu ajunge
            a, pf = t - (HARTIE_N - i) * 18000 - (ZI if i == 0 else 0), f"PF_M{i}USD"
            pune(a, pf, 1, 1 if i % 4 < 2 else -1)
            e._pe_hartie({pf: 101.7 if i % 2 or i < 6 else 98.4}, a + 60)
        h = e.hartia(t)
        assert h["net"] > 0 and h["net"] > h["martor"] and h["t_martor"] < 1.3 and e.treapta(t)[0] == 3, h
        # finanțarea: fiecare pe sensul lui, cât a ținut. LONG plătește 0,2% pe zi; martorul SHORT o primește
        b.c.execute("DELETE FROM elev_hartie")
        pune(t, "PF_FUSD", 1, -1, .2)
        e._pe_hartie({"PF_FUSD": 98.9}, t + ZI // 2)
        e._pe_hartie({"PF_FUSD": 100.0}, t + ZI)
        r = b.rand("SELECT * FROM elev_hartie")
        assert abs(r["net"] - 1500 * (-1.1 - .1 - .1) / 100) < .011 and abs(r["martor_net"] - 1500 * (0 - .1 + .2) / 100) < .011, dict(r)
    b.inchide()


# ---------- 20: scrierile și ecranul ----------
def test_20_scrierea_refuzata_se_spune():
    d = dosar()
    r, f = Registru(d), d / "stare.json"
    f.write_text('{"scris_la": 12}')
    with patch("pariuai.curajos.registru.os.replace", side_effect=PermissionError), patch("pariuai.curajos.registru.time.sleep"):
        erori = []
        r._fisierele({"stare.json": '{"scris_la": 13}'}, erori)
        assert not erori                                     # o dată se poate: cineva îl citea chiar atunci
        r._fisierele({"stare.json": '{"scris_la": 14}'}, erori)
        assert len(erori) == 1 and erori[0][0] == "stare.json" and "2 ori la rând" in str(erori[0][1])
    r._fisierele({"stare.json": '{"scris_la": 15}'}, erori)
    assert json.loads(f.read_text())["scris_la"] == 15 and len(erori) == 1 and not r.neinlocuite
    r.c.close()


JS = r"""
const fs=require('fs'),vm=require('vm'),A=process.argv[process.argv.length-1];const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
let acum=1798509600000,crono=5000;class D extends Date{constructor(...a){a.length?super(...a):super(acum)}static now(){return acum}}
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},performance:{now:()=>crono},Intl,Date:D,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8')+';window.scrieAcum=window.scrieAcum||null',w);const s=w.contAI.scrieAcum,O={};
O.bun=s(acum-2000);O.vechi=s(acum-120000);O.fara=s(null);O.viitor=s(acum+600000);O.putin=s(acum+20000);
O.sta=[];const la=acum-1000;for(let i=0;i<4;i++){O.sta.push(s(la));crono+=50000}O.pleaca=s(la+1000);console.log(JSON.stringify(O));"""


def test_20_ecranul_nu_ramane_verde():
    node = shutil.which("node")
    if not node:
        return print("   (node lipsește: ecranul nu s-a verificat aici)")
    r = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js")], input=JS, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-600:]
    assert json.loads(r.stdout) == {"bun": "", "vechi": "Nu mai scrie", "fara": "Nu se știe", "viitor": "Ceas greșit", "putin": "", "sta": ["", "", "", "Nu mai scrie"], "pleaca": ""}, r.stdout


if __name__ == "__main__":
    for nume, f in list(globals().items()):
        if nume.startswith("test_"):
            f()
            print("OK", nume)
    print("Examenele din audit: trec")
