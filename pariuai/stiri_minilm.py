"""Examenul MiniLM pe lotul etichetat (M2 / mandatul 07 §2.1 și §5; culoarul Știri, rularea 34, 11.12.2026).

De ce: sesiunea principală a descărcat MiniLM o singură dată pe stație (`m07_02_minilm`: sentence-transformers/
paraphrase-multilingual-MiniLM-L12-v2, Apache-2.0, revizia e8f8c211…, onnxruntime pe procesor, 114 titluri/s, sume în
`manifest_modele.json`), dar comparația cu gruparea actuală s-a făcut fără referință independentă („provizoriu”). Lotul
de 205 perechi reale + 24 sintetice (`stiri_lot`, rularea 32) e referința. Aici:

1. aplicația pune în coada executantului (`company/lucrari.py`) o singură lucrare, `stiri_minilm_lot_1`, cu scriptul
   SCRIPT de mai jos (scris în D:\\AITrading_lucru\\modele\\) și titlurile lotului. Lucrarea rulează în `env_text`, NUMAI
   din cache (HF_HUB_OFFLINE: nicio descărcare nouă), și scrie similaritatea cosinus pe fiecare pereche în
   rapoarte\\stiri_minilm_lot.json (plus revizia, fișierul ONNX și suma lui sha256, viteza);
2. aplicația calculează examenul (`examen`) și îl scrie în rapoarte\\stiri_minilm_examen.json: precizie, acoperire,
   erori de unire și contradicții unite, față de gruparea actuală, pe aceleași perechi.

Pragul MiniLM nu e ales pe perechile pe care e notat: validare încrucișată pe 5 părți (perechea nr → partea (nr − 1) % 5);
pe fiecare parte, pragul = cel mai mic prag cu precizia ≥ PRECIZIE_REPER pe celelalte 4 părți. Metodele (fixate înainte
de a vedea vreo similaritate): actual, stare, minilm_vi, minilm_vi + stare, (actual SAU minilm_vi) + stare,
minilm_vi + stare + aceeași categorie, plus pragul a priori 0,80 (cel folosit de sesiunea principală la 05:47) și curba.
Verdict preînregistrat: MiniLM bate reperul dacă acoperirea din afara foii > ACOPERIRE_REPER cu precizia ≥ PRECIZIE_REPER
pe perechile reale și cu cel mult CONTRADICTII_REPER contradicții sintetice unite.

Numai observație: nu schimbă gruparea poveștilor, vocea știri, deciziile, ordinele sau mărimile. Influența pe ordine = 0.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

VERSIUNE = "stiri-minilm-1"
LUCRARE = "stiri_minilm_lot_1"
SCRIPT_NUME = "stiri_minilm_lot.py"
DATE_NUME = "stiri_minilm_lot_date.json"
REZULTAT_NUME = "stiri_minilm_lot.json"
EXAMEN_NUME = "stiri_minilm_examen.json"
EXAMEN3_NUME = "stiri_minilm_examen_3et.json"     # (rularea 35) același lot, 3 etichetatori + majoritatea
VERSIUNE_3ET = "stiri-minilm-3et-1"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVIZIE = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"     # fixată de m07_02_minilm (COMPANY_PROGRESS, 11.12 05:47)
PRECIZIE_REPER = 0.861      # gruparea actuală pe perechile reale (rularea 32)
ACOPERIRE_REPER = 0.484
CONTRADICTII_REPER = 2      # din 18 sintetice, cu `stiri_stare` (rularea 32)
PRAG_APRIORI = 0.80
PARTI = 5
PAS_S = 120

_ultim = {"t": 0.0}

# Scriptul lucrării (rulează în modele\env_text: onnxruntime, tokenizers, huggingface_hub, numpy). Numai citire din cache.
SCRIPT = r'''"""stiri_minilm_lot (culoarul Știri, rularea 34): similaritatea MiniLM pe perechile lotului etichetat. Scris de
aplicație (pariuai/stiri_minilm.py). Numai din cache: nicio descărcare. Ieșire: rapoarte/stiri_minilm_lot.json."""
import hashlib, json, os, sys, time
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
MODEL_DIR_NUME = "models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2"


def jurnal(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cauta_model(modele, revizie):
    """(dosarul instantaneului, fișierul onnx, tokenizer.json) din hf_cache; altfel oriunde în modele/ (fără env_*)."""
    cand = []
    for rad, dirs, files in os.walk(modele):
        dirs[:] = [d for d in dirs if not d.startswith(("env_", "pipcache", "temp", "__pycache__"))]
        if "minilm" not in rad.lower():
            continue
        for f in files:
            if f.endswith(".onnx"):
                cand.append(os.path.join(rad, f))
    def cheie(p):
        n = os.path.basename(p)
        return (revizie not in p, n != "model.onnx", "qint" in n or "quant" in n, len(p))
    cand.sort(key=cheie)
    for onnx in cand:
        d = os.path.dirname(onnx)
        for sus in (d, os.path.dirname(d)):
            t = os.path.join(sus, "tokenizer.json")
            if os.path.isfile(t):
                return sus, onnx, t
    return None, None, None


def main():
    modele = os.path.dirname(os.path.abspath(__file__))
    date_p = os.path.join(modele, sys.argv[1] if len(sys.argv) > 1 else "stiri_minilm_lot_date.json")
    # (rularea 35) al doilea argument = numele raportului (lotul 2: stiri_minilm_lot2.json); implicit lotul 1
    out_nume = os.path.basename(sys.argv[2]) if len(sys.argv) > 2 else "stiri_minilm_lot.json"
    date = json.load(open(date_p, encoding="utf-8"))
    proiect = os.environ.get("AITRADING_PROIECT") or os.path.join(os.path.dirname(os.path.dirname(modele)), "AITrading")
    out = {"versiune": date.get("versiune"), "lucrare": date.get("lucrare"), "amprenta_lot": date.get("amprenta_lot"),
           "model": date.get("model"), "revizie_ceruta": date.get("revizie"), "scris_la": None, "eroare": None}
    t0 = time.time()
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        out["pachete"] = {"onnxruntime": ort.__version__, "numpy": np.__version__}
        snap, onnx, tok_p = cauta_model(modele, date.get("revizie") or "")
        if not onnx:
            raise RuntimeError("MiniLM nu e în cache (nicio descărcare nouă din această lucrare)")
        out["fisier_onnx"] = os.path.relpath(onnx, modele)
        out["revizie_gasita"] = os.path.basename(snap) if "snapshots" in snap else None
        out["sha256_onnx"] = sha256(onnx)
        try:
            man = json.load(open(os.path.join(modele, "manifest_modele.json"), encoding="utf-8"))
            out["in_manifest"] = out["sha256_onnx"] in json.dumps(man)
        except Exception as e:                          # noqa: BLE001
            out["in_manifest"] = None
        tok = Tokenizer.from_file(tok_p)
        tok.enable_truncation(max_length=128)
        so = ort.SessionOptions()
        so.intra_op_num_threads = 4
        sess = ort.InferenceSession(onnx, so, providers=["CPUExecutionProvider"])
        intrari = [i.name for i in sess.get_inputs()]
        t1 = time.time()
        titluri = date["titluri"]
        emb = []
        for i in range(0, len(titluri), 32):
            enc = tok.encode_batch(titluri[i:i + 32])
            L = max(len(e.ids) for e in enc)
            ids = np.zeros((len(enc), L), dtype=np.int64)
            msk = np.zeros((len(enc), L), dtype=np.int64)
            pad = tok.token_to_id("<pad>")
            ids[:] = 1 if pad is None else pad
            for j, e in enumerate(enc):
                ids[j, :len(e.ids)] = e.ids
                msk[j, :len(e.ids)] = 1
            feed = {"input_ids": ids, "attention_mask": msk}
            if "token_type_ids" in intrari:
                feed["token_type_ids"] = np.zeros_like(ids)
            feed = {k: v for k, v in feed.items() if k in intrari}
            h = sess.run(None, feed)[0]
            m = msk[:, :, None].astype(np.float32)
            v = (h * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
            emb.append(v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-12, None))
        E = np.vstack(emb)
        out["durata_codare_s"] = round(time.time() - t1, 3)
        out["titluri"] = len(titluri)
        out["titluri_pe_s"] = round(len(titluri) / max(time.time() - t1, 1e-6), 1)
        out["perechi"] = [{"cheie": p["cheie"], "sim": round(float(E[p["a"]] @ E[p["b"]]), 5)} for p in date["perechi"]]
        jurnal("perechi", len(out["perechi"]), "titluri", len(titluri), "titluri/s", out["titluri_pe_s"])
    except Exception as e:                              # noqa: BLE001
        out["eroare"] = repr(e)[:500]
        jurnal("EROARE", out["eroare"])
        out["continut_modele"] = sorted(os.listdir(modele))[:80]
    out["durata_s"] = round(time.time() - t0, 3)
    out["scris_la"] = int(time.time() * 1000)
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    for d in (os.path.join(proiect, "rapoarte"), modele):
        try:
            os.makedirs(d, exist_ok=True)
            f = os.path.join(d, out_nume if d != modele else "rezultate_" + out_nume)
            open(f + ".tmp", "w", encoding="utf-8").write(txt)
            os.replace(f + ".tmp", f)
            jurnal("scris", f)
        except Exception as e:                          # noqa: BLE001
            jurnal("nu pot scrie", d, repr(e))
    jurnal("gata" if not out["eroare"] else "gata cu eroare")
    return 0 if not out["eroare"] else 2


if __name__ == "__main__":
    sys.exit(main())
'''


# ---------------------------------------------------------------- datele lotului
def date_lot() -> dict:
    """Titlurile unice și perechile lotului (reale: cheia „r<nr>”; sintetice: „s<i>”), cu amprenta lotului."""
    from . import stiri_lot as L
    titluri, idx = [], {}

    def ix(t):
        if t not in idx:
            idx[t] = len(titluri)
            titluri.append(t)
        return idx[t]
    perechi = [{"cheie": f"r{r[0]}", "a": ix(r[3]), "b": ix(r[4])} for r in L.REAL]
    perechi += [{"cheie": f"s{i}", "a": ix(s[0]), "b": ix(s[1])} for i, s in enumerate(L.SINTETIC)]
    amp = hashlib.sha1(json.dumps([titluri, perechi], ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    return {"versiune": VERSIUNE, "lucrare": LUCRARE, "model": MODEL, "revizie": REVIZIE, "amprenta_lot": amp,
            "titluri": titluri, "perechi": perechi}


def _scrie(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _citeste(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}


def pune_lucrarea(rad: Path, rapoarte: Path, acum: float | None = None) -> dict:
    """O singură lucrare în coada executantului (fără dubluri: id fix; o lucrare terminată nu se repune — un eșec rămâne
    vizibil în `gata` / `respinse` și se repară cu un id nou). Nu face nimic fără `modele\\env_text`."""
    rad, rapoarte = Path(rad), Path(rapoarte)
    acum = time.time() if acum is None else acum
    modele = rad / "modele"
    if not (modele / "env_text").exists():
        return {"stare": "fara_mediu_text"}
    date = date_lot()
    rez = _citeste(rapoarte / REZULTAT_NUME)
    if rez.get("amprenta_lot") == date["amprenta_lot"] and rez.get("perechi"):
        return {"stare": "rezultat_gata"}
    return _pune(rad, LUCRARE, date, DATE_NUME, [DATE_NUME], "culoarul Știri (aplicația), rularea 34",
                 "M2 / 07 §2.1: similaritatea MiniLM pe lotul etichetat (229 de perechi), numai din cache", acum)


def _pune(rad: Path, lucrare: str, date: dict, date_nume: str, args: list, pus_de: str, descriere: str,
          acum: float) -> dict:
    """O lucrare MiniLM în coada executantului: id fix, fără dubluri; o lucrare terminată / respinsă nu se repune."""
    rad = Path(rad)
    modele = rad / "modele"
    if not (modele / "env_text").exists():
        return {"stare": "fara_mediu_text"}
    luc = rad / "lucrari"
    for d in ("coada", "in_lucru", "gata", "respinse"):
        f = luc / d / f"{lucrare}.json"
        if f.exists():
            j = _citeste(f)
            return {"stare": {"coada": "in_coada", "in_lucru": "ruleaza", "gata": "terminata", "respinse": "respinsa"}[d],
                    "cod": j.get("cod"), "motiv": j.get("motiv"), "ultimele_randuri": (j.get("ultimele_randuri") or [])[-3:]}
    _scrie(modele / SCRIPT_NUME, SCRIPT)
    _scrie(modele / date_nume, date)
    _scrie(luc / "coada" / f"{lucrare}.json",
           {"id": lucrare, "script": SCRIPT_NUME, "python": "text", "resursa": "text", "args": list(args),
            "timeout_min": 30, "pus_de": pus_de, "descriere": descriere, "pus_la": acum})
    return {"stare": "pus_in_coada", "id": lucrare}


# ---------------------------------------------------------------- examenul
def _perechi(rez: dict) -> tuple:
    """(reale, sintetice): liste de (cheie, nr, titlu_a, titlu_b, clasa, sim) pentru perechile cu similaritate."""
    from . import stiri_lot as L
    sim = {p["cheie"]: float(p["sim"]) for p in (rez.get("perechi") or []) if p.get("sim") is not None}
    real = [(f"r{r[0]}", r[0], r[3], r[4], r[5], sim[f"r{r[0]}"]) for r in L.REAL if f"r{r[0]}" in sim]
    sint = [(f"s{i}", i, s[0], s[1], s[2], sim[f"s{i}"]) for i, s in enumerate(L.SINTETIC) if f"s{i}" in sim]
    return real, sint


def _scor_u(clase, unite) -> dict:
    """Ca `stiri_lot._scor`, pe decizii deja calculate (clasa, unită?) — I exclus; D/C = unire corectă; A/K = greșită."""
    tp = fp = fn = tn = k_n = k_unite = 0
    for c, u in zip(clase, unite):
        if c == "I":
            continue
        u = bool(u)
        if c in ("D", "C"):
            tp += u
            fn += not u
        else:
            fp += u
            tn += not u
        if c == "K":
            k_n += 1
            k_unite += u
    return {"perechi": tp + fp + fn + tn, "unite_corect": tp, "unite_gresit": fp, "nevazute": fn, "separate_corect": tn,
            "precizie": round(tp / (tp + fp), 3) if tp + fp else None,
            "acoperire": round(tp / (tp + fn), 3) if tp + fn else None,
            "contradictii": k_n, "contradictii_unite": k_unite}


def _prag_minim(perechi, prec_min: float) -> float:
    """Cel mai mic prag t (din valorile observate) la care unirea „sim ≥ t” are precizia ≥ prec_min; fără niciunul,
    un prag peste toate (nu unește nimic)."""
    ok = [p for p in perechi if p[4] != "I"]
    for t in sorted({p[5] for p in ok}):
        u = [p for p in ok if p[5] >= t]
        tp = sum(p[4] in ("D", "C") for p in u)
        if u and tp / len(u) >= prec_min:
            return t
    return 1.01


def _praguri_vi(real, prec_min: float) -> dict:
    """Partea k → pragul ales pe celelalte părți (validare încrucișată, partea = (nr − 1) % PARTI)."""
    return {k: _prag_minim([p for p in real if (p[1] - 1) % PARTI != k], prec_min) for k in range(PARTI)}


def _bootstrap(real, u_a, u_b, n: int = 2000, seed: int = 20261211) -> dict:
    """Diferența (b − a) de acoperire și de precizie pe perechile reale, bootstrap pe perechi; interval 95%."""
    import numpy as np
    ok = [i for i, p in enumerate(real) if p[4] != "I"]
    pos = np.array([real[i][4] in ("D", "C") for i in ok])
    a = np.array([bool(u_a[i]) for i in ok])
    b = np.array([bool(u_b[i]) for i in ok])
    rng = np.random.default_rng(seed)
    da, dp = [], []
    for _ in range(n):
        s = rng.integers(0, len(ok), len(ok))
        P, A, B = pos[s], a[s], b[s]
        if P.sum() == 0 or A.sum() == 0 or B.sum() == 0:
            continue
        da.append((B & P).sum() / P.sum() - (A & P).sum() / P.sum())
        dp.append((B & P).sum() / B.sum() - (A & P).sum() / A.sum())
    q = lambda x: [round(float(np.percentile(x, 2.5)), 3), round(float(np.percentile(x, 97.5)), 3)] if x else None
    return {"delta_acoperire_i95": q(da), "delta_precizie_i95": q(dp), "esantioane": len(da)}


def examen(rez: dict) -> dict:
    """Examenul MiniLM pe lot, din similaritățile lucrării. Funcțiile de unire se aplică pe aceleași perechi și se notează
    cu `stiri_lot._scor` (aceleași definiții ca reperul din rularea 32)."""
    from . import stiri_lot as L
    from .stiri_stare import contrazic
    from .news import categorize
    real, sint = _perechi(rez)
    if not real:
        return {"versiune": VERSIUNE, "stare": "fara_similaritati", "eroare": rez.get("eroare")}
    pv = _praguri_vi(real, PRECIZIE_REPER)
    prag_tot = _prag_minim(real, PRECIZIE_REPER)       # pentru coloana sintetică (separată de perechile reale)

    def t_real(p):
        return pv[(p[1] - 1) % PARTI]

    def t_sint(p):
        return prag_tot
    reguli = {
        "actual": lambda p, t: L.uneste_actual(p[2], p[3]),
        "stare": lambda p, t: L.uneste_stare(p[2], p[3]),
        "minilm_vi": lambda p, t: p[5] >= t(p),
        "minilm_vi+stare": lambda p, t: p[5] >= t(p) and not contrazic(p[2], p[3]),
        "actual_sau_minilm_vi+stare": lambda p, t: (L.uneste_actual(p[2], p[3]) or p[5] >= t(p)) and not contrazic(p[2], p[3]),
        "minilm_vi+stare+categorie": lambda p, t: p[5] >= t(p) and not contrazic(p[2], p[3])
        and categorize(p[2]) == categorize(p[3]),
        "minilm_080": lambda p, t: p[5] >= PRAG_APRIORI,
        "minilm_080+stare": lambda p, t: p[5] >= PRAG_APRIORI and not contrazic(p[2], p[3]),
    }
    metode, unite = {}, {}
    for nume, f in reguli.items():
        ur = [bool(f(p, t_real)) for p in real]
        us = [bool(f(p, t_sint)) for p in sint]
        unite[nume] = ur
        metode[nume] = {"real": _scor_u([p[4] for p in real], ur), "sintetic": _scor_u([p[4] for p in sint], us)}
    curba = []
    for t100 in range(50, 96):
        t = t100 / 100
        s = _scor_u([p[4] for p in real], [p[5] >= t for p in real])
        k = sum(1 for p in sint if p[4] == "K" and p[5] >= t)
        curba.append({"prag": t, "precizie": s["precizie"], "acoperire": s["acoperire"], "unite_gresit": s["unite_gresit"],
                      "contradictii_unite": k})
    pe_clasa = {}
    for c in "DCAKI":
        x = sorted(p[5] for p in real + sint if p[4] == c)
        if x:
            pe_clasa[c] = {"n": len(x), "min": round(x[0], 3), "mediana": round(x[len(x) // 2], 3), "max": round(x[-1], 3)}
    ratate = [{"nr": p[1], "clasa": p[4], "sim": round(p[5], 3), "a": p[2][:90], "b": p[3][:90]}
              for p, u in zip(real, unite["minilm_vi+stare"]) if p[4] in ("D", "C") and not u]
    gresite = [{"nr": p[1], "clasa": p[4], "sim": round(p[5], 3), "a": p[2][:90], "b": p[3][:90]}
               for p, u in zip(real, unite["minilm_vi+stare"]) if p[4] in ("A", "K") and u]
    castigate = [{"nr": p[1], "clasa": p[4], "sim": round(p[5], 3), "a": p[2][:90], "b": p[3][:90]}
                 for p, u, v in zip(real, unite["minilm_vi+stare"], unite["actual"]) if p[4] in ("D", "C") and u and not v]
    m = metode["minilm_vi+stare"]
    bate = bool(m["real"]["acoperire"] is not None and m["real"]["precizie"] is not None
                and m["real"]["acoperire"] > ACOPERIRE_REPER and m["real"]["precizie"] >= PRECIZIE_REPER
                and m["sintetic"]["contradictii_unite"] <= CONTRADICTII_REPER)
    return {"versiune": VERSIUNE, "stare": "calculat", "calculat_la": int(time.time() * 1000),
            "model": rez.get("model"), "revizie": rez.get("revizie_gasita") or rez.get("revizie_ceruta"),
            "fisier_onnx": rez.get("fisier_onnx"), "sha256_onnx": rez.get("sha256_onnx"), "in_manifest": rez.get("in_manifest"),
            "titluri_pe_s": rez.get("titluri_pe_s"), "amprenta_lot": rez.get("amprenta_lot"),
            "lot": {"real": len(real), "sintetic": len(sint)},
            "reper": {"precizie": PRECIZIE_REPER, "acoperire": ACOPERIRE_REPER, "contradictii_unite": CONTRADICTII_REPER},
            "praguri_vi": {str(k): round(v, 4) for k, v in pv.items()}, "prag_sintetic": round(prag_tot, 4),
            "metode": metode, "curba": curba, "sim_pe_clasa": pe_clasa,
            "bootstrap_minilm_vi+stare_vs_actual": _bootstrap(real, unite["actual"], unite["minilm_vi+stare"]),
            "castigate_fata_de_actual": castigate[:40], "ratate": ratate[:40], "unite_gresit": gresite[:40],
            "verdict": "MiniLM + stare BATE reperul" if bate else "MiniLM + stare NU bate reperul",
            "bate_reperul": bate, "statut": "provizoriu (un singur etichetator)", "influenta_pe_ordine": 0}


# ---------------------------------------------------------------- examenul cu trei etichetatori (rularea 35)
def examen_3et(rez: dict) -> dict:
    """Același lot și aceleași similarități, cu clasele fiecărui etichetator (1, 2, 3) și ale majorității (`stiri_lot`).
    Pe fiecare etichetare, pragul MiniLM e ales tot în afara foii, cu precizia minimă = precizia regulii actuale pe acea
    etichetare (reperul se mută odată cu etichetele). Verdictul MiniLM + stare (aceeași regulă ca în rularea 34, față
    de reperul acelei etichetări) se dă pe majoritate; „uniunea 0,80” = (actual SAU MiniLM ≥ 0,80) + stare, pragul fixat
    înaintea lotului (05:47), dar combinația aleasă DUPĂ ce s-au văzut similaritățile (rularea 34): aici e numai o probă
    de robustețe pe etichete noi; proba adevărată e lotul 2 (`stiri_lot2`, preînregistrat)."""
    from . import stiri_lot as L
    from .stiri_stare import contrazic
    real1, sint = _perechi(rez)
    if not real1:
        return {"versiune": VERSIUNE_3ET, "stare": "fara_similaritati", "eroare": rez.get("eroare")}
    contra = {p[0]: bool(contrazic(p[2], p[3])) for p in real1 + sint}
    act = {p[0]: bool(L.uneste_actual(p[2], p[3])) for p in real1 + sint}
    pe = {}
    for cine in L.ETICHETATORI:
        et = L.etichete(cine)
        real = [(p[0], p[1], p[2], p[3], et[p[1]], p[5]) for p in real1]
        cl = [p[4] for p in real]
        s_act = _scor_u(cl, [act[p[0]] for p in real])
        prec = s_act["precizie"] or PRECIZIE_REPER
        pv = _praguri_vi(real, prec)
        pt = _prag_minim(real, prec)
        reg = {
            "actual": lambda p, t: act[p[0]],
            "stare": lambda p, t: act[p[0]] and not contra[p[0]],
            "minilm_vi+stare": lambda p, t: p[5] >= t and not contra[p[0]],
            "uniune_vi+stare": lambda p, t: (act[p[0]] or p[5] >= t) and not contra[p[0]],
            "minilm_080+stare": lambda p, t: p[5] >= PRAG_APRIORI and not contra[p[0]],
            "uniune_080+stare": lambda p, t: (act[p[0]] or p[5] >= PRAG_APRIORI) and not contra[p[0]],
        }
        met, un = {}, {}
        for nume, f in reg.items():
            ur = [bool(f(p, pv[(p[1] - 1) % PARTI])) for p in real]
            us = [bool(f(p, pt)) for p in sint]
            un[nume] = ur
            met[nume] = {"real": _scor_u(cl, ur), "sintetic": _scor_u([p[4] for p in sint], us)}
        m, a = met["minilm_vi+stare"], met["actual"]
        bate = bool(m["real"]["acoperire"] is not None and a["real"]["acoperire"] is not None
                    and m["real"]["acoperire"] > a["real"]["acoperire"] and m["real"]["precizie"] >= a["real"]["precizie"]
                    and m["sintetic"]["contradictii_unite"] <= CONTRADICTII_REPER)
        pe[cine] = {"reper": {"precizie": a["real"]["precizie"], "acoperire": a["real"]["acoperire"]},
                    "praguri_vi": {str(k): round(v, 4) for k, v in pv.items()}, "metode": met,
                    "minilm_bate_reperul": bate,
                    "bootstrap_minilm_vi+stare_vs_actual": _bootstrap(real, un["actual"], un["minilm_vi+stare"]),
                    "bootstrap_uniune_080+stare_vs_actual": _bootstrap(real, un["actual"], un["uniune_080+stare"])}
    maj = pe["majoritate"]
    ac = L.acord()
    return {"versiune": VERSIUNE_3ET, "stare": "calculat", "calculat_la": int(time.time() * 1000),
            "amprenta_lot": rez.get("amprenta_lot"), "model": rez.get("model"), "sha256_onnx": rez.get("sha256_onnx"),
            "lot": {"real": len(real1), "sintetic": len(sint)}, "acord": ac, "pe_etichetator": pe,
            "verdict": "MiniLM + stare BATE reperul (majoritate)" if maj["minilm_bate_reperul"]
            else "MiniLM + stare NU bate reperul (majoritate)",
            "minilm_bate_pe": [c for c in L.ETICHETATORI if pe[c]["minilm_bate_reperul"]],
            "statut": f"3 etichetatori independenți (Claude, nu oameni), majoritate; Fleiss κ binar {ac['fleiss_binar']}",
            "influenta_pe_ordine": 0}


# ---------------------------------------------------------------- pasul din aplicație
def dosare(store) -> tuple:
    """(rad lucrări, rapoarte) pentru baza reală a aplicației (D:\\AITrading\\date\\memorie.db); None pentru orice altă
    bază (testele lucrează pe baze temporare și nu trebuie să pună lucrări pe stație)."""
    p = Path(getattr(store, "path", "") or "").resolve()
    proiect = Path(__file__).resolve().parents[1]
    if p.name != "memorie.db" or p.parent.name != "date" or p.parent.parent != proiect:
        return None, None
    from .company import lucrari
    return lucrari.radacina(), proiect / "rapoarte"


def pas(store=None, rad: Path | None = None, rapoarte: Path | None = None, acum: float | None = None,
        fortat: bool = False) -> dict:
    """Din ciclul știrilor (cel mult o dată la PAS_S): pune lucrarea dacă lipsește; când similaritățile sunt gata,
    calculează examenul o dată (sau când lipsește / e de altă versiune) și îl scrie în rapoarte."""
    acum = time.time() if acum is None else acum
    if not fortat and acum - _ultim["t"] < PAS_S:
        return {"stare": "asteapta"}
    _ultim["t"] = acum
    if rad is None or rapoarte is None:
        rad, rapoarte = dosare(store)
        if rad is None:
            return {"stare": "nu_e_baza_aplicatiei"}
    rad, rapoarte = Path(rad), Path(rapoarte)
    if not rad.parent.exists():
        return {"stare": "fara_dosar_lucru"}
    st = _pas_lot1(rad, rapoarte, acum)
    try:  # (rularea 35) lotul 2: construit din titlurile de după lotul 1, etichetat orb, examen preînregistrat
        from . import stiri_lot2
        st["lot2"] = stiri_lot2.pas(store, rad, rapoarte, acum)
    except Exception as e:                              # noqa: BLE001
        st["lot2"] = {"stare": "eroare", "eroare": repr(e)[:200]}
    try:  # (rularea 40) 07 §2.3: extracția Qwen pe lotul etichetat orb al titlurilor lotului 2, față de reguli
        from . import stiri_extragere
        st["extragere"] = stiri_extragere.pas(store, rad, rapoarte, acum)
    except Exception as e:                              # noqa: BLE001
        st["extragere"] = {"stare": "eroare", "eroare": repr(e)[:200]}
    try:  # (rularea 41) 07 §2.3: evenimentul și starea din extracția Qwen, pe etichete oarbe, față de reguli
        from . import stiri_extragere_ev
        st["extragere_ev"] = stiri_extragere_ev.pas(store, rad, rapoarte, acum)
    except Exception as e:                              # noqa: BLE001
        st["extragere_ev"] = {"stare": "eroare", "eroare": repr(e)[:200]}
    return st


def _pas_lot1(rad: Path, rapoarte: Path, acum: float) -> dict:
    rez = _citeste(rapoarte / REZULTAT_NUME)
    date = date_lot()
    if not (rez.get("amprenta_lot") == date["amprenta_lot"] and rez.get("perechi")):
        st = pune_lucrarea(rad, rapoarte, acum)
        if rez.get("eroare") and rez.get("amprenta_lot") == date["amprenta_lot"]:
            st["eroare_lucrare"] = rez.get("eroare")
        return st
    ex = _citeste(rapoarte / EXAMEN_NUME)
    if ex.get("versiune") == VERSIUNE and ex.get("amprenta_lot") == date["amprenta_lot"] and ex.get("stare") == "calculat":
        out = {"stare": "examen_gata", "verdict": ex.get("verdict")}
    else:
        ex = examen(rez)
        _scrie(rapoarte / EXAMEN_NUME, ex)
        out = {"stare": "examen_scris", "verdict": ex.get("verdict")}
    e3 = _citeste(rapoarte / EXAMEN3_NUME)
    if e3.get("versiune") == VERSIUNE_3ET and e3.get("amprenta_lot") == date["amprenta_lot"] and e3.get("stare") == "calculat":
        out["examen_3et"] = "gata"
    else:
        e3 = examen_3et(rez)
        _scrie(rapoarte / EXAMEN3_NUME, e3)
        out["examen_3et"] = "scris"
    out["verdict_3et"] = e3.get("verdict")
    return out
