"""ASTRA 02 secț. 5 d–e — instrucțiunea versionată, schema strictă și validarea independentă a răspunsului.

Răspunsul lui Astra e DATE, nu comenzi: nu se execută nimic din el (nici cod, nici SQL, nici configurare). Se acceptă numai
acțiuni, ID-uri de probe, condiții și birouri din registrul local; orice ambiguitate respinge lotul.
Astra nu stabilește volumul, levierul, riscul, prețul de umplere sau regulile de ieșire.
"""
from __future__ import annotations

from datetime import datetime, timezone

INSTRUCTIUNE_VERSIUNE = "astra-instr-2"        # 2: numai numele aplicației (Pascal); nicio întrebare nu fusese trimisă până atunci
INSTRUCTIUNE = ("Ești analistul portofoliului virtual Pascal. Folosește numai probele primite pentru fiecare caz. "
                "Evaluează separat ipoteza de creștere, ipoteza de scădere și opțiunea de a păstra numerar. Caută semnale redundante, "
                "expunerea comună la BTC, lipsuri de lichiditate și situații în care costurile pot consuma avantajul. Alege o acțiune permisă. "
                "Indică probele decisive, cel mai puternic contraargument și condiția observabilă care ar invalida alegerea. "
                "Când nu ai o bază suficientă, abține-te. Returnează numai structura cerută, cu explicații scurte în română. "
                "Nu inventa date, surse sau prețuri.")
SCHEMA_VERSIUNE = "astra-schema-1"

ACTIUNI = ("LONG_SIM", "SHORT_SIM", "ASTEAPTA", "REFUZA")
# coduri atribuite de sistem, nu de Astra
CODURI_SISTEM = ("INDISPONIBIL", "NESELECTAT", "EXPIRAT", "VETO_RISC", "DATE_INSUFICIENTE")

# condiții observabile pe care aplicația le poate verifica singură (pentru ASTEAPTA și pentru invalidare)
CONDITII = {
    "r5_devine_pozitiv": "randamentul pe 5 minute trece peste 0",
    "r5_devine_negativ": "randamentul pe 5 minute trece sub 0",
    "btc_r15_pozitiv": "BTC crește în ultimele 15 minute",
    "btc_r15_negativ": "BTC scade în ultimele 15 minute",
    "spread_sub_5pb": "spreadul scade sub 5 pb",
    "spread_peste_20pb": "spreadul urcă peste 20 pb",
    "pret_sub_q10": "prețul coboară sub cuantila 10 a prognozei",
    "pret_peste_q90": "prețul urcă peste cuantila 90 a prognozei",
    "miscare_contra_30pb": "prețul merge 30 pb împotriva poziției",
}
BIROURI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")
LUNGIME_TEXT = 400
MAX_LIPSURI = 40                                  # 19 trăsături + 10 ieșiri + prag + cost + 8 voci = 39 probe pe caz


def schema(snapshot_id: str, case_ids: list[str], evidence_ids: list[str]) -> dict:
    """Schema JSON strictă pentru lotul acesta (Structured Outputs: toate câmpurile obligatorii, fără proprietăți suplimentare)."""
    nul_sau = lambda vals: {"type": ["string", "null"], "enum": list(vals) + [None]}   # noqa: E731
    elem = {"type": "object", "additionalProperties": False,
            "properties": {
                "case_id": {"type": "string", "enum": list(case_ids)},
                "snapshot_id": {"type": "string", "enum": [snapshot_id]},
                "horizon_min": {"type": "integer", "enum": [60]},
                "action": {"type": "string", "enum": list(ACTIUNI)},
                "evidence_ids": {"type": "array", "items": {"type": "string", "enum": list(evidence_ids)}},
                "argument_scurt": {"type": "string"},
                "contraargument": {"type": ["string", "null"]},
                "date_lipsa": {"type": "array", "items": {"type": "string"}},
                "condition_id": nul_sau(CONDITII),
                "actiune_la_confirmare": nul_sau(("LONG_SIM", "SHORT_SIM")),
                "invalidation_id": nul_sau(CONDITII),
                "valid_until_utc": {"type": ["string", "null"]},
                "birou_destinatar": nul_sau(BIROURI)},
            "required": ["case_id", "snapshot_id", "horizon_min", "action", "evidence_ids", "argument_scurt", "contraargument", "date_lipsa",
                         "condition_id", "actiune_la_confirmare", "invalidation_id", "valid_until_utc", "birou_destinatar"]}
    return {"type": "object", "additionalProperties": False,
            "properties": {"snapshot_id": {"type": "string", "enum": [snapshot_id]}, "raspunsuri": {"type": "array", "items": elem}},
            "required": ["snapshot_id", "raspunsuri"]}


