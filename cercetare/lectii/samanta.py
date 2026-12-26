"""Lecțiile, pe date reale la 5 minute (1 iulie – 14 octombrie 2026, 290 de piețe), cu aceleași trăsături, aceeași uitare și aceleași greutăți ca motorul din aplicație (`pariuai/lectii/motor.py`).

    python cercetare/lectii/samanta.py proba       pornirea de la zero față de pornirea cu ce s-a învățat cu 45 de zile înainte, pe ultimele 30 de zile
    python cercetare/lectii/samanta.py scrie       starea de la capătul datelor → pariuai/lectii/samanta.json (numai sumele regresiei; nicio dată de piață)

Datele stau pe calculatorul unde s-a făcut studiul: prețurile la 5 minute și ce spuneau atunci două creiere ale noastre, antrenate numai pe date de dinainte de 1 iulie. Dosarele se dau în EWT_PRETURI și EWT_PARERI.
O lecție la 5 minute ține loc de cinci lecții la un minut, deci cântărește 5 / (termen + 1)."""
import base64
import json
import os
import sys
import zlib
from pathlib import Path

import numpy as np

RAD = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAD))
from pariuai.lectii.captura import SIMTURI  # noqa: E402
from pariuai.lectii.motor import CREIERE, D, D0, DOVADA_T, H, ORI, USD  # noqa: E402

PRET, PARERI = Path(os.environ["EWT_PRETURI"]), Path(os.environ["EWT_PARERI"])
FIS = {"burse": "burse_v5_1iul_14oct.npz", "multime": "multime_v5_1iul_14oct.npz"}
TERMENE = [i for i, h in enumerate(H) if h >= 5]                                    # sub 5 minute nu avem ce învăța din bare de 5 minute
UITARE, ZI = 2 ** (-5 / 10080), 288


