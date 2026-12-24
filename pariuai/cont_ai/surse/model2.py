"""Modelul zilnic 2 (MODEL2): în fiecare noapte ordonează cele mai lichide 100 de piețe Kraken după câștigul net calculat pe 7 zile, neutru față de piață. Regula e în model2_semnal.py, neschimbată (agentul MODEL2); datele, trăsăturile și modelul lunii le pregătește ..m2."""
from . import model2_semnal as S
from ..regula import numar


def model2(date, zi, carte):
    q = date.get("model2") or {"eroare": "lipsesc datele modelului"}
    if "eroare" in q:
        raise ValueError(q["eroare"])
    w, st = S.calculeaza({"spread": q["spread"]}, q["ziua"], dict(carte["ponderi"]), q["model"], q=q["q"])
    if "motiv" in st or st["piete"] < q["piete_min"]:
        raise ValueError(st.get("motiv") or f"numai {st['piete']} piețe Kraken cu date")
    tinute = {s: v for s, v in carte["ponderi"].items() if s not in w and s in q["q"]["fara"] and s in date["cotate"]}; w = {**w, **tinute}      # o bară lipsă azi nu închide poziția
    z = sorted(st["scor"], key=lambda s: (-st["scor"][s], s)); loc, n = {s: i + 1 for i, s in enumerate(z)}, len(z)

    def text(s):
        if s in tinute:
            return "Lipsește bara de ieri; poziția rămâne neschimbată."
        if s not in loc:
            return "A ieșit din lista piețelor pe care le ordonează modelul."
        x = st["scor"][s]; c = f"Locul {loc[s]} din {n} în clasamentul pe 7 zile (scor {numar(x, 1, True)})"
        if s not in w:
            return f"{c}: nu mai e destul de departe de mijloc."
        if w[s] * x < 0:
            return f"{c}: {'LONG' if w[s] > 0 else 'SHORT'} ca să anuleze mișcarea întregii piețe."
        return f"{c}: {'se așteaptă să bată restul pieței, deci LONG' if w[s] > 0 else 'se așteaptă să rămână în urma pieței, deci SHORT'}."
    return {"fel": "tinta", "ponderi": w, "pastrate": carte["ponderi"], "motive": {s: text(s) for s in set(w) | set(carte["ponderi"])}, "note": {"model": q["luna_model"], "piete": st["piete"], "mutat": round(st["mutat"], 4), "expunere": round(st["expunere"], 3), "beta_btc": round(st["beta_btc"], 4)}}


SURSE = {"model2": model2}
