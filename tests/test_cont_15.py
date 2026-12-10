import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 15 — A8, pasul 2: citirea știrilor nu mai ține pe loc verificarea stopurilor.

Pe stație (10.12, ferestrele 12:30–13:40 UTC, 1.603 verificări ale stopurilor cu poziții deschise) `news.collect` rula în
bucla principală, la fiecare 2 minute, 10,9 s în medie (p50 12,3 s): 34 de intervale dintre verificări au trecut de 5 s
(toate și de 10 s), p99 15,0 s, max 44,8 s; 361 s din 80 de minute stopurile au așteptat după știri.
Pe codul vechi testul pică: `news.collect` rulează în firul buclei, iar intervalul dintre două `tick` crește cu durata
citirii (2 s + 3 s). Pe codul nou citirea rulează în firul ei, intervalul rămâne ~2 s, iar mesajul și calea rapidă
(`check_important_news`) rămân în firul buclei. Rulează: python tests/test_cont_15.py"""
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_cont15_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
DURATA_STIRI_S = 3.0


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine():
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    ex = SyntheticExchange(n_crypto=4, n_stocks=1, bars=300, seed=15)
    ex.cursor = 250
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "cont15.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_cont15.json")
    eng.state_file = eng.state_file.with_name("stare_cont15.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_cont15.json"); eng.lab.state = {}; eng.lab.last_bar = None
    return eng


def test_bucla_nu_asteapta_stirile():
    config.save({"capital_simulare": 10000.0, "pornit": True, "mod": "simulare", "notificari": False})
    eng = _engine()
    fir_bucla = {}
    ticks, citiri, rapide = [], [], []

    def tick():
        ticks.append(time.monotonic())

    def collect(backfill=False):
        citiri.append(threading.current_thread())
        time.sleep(DURATA_STIRI_S)
        return 2

    def rapid():
        rapide.append(threading.current_thread())

    # bucla izolată: fără bootstrap / bară / antrenare / studiu; numai tick, știrile și restul pașilor periodici, opriți
    eng.bootstrap = lambda: fir_bucla.setdefault("fir", threading.current_thread())
    eng.tick = tick
    eng.on_bar = lambda: None
    eng.last_bar_ts = 10 ** 15
    eng.news.collect = collect
    eng.news.update_reactions = lambda *a, **k: None
    eng.check_important_news = rapid
    eng.universe.update_all = lambda *a, **k: None
    eng._neuronal = lambda: None
    eng._companie = lambda: None
    eng._daily_busy = True
    eng.brain.last_train = time.time()
    eng.brain.struggling = False

    th = threading.Thread(target=eng.run, daemon=True)
    th.start()
    time.sleep(7.6)
    eng._stop.set()
    th.join(timeout=10)
    assert not th.is_alive(), "bucla nu s-a oprit"
    fb = fir_bucla["fir"]
    assert len(citiri) == 1, f"o singură citire în 7,6 s (interval 120 s), nu {len(citiri)}"
    assert citiri[0] is not fb, "news.collect rulează în firul buclei: stopurile așteaptă după știri"
    inter = [b - a for a, b in zip(ticks, ticks[1:])]
    assert len(ticks) >= 3 and max(inter) < 2.0 + DURATA_STIRI_S - 0.5, (len(ticks), [round(x, 2) for x in inter])
    assert rapide == [fb], "calea rapidă (check_important_news) trebuie să ruleze o dată, în firul buclei"
    assert any(m["msg"] == "2 știri noi" for m in eng.messages), [m["msg"] for m in eng.messages][:5]
    fs = eng._fir_stiri.stare()
    assert fs["porniri"] == 1 and fs["terminate"] == 1 and fs["erori"] == 0 and fs["durata_max_s"] >= DURATA_STIRI_S - 0.1
    # cronometrul măsoară citirea și în firul ei, dar n-o mai pune pe seama buclei
    c = eng._cronometru
    c.scrie(fortat=True)
    n_st = eng.store.query("SELECT COALESCE(SUM(n), 0), MAX(max_ms) FROM performanta WHERE pas='stiri'")[0]
    assert n_st[0] == 1 and n_st[1] >= (DURATA_STIRI_S - 0.1) * 1000, n_st
    ok(f"bucla reală: citirea de {DURATA_STIRI_S:.0f} s rulează în alt fir; intervalul maxim dintre tick-uri "
       f"{max(inter):.2f} s (vechi: ≥ {2 + DURATA_STIRI_S:.0f} s); „2 știri noi” și calea rapidă în firul buclei; "
       f"durata citirii tot în `performanta` ({n_st[1] / 1000:.1f} s)")


def test_firul_secundar():
    from pariuai.contabilitate_fir import FirSecundar

    class Ceas:
        t = 1000.0

        def __call__(self):
            return self.t

    ceas = Ceas()
    poarta = threading.Event()
    apeluri = []

    def lent():
        apeluri.append(1)
        poarta.wait(5)
        if len(apeluri) == 2:
            raise RuntimeError("feed 503")
        return 7

    f = FirSecundar("stiri", lent, 120.0, ceas=ceas)
    assert f.pas() == [] and f.in_curs() and f.porniri == 1          # prima trecere pornește imediat
    ceas.t += 130.0
    assert f.pas() == [] and f.porniri == 1 and f.amanate == 1       # încă în curs: nu se dublează
    ceas.t += 2.0
    f.pas()
    assert f.amanate == 1                                            # amânarea se numără o dată pe interval
    poarta.set(); f._fir.join(5)
    r = f.pas()                                                      # rezultatul vine la trecerea următoare
    assert len(r) == 1 and r[0][0] is True and r[0][1] == 7, r
    assert f.porniri == 2 and f.in_curs() is not None                # intervalul trecuse: a doua citire pornește
    f._fir.join(5)
    ceas.t += 1.0
    r = f.pas()
    assert len(r) == 1 and r[0][0] is False and "503" in str(r[0][1]) and f.erori == 1, r
    ceas.t += 60.0
    assert f.pas() == [] and f.porniri == 2                          # sub 120 s de la pornire: nu pornește
    ceas.t += 61.0
    f.pas(); f._fir.join(5)
    assert f.porniri == 3 and len(apeluri) == 3
    ok("firul secundar: o singură citire deodată, amânare numărată o dată, rezultatul / excepția predate buclei, "
       "cadența de 120 s de la pornire păstrată")


def test_c12_numara_intarzierile():
    from pariuai import contabilitate_performanta as cp
    st = Store(os.path.join(TMP, "c12.db"))

    class Ceas:
        t = 1796904000.0

        def __call__(self):
            return self.t

    ceas = Ceas()
    c = cp.Cronometru(st, ceas=ceas)
    c.tick_terminat(True, 4, 5.0)
    for i in range(100):
        ceas.t += 2.0 if i % 25 else 14.5     # 4 citiri de știri în buclă (vechi): 4 intervale de 14,5 s
        c.tick_terminat(True, 4, 5.0)
    c.inregistreaza("stiri", 12_400.0, in_bucla=False)   # în firul ei: măsurată, dar nu pe seama buclei
    assert "stiri" not in c._intre and len(c._probe["stiri"]) == 1
    c.scrie(fortat=True)
    _, _, _, cifra, _ = cp.control_c12(st, int(ceas.t * 1000) + 1)
    assert cifra["stopuri_peste_5s"] == 4 and cifra["stopuri_peste_10s"] == 4, cifra
    assert cifra["verificari_cu_pozitii"] == 100 and cifra["stiri_p50_s"] is not None
    ok(f"C12 numără intervalele peste 5 s / 10 s ({cifra['stopuri_peste_5s']} / {cifra['stopuri_peste_10s']} din "
       f"{cifra['verificari_cu_pozitii']}); știrile din firul lor nu intră în timpul buclei")


if __name__ == "__main__":
    print("[CONT] 15 — A8, pasul 2: știrile în firul lor, stopurile verificate la ~2 s")
    try:
        test_bucla_nu_asteapta_stirile()
        test_firul_secundar()
        test_c12_numara_intarzierile()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK — {len(PASSED)} verificări")
