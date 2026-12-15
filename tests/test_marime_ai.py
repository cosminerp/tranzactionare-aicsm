"""[AI] marime_ai: mărimea crește doar cu câștig dovedit, coboară fără el, frâna la scădere, plafon 8, o creștere pe zi."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import marime_ai as M

ok = True
def verifica(cond, msg):
    global ok
    print(("OK " if cond else "EȘUAT ") + msg); ok &= bool(cond)

st = M.statistica([0.2, 0.3, 0.25] * 40)            # 120 tranzacții, câștig clar
k, mot, z = M.decide(st, 1.0, None, "2026-12-15", 0.0)
verifica(abs(k - 1.5) < 1e-9 and z == "2026-12-15", "câștig dovedit → ×1,5")
k2, _, _ = M.decide(st, k, z, "2026-12-15", 0.0)
verifica(k2 == k, "cel mult o creștere pe zi")
kk = 1.0
for i in range(20):
    kk, _, _ = M.decide(st, kk, None, f"d{i}", 0.0)
verifica(kk == M.K_MAX, "plafonul de 8")
verifica(M.decide(st, 4.0, None, "z", 0.06)[0] == 1.0, "frâna la 6% sub vârf → 1")
neg = M.statistica([-0.1, 0.05] * 60)
verifica(M.decide(neg, 4.0, None, "z", 0.0)[0] == 1.0, "media ≤ 0 → 1")
putine = M.statistica([0.5] * 10)
verifica(M.decide(putine, 1.0, None, "z", 0.0)[0] == 1.0, "sub 100 de tranzacții nu crește")
zgomot = M.statistica([1.0, -0.9] * 60)
verifica(M.decide(zgomot, 2.0, None, "z", 0.0)[0] == 2.0, "pozitiv dar nesigur → rămâne")
verifica(M.decide(M.statistica([]), 0.2, None, "z", 0.0)[0] == 1.0, "niciodată sub 1")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT")
sys.exit(0 if ok else 1)
