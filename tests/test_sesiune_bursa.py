"""13.12: în afara sesiunii bursei, o monedă stabilă (fără birou) arunca TypeError în filtrul de sesiune și oprea
coordonatorul portofoliului și portofoliile M17 (jurnal: „'NoneType' object is not subscriptable”)."""
import sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.company import academy as _acad
from pariuai.portofoliu_m15 import e_bursa
from pariuai.engine import Engine

ok = True
def verif(c, m):
    global ok
    print(("ok: " if c else "PICAT: ") + m); ok = ok and bool(c)

verif(e_bursa("NVDAX/USD:USD") and not e_bursa("BTC/USD:USD"), "acțiunea tokenizată e de bursă, BTC nu")
try:
    r = e_bursa("USDT/USD:USD")
    verif(r is False, "moneda stabilă: fără eroare, nu e de bursă")
except Exception as ex:
    verif(False, f"moneda stabilă aruncă {ex!r}")
vechi = _acad._us_deschis
try:
    _acad._us_deschis = lambda *_a, **_k: False
    f = Engine._m17_sesiune(types.SimpleNamespace(s={"orizont_bare": 6}, bar_ms=3_600_000))
    verif(f is not None, "filtrul de sesiune se construiește")
    try:
        rez = [f(x) for x in ("BTC/USD:USD", "USDT/USD:USD", "USDC/USD:USD", "NVDAX/USD:USD")]
        verif(rez == [True, True, True, False], f"bursa închisă: crypto și monede stabile trec, acțiunea nu ({rez})")
    except Exception as ex:
        verif(False, f"filtrul aruncă pe bursa închisă: {ex!r}")
    _acad._us_deschis = lambda *_a, **_k: True
    f = Engine._m17_sesiune(types.SimpleNamespace(s={"orizont_bare": 6}, bar_ms=3_600_000))
    verif(f("NVDAX/USD:USD") and f("USDT/USD:USD"), "bursa deschisă: totul trece")
finally:
    _acad._us_deschis = vechi
print("REZULTAT:", "TOATE OK" if ok else "EȘEC")
sys.exit(0 if ok else 1)
