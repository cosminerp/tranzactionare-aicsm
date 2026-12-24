"""Studiile separate pornite de motor: steagul care începe cu 0 oprește studiul fără să-i șteargă registrul (M43, 25.12);
registrele M38 (trend) și M39 (VWAP) se scriu la termen și când nimeni nu deschide pagina."""
import os
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pariuai import config, selectie_m43 as S  # noqa: E402
from pariuai.engine import Engine  # noqa: E402

n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("OK  ", m)


# ---- steagul: „0” oprește, orice alt text pornește, un steag necitibil nu oprește pornirea celorlalte
d = Path(tempfile.mkdtemp())
pornite, jurnal = [], []
fals = types.ModuleType("pariuai.selectie_m43_fals")
vechi_root, vechi_fire = config.ROOT, threading.Thread
mot = types.SimpleNamespace(store=types.SimpleNamespace(log=lambda *a: jurnal.append(a[0])))


class Fir:  # în test nu pornește nimic: se notează numai ce ar porni
    def __init__(self, target=None, args=(), daemon=None, name=None, kwargs=None):
        self.name = name

    def start(self):
        pornite.append(self.name)


try:
    config.ROOT = d
    threading.Thread = Fir
    (d / "SELECTIE_M43").write_text("0\nOprit.", encoding="utf-8")
    (d / "SELECTIE_M43_NET").write_text("Steag: pornește raportul M43-net", encoding="utf-8")
    (d / "FINANTARE_V2").mkdir()                       # steag necitibil: se poartă ca înainte (existența îl pornește)
    Engine._porneste_studii_separate(mot)
    ok(pornite == ["finantare-v2", "selectie-m43-net"], f"0 oprește M43, celelalte pornesc: {pornite}")
    pornite.clear()
    (d / "SELECTIE_M43").write_bytes(b"\xef\xbb\xbf0\r\n")   # salvat cu Notepad (BOM, CRLF)
    (d / "SELECTIE_M43_NET").unlink(); (d / "FINANTARE_V2").rmdir()
    Engine._porneste_studii_separate(mot)
    ok(pornite == [], "0 scris cu Notepad oprește și el")
    (d / "SELECTIE_M43").write_text("Oprit din 25.12.2026", encoding="utf-8")
    Engine._porneste_studii_separate(mot)
    ok(pornite == ["selectie-m43"], "fără 0 pe primul rând, studiul repornește")
finally:
    config.ROOT, threading.Thread = vechi_root, vechi_fire
ok((ROOT / "SELECTIE_M43").read_text(encoding="utf-8").split()[0] == "0" and (ROOT / "SELECTIE_M43_NET").read_text(encoding="utf-8").split()[0] != "0", "în depozit: M43 oprit, M43-net pornit")

# ---- pagina: proba oprită spune că e oprită, iar registrul rămâne neatins
(d / S.FISIER).write_text('{"versiune": "x", "ferestre": {}}', encoding="utf-8")
(d / "SELECTIE_M43").write_text("0", encoding="utf-8")
r = S.raspuns(d, d / "SELECTIE_M43")
ok(r["oprita"] and "ferestre" not in r and "Oprită" in r["stare"] and "Ultimul calcul" in r["stare"], "răspunsul spune că proba e oprită și când a calculat ultima dată")
ok((d / S.FISIER).read_text(encoding="utf-8") == '{"versiune": "x", "ferestre": {}}' and S.raspuns(d)["versiune"] == "x", "registrul e neatins")
(d / "SELECTIE_M43").unlink()
ok(S.raspuns(d, d / "SELECTIE_M43") == {"versiune": "x", "ferestre": {}}, "fără steag, răspunsul e cel dinainte")

# ---- M38 și M39: motorul le aduce la zi fără pagină, fără lacătul bazei; o eroare într-unul nu îl oprește pe celălalt
import sqlite3  # noqa: E402

from pariuai import trend_m38 as T38, vwap_m39 as V39  # noqa: E402
from pariuai.store import Store  # noqa: E402

