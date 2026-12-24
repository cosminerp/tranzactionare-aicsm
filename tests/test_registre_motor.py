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

print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
