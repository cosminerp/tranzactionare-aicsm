"""13.12: supraveghetorul nu mai acceptă o versiune cu pagina vie și motorul blocat (11:58 și 12:43: „database is locked”)."""
import io, json, sys, time, types
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

sv = run.Supervisor.__new__(run.Supervisor)
sv.port = 8765

def raspuns(mesaje):
    class R(io.BytesIO):
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
    return lambda *a, **k: R(json.dumps({"mesaje": mesaje}).encode())

acum = time.time()
with patch.object(run.urllib.request, "urlopen", raspuns([{"ts": acum - 30 * i, "msg": "Eroare temporară: database is locked"} for i in range(6)])):
    ok(sv.motor_blocat() and "database is locked" in sv.motor_blocat(), "6 erori de lacăt în 10 minute: versiunea respinsă")
with patch.object(run.urllib.request, "urlopen", raspuns([{"ts": acum - 30, "msg": "Bucla motorului a căzut și repornește: X"}])):
    ok(sv.motor_blocat() is not None, "o cădere a buclei în probă: versiunea respinsă")
with patch.object(run.urllib.request, "urlopen", raspuns([{"ts": acum - 3000 - 30 * i, "msg": "Eroare temporară: database is locked"} for i in range(6)]
                                                          + [{"ts": acum - 10, "msg": "2 știri noi"}])):
    ok(sv.motor_blocat() is None, "erori vechi (peste 10 minute) sau mesaje normale: versiunea acceptată")
def cade(*a, **k):
    raise OSError("conexiune refuzată")
with patch.object(run.urllib.request, "urlopen", cade):
    ok(sv.motor_blocat() is None, "pagina nu răspunde: nicio concluzie (proba de proces decide, ca înainte)")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
