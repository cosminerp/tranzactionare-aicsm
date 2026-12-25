import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""25.12.2026. Paza „fără LONG” (pariuai/oracol/citire.py: fara_long): 4 ore după ce Binance anunță că scoate o monedă. Titlurile sunt cele oficiale; drumul e cel adevărat: cititorul Binance, baza, citirea.
Numai internetul e fals."""
import calendar
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.oracol import baza, citire  # noqa: E402
from pariuai.oracol.cititori import anunturi  # noqa: E402
from pariuai.oracol.unelte import moneda  # noqa: E402

T, n = Path(tempfile.mkdtemp(prefix="oracol_paza_")), 0
baza.Baza.SINCRON = "OFF"
ORA = 3600
T0 = calendar.timegm((2026, 12, 26, 8, 0, 0))                # 10:00, ora României


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m)


class Net:
    """Pagina de scoateri Binance (161) cu titlurile date; celelalte pagini au numai reclame."""
    def __init__(self, titluri, t):
        self.A = [{"id": i, "code": f"a{int(t)}-{i}", "title": x, "type": 1, "releaseDate": int(t * 1000)} for i, x in enumerate(titluri)]

    def ia(self, url, antete=None):
        return json.dumps({"data": {"catalogs": [{"articles": self.A if url.endswith("=161") else [{"id": 9, "code": "z", "title": "Join the Trading Competition", "releaseDate": 1}]}]}}).encode()


def afla(dosar, titluri, contracte, publicat=T0, dupa=30, cititor=anunturi.Binance):
    """Cititorul adevărat vede titlurile la `dupa` secunde de la publicare și le scrie în bază."""
    c, b = cititor(), baza.Baza(T / dosar)
    c.comun = {"contracte": set(contracte)}
    for k in range(len(c.cai)):
        E, _ = c.citeste(Net(titluri, publicat), publicat + dupa)
        b.scrie([(c.id, publicat + dupa, E, [], {})])
    b.c.close()
    return T / dosar


# scoaterile Binance de la 1.07.2024 încolo care aveau contract viu pe Kraken: (titlul, monedele cu contract)
CAZURI = [("Binance Will Delist BOND, DOCK, MDX, POLS on 2024-07-22", "BOND"), ("Binance Will Delist IDRT, KP3R, OOKI, UNFI on 2024-11-06", "UNFI"), ("Binance Will Delist GFT, IRIS, KEY, OAX, REN on 2024-12-10", "KEY REN"),
          ("Binance Will Delist AKRO, BLZ, WRX on 2024-12-25", "BLZ"), ("Binance Will Delist AMB, CLV, STMX, VITE on 2025-02-24", "STMX"), ("Binance Will Delist AERGO, AST, BURGER, COMBO, LINA on 2025-03-28", "LINA"),
          ("Binance Announced the First Batch of Vote to Delist Results and Will Delist BADGER, BAL, BETA, CREAM, CTXC, ELF, FIRO, HARD, NULS, PROS, SNT, TROY, UFT, VIDT on 2025-04-16", "BADGER BAL TROY"),
          ("Binance Will Delist ALPHA, BSW, KMD, LEVER, LTO on 2025-07-04", "ALPHA LEVER"), ("Binance Will Delist BAKE, HIFI, SLF on 2025-09-17", "BAKE"), ("Binance Will Delist FLM, KDA, PERP on 2025-11-12", "FLM PERP"),
          ("Binance Will Delist ACA, CHESS, DATA, DF, GHST, NKN on 2026-02-13", "DF"), ("Binance Will Delist A2Z, FORTH, HOOK, IDEX, LRC, NTRN, RDNT, SXP on 2026-04-01", "HOOK LRC SXP"), ("Binance Will Delist BIFI, FIO, FUN, MDT, OXT, WAN on 2026-04-23", "OXT"),
          ("Binance Will Delist DEGO, DENT, TRU on 2026-04-28", "DENT TRU"), ("Binance Will Delist COS, D, HIGH, MBOX on 2026-06-19", "HIGH"), ("Binance Will Delist ACX, HFT, PIVX, PYR, VANRY, VIC on 2026-08-17", "HFT"),
          ("Binance Will Delist ICX, SCRT, STORJ on 2026-09-03", "ICX STORJ"), ("Binance Will Delist GLMR, GNS, HEI, MOVR on 2026-12-22", "MOVR")]
# alarmele false ale clasificării de dinainte și rudele lor: nimic din ele nu scoate moneda de la tranzacționare
FALSE = ["Binance Alpha Will Remove REX, XO, TANSSI, DARKSTAR, YALA, RCADE, RDAC, SKATE, OVL, SLAY, Ghibli (SOL), Ghibli (BSC), PHY, VLR, SVSA, WBAI, EDGEN, FAIR3, MM, BUBB, AICELL, XLAB, SIGHT (2026-04-30)",
         "Binance Will Discontinue Mainnet Support of Moonriver (MOVR) and Moonbeam (GLMR)", "Binance Will Discontinue Mainnet Support of BounceBit (BB)", "Binance Futures Will Delist USDⓈ-M ALPHAUSDT Perpetual Contract (2025-09-23)",
         "Binance Futures Will Delist USDⓈ-M SLERFUSDT and COIN-M CHZUSD Perpetual Contracts (2025-10-20 & 2025-10-21)", "Notice of Removal of Spot Trading Pairs - 2026-06-05", "Binance Margin And Loan Will Delist BTTC & POWR on 2026-08-14",
         "Binance Will Extend the Monitoring Tag to Include ACT, BLUR, PIVX & QKC on 2026-06-18", "Binance Will Update the Collateral Ratio of SOL, BB and MOVR Under Portfolio Margin (2026-06-05)"]

try:
    # ---------- ce o pornește ----------
    vazut = {t: sorted(citire.fara_long(T0 + 60, afla(f"c{i}", [t], m.split()))) for i, (t, m) in enumerate(CAZURI)}
    ok(all(vazut[t] == sorted(m.split()) for t, m in CAZURI) and sum(len(x) for x in vazut.values()) == 27, "fiecare scoatere de la Binance pornește paza, pe toate monedele ei cu contract Kraken (27 din 27)", vazut)
    toate = {x for t in FALSE for x in anunturi.Binance()._fel(t, None, "")[1]} | {"SOL", "MOVR", "GLMR", "BB", "ALPHA", "SLERF", "CHZ", "BTTC", "POWR", "ACT", "BLUR"}
    ok(citire.fara_long(T0 + 60, afla("false", FALSE, toate)) == {}, "nu o pornesc: Binance Alpha, rețeaua oprită, contractul scos, perechile, marja, supravegherea, garanțiile")
    ok(citire.fara_long(T0 + 60, afla("fara_contract", [CAZURI[0][0]], ["BTC"])) == {}, "o monedă fără contract pe Kraken nu are ce păzi")

    class Bybit(anunturi.Bybit):                             # aceeași monedă, scoasă de altă bursă
        def lista(self, b):
            return [("1", T0, "Delisting of BOND, WEN and PERP", "")]
    ok(citire.fara_long(T0 + 60, afla("alta_bursa", [], ["BOND", "PERP"], cititor=Bybit)) == {}, "altă bursă nu o pornește")

    # ---------- cât ține ----------
    d = afla("timp", [CAZURI[0][0]], ["BOND"])
    ok([bool(citire.fara_long(T0 + s, d)) for s in (29, 30, 4 * ORA + 29, 4 * ORA + 30)] == [False, True, True, False], "ține patru ore, din secunda în care am aflat")
    p = citire.fara_long(T0 + 60, d)["BOND"]
    ok(set(p) == {"pana_la", "de_la", "de_ce"} and (p["de_la"], p["pana_la"]) == (T0 + 30, T0 + 30 + 4 * ORA) and p["de_ce"] == "Binance scoate BOND de la tranzacționare (aflat la 10:00). După cele mai multe anunțuri ca acesta prețul a mai "
       "căzut câteva ore: fără LONG până la 14:00.", "spune până când și de ce, în română, la ora României", p)
    ok(moneda("PF_BONDUSD") in citire.fara_long(T0 + 60, d), "din simbolul contractului se ajunge la monedă cu `unelte.moneda`")
    d = afla("tarziu", [CAZURI[0][0]], ["BOND"], dupa=ORA)
    ok(citire.fara_long(T0 + ORA, d)["BOND"]["pana_la"] == T0 + 600 + 4 * ORA and not citire.fara_long(T0 + 600 + 4 * ORA, d), "aflat după o oră: patru ore de la anunț, nu de la aflare")
    ok(citire.fara_long(T0 + 6 * ORA, afla("prea_tarziu", [CAZURI[0][0]], ["BOND"], dupa=6 * ORA)) == {}, "aflat după șase ore: nu mai e nimic de păzit")
    d = afla("doua", [CAZURI[2][0]], ["KEY", "REN"])
    afla("doua", ["Binance Will Delist REN on 2024-12-20"], ["KEY", "REN"], publicat=T0 + ORA)
    P = citire.fara_long(T0 + 2 * ORA, d)
    ok(P["KEY"]["pana_la"] == T0 + 30 + 4 * ORA and P["REN"]["pana_la"] == T0 + ORA + 30 + 4 * ORA, "două anunțuri despre aceeași monedă: ține cea care se termină mai târziu", P)

    # ---------- când baza nu răspunde ----------
    ok(citire.fara_long(T0, T / "nu_exista") == {}, "fără Colector: nimic, nicio eroare")
    d = afla("stricata", [CAZURI[0][0]], ["BOND"])
    inainte = citire.fara_long(T0 + 60, d)
    for f in d.glob("oracol.db*"):
        f.unlink()
    (d / "oracol.db").write_bytes(b"nu mai e o baza de date" * 100)
    ok(inainte and citire.fara_long(T0 + 120, d).keys() == inainte.keys() and citire.fara_long(T0 + 5 * ORA, d) == {}, "baza stricată sau ocupată: paza pornită rămâne până îi trece ora, apoi se stinge singură")
    d = afla("numai_citire", [CAZURI[0][0]], ["BOND"])
    a = (d / "oracol.db").read_bytes()
    citire.fara_long(T0 + 60, d)["BOND"]["pana_la"] = 0
    ok((d / "oracol.db").read_bytes() == a and citire.fara_long(T0 + 60, d)["BOND"]["pana_la"] == T0 + 30 + 4 * ORA, "numai citire; ce schimbă cine o cheamă nu atinge paza")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(T, ignore_errors=True)
