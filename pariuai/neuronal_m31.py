"""Lucrător separat de calcul al aceluiași motor. Citește numai prețuri și tranzacții simulate.
Nu importă motorul, setările, clienții de bursă sau fișiere de modele externe.
"""
import csv
import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.analogii_m31 import pregateste, H


def citire(cale):
    return sqlite3.connect(cale.resolve().as_uri() + "?mode=ro", uri=True, timeout=8)


def cheie(nume):
    if nume.startswith("PF_"):
        return nume
    if nume.endswith("/USD:USD"):
        return "PF_" + nume.split("/")[0].replace("BTC", "XBT") + "USD"
    return nume


def surse(dosar, la):
    """Combină istoriile pe același contract, fără a uni spot cu futures."""
    with closing(citire(dosar / "memorie.db")) as con:
        simboluri = [s for s, in con.execute("SELECT DISTINCT symbol FROM candles")]
        for s in simboluri:
            rows = con.execute("SELECT ts/1000,c FROM candles WHERE symbol=? AND ts<? ORDER BY ts", (s, la * 1000)).fetchall()
            yield cheie(s), rows
    for f in (dosar / "kraken").glob("PF_*_trade_1h.csv"):
        with f.open(encoding="utf-8-sig") as src:
            yield f.stem.removesuffix("_trade_1h"), [(int(r[0]), float(r[4])) for r in list(csv.reader(src))[1:] if int(r[0]) < la]
    if (dosar / "arhiva_m31.db").is_file():
        with closing(citire(dosar / "arhiva_m31.db")) as con:
            for k, bare in con.execute("SELECT id,bare FROM pagini"):
                yield k, json.loads(bare)
    if (dosar / "analogii_m31.db").is_file():
        with closing(citire(dosar / "analogii_m31.db")) as con:
            for k, bare in con.execute("SELECT id,bare FROM serii"):
                yield k, json.loads(bare)


def invata(dosar, acum, runda=0):
    import torch
    from torch import nn
    torch.set_num_threads(4)
    torch.manual_seed(3101 + runda)
    # Familii cu ferestre și dimensiuni diferite, controlate de un singur lucrător.
    profil = runda % 4
    luni = (0, 3, 6, 12)[profil]
    latime = (64, 48, 96, 128)[profil]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    la = int(acum // 3600) * 3600
    limita = la - 14 * 86400
    ist = {}
    for k, rows in surse(dosar, la):
        ist.setdefault(k, {}).update((int(t), float(c)) for t, c in rows
                                     if t < la and t % 3600 == 0 and c and c > 0 and np.isfinite(c))
    reper = ist.get("PF_XBTUSD", {})
    train, test, ultime, chei, verificari, tranz = [], [], [], [], [], {}
    with closing(citire(dosar / "memorie.db")) as con:
        for sym, ts, side, pnl in con.execute("SELECT symbol,entry_ts,side,pnl FROM trades WHERE mode='simulare' "
                                              "AND exit_ts IS NOT NULL AND exit_ts<? AND entry_ts>=?", (acum*1000, limita*1000)):
            tranz.setdefault(cheie(sym), []).append((ts // 3600000 * 3600, side, pnl))
    for k, rows in ist.items():
        if len(rows) < 48:
            continue
        t, c, x, ok = pregateste(sorted(rows.items()), reper)
        # t este ora deschiderii, predicția este disponibilă la t + 3600.
        ix = np.flatnonzero(ok[:-H] & (t[H:] - t[:-H] == H * 3600) & (c[H:] != c[:-H]))
        y = (c[ix + H] > c[ix]).astype(np.float32)
        tab = np.column_stack((x[ix], y)).astype(np.float32)
        foloseste = t[ix + H] + 3600 < limita
        if luni:
            foloseste &= t[ix] >= limita - luni * 30 * 86400
        train.append(tab[foloseste])
        test.append(tab[(t[ix] + 3600 >= limita) & ((t[ix]+3600) % (3600*H) == 0)])
        if ok[-1] and t[-1]+3600 == la:
            chei.append(k)
            ultime.append(x[-1])
        for ora, side, pnl in tranz.get(k, []):
            i = int(np.searchsorted(t, ora - 3600))
            if i < len(t) and t[i]+3600 == ora and ok[i]:
                verificari.append((x[i], side == "long", float(pnl or 0)))
    if not train or sum(map(len, train)) < 1000 or sum(map(len, test)) < 100:
        return dict(stare="istoric insuficient", ora=la, piete=len(ist))
    def tensor(x):
        return torch.as_tensor(np.asarray(x), dtype=torch.float32, device=device)
    a, b = tensor(np.concatenate(train)), tensor(np.concatenate(test))
    net = nn.Sequential(nn.Linear(6,latime), nn.SiLU(), nn.Linear(latime,32), nn.SiLU(), nn.Linear(32,1)).to(device)
    optim = torch.optim.AdamW(net.parameters(), lr=.002)
    criterion = nn.BCEWithLogitsLoss()
    for _ in range(5):
        for ind in torch.randperm(len(a), device=device).split(8192):
            lot = a[ind]
            loss = criterion(net(lot[:,:6]).flatten(),lot[:,6])
            optim.zero_grad(set_to_none=True)
            loss.backward()
            optim.step()
    net.eval()
    with torch.no_grad():
        prob = lambda x: torch.sigmoid(net(x).flatten()).cpu().numpy()
        p = prob(b[:,:6])
        y = b[:,6].cpu().numpy()
        brier = float(np.mean((p-y)**2))
        baza = float(np.mean((float(a[:,6].mean())-y)**2))
        pred = dict(zip(chei, map(float, prob(tensor(ultime))))) if ultime else {}
        acord = []
        if verificari:
            prob_t = prob(tensor([v[0] for v in verificari]))
            acord = [pnl for p0, (_, sens, pnl) in zip(prob_t, verificari) if (p0>=.5) == sens]
    from pariuai.tranzactionabil_m31 import studiaza
    proba = studiaza(ist, la)
    # Rezultate strict în umbră. Nicio creștere de levier și nicio selecție pe setul de test.
    return dict(stare="evaluat", ora=la, dispozitiv=torch.cuda.get_device_name(0) if device=="cuda" else "CPU",
                gpu=device=="cuda", runda=runda+1, luni=luni, latime=latime,
                piete=len(ist), bare=sum(map(len, ist.values())), antrenare=len(a), test=len(b), proba=proba,
                corecte=int(((p>=.5)==y).sum()), brier=brier, reper=baza, inceput_test=limita,
                tranzactii=len(verificari), acord=len(acord), pnl_acord=round(sum(acord),2),
                pnl_total=round(sum(v[2] for v in verificari),2), predictii=pred,
                secunde=round(time.time()-acum,2))


if __name__ == "__main__":
    dosar, iesire = map(Path, sys.argv[1:3])
    rezultat = invata(dosar, time.time(), int(sys.argv[3]) if len(sys.argv)>3 else 0)
    tmp = iesire.with_suffix(".tmp")
    tmp.write_text(json.dumps(rezultat, allow_nan=False), encoding="utf-8")
    tmp.replace(iesire)
    print({k:v for k,v in rezultat.items() if k != "predictii"}, flush=True)
