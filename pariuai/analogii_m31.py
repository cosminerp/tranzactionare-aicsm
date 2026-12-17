"""Estimare la 6 h. Toate exemplele, normalizările și ponderile sunt anterioare prognozei."""
import numpy as np

H = 6
MINIM = 240


def pregateste(serii, reper):
    """Trăsături la închiderea orei. Nu umple goluri și nu folosește valoarea viitoare a reperului."""
    t, c = np.asarray(serii, dtype=float).T
    if not (np.all(np.isfinite(c)) and np.all(c > 0) and np.all(np.diff(t) > 0)):
        raise ValueError("serie nevalidă")
    ok = np.zeros(len(c), dtype=bool)
    ok[24:] = np.convolve((np.diff(t) == 3600).astype(int), np.ones(24), mode="valid") == 24 if len(t) >= 25 else False
    x = np.log(c)
    r = np.diff(x, prepend=x[0])
    vol = np.sqrt(np.convolve(r * r, np.ones(24) / 24, mode="full")[:len(c)]).clip(1e-5)
    def rand(k):
        return (x - np.roll(x, k)) / (vol * np.sqrt(k))
    piata = np.array([reper.get(int(sec), np.nan) for sec in t])
    context = np.zeros(len(c))
    valid = np.isfinite(piata) & np.isfinite(np.roll(piata, H)) & (piata > 0) & (np.roll(piata, H) > 0)
    context[valid] = np.log(piata[valid] / np.roll(piata, H)[valid]) / .01
    X = np.column_stack((rand(1), rand(6), rand(24), np.log(vol / .005), context, valid.astype(float)))
    X[~ok] = 0  # primele 24 de rânduri și golurile nu pot depinde de capătul seriei prin roll
    return t, c, X.clip(-8, 8), ok


def compara_forme(t, c, q, ii, y, dist, ret, valid, pv):
    """Studiu paralel. Nici măcar rezultatul analogului nu se suprapune ultimelor 24 de ore."""
    ind = np.arange(24, -1, -1)
    preturi = c[np.arange(len(c))[:, None] - ind]
    trasee = np.log(preturi / preturi[:, :1])
    scara = np.maximum(1e-5, np.sqrt(np.sum(np.diff(trasee, axis=1)**2, axis=1)))
    forme = (trasee / scara[:, None]).clip(-5, 5)
    # Distanța păstrează și contextul de piață și volatilitatea din modelul de referință.
    a, b = forme[q], forme[ii]
    delta = (a*a).sum(1)[:, None] + (b*b).sum(1)[None, :] - 2 * a @ b.T
    metric = dist + 4 * np.maximum(0., delta) / len(ind)
    metric[ii[None, :] + H >= q[:, None]-24] = np.inf
    idx = np.argsort(metric, axis=1, kind="stable")[:, :32]
    d = np.take_along_axis(metric, idx, axis=1)
    n = np.isfinite(d).sum(1)
    if n[-1] < 20:
        return None
    w = 1/(1+d)
    z = y[idx]
    p = .5 + .8 * ((w * ((z > 0) + .5*(z == 0))).sum(1) / np.maximum(w.sum(1), 1e-12) - .5)
    comun = n[:-1][valid] >= 20
    obs = ret[valid][comun] > 0
    def scor(prob):
        return float(np.mean((prob[comun] - obs)**2)) if len(obs) else None
    i = ii[idx[-1, 0]]
    return dict(p=float(p[-1]), n=len(obs), brier=scor(p[:-1][valid]), reper=scor(pv),
                ora=int(t[i])+3600, ulterior=float(y[idx[-1, 0]]/100),
                trecut=np.round(100*np.expm1(trasee[i]), 4).tolist(),
                acum=np.round(100*np.expm1(trasee[-1]), 4).tolist())


