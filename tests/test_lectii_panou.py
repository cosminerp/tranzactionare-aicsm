"""Verificări locale ale paginii de progres. Fără server sau dependențe externe."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.lectii.panou import pagina

T = 1798509600
def test_pagina():
    sigure = dict(t=T, acum=T, sursa="captura", total=195, valide=193, pierdute=0,
                  estimari=5018, resurse=dict(cpu=12.4, ram=54.1, fire=24))
    with patch("time.time", return_value=T):
        p = pagina(sigure)
        assert "Date recente" in p and "5.018" in p and "location.reload()" in p
        assert 'id="ceas" class="stare atentie"' in pagina({})
        for t in (T-151, T+2, None, float("nan"), 0, "oră", 9e33):
            p = pagina({**sigure, "t":t})
            assert 'id="ceas" class="stare atentie"' in p and "Date recente" not in p
        assert 'id="ceas" class="stare atentie"' in pagina({**sigure, "acum":T+1})
    pericol = '</script><img src=x onerror=alert(1)>'
    d = dict(sigure, demo=True, alerta=pericol, acoperire=pericol, costuri=pericol,
             ferestre=[dict(nume="Ultima oră", invatate=2341, recuperate=231, evaluate=10, brier=.24591, martor=.25,
                            estimate_n=20, direct_n=10, plus20=12, minus20=7, plus50=3, minus50=4, plus100=1,
                            minus100=0, erori_abs=212.4)],
             lectii=[dict(piata=pericol, statut="refuz", motiv=pericol, probabilitate=.536, net=-20.22)],
             istoric=dict(stare="gata",sursa=pericol, brier=1.12, exemple=[dict(piata=pericol,pct=1.5, urma=pericol)]),
             clasament=[dict(piata=pericol, sens="SHORT", probabilitate=.66, n=330, estimat=-.56)],
             orizonturi=[dict(minute=1440, n=930, brier=.255, martor=.25)])
    p = pagina(d)
    assert pericol not in p and "&lt;/script&gt;" in p and "<script" not in p
    assert "date sintetice" in p and "2.341" in p and "53,6%" in p
    assert "0,24591" in p and "−20,22 USD" in p and "−0,56 USD" in p and "1 zi" in p
    assert "Mai mare" in p and "66,0%" in p and "Refuz" in p
    assert "12 / 7" in p and "3 / 4" in p and "1 / 0" in p and "21,24 USD" in p
    assert 'data-camp="În timp real">2.110' in p and 'data-camp="Sensuri evaluate">20' in p
    assert "1,12000" in p and "sunt cumulative" in p
    gol = pagina(dict(d, ferestre=[dict(estimate_n=20, direct_n=0, erori_abs=0)]))
    assert 'data-camp="Eroare medie">—' in gol
    assert "Ipoteze de urmărit" not in pagina(dict(d, sursa="marcaje"))
    assert "nan" not in pagina(dict(d, proces_ms=float("nan"))).split("Durata procesării")[1].split("</dd>")[0]
    print("OK panou • ceas, date lipsă, demonstrator, clasament, costuri și afișare sigură")

if __name__ == "__main__":
    test_pagina()
