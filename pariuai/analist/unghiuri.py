"""Unghiurile din care analistul privește o tranzacție. Tot ce intră aici se știa în seara dinainte: lumânările zilnice până ieri și ce voiau sursele. Funcție pură; aceeași la studiul pe trecut și pe viu."""
import warnings

import numpy as np

ZILE = 100                   # câte zile de lumânări îi trebuie
VOLUM_MIN = 50_000.0         # USD pe zi: sub atât nu se tranzacționează, deci nici nu se studiază

# cheia; dacă are sens (pentru SHORT se întoarce); „piețele …”
UNGHIURI = (
    ("trend_1", 1, "care au urcat ieri"), ("trend_3", 1, "care au urcat în ultimele 3 zile"), ("trend_7", 1, "care au urcat în ultima săptămână"), ("trend_14", 1, "care au urcat în ultimele două săptămâni"),
    ("trend_28", 1, "care au urcat în ultima lună"), ("trend_90", 1, "care au urcat în ultimele trei luni"), ("grabire", 1, "care urcă mai repede decât în luna dinainte"), ("loc_60", 1, "aflate aproape de vârful ultimelor 60 de zile"),
    ("inchidere", 1, "care își încheie zilele aproape de maxim"), ("fata_7", 1, "care au bătut restul pieței în ultima săptămână"), ("fata_28", 1, "care au bătut restul pieței în ultima lună"), ("tras_btc", 1, "trase în sus de Bitcoin săptămâna asta"),
    ("fitil", 1, "cumpărate repede la fiecare scădere (fitile lungi în jos)"), ("model2", 1, "alese LONG de Modelul zilnic 2"), ("model", 1, "alese LONG de Modelul zilnic A"), ("trend_saptamanal", 1, "alese LONG de Trendul săptămânal"),
    ("agitatie", 0, "mai agitate decât celelalte"), ("agitatie_noua", 0, "agitate brusc, peste obișnuitul lor"), ("volum_nou", 0, "cu volumul crescut brusc"), ("marime", 0, "mari, cu volum mult"),
    ("salt_7", 0, "care au făcut un salt mare în ultimele 7 zile"), ("beta", 0, "care se mișcă mult după Bitcoin"), ("vechime", 0, "mai vechi la Kraken"))
SEMN = np.array([s for _, s, _ in UNGHIURI], bool)
SURSE = ("model2", "model", "trend_saptamanal")


def _rang(x):
    """locul fiecăreia între celelalte, de la 0 la 1"""
    o = np.full(len(x), np.nan); f = np.flatnonzero(np.isfinite(x))
    if len(f):
        o[f[np.argsort(x[f], kind="stable")]] = (np.arange(len(f)) + 1) / len(f)
    return o


def o_zi(o, h, l, c, u, surse, btc, vechime):
    """Ce se știe în dimineața unei zile. o, h, l, c, u (volumul în USD): zile × piețe, ultima linie = ieri. surse: {sursa: ponderea pe fiecare piață}. btc: coloana Bitcoin. vechime: de câte zile are fiecare piață lumânări.
    Întoarce (unghiuri: piețe × 23, care piețe se studiază, agitația pe zi, volumul obișnuit)."""
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = c[1:] / c[:-1] - 1; lr = np.log1p(np.clip(r, -.95, 5.)); cate = lambda x: np.isfinite(x).sum(0)

        def suma(n): x = lr[-n:]; return np.where(cate(x) >= max(1, n // 2), np.nansum(x, 0), np.nan)

        def medie(x, n, mn): x = x[-n:]; return np.where(cate(x) >= mn, np.nanmean(x, 0), np.nan)

        def ab(n, mn): x = lr[-n:]; return np.where(cate(x) >= mn, np.nanstd(x, 0, ddof=1), np.nan)
        vol = np.maximum(ab(60, 15), .004); med = medie(u, 30, 15); z = lambda x, n: x / (vol * n ** .5)
        lichide = np.isfinite(r[-1]) & (med > 2e5); lichide = lichide if lichide.sum() >= 5 else np.isfinite(r[-1])
        p = np.log1p(np.nan_to_num(np.nanmean(np.clip(np.where(lichide, r[-28:], np.nan), -.4, .4), 1))); b = np.nan_to_num(r[-60:, btc]); r60 = np.nan_to_num(r[-60:])
        beta = np.where(cate(r[-60:]) >= 20, ((r60 - r60.mean(0)) * (b - b.mean())[:, None]).mean(0) / max(float(b.var()), 1e-6), np.nan)
        s7, s28 = suma(7), suma(28); sus, jos = np.nanmax(h[-60:], 0), np.nanmin(l[-60:], 0); lat = np.where(h > l, h - l, np.nan)
        w = {s: np.nan_to_num(np.asarray(surse[s], float)) if s in surse else np.zeros(len(med)) for s in SURSE}
        X = {"trend_1": z(suma(1), 1), "trend_3": z(suma(3), 3), "trend_7": z(s7, 7), "trend_14": z(suma(14), 14), "trend_28": z(s28, 28), "trend_90": z(suma(90), 90), "grabire": z(s7 - s28 / 4, 7),
             "loc_60": np.where(cate(h[-60:]) >= 20, (c[-1] - jos) / (sus - jos) - .5, np.nan), "inchidere": medie((c - l) / lat, 5, 3) - .5, "fata_7": z(s7 - p[-7:].sum(), 7), "fata_28": z(s28 - p.sum(), 28),
             "tras_btc": beta * np.log1p(b[-7:]).sum() / (vol * 7 ** .5), "fitil": medie((np.minimum(c, o) - l - (h - np.maximum(c, o))) / lat, 7, 3), **{s: x / max(float(np.abs(x).max(initial=0.)), 1e-9) for s, x in w.items()},
             "agitatie": _rang(vol), "agitatie_noua": ab(10, 5) / vol, "volum_nou": medie(u, 5, 3) / np.maximum(medie(u, 60, 30), 1.), "marime": _rang(med), "salt_7": np.nanmax(np.abs(lr[-7:]), 0) / vol, "beta": beta, "vechime": np.minimum(np.asarray(vechime, float), 1500.)}
    U = np.stack([np.where(np.isfinite(X[k]), X[k], np.nan) for k, _, _ in UNGHIURI], 1).astype(np.float32)
    return U, np.isfinite(c[-1]) & np.isfinite(vol) & (med > VOLUM_MIN), vol, med