def _ora(s) -> float | None:
    if not isinstance(s, str): return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None: return None
    return d.astimezone(timezone.utc).timestamp()


CHEI = set(schema("x", ["C1"], ["C1.a"])["properties"]["raspunsuri"]["items"]["properties"])


def valideaza(dosar: dict, snapshot_id: str, raspuns, primit_la: float) -> dict:
    """Validare independentă de schemă (care poate fi ocolită de un furnizor greșit sau de un text trunchiat).
    {lot_ok, motiv_lot, decizii: {case_id: {valid, actiune, motiv, corp}}}. Lot respins → toate cazurile INDISPONIBIL."""
    cazuri = {c["case_id"]: c for c in dosar.get("cazuri", [])}
    dov = {cid: {d["id"] for d in c["dovezi"]} for cid, c in cazuri.items()}
    E = int(dosar.get("ora_decizie_utc", 0)); termen = E + 3600

    def lot(motiv):
        return {"lot_ok": False, "motiv_lot": motiv,
                "decizii": {cid: {"valid": False, "actiune": "INDISPONIBIL", "motiv": "lot respins: " + motiv, "corp": None} for cid in cazuri}}
    if not isinstance(raspuns, dict) or set(raspuns) != {"snapshot_id", "raspunsuri"}: return lot("structură neașteptată")
    if raspuns.get("snapshot_id") != snapshot_id: return lot("alt instantaneu decât cel trimis")
    lst = raspuns.get("raspunsuri")
    if not isinstance(lst, list): return lot("lista de răspunsuri lipsește")
    ids = [x.get("case_id") if isinstance(x, dict) else None for x in lst]
    if len(ids) != len(set(ids)): return lot("caz dublat")
    if set(ids) != set(cazuri): return lot(f"acoperire greșită: lipsă {sorted(set(cazuri) - set(ids))}, în plus {sorted(set(ids) - set(cazuri), key=str)}")
    if primit_la > termen: return lot("răspuns sosit după termenul cohortei")
    out = {}
    for x in lst:
        cid = x["case_id"]; erori = []
        if set(x) != CHEI: erori.append("câmpuri lipsă sau în plus")
        a = x.get("action")
        if a not in ACTIUNI: erori.append("acțiune nepermisă")
        if x.get("snapshot_id") != snapshot_id: erori.append("alt instantaneu")
        if x.get("horizon_min") != 60: erori.append("alt orizont decât 60 de minute")
        ev = x.get("evidence_ids")
        if not isinstance(ev, list) or not ev or len(ev) != len(set(ev)) or any(e not in dov[cid] for e in ev):
            erori.append("probe inexistente, din alt caz, dublate sau lipsă")
        for k in ("argument_scurt", "contraargument"):
            v = x.get(k)
            if v is not None and (not isinstance(v, str) or len(v) > LUNGIME_TEXT): erori.append(f"{k} prea lung sau greșit")
        if not isinstance(x.get("argument_scurt"), str) or not x["argument_scurt"].strip(): erori.append("argument lipsă")
        dl = x.get("date_lipsa")
        if not isinstance(dl, list) or len(dl) > MAX_LIPSURI or any(not isinstance(s, str) or len(s) > 80 for s in dl): erori.append("date_lipsa greșit")
        for k in ("condition_id", "invalidation_id"):
            if x.get(k) is not None and x[k] not in CONDITII: erori.append(f"{k} necunoscut")
        if x.get("birou_destinatar") is not None and x["birou_destinatar"] not in BIROURI: erori.append("birou necunoscut")
        vu = x.get("valid_until_utc"); t_vu = _ora(vu) if vu is not None else None
        if vu is not None and (t_vu is None or t_vu <= primit_la or t_vu > termen): erori.append("valabilitate în afara ferestrei (după primire, până la termenul cohortei)")
        if a == "ASTEAPTA":
            if x.get("condition_id") is None or x.get("actiune_la_confirmare") not in ("LONG_SIM", "SHORT_SIM") or vu is None:
                erori.append("ASTEAPTA cere condiție, direcție și valabilitate")
        elif x.get("actiune_la_confirmare") is not None:
            erori.append("direcție condiționată fără ASTEAPTA")
        if a in ("LONG_SIM", "SHORT_SIM") and x.get("invalidation_id") is None: erori.append("poziție fără condiție de invalidare")
        out[cid] = {"valid": not erori, "actiune": a if not erori else "INDISPONIBIL", "motiv": "; ".join(erori) or None, "corp": x}
    return {"lot_ok": True, "motiv_lot": None, "decizii": out}
