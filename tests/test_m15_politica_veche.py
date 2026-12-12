"""[M15 §1] Politica veche rulează în paralel, într-un registru separat (contul V), cu aceleași decizii, prețuri, costuri și
același capital: o intrare pe oră, latura cu mai puține intrări, ieșire la orizont; o bară refăcută nu dublează nimic."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m15v_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pandas as pd  # noqa: E402

from pariuai.comparatie_m11 import ConturiM11  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


try:
    st = Store(os.path.join(TMP, "v.db"))
    c = ConturiM11(st)
    s = {"orizont_bare": 6, "stop_mult": 1.0, "risc_pe_tranzactie_pct": 1.0, "levier_global": 3}
    syms = ["A/USD:USD", "B/USD:USD"]
    dec = pd.DataFrame({"symbol": syms, "e_long_pb": [5.0, 1.0], "e_short_pb": [-3.0, 2.0], "atr_pct": 0.01, "vol24": 0.01})
    sp = {x: 0.0002 for x in syms}
    vol = {x: 1e6 for x in syms}
    T0 = 1_797_000_000_000
    cl = {x: 100.0 for x in syms}
    r = c.politica_veche(T0, dec, cl, cl, cl, sp, vol, s)
    ok(r["deschise"] == 1, f"o intrare pe bară: {r}")
    ok(c.politica_veche(T0, dec, cl, cl, cl, sp, vol, s).get("sarit"), "aceeași bară refăcută nu dublează nimic")
    for k in range(1, 8):
        r = c.politica_veche(T0 + k * H, dec, cl, cl, cl, sp, vol, s)
    inch = st.query("SELECT symbol, side, pnl_usd, motiv FROM m11_inchise WHERE cont = 'V_politica_veche' ORDER BY t0")
    ok(len(inch) >= 1 and inch[0][3] == "timp expirat" and inch[0][2] < 0, f"ieșire la orizont, la preț constant netul = −costul: {inch[0]}")
    laturi = [x[0] for x in st.query("SELECT side FROM m11_inchise WHERE cont='V_politica_veche' UNION ALL SELECT side FROM m11_pozitii WHERE cont='V_politica_veche'")]
    ok(1 in laturi and -1 in laturi, "laturile alternează ca în politica veche")
    cap = st.query("SELECT capital FROM m11_bare WHERE cont = 'V_politica_veche' ORDER BY ts LIMIT 1")[0][0]
    ok(abs(cap - 10_000) < 1, "același capital inițial: 10.000 USD")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
