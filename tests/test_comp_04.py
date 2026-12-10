import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 04 — mandatul 04 §3, integritatea riscului: starea necunoscută a contului nu mai înseamnă „pierderi zero”;
fiecare verdict poartă amprenta setului de limite efectiv aplicat (stopurile proprietarului incluse)."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import orchestration, risk_control as rc  # noqa: E402
from pariuai.company.contracts import PortfolioIntent  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


T = 1_796_900_400_000
k = ("BTC/USD:USD", 1)
intent = PortfolioIntent(T, {k: 0.10}, {k: "C01"}, {k: 12.0})
sp = {"BTC/USD:USD": 0.0004}

v = rc.evalueaza(intent, sp, acum_ms=T)
ok(v.status == "approved" and abs(v.approved[k] - 0.10) < 1e-12, "stare cunoscută, fără pierderi: intenția e aprobată")
vn = rc.evalueaza(intent, sp, acum_ms=T, stare_necunoscuta=True)
ok(vn.status == "veto" and vn.approved == {} and "necunoscut" in vn.reasons[0], "stare de risc necunoscută: nicio creștere de expunere, cu motivul scris")

strict, larg = {"stop_zilnic_pct": 1.0, "stop_total_pct": 10.0}, {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}
v1 = rc.evalueaza(intent, sp, acum_ms=T, pierdere_zi_pct=-2.0, limite=strict)
v3 = rc.evalueaza(intent, sp, acum_ms=T, pierdere_zi_pct=-2.0, limite=larg)
ok(v1.status == "veto" and v3.status == "approved", "pierdere zilnică de 2%: pragul de 1% blochează, cel de 3% aprobă")
ok(v1.risk_limits_version != v3.risk_limits_version, f"cele două verdicte poartă versiuni diferite ale limitelor ({v1.risk_limits_version} / {v3.risk_limits_version})")
ok(rc.evalueaza(intent, sp, acum_ms=T, pierdere_zi_pct=-2.0, limite=strict).risk_limits_version == v1.risk_limits_version
   and rc.versiune_limite(rc.limite_efective(strict)) == v1.risk_limits_version, "aceleași limite dau aceeași versiune (reconstituibilă după repornire)")
slab = {"stop_zilnic_pct": 100.0, "stop_total_pct": 100.0}       # limitele scoase pe demo NU slăbesc compania
ok(rc.limite_efective(slab)["stop_zilnic_pct"] <= 3.0 and rc.evalueaza(intent, sp, acum_ms=T, pierdere_zi_pct=-3.5, limite=slab).status == "veto",
   "stopurile mai largi ale contului demo nu lărgesc limitele companiei (rămân cele certificate)")

con = sqlite3.connect(":memory:")
orig = orchestration._cro.stare_cont
try:
    orchestration._cro.stare_cont = lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked"))
    st, nec = orchestration._stare_risc(con, T, strict)
    ok(st is None and nec is True, "eroare la citirea registrului: starea e explicit necunoscută (nu pierderi zero)")
    orchestration._cro.stare_cont = lambda *a, **kw: {"pierdere_zi_pct": None, "pierdere_totala_pct": -1.0}
    ok(orchestration._stare_risc(con, T, strict) == (None, True), "o pierdere lipsă din răspuns = tot stare necunoscută")
    orchestration._cro.stare_cont = lambda *a, **kw: {"pierdere_zi_pct": -0.4, "pierdere_totala_pct": -1.0}
    st, nec = orchestration._stare_risc(con, T, strict)
    ok(nec is False and st["pierdere_zi_pct"] == -0.4, "stare citită corect: se folosesc pierderile reale ale registrului")
finally:
    orchestration._cro.stare_cont = orig
src = Path(orchestration.__file__).read_text(encoding="utf-8")
ok("stare_necunoscuta=necunoscuta" in src and "if st_cro else 0.0, limite=lim)" not in src, "orchestratorul v1 trimite starea necunoscută la CRO")
print(f"\nTOATE CELE {n} VERIFICĂRI AU TRECUT")