def estima(serii, reper, cost, corectie=0.0):
    """Validare succesivă pe până la 48 ferestre distincte. Eticheta ultimei nu intră în propria predicție."""
    if len(serii) < MINIM or not np.isfinite(cost) or cost < 0:
        return None
    t, c, X, ok = pregateste(serii, reper)
    if not ok[-1]:
        return None
    q = np.arange(len(c) - 1, max(150, len(c) - 1 - 49 * H), -H)[::-1]
    q = q[ok[q]]
    if not len(q):
        return None
    # Aceeași fază a orizontului. Etichete de antrenare neintersectate.
    ii = np.arange((len(c) - 1) % H, len(c) - H, H)
    ii = ii[ok[ii] & ((t[ii + H] - t[ii]) == H * 3600)]
    if len(ii) < 24:
        return None
    y = (c[ii + H] / c[ii] - 1) * 1e4
    dist = np.sum((X[q, None, :] - X[ii][None, :, :]) ** 2, axis=2)
    dist[ii[None, :] + H >= q[:, None]] = np.inf
    k = min(32, len(ii))
    vecini = np.argsort(dist, axis=1, kind="stable")[:, :k]
    d = np.take_along_axis(dist, vecini, axis=1)
    w = 1 / (1 + d)
    n = np.isfinite(d).sum(1)
    if n[-1] < 20:
        return None
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-12)
    z = y[vecini]
    # Contracție către 50% și penalizare pentru dispersia mare. Fără alegerea direcției după rezultat.
    p = .5 + .8 * (np.sum(w * ((z > 0) + .5 * (z == 0)), axis=1) - .5)
    mu = np.sum(w * z, axis=1)
    sigma = np.sqrt(np.sum(w * (z - mu[:, None]) ** 2, axis=1))
    valid = (n[:-1] >= 20) & (t[q[:-1] + H] - t[q[:-1]] == H * 3600)
    ret = (c[q[:-1] + H] / c[q[:-1]] - 1) * 1e4
    valid &= ret != 0
    pv, yv = p[:-1][valid], ret[valid]
    brier = float(np.mean((pv - (yv > 0)) ** 2)) if len(yv) else None
    proba = float(np.clip(p[-1] + np.clip(corectie, -.08, .08), .05, .95))
    sens = 1 if proba >= .5 else -1
    net = float(sens * mu[-1] - cost)
    eroare = float(sigma[-1] * np.sqrt(np.sum(w[-1] ** 2)))
    best = ii[vecini[-1, :3]]
    return dict(p=proba, brut=float(mu[-1]), sens=sens, net=net, scor=net - 1.64 * eroare,
                forma24=compara_forme(t, c, q, ii, y, dist, ret, valid, pv),
                n=int(n[-1]), verificari=len(yv), brier=brier, corectie=float(corectie),
                corecte=int(np.sum((pv >= .5) == (yv > 0))), cost=float(cost),
                istoric=[[int(t[i]) + 3600, float((c[i + H] / c[i] - 1) * 100)] for i in best],
                traseu=[float(x) for x in c[-48:]], inchidere=int(t[-1]) + 3600, pret=float(c[-1]))


def motiv(m, a, acum):
    if not m.get("activ"):
        return "Piață inactivă"
    if not m.get("ts") or not -5 <= acum - m["ts"] <= 120:
        return "Cotație indisponibilă sau veche"
    if not a or a["inchidere"] != int(acum // 3600) * 3600:
        return "Istoric insuficient sau în curs"
    if not m.get("usd"):
        return "Studiu · conversie sau contract"
    if m["tip"] == "Spot" and a["sens"] < 0:
        return "Studiu · scădere pe spot"
    if m["vol"] < 100_000 or m["spread"] > 15:
        return "Lichiditate sau spread"
    if a["verificari"] < 32 or a["brier"] is None or a["brier"] >= .25:
        return "Avantaj direcțional nedovedit"
    if a["net"] <= 0:
        return "Costuri neacoperite"
    if a["scor"] <= 0 or abs(a["p"] - .5) < .1:
        return "Incertitudine ridicată"
    return "Candidat pentru verificare"
