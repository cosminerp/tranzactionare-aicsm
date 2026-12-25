"""Proba vie a perechii neutre, pe calculatorul pe care va lucra: numai citire publică (Kraken, Yahoo), într-un dosar temporar. Nu atinge contul, registrul sau setările.
python3 proba_perechi.py            (circa 3 minute; în minutele 16-57 ale orei, ca să nu atingă ferestrele planului P+V)"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai import alaturi as A, cotatii as Q, evenimente as V  # noqa: E402
from pariuai.cont_ai.instrumente import baza  # noqa: E402


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t0 = time.time(); q, la = Q.citeste_kraken(); s = M._cotatii_alaturi(); cot = {**q, **s}; m = A.masuri_neutru(cot); print(f"cotații: {len(q)} perpetue, {len(s)} din 25 pe spot, la {time.strftime('%d.%m %H:%M:%S', time.gmtime(la))} UTC; decalaj între cele două citiri: {max((x['ts'] for x in s.values()), default=la) - la:.1f} s")
    print("pereche: baza / spread spot / spread perpetuu, în puncte de bază:", ", ".join(f"{k} {a:+.0f}/{b:.0f}/{c:.0f}" for k, (a, b, c) in sorted(m.items())))
    zi, D = int(la // 86_400), Path(tempfile.mkdtemp(prefix="perechi_")); a = {"zi": zi, "dosar": str(D), "db": str(D / "alaturi.db"), "pana_la": time.time() + 1500, "actiuni": [], A.NEUTRU: A.intrare_neutru(None, cot, la)}
    print("spotul nu se tranzacționează acum la:", ", ".join(baza(p) for p, x in a[A.NEUTRU]["spot_deschis"].items() if not x) or "niciuna"); r = A.lucreaza(a); x = r["surse"][A.NEUTRU]
    if "eroare" in x:
        raise SystemExit("exercițiul a căzut: " + x["eroare"])
    print("date lipsă:", {baza(k): v for k, v in r["lipsa"][A.NEUTRU].items()} or "niciuna", "| fără listă de evenimente:", r.get("lipsa_evenimente") or "niciuna")
    print("finanțarea pe 30 de zile, pe an:", ", ".join(f"{baza(p)} {100 * v:.1f}%" for p, v in sorted(x["fin_30z"].items(), key=lambda y: -y[1])))
    print("s-ar deschide:", ", ".join(f"{baza(p)} {100 * t['long_spot']:.1f}% din cont" for p, t in x["perechi"].items()) or "nimic", f"| capital folosit {100 * x['capital_folosit']:.1f}%")
    print("oprite de regulile de după verdict:", {baza(p): w for p, w in x["nu_se_deschid"].items()} or "niciuna"); b = {"u": {}, "departe": {}, "memorie": {}}; n, _ = A.carte_neutru(b, x, cot); print(f"cartea: {len(n['u'])} laturi, cost estimat {sum(n['cost'].values()):.2f} USD; aceleași unități pe laturi: {all(abs(n['u'][x_] + n['u'][p]) < 1e-9 for p, (x_, _) in n['perechi'].items())}")
    L = V.lista(D); print("dividende mari cunoscute:", {k: v["mari"] for k, v in L.items() if v["mari"]} or "niciunul", f"| timp: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
