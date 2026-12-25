"""Dirijorul: legătura dintre aplicație și Claude. Cosmin instalează programul oficial Claude Code și se conectează el, în fereastra oficială, cu abonamentul lui; aplicația numai pornește
programul, îi dă starea ei și aplică din răspuns numai ce e pe lista închisă (`hotarari.py`). Fără chei, fără parole, numai bani virtuali.

Un fir ușor în aplicație, pornit de motor numai dacă există fișierul `DIRIJOR` în rădăcină și primul lui rând nu începe cu „0”; steagul se citește mereu, deci „0” îl oprește din mers.
Scrie numai în `date/dirijor/`. Ce scrie și cine citește: README din livrare și contract_dirijor.md. Numai biblioteca standard aici: importul nu costă nimic motorul."""
from __future__ import annotations

from pathlib import Path

STEAG = "DIRIJOR"
PAUZE_S = (5, 15, 60, 300, 900)


def activ(radacina) -> bool:
    """Steagul există și primul lui rând nu începe cu „0” („0”, „0 oprit până luni”), la fel ca la celelalte module separate."""
    try:
        r = (Path(radacina) / STEAG).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return False
    return (r[0].split() if r else [])[:1] != ["0"]


def ruleaza(engine, data_dir, radacina=None, **k):
    """Chemată de motor într-un fir propriu, numai cu steagul DIRIJOR. Ruta /api/dirijor găsește firul prin `engine._dirijor`."""
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn")
        except Exception:  # noqa: BLE001 — jurnalul nu are voie să oprească nimic
            pass
    for i in range(1_000_000):
        try:
            from .bucla import Dirijor
            d = Dirijor(engine, data_dir, radacina or ROOT, **k)
            break
        except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
            p = PAUZE_S[min(i, len(PAUZE_S) - 1)]
            noteaza(f"dirijorul nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {p} s")
            if engine._stop.wait(p):
                return
    engine._dirijor = d
    d.ruleaza(engine._stop)