d2 = Path(tempfile.mkdtemp())
st = Store(d2 / "memorie.db")
H, ZI = 3_600_000, 86_400_000
acum = int(time.time() * 1000)
azi = acum // ZI
c = sqlite3.connect(d2 / "memorie.db", timeout=30)
col = [r[1] for r in c.execute("PRAGMA table_info(candles)")]
pret = lambda k, i: 100 * (1 + k) * (1 + .002 * ((i * (k + 3)) % 17 - 8))
c.executemany(f"INSERT OR REPLACE INTO candles({','.join(col[:7])}) VALUES (?,?,?,?,?,?,?)",
              [(f"S{k}/USD:USD", (azi - 80 + z) * ZI + 23 * H, *[pret(k, z)] * 4, 1.0) for k in range(6) for z in range(80)])
c.execute("CREATE TABLE IF NOT EXISTS candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
c.executemany("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)", [("S0/USD:USD", acum // 60_000 * 60_000 - i * 60_000, 100, 101, 99, 100, 1.0) for i in range(1, 400)])
c.commit(); c.close()
jurnal2, gata = [], [False]
mot2 = types.SimpleNamespace(_stop=threading.Event(), store=types.SimpleNamespace(path=st.path, log=lambda *a: jurnal2.append(a[0])), _gata_pentru_rapoarte=lambda: gata[0])
vechi_data = config.DATA_DIR
asteapta = lambda f, s=20: next((True for _ in range(int(s / .05)) if f() or time.sleep(.05)), False)
try:
    config.DATA_DIR = d2
    fir = threading.Thread(target=Engine._tine_registrele, args=(mot2, .05), daemon=True); fir.start()
    time.sleep(.4)
    ok(not (d2 / "trend_m38.db").exists() and not (d2 / "vwap_m39.db").exists(), "înainte ca motorul să fie gata, registrele nu pornesc")
    st._lock.acquire()                                  # motorul ține lacătul bazei: registrele nu au voie să-l aștepte
    try:
        gata[0] = True
        ok(asteapta(lambda: T38._cache["d"] is not None and V39._cache["d"] is not None), "ambele registre se scriu fără pagină, cât timp lacătul bazei e ținut de altcineva")
    finally:
        st._lock.release()
    with sqlite3.connect(d2 / "trend_m38.db") as r:
        ok(r.execute("SELECT COUNT(*) FROM trend_ponderi").fetchone()[0] == len(T38.STRATEGII), "M38 are pozițiile zilei în registru")
    with sqlite3.connect(d2 / "vwap_m39.db") as r:
        ok(dict(r.execute("SELECT cheie, valoare FROM vwap_meta").fetchall()).get("pana_la"), "M39 are minutul până la care a ajuns")
    t38, t39 = T38._cache["t"], V39._cache["t"]
    time.sleep(.5)
    ok((T38._cache["t"], V39._cache["t"]) == (t38, t39), "ritmul rămâne al registrelor (10 și 2 minute), oricât de des le cheamă motorul sau pagina")
    chemat = []
    bun, rau = V39.raspuns, T38.raspuns
    T38.raspuns = lambda *a: (_ for _ in ()).throw(ValueError("defect de probă"))
    V39.raspuns = lambda *a: chemat.append(a) or {}
    try:
        ok(asteapta(lambda: len(chemat) >= 3), "o eroare la M38 nu oprește M39")
        ok(len([x for x in jurnal2 if "defect de probă" in x]) == 1, "aceeași eroare se scrie o singură dată în jurnal")
    finally:
        T38.raspuns, V39.raspuns = rau, bun
    mot2._stop.set(); fir.join(5)
    ok(not fir.is_alive(), "firul se oprește odată cu motorul")
finally:
    mot2._stop.set(); config.DATA_DIR = vechi_data
src = (ROOT / "pariuai" / "engine.py").read_text(encoding="utf-8")
ok('target=self._tine_registrele, daemon=True, name="registre-trend-vwap"' in src, "motorul pornește firul la start, numai în simulare")

print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