def date():
    F, B = json.loads((PRET / "fisa.json").read_text("utf-8")), {k: np.load(PARERI / f) for k, f in FIS.items()}
    t, sim, IX = B["burse"]["t"], [str(s) for s in B["burse"]["simbol"]], {s: k for k, s in enumerate(F["simboluri"])}
    pl = np.array([s in IX for s in sim])
    pi, c, i0 = np.array([IX[s] for s in sim if s in IX]), np.load(PRET / "c.npy", mmap_mode="r"), int((t[0] - F["t_a"]) // 300 - 1)
    P = np.asarray(c[:, i0 - ZI: i0 + len(t)], "f8")[pi].T
    P[P < -1e9] = np.nan
    P *= 1e-6
    V, X, C = P[ZI:], [], []                                                        # C: coloana din motor a fiecărei trăsături

    def pun(k, v):
        C.append(k)
        X.append(np.nan_to_num(v).astype("f4"))
    for j, h in enumerate((1, 5, 15, 60)):
        if h >= 5:
            r = V - P[ZI - h // 5: len(P) - h // 5]
            pun(j + 1, np.tanh(r * 200 / np.sqrt(h)))
            pun(j + 5, np.isfinite(r))
    for s, f in B.items():
        k, ok = SIMTURI.index(s), f["ok"][:, pl]
        for u, m in enumerate(("m15", "m60", "m240")):
            pun(D0 + k * ORI + u, np.where(ok, np.tanh(20 * f[m][:, pl].astype("f4")), 0))
        pun(D0 + CREIERE * ORI + k, ok)
    return t, V, np.stack(X, 2), np.array(C)


def invata(V, X, a, z, A=None, b=None, pastreaza=()):
    """Examen înainte de învățare, pas cu pas, pe barele [a, z). → pierderea pe zi și termen (față de datul cu banul), starea de la capăt și stările cerute."""
    d, nh = X.shape[2], len(H)
    A, b = (np.zeros((nh, d, d)), np.zeros((nh, d, 2))) if A is None else (A.copy(), b.copy())
    bun, zi, ist, S = np.isfinite(V), np.zeros(((z - a) // ZI + 1, nh, 3)), {}, {}
    for s in range(a, z):
        A *= UITARE
        b *= UITARE
        for i in TERMENE:
            h = H[i] // 5
            q = s - h - 1
            if q < a:
                continue
            ok = bun[s] & bun[s - h] & bun[q]
            if ok.sum() < 2:
                continue
            r = V[s, ok] - V[s - h, ok]
            se, p = np.where(r > 0, 1., np.where(r < 0, 0., .5)), np.clip(.5 + ist[q][i][ok], .02, .98)
            zi[(s - a) // ZI, i] += (se * (1 - p) ** 2 + (1 - se) * p ** 2 - .25).sum(), len(r), np.where((p == .5) | (se == .5), .5, (p > .5) == (se == 1.)).sum()
            x, y = X[q, ok].astype("f8"), np.stack((se - .5, USD * np.expm1(r)), 1)
            x, y = x - x.mean(0), y - y.mean(0)
            A[i] += x.T @ x * 5 / (H[i] + 1)
            b[i] += x.T @ y * 5 / (H[i] + 1)
        w = np.linalg.solve(A + np.eye(d) * 40, b)[:, :, 0]
        x = X[s].astype("f8")
        x = x - x[bun[s]].mean(0)
        ist[s] = w @ x.T
        ist.pop(s - H[-1] // 5 - 2, None)
        if s + 1 in pastreaza:
            S[s + 1] = (A.copy(), b.copy())
    return zi, A, b, S


def dovada(zi, i):
    """→ (față de datul cu banul, ×1e-5; t pe bucăți de timp care nu se suprapun)"""
    k = max(1, H[i] // 1440)
    g = np.array([x[:, 0].sum() / x[:, 1].sum() for x in (zi[j:j + k, i] for j in range(0, len(zi) - k + 1, k)) if x[:, 1].sum()])
    return 1e5 * zi[:, i, 0].sum() / zi[:, i, 1].sum(), g.mean() / (g.std(ddof=1) / len(g) ** .5)


def main():
    t, V, X, C = date()
    T = len(t)
    if sys.argv[1] == "scrie":
        zi, A, b, _ = invata(V, X, 0, T)
        ales = [i for i in TERMENE if dovada(zi, i)[1] <= -DOVADA_T]                 # aceeași dovadă ca pe viu; celelalte termene pornesc de la zero
        Am, bm = np.zeros((len(H), D, D)), np.zeros((len(H), D, 2))
        Am[np.ix_(ales, C, C)], bm[np.ix_(ales, C)] = A[ales], b[ales]
        cod = [base64.b64encode(zlib.compress(z.astype("<f8").tobytes(), 9)).decode("ascii") for z in (Am, bm)]
        text = json.dumps({"ce": "sumele regresiei din lecții, la capătul a 106 zile reale", "de_la": int(t[0]), "pana_la": int(t[-1]), "forma": [len(H), D], "termene": [H[i] for i in ales], "A": cod[0], "b": cod[1]}, ensure_ascii=False)
        (RAD / "pariuai" / "lectii" / "samanta.json").write_text(text, "utf-8")
        print("scris", len(text) // 1024, "KB;", V.shape[1], "piețe,", T // ZI, "zile")
        rezultate = {"de la zero, toate cele 106 zile": zi}
    else:
        a, vechi = T - 30 * ZI, T - 75 * ZI
        zi, _, _, S = invata(V, X, 0, T, pastreaza=(vechi,))
        rezultate = {"de la zero, pe ultimele 30 de zile": invata(V, X, a, T)[0], "cu ce știa cu 45 de zile înainte": invata(V, X, a, T, *S[vechi])[0], "fără oprire, din 1 iulie": zi[a // ZI:]}
    for nume, zi in rezultate.items():
        print("\n" + nume)
        for i in TERMENE:
            (e, tt), s, u = dovada(zi, i), zi[:, i].sum(0), zi[:7, i].sum(0)
            print(f"  {H[i]:>5} min: {e:+7.1f}e-5 față de ban (t {tt:+.1f}), nimerite {100 * s[2] / s[1]:.2f}%" + (f"; prima săptămână {1e5 * u[0] / u[1]:+.1f}e-5" if u[1] else ""))


if __name__ == "__main__":
    main()
