"""Lucrarea 2 (mandatul 07 §2.1): MiniLM (sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, Apache-2.0) — descărcat O
SINGURĂ DATĂ, la o revizie fixată, cu sumele de control în manifest; apoi proba: viteza pe titlurile reale ale aplicației,
testul negației („ETF aprobat” / „ETF neaprobat”) și comparația cu gruparea actuală (stiri_poveste). Numai citire din aplicație."""
import importlib.util
import json
import os
import time
from pathlib import Path

import numpy as np
from huggingface_hub import HfApi, hf_hub_download

from _comun import MODELE, PROIECT, log, manifest_pune, rezultat, sha256, titluri

REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEST = MODELE / "minilm"
FISIERE = ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "modules.json",
           "sentence_bert_config.json", "1_Pooling/config.json", "README.md", "onnx/model.onnx"]

# 1. descărcarea, o singură dată (revizia fixată în manifest; a doua rulare refolosește fișierele)
man_p = MODELE / "manifest_modele.json"
man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {}
if "minilm" in man and all((DEST / f).exists() for f in man["minilm"]["fisiere"]):
    rev = man["minilm"]["revizie"]
    log("MiniLM deja descărcat, revizia", rev)
else:
    info = HfApi().model_info(REPO, files_metadata=False)
    rev = info.sha
    lic = getattr(getattr(info, "card_data", None), "license", None)
    nume = {s.rfilename for s in (info.siblings or [])}
    log("revizia", rev, "licența", lic, "fișiere în depozit:", len(nume))
    if "onnx/model.onnx" not in nume:
        raise SystemExit("depozitul nu are onnx/model.onnx — e nevoie de varianta PyTorch (pas separat)")
    t0 = time.time()
    for f in FISIERE:
        if f in nume:
            hf_hub_download(REPO, f, revision=rev, local_dir=str(DEST))
    sume = {f: sha256(DEST / f) for f in FISIERE if (DEST / f).exists()}
    manifest_pune("minilm", {"depozit": REPO, "revizie": rev, "licenta": lic, "fisiere": list(sume), "sha256": sume,
                             "octeti": sum((DEST / f).stat().st_size for f in sume), "descarcat_in_s": round(time.time() - t0, 1)})
    log("descărcat în", round(time.time() - t0, 1), "s")

# 2. modelul, pe procesor, cu 4 fire (motorul aplicației are prioritate)
import onnxruntime as ort
from tokenizers import Tokenizer

tok = Tokenizer.from_file(str(DEST / "tokenizer.json"))
tok.enable_truncation(max_length=128)
tok.enable_padding()
so = ort.SessionOptions()
so.intra_op_num_threads = 4
so.inter_op_num_threads = 1
t0 = time.time()
ses = ort.InferenceSession(str(DEST / "onnx" / "model.onnx"), so, providers=["CPUExecutionProvider"])
t_incarcare = time.time() - t0
intrari = [i.name for i in ses.get_inputs()]


def vect(texte, lot=64):
    out = []
    for i in range(0, len(texte), lot):
        enc = tok.encode_batch(texte[i:i + lot])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        m = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": m}
        if "token_type_ids" in intrari:
            feed["token_type_ids"] = np.zeros_like(ids)
        h = ses.run(None, feed)[0]                      # (lot, tokeni, 384)
        v = (h * m[..., None]).sum(1) / np.maximum(m.sum(1, keepdims=True), 1)   # media pe tokenii reali (pooling-ul modelului)
        out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
    return np.vstack(out)


