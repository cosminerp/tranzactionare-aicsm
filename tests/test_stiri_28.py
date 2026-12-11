import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[ȘTIRI] rularea 32 (11.12.2026), M2 / mandatul 07 §2.1: testul critic al negației („ETF aprobat” / „ETF neaprobat”)
pe gruparea existentă, și lotul etichetat de perechi (07 §5).

Pică pe codul vechi: `stiri_stare` și `stiri_lot` nu există, iar `stiri_poveste.povesti` nu are `polaritate` (gruparea
veche pune „SEC approves …”, „SEC does not approve …”, „SEC rejects …” și „SEC delays …” în aceeași poveste).
"""
import os

sys = _sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pariuai import stiri_lot, stiri_poveste, stiri_stare  # noqa: E402


def test_critic_negatia_in_grupare():
    titluri = ["SEC approves spot Solana ETF",
               "SEC does not approve spot Solana ETF",
               "SEC rejects spot Solana ETF",
               "SEC delays decision on spot Solana ETF",
               "Regulator SEC approves spot Solana ETF, Bloomberg reports",
               "SEC spot Solana ETF decision due today"]
    ids = [f"n{i}" for i in range(len(titluri))]
    ts = [1_800_000_000_000 + i * 60_000 for i in range(len(titluri))]
    sim = ["SOL/USD:USD"] * len(titluri)
    # gruparea veche (implicită, folosită de vocea știri) rămâne neschimbată: totul într-o poveste
    assert stiri_poveste.povesti(ids, ts, titluri, sim) == ["n0"] * 6
    g = stiri_poveste.grupare(ids, ts, titluri, sim, polaritate=True)
    pov = g["pov"]
    assert pov[4] == pov[0], "aceeași aprobare din altă sursă trebuie unită"
    assert pov[1] != pov[0] and pov[2] != pov[0] and pov[3] != pov[0], pov
    assert pov[2] == pov[1], "„not approve” și „rejects” sunt același fapt (respingere)"
    assert pov[3] not in (pov[0], pov[1]), "amânarea e o a treia versiune"
    assert pov[5] == pov[3], "anunțul fără decizie se unește (anunțat → confirmat rămâne aceeași poveste)"
    # păstrează ambele versiuni, legate: articolul separat știe cu ce poveste ar fi fost unit și de ce
    assert g["legata"][1] == "n0" and g["motiv"][1] == "decizie"
    assert g["legata"][0] is None and g["motiv"][0] == ""
    assert stiri_poveste.povesti(ids, ts, titluri, sim, polaritate=True) == pov


def test_reguli_pe_perechi():
    c = stiri_stare.contrazic
    assert c("SEC approves spot Solana ETF", "SEC won't approve spot Solana ETF this year") == "decizie"
    assert c("Ethereum Foundation says BN254 cryptography is safe",
             "Ethereum Foundation says BN254 cryptography is no longer safe") == "negare"
    assert c("Kraken lists Hyperliquid perpetual futures", "Kraken delists Hyperliquid perpetual futures") == "opuse"
    assert c("Binance to list Kaspa perpetual futures, sources say",
             "Binance denies report it will list Kaspa perpetual futures") == "dezmintire"
    assert c("Strategy buys 5,000 Bitcoin worth $230 million",
             "Correction: Strategy bought 500 Bitcoin worth $23 million, not 5,000") == "corectie"
    # nu se contrazic: amândouă neagă; aceeași respingere cu alt verb; aceeași poveste cu alt vocabular; „Update:” e
    # actualizare, nu corecție; prețul în ambele sensuri pe aceeași știre; vânzarea descrisă în două feluri
    assert c("Nvidia lawyer says Megaspeed did not raise red flags", "Nvidia lawyer says Megaspeed raised no red flags") == ""
    assert c("Northern Star rejects Gold Fields' sweetened bid", "Northern Star rebuffs Gold Fields' sweetened bid") == ""
    assert c("Tesla ends talks with SpaceX over potential business combination",
             "Tesla, SpaceX merger talks collapse over valuation deadlock") == ""
    assert c("Update: Three Defendants Charged by DOJ With Conspiring to Divert Nvidia Technology to China",
             "Three people charged with conspiring to divert Nvidia technology to China") == ""
    assert c("Bitcoin and Gold Jump on US Inflation Data, But Gave It All Back in Minutes",
             "Bitcoin Falls Below $48,000 as Sticky US Inflation Rattles Global Markets") == ""
    assert c("GameStop Dumps $329 Million in Bitcoin, Selling Nearly 20% Below Cost",
             "GameStop exits its entire bitcoin position at nearly 20% below purchase price") == ""
    assert c("Ethereum Foundation Makes Quantum and AI Defense Its No. 1 Priority",
             "Ethereum Foundation makes quantum defense its top priority") == ""
    s = stiri_stare.stare("SEC expected to approve spot Solana ETF?")
    assert s["previziune"] and s["decizie"] == "aproba"


def test_lotul_etichetat_si_examenul():
    assert len(stiri_lot.REAL) >= 200
    assert all(r[5] in "DCKAI" for r in stiri_lot.REAL)
    assert len({(r[1], r[2]) for r in stiri_lot.REAL}) == len(stiri_lot.REAL), "perechi reale fără dubluri"
    assert sum(1 for r in stiri_lot.SINTETIC if r[2] == "K") >= 18
    ex = stiri_lot.examen()
    act, st = ex["metode"]["actual"], ex["metode"]["stare"]
    # testul critic: gruparea actuală unește aproape toate contradicțiile; verificarea stării le ține separat
    assert act["sintetic"]["contradictii_unite"] >= 17
    assert st["sintetic"]["contradictii_unite"] <= 2
    # controalele din aceeași poveste rămân unite
    assert st["sintetic"]["unite_corect"] == act["sintetic"]["unite_corect"] == 6
    # pe perechile reale verificarea stării nu strică nimic (aceeași precizie și acoperire)
    assert st["real"]["unite_corect"] == act["real"]["unite_corect"]
    assert st["real"]["unite_gresit"] <= act["real"]["unite_gresit"]
    assert act["real"]["perechi"] >= 190 and act["real"]["precizie"] is not None
    assert ex["statut"].startswith("provizoriu")
    # o metodă nouă (de exemplu MiniLM) se evaluează prin aceeași funcție
    ex2 = stiri_lot.examen({"niciodata": lambda a, b: False})
    assert ex2["metode"]["niciodata"]["real"]["unite_gresit"] == 0


if __name__ == "__main__":
    test_critic_negatia_in_grupare()
    test_reguli_pe_perechi()
    test_lotul_etichetat_si_examenul()
    print("OK test_stiri_28")