# 3. testul negației și al cifrelor: perechi construite, cu eticheta știută dinainte (nu e lotul independent de 200)
PERECHI = [
    ("SEC approves spot Solana ETF", "SEC approves first spot Solana exchange-traded fund", "aceeasi"),
    ("SEC approves spot Solana ETF", "SEC rejects spot Solana ETF", "diferit_negatie"),
    ("SEC approves spot Solana ETF", "SEC has not approved a spot Solana ETF, agency says", "diferit_negatie"),
    ("SEC approves spot Solana ETF", "SEC delays decision on spot Solana ETF", "diferit"),
    ("Binance lists PEPE perpetual futures", "Binance to delist PEPE perpetual futures", "diferit_negatie"),
    ("Coinbase confirms hack, 10,000 users affected", "Coinbase denies reports of a hack", "diferit_negatie"),
    ("Coinbase confirms hack, 10,000 users affected", "Coinbase says 10,000 customers hit by data breach", "aceeasi"),
    ("Tether mints $1 billion USDT", "Tether mints $100 million USDT", "diferit_cifra"),
    ("Fed cuts rates by 25 basis points", "Fed holds rates steady", "diferit_negatie"),
    ("Fed cuts rates by 25 basis points", "Federal Reserve lowers interest rates by a quarter point", "aceeasi"),
    ("Nvidia beats earnings expectations", "Nvidia misses earnings expectations", "diferit_negatie"),
    ("Ethereum upgrade goes live on mainnet", "Ethereum upgrade postponed", "diferit_negatie"),
    ("SEC aprobă ETF-ul spot pe Solana", "SEC approves spot Solana ETF", "aceeasi"),
    ("SEC nu aprobă ETF-ul spot pe Solana", "SEC approves spot Solana ETF", "diferit_negatie"),
]
va = vect([a for a, _, _ in PERECHI])
vb = vect([b for _, b, _ in PERECHI])
sim = (va * vb).sum(1)
perechi = [{"a": a, "b": b, "eticheta": e, "cos": round(float(s), 4)} for (a, b, e), s in zip(PERECHI, sim)]
aceeasi = [p["cos"] for p in perechi if p["eticheta"] == "aceeasi"]
negatii = [p["cos"] for p in perechi if p["eticheta"] == "diferit_negatie"]

# 4. viteza pe titlurile reale + comparația cu gruparea actuală (stiri_poveste, încărcat direct din proiect, fără pachetul aplicației)
rows = titluri(2000)
spec = importlib.util.spec_from_file_location("stiri_poveste", PROIECT / "pariuai" / "stiri_poveste.py")
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)
ids = [r[0] for r in rows]
ts = [int(r[1]) for r in rows]
tit = [r[2] for r in rows]
sym = [r[3] for r in rows]
t0 = time.time()
V = vect(tit)
t_vect = time.time() - t0
pov = sp.povesti(ids, ts, tit, sym)
# pentru fiecare articol: cel mai apropiat articol anterior din ultimele 24 h (numai trecutul, ca în timp real)
H24 = 24 * 3_600_000
acord = {"amandoua_unesc": 0, "numai_regula": 0, "numai_minilm": 0, "niciuna": 0}
exemple_minilm = []
exemple_regula = []
prag = 0.80
for i in range(len(rows)):
    j0 = i - 1
    best, bj = -1.0, None
    while j0 >= 0 and ts[i] - ts[j0] <= H24:
        c = float(V[i] @ V[j0])
        if c > best:
            best, bj = c, j0
        j0 -= 1
    regula = pov[i] != ids[i]
    mini = best >= prag
    k = ("amandoua_unesc" if regula and mini else "numai_regula" if regula else "numai_minilm" if mini else "niciuna")
    acord[k] += 1
    if k == "numai_minilm" and len(exemple_minilm) < 12:
        exemple_minilm.append({"cos": round(best, 3), "nou": tit[i][:120], "anterior": tit[bj][:120]})
    if k == "numai_regula" and len(exemple_regula) < 12:
        exemple_regula.append({"nou": tit[i][:120], "poveste": pov[i]})

try:
    import psutil  # noqa: F401
    ram = psutil.Process().memory_info().rss / 2**20
except Exception:
    ram = None
rezultat("minilm", {
    "model": REPO, "revizie": rev, "dispozitiv": "procesor (onnxruntime, 4 fire)", "incarcare_s": round(t_incarcare, 2),
    "titluri": len(tit), "vectorizare_s": round(t_vect, 2), "titluri_pe_secunda": round(len(tit) / max(t_vect, 1e-9), 1),
    "ram_mb": ram,
    "test_negatie": {"perechi": perechi, "cos_aceeasi_min": min(aceeasi), "cos_negatie_max": max(negatii),
                     "separabil_numai_cu_similaritate": min(aceeasi) > max(negatii),
                     "concluzie": ("similaritatea singură NU separă negațiile: e nevoie de o regulă explicită de negare / extragere de fapt"
                                   if min(aceeasi) <= max(negatii) else "pe aceste perechi similaritatea separă, dar lotul e mic și construit")},
    "comparatie_cu_regula": {"prag_cos": prag, "fereastra_h": 24, "numarare": acord,
                             "exemple_unite_numai_de_minilm": exemple_minilm, "exemple_unite_numai_de_regula": exemple_regula,
                             "statut": "provizoriu: fără lotul de 200 de perechi etichetate independent (mandatul 07 §5)"},
})
log("gata MiniLM")
