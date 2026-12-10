"""[CONT] P0.6 — Schema datelor: fiecare tabel din `memorie.db`, fiecare coloană, unitatea ei, cine scrie și
interogările standard ale studiului orar. O singură sursă: din `TABELE` și `INTEROGARI` se generează `SCHEMA_DATE.md`
(`genereaza_md()`) și tot din ele verifică controlul C11 baza reală, la fiecare bară (`verifica()`).

C11 (în `contabilitate_controale`) raportează, doar citind:
  - tabelele și coloanele din bază care nu sunt documentate aici (un culoar a adăugat ceva fără să-l descrie);
  - coloanele documentate care au dispărut din bază (o redenumire care strică interogările altora);
  - unitatea de timp: o coloană documentată în ms care primește secunde (sau invers) ori o zi care nu e AAAA-LL-ZZ;
  - interogările standard care nu se mai compilează (EXPLAIN QUERY PLAN, fără să citească datele).
Un tabel documentat care lipsește din bază nu e excepție: unele tabele se creează abia la primul lor rând.

De ce (10.12): baza are 44 de tabele și 365 de coloane, scrise de 17 module din cinci culoare, fără nicio descriere;
în aceeași dimineață au apărut încă 8 (`comp_*`, `levier_*`, `lab_univers`), descrise și ele aici.
Timpul e în milisecunde în 43 de coloane și în secunde în 6 (`equity.ts`, `log.ts`, `models.ts`, `lab_incercari.ts`,
`lab_strategii.adaugat`, `studiu_piete.adaugat`); `trades.side` e text, `lab_tranzactii.side` e ±1; `trades.pnl` nu
are comisionul de intrare și fundingul (netul e în `jurnal_contabil`). Fiecare din ele a produs deja o eroare de studiu.
"""
import re
import sqlite3

# unitățile folosite mai jos
UNITATI = {
    "ms": "milisecunde de la 1.1.1970 UTC (epoch ms)",
    "s": "secunde de la 1.1.1970 UTC (epoch s)",
    "zi": "text AAAA-LL-ZZ, ziua UTC",
    "USD": "dolari (numerarul simulării sau al laboratorului)",
    "fracție": "0,01 = 1% (randament, spread relativ la mijloc, rată)",
    "pb": "puncte de bază: 1 pb = 0,01% = 0,0001",
    "preț": "prețul pieței, în moneda de cotare (USD)",
    "unități": "cantitate din activul de bază (contracte de 1 unitate pe Kraken Futures)",
    "-1..1": "semnal sau ton, negativ = scădere / rău",
    "±1": "latura: +1 LONG, -1 SHORT (0 = fără latură)",
    "0/1": "boolean",
    "nr": "număr întreg (numărătoare)",
    "text": "text liber",
    "json": "text JSON",
    "ore": "ore",
    "bare": "bare orare de 1 h",
    "simbol": "piața, în forma ccxt: BTC/USD:USD (perpetual Kraken) sau tickerul sursei (Yahoo, FRED)",
}
UNITATI_TIMP = {"ms": (1.0e12, 4.1e12), "s": (1.0e9, 4.1e9)}   # 2001…2100, ca să prindă confuzia ms ↔ s
RE_ZI = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ESANTION = 50


def _t(culoar, scrie, regim, cheie, scop, coloane, nota=""):
    return {"culoar": culoar, "scrie": scrie, "regim": regim, "cheie": cheie, "scop": scop,
            "coloane": coloane, "nota": nota}


# regim: append-only (nimic nu se modifică), adaugă (INSERT), upsert (INSERT OR REPLACE / IGNORE),
# actualizează (UPDATE pe rânduri existente), păstrare N zile (DELETE periodic al rândurilor vechi)
TABELE = {
    # ---------------- contabilitate și control [CONT] ----------------
    "jurnal_contabil": _t(
        "CONT", "contabilitate.RegistruContabil (apelat din broker.PaperBroker)", "append-only (declanșatoare SQLite)",
        "id", "Registrul contabil: un rând pentru fiecare mișcare de numerar. Σ suma_usd pe mod = numerarul.",
        [("id", "nr", "numărul rândului (crescător)"),
         ("ts", "ms", "momentul mișcării"),
         ("mod", "text", "simulare / real"),
         ("simbol", "simbol", "piața (NULL la capital_initial, resetare)"),
         ("tip", "text", "capital_initial, comision_intrare, comision_iesire, pnl_realizat, finantare, acoperire_pnl, "
                         "acoperire_comision, acoperire_finantare, resetare, diferenta_neexplicata"),
         ("suma_usd", "USD", "cu semn: + intră în numerar, − iese"),
         ("trade_id", "nr", "trades.id (NULL la acoperire și capital)"),
         ("nota", "text", "explicație (reconstituire, corectură)")],
        "O corectură se scrie ca rând nou, niciodată UPDATE/DELETE."),
    "reconciliere": _t(
        "CONT", "contabilitate.RegistruContabil.reconciliaza (o dată pe bară)", "adaugă", "—",
        "Reconcilierea pe bară: 10.000 + Σ registru față de numerarul brokerului.",
        [("ts", "ms", "bara (începutul ei)"), ("mod", "text", "simulare / real"),
         ("sold_registru", "USD", "Σ jurnal_contabil.suma_usd pe mod"), ("numerar", "USD", "numerarul brokerului"),
         ("abatere", "USD", "numerar − sold_registru (toleranța 0,01)"), ("inregistrari", "nr", "rânduri în registru"),
         ("ok", "0/1", "1 = abatere ≤ 0,01 USD")]),
    "executii": _t(
        "CONT", "contabilitate.RegistruContabil.executie (din broker._executie)", "append-only (declanșatoare SQLite)",
        "—", "Fiecare execuție (intrare, adăugare, ieșire, acoperire) cu mijlocul cotației din acel moment.",
        [("ts", "ms", "momentul execuției"), ("mod", "text", "simulare / real"), ("simbol", "simbol", "piața"),
         ("trade_id", "nr", "trades.id (NULL la acoperire)"),
         ("faza", "text", "intrare / adaugare / iesire / acoperire"), ("sens", "±1", "+1 cumpărare, −1 vânzare"),
         ("cantitate", "unități", "cantitatea executată"), ("pret_ref", "preț", "ultimul preț (referința)"),
         ("mijloc", "preț", "(bid + ask) / 2 folosit la execuție"),
         ("sursa_mijloc", "text", "cotatie = bid/ask real; ref = lipsă cotație, mijloc = pret_ref (înainte de 9.12 17:57)"),
         ("pret_executie", "preț", "prețul plătit / primit"), ("spread", "fracție", "(ask − bid) / mijloc"),
         ("cost_usd", "USD", "costul față de mijloc: sens × (pret_executie − mijloc) × cantitate"),
         ("cost_model_usd", "USD", "același cost față de ultimul preț: sens × (pret_executie − pret_ref) × cantitate")],
        "De la V4 (10.12, 06:03 UTC) simularea execută la mijloc × (1 ± (spread/2 + 3 pb)): cost_usd = costul modelului, "
        "mereu ≥ 0, iar cost_model_usd poate fi negativ (ultimul preț în afara cotației: RAY 06:04, −1,57 USD). Înainte, "
        "umplerea pornea de la ultimul preț: cost_model_usd era costul modelului, iar cost_usd sărea (7 din 35 sub mijloc)."),
    "controale_test": _t(
        "CONT", "contabilitate_controale.TesterControale (după fiecare reconciliere)", "upsert (zi, control)",
        "zi, control", "Testarea controalelor C0–C11: rezultatul ultimei bare din fiecare zi.",
        [("zi", "zi", "ziua testului"), ("control", "text", "C0…C11"), ("ts", "ms", "momentul testului"),
         ("nume", "text", "numele controlului"), ("populatie", "nr", "elemente testate"),
         ("exceptii", "nr", "elemente în abatere"),
         ("rezultat", "text", "eficient / deficiență / deficiență de proiectare / fără populație / dezactivat de Cosmin "
                              "(demo) / netestat"),
         ("detalii", "json", "{detalii: [...], cifra: {...}}")]),
    # ---------------- tranzacționare (motor și broker) ----------------
    "trades": _t(
        "AI", "broker.PaperBroker (open / close / update_stop); store.SCHEMA", "adaugă + actualizează (închidere, stop)",
        "id", "Tranzacțiile contului (simulare sau real): una pe poziție.",
        [("id", "nr", "numărul tranzacției"), ("symbol", "simbol", "piața"), ("side", "text", "long / short (text!)"),
         ("size", "unități", "cantitatea"), ("leverage", "nr", "levierul declarat"), ("entry_ts", "ms", "intrarea"),
         ("entry", "preț", "prețul de intrare (cu spread și alunecare)"), ("stop", "preț", "stopul curent"),
         ("target", "preț", "ținta (de obicei NULL)"), ("exit_ts", "ms", "ieșirea (NULL = deschisă)"),
         ("exit", "preț", "prețul de ieșire"),
         ("pnl", "USD", "P&L la închidere, FĂRĂ comisionul de intrare și fără funding (netul: jurnal_contabil)"),
         ("reason", "text", "stop-loss / timp expirat / stop de protecție a profitului / …"),
         ("mode", "text", "simulare / real"), ("why", "text", "motivul intrării ([învățare] / peste prag, E_net, voci)")],
        "Netul pe tranzacție = Σ jurnal_contabil.suma_usd WHERE trade_id = id."),
    "equity": _t(
        "AI", "engine.Engine (o dată pe minut)", "upsert (ts, mode)", "ts, mode",
        "Capitalul contului (numerar + nerealizat) în timp.",
        [("ts", "s", "momentul (SECUNDE, nu ms)"), ("mode", "text", "simulare / real"),
         ("equity", "USD", "capitalul marcat la piață")],
        "ts e în secunde: la comparația cu ms se împarte la 1000."),
    "acoperire": _t(
        "AI", "broker.PaperBroker.hedge", "adaugă", "—", "Operațiile de acoperire BTC (beta × expunere).",
        [("ts", "ms", "momentul"), ("symbol", "simbol", "BTC/USD:USD"), ("delta", "unități", "schimbarea poziției, cu semn"),
         ("price", "preț", "prețul de execuție"), ("pnl", "USD", "P&L realizat de schimbare (rotunjit la cenți)"),
         ("fee", "USD", "comisionul (rotunjit la cenți)"), ("mode", "text", "simulare / real")],
        "Sumele exacte sunt în jurnal_contabil (acoperire_pnl, acoperire_comision)."),
    "intentii": _t(
        "AI", "exchange.Exchange.place_orders (doar bani reali)", "upsert", "id",
        "Ordinele trimise pe bursă (bani reali), cu id-ul clientului, ca să nu se trimită de două ori.",
        [("id", "text", "cliOrdId"), ("ts", "ms", "trimiterea"), ("symbol", "simbol", "piața"),
         ("side", "text", "buy / sell"), ("amount", "unități", "cantitatea"), ("type", "text", "market / stop"),
         ("price", "preț", "prețul stopului (NULL la market)"), ("status", "text", "răspunsul bursei"),
         ("info", "json", "răspunsul complet")],
        "Gol pe simulare (0 rânduri)."),
    "inregistrari": _t(
        "AI", "engine.Engine (la fiecare bară, toate piețele)", "upsert; păstrare 120 de zile", "ts, symbol",
        "Fotografia pieței la fiecare bară: preț, mark, spread, funding, interes deschis, volum.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("last", "preț", "ultimul preț"), ("mark", "preț", "prețul mark"),
         ("spread", "fracție", "(ask − bid) / mijloc"), ("funding", "fracție", "rata relativă de funding pe oră"),
         ("oi", "unități", "interesul deschis"), ("vol24", "USD", "volumul pe 24 h în moneda de cotare")]),
    "funding": _t(
        "AI", "engine.Engine (istoricul de funding Kraken)", "upsert", "symbol, ts", "Istoricul ratelor de funding.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "ora de funding"),
         ("rate", "fracție", "rata relativă pe oră (+ = LONG plătește)")]),
    "candles": _t(
        "AI", "store.Store.save_candles (engine)", "upsert", "symbol, ts", "Barele de 1 h ale piețelor Kraken Futures.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "începutul barei"), ("o", "preț", "deschidere"), ("h", "preț", "maxim"),
         ("l", "preț", "minim"), ("c", "preț", "închidere (ultima tranzacție, nu mijlocul)"), ("v", "unități", "volumul")]),
    "candles_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert; păstrare 45 de zile", "symbol, ts", "Bare de 1 minut.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "începutul barei"), ("o", "preț", "deschidere"), ("h", "preț", "maxim"),
         ("l", "preț", "minim"), ("c", "preț", "închidere"), ("v", "unități", "volumul")]),
    "spread_istoric": _t(
        "AI", "cost (profilul de spread Kraken analytics)", "upsert", "symbol, ts",
        "Cotațiile bid/ask orare: baza costului de execuție în studiu și laborator.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "ora"), ("bid", "preț", "cea mai bună cerere"),
         ("ask", "preț", "cea mai bună ofertă"), ("spread", "fracție", "(ask − bid) / mijloc; > 0,5 = eroare, sărit")]),
    "log": _t(
        "toate", "store.Store.log", "adaugă", "—", "Jurnalul aplicației (ce vede Cosmin în fereastră).",
        [("ts", "s", "momentul (SECUNDE)"), ("level", "text", "info / warn / error"), ("msg", "text", "mesajul")]),
    # ---------------- AI: voci, predicții, creier ----------------
    "predictions": _t(
        "AI", "brain.Brain (la fiecare bară); evaluare engine/brain", "adaugă + actualizează (evaluare); păstrare 60 de zile",
        "id", "Prezicerea fiecărei voci, pe fiecare piață și bară, apoi rezultatul real.",
        [("id", "nr", "numărul"), ("ts", "ms", "bara prezicerii"), ("symbol", "simbol", "piața"),
         ("voice", "text", "vocea (trend, revenire, relatii, stiri, maestri, ml, …, ansamblu_context)"),
         ("horizon", "bare", "orizontul (6)"), ("signal", "-1..1", "semnalul vocii"),
         ("expected", "fracție", "randamentul așteptat pe orizont"), ("price", "preț", "prețul la prezicere"),
         ("realized", "fracție", "randamentul realizat pe orizont (NULL până la evaluare)"),
         ("evaluated", "0/1", "1 = evaluată"), ("regime", "nr", "regimul pieței (0–3, −1 necunoscut)")]),
    "jurnal_ai": _t(
        "AI", "meta.MetaModel (la fiecare bară)", "upsert + actualizează (evaluare)", "ts, symbol",
        "Trăsăturile deciziei pe piață și bară (intrarea meta-modelului) și rezultatul.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("semnal", "-1..1", "semnalul final"),
         ("consens", "nr", "câte voci sunt de acord"), ("vol24", "fracție", "volatilitatea: abaterea randamentelor orare pe 24 h"),
         ("atr_pct", "fracție", "ATR(14) / preț"), ("spread", "fracție", "(ask − bid) / mijloc"),
         ("clasa_cod", "nr", "clasa activului (0 = crypto)"), ("regim", "nr", "regimul (0–3)"), ("ora", "nr", "ora UTC"),
         ("trend", "-1..1", "vocea trend"), ("revenire", "-1..1", "vocea revenire"), ("relatii", "-1..1", "vocea relații"),
         ("stiri", "-1..1", "vocea știri"), ("maestri", "-1..1", "vocea maeștri"), ("ml", "-1..1", "vocea ML"),
         ("kronos", "-1..1", "vocea Kronos (0 = neinstalat)"), ("istoric", "-1..1", "vocea istoric 15 ani"),
         ("price", "preț", "prețul la bară"), ("horizon", "bare", "orizontul"),
         ("realized", "fracție", "randamentul realizat"), ("evaluated", "0/1", "1 = evaluată")]),
    "jurnal_ai_tranzactii": _t(
        "AI", "brain (explicația fiecărei tranzacții închise)", "upsert", "trade_id",
        "De ce a câștigat / pierdut fiecare tranzacție: factor BTC, mișcarea proprie, știri, voci.",
        [("trade_id", "nr", "trades.id"), ("ts", "ms", "închiderea"), ("symbol", "simbol", "piața"),
         ("side", "text", "long / short"), ("invatare", "0/1", "1 = tranzacție de învățare"), ("ore", "ore", "durata"),
         ("miscare_pb", "pb", "mișcarea prețului pe latură"), ("sursa", "text", "mijloc / executie (de unde e măsurată mișcarea)"),
         ("btc_pb", "pb", "mișcarea BTC în aceeași fereastră"), ("beta", "nr", "beta față de BTC (336 h)"),
         ("factor_pb", "pb", "beta × BTC"), ("propriu_pb", "pb", "mișcarea − factor"),
         ("stiri_piata", "nr", "știri despre piață în fereastră"), ("stiri_macro", "nr", "știri macro în fereastră"),
         ("stire", "text", "cea mai importantă știre"), ("voci_corecte", "text", "voci cu latura corectă (listă)"),
         ("voci_gresite", "text", "voci cu latura greșită (listă)"), ("latura_corecta", "0/1", "1 = piața a mers pe latură"),
         ("pnl", "USD", "trades.pnl"), ("text", "text", "explicația pentru panou")]),
    "ponderi_decizie": _t(
        "AI", "brain (la fiecare bară)", "upsert; păstrare 60 de zile", "ts",
        "Ponderile vocilor folosite la decizia fiecărei bare (ca decizia să se poată reface exact).",
        [("ts", "ms", "bara"), ("regim", "nr", "regimul"), ("ponderi", "json", "voce → pondere"),
         ("jumatate", "0/1", "1 = ponderi înjumătățite („în dificultate”)"), ("versiune", "nr", "versiunea modelului")]),
    "retea_invatare": _t(
        "AI", "brain (alegerea pieței de învățare)", "upsert", "ts, latura, sursa",
        "Ce piață ar alege rețeaua neuronală față de E_net pentru tranzacția de învățare.",
        [("ts", "ms", "bara"), ("latura", "±1", "latura"), ("sursa", "text", "retea / e_net"),
         ("symbol", "simbol", "piața aleasă"), ("scor", "nr", "scorul (prezicerea rețelei sau E_net)"),
         ("spread", "fracție", "spreadul pieței alese"), ("eligibile", "nr", "piețe eligibile")]),
    "models": _t(
        "AI", "brain.Brain (antrenarea creierului)", "adaugă", "version", "Versiunile modelului ML și validarea lor.",
        [("version", "nr", "versiunea"), ("ts", "s", "antrenarea (SECUNDE)"), ("status", "text", "campion / …"),
         ("auc", "nr", "AUC pe validare"), ("sharpe", "nr", "Sharpe pe validare"), ("dsr", "nr", "Deflated Sharpe Ratio"),
         ("trials", "nr", "încercări numărate"), ("n_rows", "nr", "rânduri de antrenare"), ("note", "text", "rezumatul pe voci")]),
    "neuronal_istoric": _t(
        "AI", "neuronal (rețeaua pe oră)", "upsert", "ts", "Antrenarea rețelei neuronale orare și calitatea ei live.",
        [("ts", "ms", "bara"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"), ("acceptat", "0/1", "1 = folosită"),
         ("ic_validare", "nr", "IC (Spearman) pe validare"), ("ic_live_24h", "nr", "IC pe prezicerile verificate din 24 h"),
         ("n_live_24h", "nr", "preziceri verificate în 24 h"), ("directie_live_24h", "fracție", "direcția nimerită"),
         ("randuri", "nr", "rânduri de antrenare"), ("secunde", "nr", "durata antrenării, secunde")]),
    "neuronal_istoric_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert", "ts", "Ca neuronal_istoric, pentru rețeaua pe bare de 1 minut.",
        [("ts", "ms", "momentul"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"),
         ("acceptat", "0/1", "1 = folosită"), ("ic_validare", "nr", "IC pe validare"), ("ic_live_24h", "nr", "IC live 24 h"),
         ("n_live_24h", "nr", "preziceri verificate"), ("directie_live_24h", "fracție", "direcția nimerită"),
         ("randuri", "nr", "rânduri"), ("secunde", "nr", "durata, secunde")]),
    "neuronal_pred": _t(
        "AI", "neuronal (rețeaua pe oră)", "upsert + actualizează (realizat)", "ts, symbol",
        "Prezicerile rețelei orare și eticheta reală (aceeași scară ca la antrenare).",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("pred", "nr", "prezicerea (randament normalizat)"),
         ("realizat", "nr", "eticheta reală, după orizont")]),
    "neuronal_pred_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert + actualizează", "ts, symbol", "Prezicerile rețelei pe minut.",
        [("ts", "ms", "momentul"), ("symbol", "simbol", "piața"), ("pred", "nr", "prezicerea"),
         ("realizat", "nr", "eticheta reală")]),
    "daily": _t(
        "AI", "istoric15.LongMemory (Yahoo, 15 ani)", "upsert", "ticker, d", "Bare zilnice pe 15 ani (memoria lungă).",
        [("ticker", "simbol", "tickerul Yahoo (BTC-USD, ^VIX, …)"), ("d", "zi", "ziua"), ("o", "preț", "deschidere"),
         ("h", "preț", "maxim"), ("l", "preț", "minim"), ("c", "preț", "închidere"), ("v", "unități", "volumul")],
        "Rar, o / h / l = 0 când sursa dă doar închiderea (3 rânduri pe 10.12): filtrați o > 0 la intervale."),
    "macro": _t(
        "AI", "istoric15.LongMemory (Fed FRED sau Yahoo)", "upsert; o serie se rescrie întreagă", "serie, d",
        "Serii macro zilnice (dolar, dobânzi, …).",
        [("serie", "text", "id-ul seriei (ex. DTWEXBGS)"), ("d", "zi", "ziua"), ("val", "nr", "valoarea, în unitatea seriei")]),
    "macro_sursa": _t(
        "AI", "istoric15.LongMemory", "upsert", "serie", "De unde vine fiecare serie macro.",
        [("serie", "text", "id-ul seriei"), ("sursa", "text", "fed / yahoo")]),
    "studiu_piete": _t(
        "AI", "universe.StudyUniverse", "upsert + actualizează", "symbol", "Piețele de studiu din afara Kraken (Yahoo).",
        [("symbol", "simbol", "tickerul"), ("sursa", "text", "yahoo / …"), ("nume", "text", "numele afișat"),
         ("adaugat", "s", "adăugarea (SECUNDE)"), ("ultima", "ms", "ultima bară descărcată"),
         ("eroare", "text", "ultima eroare (NULL = merge)")]),
    "candles_studiu": _t(
        "AI", "universe.StudyUniverse", "upsert; păstrare 400 de zile", "symbol, ts",
        "Închiderile orare ale piețelor de studiu.",
        [("symbol", "simbol", "tickerul"), ("ts", "ms", "bara"), ("c", "preț", "închiderea")]),
    # ---------------- știri [ȘTIRI] ----------------
    "news": _t(
        "STIRI", "news.NewsEngine", "upsert + actualizează (migrări)", "id",
        "Știrile legate de piețe, cu ora la care puteau fi folosite (fără viitor: avail_ts ≥ ts).",
        [("id", "text", "hash-ul știrii"), ("ts", "ms", "ora publicării"), ("title", "text", "titlul"),
         ("source", "text", "sursa"), ("url", "text", "adresa"), ("symbols", "text", "piețele legate, cu virgulă (MACRO = macro)"),
         ("sentiment", "-1..1", "tonul"), ("category", "text", "categoria"), ("importance", "fracție", "importanța 0–1"),
         ("avail_ts", "ms", "ora de la care știrea poate intra într-o decizie"), ("received_ts", "ms", "ora primirii")]),
    "reactions": _t(
        "STIRI", "news.NewsEngine (după 1, 24, 168 h)", "upsert", "news_id, symbol",
        "Reacția pieței după fiecare știre (pentru vocea știri).",
        [("news_id", "text", "news.id"), ("symbol", "simbol", "piața"), ("category", "text", "categoria știrii"),
         ("sent_sign", "±1", "semnul tonului"), ("asset_class", "text", "crypto / actiuni / traditional"),
         ("r1", "fracție", "randamentul după 1 h"), ("r24", "fracție", "după 24 h"), ("r168", "fracție", "după 168 h")]),
    "stiri_vazute": _t(
        "STIRI", "news.NewsEngine", "upsert", "id, sursa",
        "Fiecare titlu citit din fluxuri, legat sau nu de o piață (rata de legare).",
        [("id", "text", "hash-ul"), ("sursa", "text", "fluxul"), ("ts", "ms", "ora publicării"),
         ("first_seen", "ms", "prima observare"), ("titlu", "text", "titlul"), ("simboluri", "text", "piețele legate"),
         ("legata", "0/1", "1 = legată de cel puțin o piață"), ("rezumat", "text", "rezumatul din flux")]),
    "surse_stiri": _t(
        "STIRI", "news.NewsEngine", "upsert", "cheie", "Starea fiecărei surse de știri pe calculatorul lui Cosmin.",
        [("cheie", "text", "cheia sursei"), ("sursa", "text", "numele"), ("url", "text", "fluxul"),
         ("cereri", "nr", "cereri"), ("reusite", "nr", "reușite"), ("ultima_incercare", "ms", "ultima cerere"),
         ("ultima_reusita", "ms", "ultima reușită"), ("http", "nr", "codul HTTP"), ("eroare", "text", "ultima eroare"),
         ("itemi", "nr", "titluri în ultimul răspuns"), ("cea_mai_noua_pub", "ms", "cea mai nouă publicare"),
         ("ms", "nr", "durata cererii, milisecunde")]),
    "migrari": _t(
        "STIRI", "news.NewsEngine (o singură dată)", "upsert", "nume", "Migrările de date făcute deja.",
        [("nume", "text", "numele migrării"), ("ts", "ms", "momentul")]),
    # ---------------- radar [RADAR] ----------------
    "beculete": _t(
        "RADAR", "panou (la fiecare bară)", "adaugă (OR IGNORE); păstrare 120 de zile", "ts, symbol",
        "Beculețele radarului pe piață și bară.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("semnal", "-1..1", "semnalul"),
         ("verzi", "nr", "beculețe verzi"), ("rosii", "nr", "beculețe roșii"), ("lumini", "json", "voce → −1 / 0 / 1"),
         ("pret", "preț", "prețul"), ("spread", "fracție", "spreadul")]),
    # ---------------- laborator [LAB] ----------------
    "lab_strategii": _t(
        "LAB", "laborator.Laborator", "upsert + actualizează (activ)", "id", "Strategiile laboratorului.",
        [("id", "text", "id-ul"), ("nume", "text", "numele"), ("params", "json", "parametrii"),
         ("adaugat", "s", "adăugarea (SECUNDE)"), ("activ", "0/1", "1 = rulează"),
         ("sursa", "text", "productie / idee / experiment D1…D10, M8, U3 / fosta")]),
    "lab_tranzactii": _t(
        "LAB", "laborator.Laborator._close", "adaugă", "—", "Tranzacțiile închise ale fiecărei strategii (capital virtual 10.000).",
        [("strategie", "text", "lab_strategii.id"), ("symbol", "simbol", "piața"), ("side", "±1", "latura (număr!)"),
         ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"), ("ret", "fracție", "pnl / noțional"),
         ("pnl", "USD", "P&L FĂRĂ comisionul de intrare (V1; netul corect: contabilitate_lab)"),
         ("motiv", "text", "stop / timp / rebalansare / …")]),
    "lab_mijloc": _t(
        "LAB", "laborator.Laborator (umbra la mijloc)", "adaugă", "—", "Aceeași tranzacție cu umplerea la mijlocul cotației.",
        [("strategie", "text", "lab_strategii.id"), ("symbol", "simbol", "piața"), ("side", "±1", "latura"),
         ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"), ("notional", "USD", "noționalul de intrare"),
         ("pnl", "USD", "P&L cu umplerea laboratorului"), ("pnl_mijloc", "USD", "P&L cu umplerea la mijloc"),
         ("motiv", "text", "motivul ieșirii")]),
    "lab_capital": _t(
        "LAB", "laborator.Laborator", "upsert + actualizează", "strategie, zi", "Capitalul fiecărei strategii pe zi.",
        [("strategie", "text", "lab_strategii.id"), ("zi", "zi", "ziua"), ("equity", "USD", "capitalul virtual")]),
    "lab_baza": _t(
        "LAB", "laborator.Laborator (D4)", "upsert; păstrare 30 de zile", "ts, symbol", "Baza perp – index spot la fiecare bară.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("perp", "preț", "perpetualul la mijloc"),
         ("idx", "preț", "indexul spot Kraken")]),
    "lab_incercari": _t(
        "LAB", "validare (registrul încercărilor)", "upsert", "id",
        "Registrul tuturor încercărilor (numărul lor intră în Deflated Sharpe).",
        [("id", "text", "id-ul"), ("ts", "s", "înregistrarea (SECUNDE)"), ("culoar", "text", "AI / STIRI / RADAR / CONT / LAB"),
         ("experiment", "text", "D1–D10 / idee / …"), ("nume", "text", "numele"), ("set_date", "text", "setul de date"),
         ("metrica", "text", "metrica"), ("valoare", "nr", "valoarea, în unitatea metricii"), ("n", "nr", "observații"),
         ("sharpe_zi", "nr", "Sharpe zilnic"), ("zile", "nr", "zile"), ("verdict", "text", "activ / exploratoriu / slabă / nu trece Holm / retrasă / …")]),
    "lab_scenarii": _t(
        "LAB", "experiment_scenarii (M3)", "upsert", "ts, symbol, h",
        "Rezultatul brut și net pe piață, bară și orizont, la mijlocul cotației.",
        [("ts", "ms", "bara de intrare"), ("symbol", "simbol", "piața"), ("h", "bare", "orizontul"),
         ("sp0", "fracție", "spreadul la intrare"), ("sp1", "fracție", "spreadul la ieșire"), ("fund_pb", "pb", "fundingul"),
         ("brut_pb", "pb", "mișcarea mijlocului"), ("net_long_pb", "pb", "netul LONG după cost"),
         ("net_short_pb", "pb", "netul SHORT după cost")]),
    "lab_scenarii_decizie": _t(
        "LAB", "experiment_scenarii (M3)", "upsert", "ts, symbol", "Vocile și decizia reală la fiecare bară, pentru scenarii.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("mid0", "preț", "mijlocul la bară"),
         ("ansamblu", "-1..1", "semnalul ansamblului"), ("rang", "nr", "rangul AI"), ("retea", "nr", "rețeaua"),
         ("trend", "-1..1", "trend"), ("revenire", "-1..1", "revenire"), ("relatii", "-1..1", "relații"),
         ("stiri", "-1..1", "știri"), ("maestri", "-1..1", "maeștri"), ("ml", "-1..1", "ML"), ("istoric", "-1..1", "istoric"),
         ("exec_latura", "±1", "latura executată (0 = nimic)"), ("exec_invatare", "0/1", "1 = tranzacție de învățare")]),
    "studiu_pozitii": _t(
        "LAB", "laborator.Laborator (pozițiile de studiu)", "adaugă", "—",
        "Pozițiile de studiu (toate piețele, fără bani): rezultatul și trăsăturile de la intrare.",
        [("symbol", "simbol", "piața"), ("side", "±1", "latura"), ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"),
         ("ret", "fracție", "randamentul net (umplere ± spread/2 + alunecare, 2 comisioane)"),
         ("motiv", "text", "stop / timp"), ("semnal", "-1..1", "semnalul"), ("consens", "nr", "consensul"),
         ("vol24", "fracție", "volatilitatea 24 h"), ("atr_pct", "fracție", "ATR / preț"), ("spread", "fracție", "spreadul"),
         ("clasa", "text", "crypto / actiuni / traditional"), ("regim", "nr", "regimul"), ("ora", "nr", "ora UTC"),
         ("miscare", "fracție", "mișcarea așteptată"), ("trend", "-1..1", "trend"), ("revenire", "-1..1", "revenire"),
         ("relatii", "-1..1", "relații"), ("stiri", "-1..1", "știri"), ("maestri", "-1..1", "maeștri"), ("ml", "-1..1", "ML"),
         ("kronos", "-1..1", "Kronos"), ("istoric", "-1..1", "istoric")],
        "Piețele cu spread > 5% (CHF, GBP pe 10.12) au ret mediu −12%: 6% din poziții, 36% din Σ ret."),
    # ---------------- noi în 10.12 dimineață (adăugate la P0.6 înainte de încărcare) ----------------
    "lab_univers": _t(
        "LAB", "validare_oportunitati.salveaza_univers", "adaugă (OR IGNORE)", "ts, univ",
        "Universul din care un braț putea alege la fiecare bară (comparația cu aleatorul de pe aceeași bară).",
        [("ts", "ms", "bara"), ("univ", "text", "lichid / d2 / 1m"), ("simboluri", "json", "lista piețelor")]),
    "lab_levier": _t(
        "LAB", "laborator._step_oglinda (experiment_levier.inregistreaza)", "append-only", "strategie, ts, symbol, latura",
        "M12 (b): fiecare intrare a brațelor oglindă (rețeaua de levier, fix, aleator) pe intrările producției din "
        "laborator, cu multiplicatorul mărimii folosit; și intrările sărite.",
        [("strategie", "text", "exp_m12_levier / exp_m12_fix / exp_m12_aleator"),
         ("ts", "ms", "bara intrării (= t0 în lab_tranzactii)"), ("symbol", "simbol", "piața"), ("latura", "±1", "latura"),
         ("m", "nr", "multiplicatorul mărimii (0–3; 1 la brațul fix și „fără m”)"),
         ("sursa", "text", "model / fix / aleator / fără m / pauza"),
         ("notional", "USD", "noționalul deschis (0 = sărită)"),
         ("risc", "USD", "riscul la stop = noțional × distanța stopului (0 = sărită)"),
         ("motiv", "text", "deschisa / m0 (sărită de rețea) / risc (sub minim sau plafon) / pauza (stop zilnic sau total)")],
        "Brațele copiază intrările și ieșirile brațului „productie” (aceeași piață, bară, latură, preț); diferă doar mărimea."),
    "levier_umbra": _t(
        "AI", "levier (rețeaua de levier M12, în umbră)", "adaugă (OR IGNORE) + actualizează (rezultat)",
        "ts, symbol, latura", "Multiplicatorul de risc propus de rețeaua de levier pe piață, bară și latură, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("symbol", "simbol", "piața"), ("latura", "±1", "latura"),
         ("mult", "nr", "multiplicatorul riscului de 1% (0 = nu intra, plafon 3)"), ("mu_r", "nr", "câștigul așteptat, în R"),
         ("risc_pb", "pb", "1 R = vol24 × √6, în pb"), ("executat", "0/1", "1 = poziția a fost executată"),
         ("realizat_pb", "pb", "netul realizat la 6 h"), ("realizat_r", "nr", "netul realizat, în R")]),
    "levier_istoric": _t(
        "AI", "levier (rețeaua de levier M12)", "upsert", "ts", "Antrenarea rețelei de levier și creșterea pe date nevăzute.",
        [("ts", "ms", "bara"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"), ("acceptat", "0/1", "1 = folosită"),
         ("g_validare", "nr", "creșterea log pe tranzacție (validare)"), ("g_fix", "nr", "aceeași cu m = 1"),
         ("g_aleator", "nr", "aceeași cu m amestecat"), ("mult_mediu", "nr", "multiplicatorul mediu acum"),
         ("intra_pct", "nr", "% din oportunități cu m > 0"), ("randuri", "nr", "rânduri de antrenare"),
         ("randuri_val", "nr", "rânduri de validare"), ("secunde", "nr", "durata, secunde")]),
    "comp_instrumente": _t(
        "COMPANIE", "company.orchestration (în umbră)", "adaugă (OR IGNORE)", "symbol",
        "Piețele companiei și biroul lor.",
        [("symbol", "simbol", "piața"), ("desk", "text", "biroul"), ("clasa", "text", "clasa biroului"),
         ("prima_data", "ms", "prima bară văzută")]),
    "comp_puls": _t(
        "COMPANIE", "company.orchestration", "adaugă (OR IGNORE)", "ts, desk", "Starea fiecărui birou la fiecare bară.",
        [("ts", "ms", "bara"), ("desk", "text", "biroul"), ("stare", "text", "shadow / …"),
         ("n_instrumente", "nr", "piețe"), ("n_eligibile", "nr", "piețe eligibile (spread mic, semnal)"),
         ("n_idei", "nr", "oportunități propuse"), ("n_experiment", "nr", "din ele, experiment"),
         ("evidenta", "nr", "exemple maturizate ale specialistului"), ("scris_la", "ms", "momentul scrierii")]),
    "comp_oportunitati": _t(
        "COMPANIE", "company.orchestration", "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, desk, symbol, sens",
        "Oportunitățile propuse de birouri, cu distribuția netului, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("desk", "text", "biroul"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("h", "bare", "orizontul"), ("mu_pb", "pb", "netul așteptat"), ("q05_pb", "pb", "cuantila 5%"),
         ("q95_pb", "pb", "cuantila 95%"), ("p_net_pozitiv", "fracție", "probabilitatea unui net > 0"),
         ("incertitudine_pb", "pb", "incertitudinea"), ("evidenta", "nr", "exemple"), ("model", "text", "modelul"),
         ("experiment", "0/1", "1 = experiment"), ("spread", "fracție", "spreadul"), ("realizat_pb", "pb", "netul realizat"),
         ("schema", "nr", "versiunea schemei companiei")]),
    "comp_portofoliu": _t(
        "COMPANIE", "company.orchestration (CIO + CRO)", "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, symbol, sens",
        "Portofoliul unic al companiei la fiecare bară: ponderea CIO și cea aprobată de CRO.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"), ("desk", "text", "biroul"),
         ("mu_pb", "pb", "netul așteptat"), ("w_cio", "fracție", "ponderea propusă de CIO"),
         ("w_cro", "fracție", "ponderea aprobată de CRO"), ("realizat_pb", "pb", "netul realizat")]),
    "comp_cicluri": _t(
        "COMPANIE", "company.orchestration (COO; evaluarea CFO/Audit)", "adaugă (OR IGNORE) + actualizează (evaluare)", "ts",
        "Un ciclu al companiei pe bară și evaluarea lui față de generația existentă și de aleator.",
        [("ts", "ms", "bara"), ("brut_cio", "fracție", "expunerea brută propusă"), ("brut_cro", "fracție", "expunerea aprobată"),
         ("verdict", "text", "verdictul CRO"), ("motive", "json", "motivele CRO"), ("conflicte", "json", "conflictele CIO"),
         ("motiv_cio", "text", "motivul CIO"), ("limite", "text", "versiunea limitelor de risc"),
         ("n_eligibile", "nr", "piețe eligibile"), ("scris_la", "ms", "momentul scrierii"),
         ("net_companie_pb", "pb", "netul companiei"), ("net_generatie_pb", "pb", "netul generației existente"),
         ("net_aleator_pb", "pb", "netul aleatorului"), ("aleator_p", "fracție", "p față de aleator"),
         ("evaluat_la", "ms", "evaluarea (NULL = nematurizat)")]),
    "comp_manifest": _t(
        "COMPANIE (K3, [LAB])", "company.orchestration._bara", "adaugă (OR IGNORE)", "ts, symbol",
        "Manifestul barei la T: universul văzut de companie la decizie (pozițiile și ponderile sunt în comp_portofoliu). "
        "Generația existentă și aleatorul se evaluează pe acest univers, nu pe ce etichete au sosit.",
        [("ts", "ms", "bara deciziei"), ("symbol", "simbol", "piața"), ("desk", "text", "biroul"),
         ("sp0", "fracție", "spreadul cunoscut la T (cotația barei sau cel înregistrat la decizie)"),
         ("ansamblu", "-1..1", "ansamblul la T"), ("eligibil", "0/1", "1 = spread < 1% și ansamblu cunoscut"),
         ("scris_la", "ms", "momentul scrierii")]),
    "comp_maturizare": _t(
        "COMPANIE (K3, [LAB])", "company.orchestration._evalueaza", "adaugă + actualizează până la starea finală", "ts",
        "Starea maturizării fiecărei bare a companiei v1, ca academy.scoreaza: pending / partial / complete / expired_missing. "
        "O etichetă întârziată intră o singură dată; o bară finală (complete, expired_missing) nu se mai rescrie.",
        [("ts", "ms", "bara"), ("stare", "text", "pending / partial / complete / expired_missing"),
         ("n_pozitii", "nr", "poziții aprobate (w_cro > 0)"), ("n_etichete", "nr", "din ele, cu etichetă"),
         ("n_univers", "nr", "piețe eligibile în manifest"), ("n_univers_etichete", "nr", "din ele, cu etichetă"),
         ("n_generatie", "nr", "alegerile generației existente (4)"), ("n_generatie_etichete", "nr", "din ele, cu etichetă"),
         ("manifest", "text", "la T / reconstituit (barele de dinainte de K3) / vechi (închise de regula veche)"),
         ("rev", "nr", "a câta rescriere (0 = prima)"), ("actualizat_la", "ms", "ultima scriere")]),
    "comp_candidati": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (specialistul generația 2)",
        "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, model, desk, symbol, sens",
        "Ideile candidatului generația 2 (specialist-v2-h1/h6/h24), cu componentele netului așteptat, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("model", "text", "specialist-v2-h{orizont}"), ("desk", "text", "biroul"),
         ("symbol", "simbol", "piața"), ("sens", "±1", "latura"), ("h", "bare", "orizontul"),
         ("mu_pb", "pb", "netul așteptat = selecție − cost − funding"), ("selectie_pb", "pb", "mișcarea relativă așteptată, în sensul laturii"),
         ("cost_pb", "pb", "costul dus-întors cunoscut la decizie"), ("funding_pb", "pb", "fundingul așteptat (+ = încasat de latură)"),
         ("incertitudine_pb", "pb", "abaterea reziduală"), ("evidenta", "nr", "exemple ale biroului"),
         ("experiment", "0/1", "1 = sub pragul învățat (cash)"), ("spread", "fracție", "spreadul cotat"),
         ("realizat_pb", "pb", "netul realizat (lab_scenarii)"), ("schema", "nr", "versiunea schemei companiei")]),
    "comp_candidati_portofoliu": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (CIO + CRO)", "adaugă (OR IGNORE) + actualizează (realizat_pb)",
        "ts, model, symbol, sens", "Portofoliul candidatului la fiecare bară, prin același CIO și CRO ca v1.",
        [("ts", "ms", "bara"), ("model", "text", "modelul"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("desk", "text", "biroul"), ("mu_pb", "pb", "netul așteptat"), ("w_cio", "fracție", "ponderea propusă de CIO"),
         ("w_cro", "fracție", "ponderea aprobată de CRO"), ("realizat_pb", "pb", "netul realizat")]),
    "comp_candidati_cicluri": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (evaluarea: _evalueaza_v2)", "adaugă (OR IGNORE) + actualizează (evaluare)",
        "ts, model", "Un ciclu al candidatului pe bară și orizont: pragul învățat și netul față de generația existentă și aleator.",
        [("ts", "ms", "bara"), ("model", "text", "modelul"), ("h", "bare", "orizontul"),
         ("prag_pb", "pb", "pragul de intrare învățat (NULL = cash)"), ("prag_detalii", "json", "prag -> [idei, medie pb, t]"),
         ("n_idei", "nr", "idei propuse"), ("n_peste_prag", "nr", "idei peste prag"), ("bare_antrenare", "nr", "bare maturizate în antrenare"),
         ("brut_cio", "fracție", "expunerea propusă"), ("brut_cro", "fracție", "expunerea aprobată"), ("verdict", "text", "verdictul CRO"),
         ("motiv_cio", "text", "motivul CIO"), ("scris_la", "ms", "momentul scrierii"), ("net_pb", "pb", "netul candidatului"),
         ("net_generatie_pb", "pb", "generația existentă, aceeași expunere"), ("net_aleator_pb", "pb", "aleatorul, aceeași expunere"),
         ("aleator_p", "fracție", "p față de aleator"), ("evaluat_la", "ms", "evaluarea (NULL = nematurizat)")]),
}

# Interogările standard ale studiului orar: (nume, ce răspunde, SQL, parametri de exemplu).
# Parametrii: mod = 'simulare'; t_ms = un moment în ms; t_s = același moment în secunde; zi = 'AAAA-LL-ZZ'.
INTEROGARI = [
    ("sold_registru", "Σ registru pe mod (= numerarul; 10.000 e rândul capital_initial)",
     "SELECT mod, ROUND(SUM(suma_usd), 4) AS sold, COUNT(*) AS randuri FROM jurnal_contabil GROUP BY mod", ()),
    ("reconciliere_ultima", "ultima reconciliere pe bară și abaterea ei",
     "SELECT ts, sold_registru, numerar, abatere, ok FROM reconciliere WHERE mod = ? ORDER BY ts DESC LIMIT 1",
     ("simulare",)),
    ("registru_pe_zi_si_tip", "situația P&L din registru: fiecare zi pe tipuri",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd, COUNT(*) AS n "
     "FROM jurnal_contabil WHERE mod = ? AND ts >= ? GROUP BY zi, tip ORDER BY zi, tip", ("simulare", 0)),
    ("net_pe_tranzactie", "netul real pe tranzacție (pnl + ambele comisioane + funding), cu latura",
     "SELECT t.id, t.symbol, t.side, t.entry_ts, t.exit_ts, t.pnl AS pnl_trades, ROUND(SUM(j.suma_usd), 4) AS net "
     "FROM trades t JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode "
     "WHERE t.mode = ? AND t.exit_ts >= ? GROUP BY t.id ORDER BY t.exit_ts", ("simulare", 0)),
    ("net_pe_latura", "LONG față de SHORT, din registru",
     "SELECT t.side, COUNT(DISTINCT t.id) AS n, ROUND(SUM(j.suma_usd), 2) AS net FROM trades t "
     "JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode WHERE t.mode = ? AND t.exit_ts IS NOT NULL "
     "AND t.exit_ts >= ? GROUP BY t.side", ("simulare", 0)),
    ("cost_executie", "costul execuției față de mijloc și față de ultimul preț, pe fază și sursa mijlocului",
     "SELECT faza, sursa_mijloc, COUNT(*) AS n, ROUND(SUM(cost_usd), 2) AS cost, ROUND(SUM(cost_model_usd), 2) AS fata_de_ultimul, "
     "ROUND(AVG(spread) * 10000, 1) AS spread_pb FROM executii WHERE mod = ? AND ts >= ? GROUP BY faza, sursa_mijloc",
     ("simulare", 0)),
    ("controale_azi", "rezultatul controalelor C0–C11 de azi",
     "SELECT control, nume, populatie, exceptii, rezultat FROM controale_test WHERE zi = ? ORDER BY ts, control",
     ("2026-12-10",)),
    ("capital_48h", "curba capitalului (equity.ts e în SECUNDE)",
     "SELECT ts * 1000 AS ts_ms, equity FROM equity WHERE mode = ? AND ts >= ? ORDER BY ts", ("simulare", 0)),
    ("bare_lipsa", "barele reconciliate pe zi (24 = nicio oră fără aplicație)",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, COUNT(DISTINCT ts) AS bare FROM reconciliere WHERE mod = ? "
     "GROUP BY zi ORDER BY zi", ("simulare",)),
    ("finantare_pe_tranzactie", "fundingul plătit / primit pe fiecare poziție",
     "SELECT trade_id, simbol, COUNT(*) AS ore, ROUND(SUM(suma_usd), 4) AS usd FROM jurnal_contabil "
     "WHERE mod = ? AND tip = 'finantare' AND ts >= ? GROUP BY trade_id ORDER BY usd", ("simulare", 0)),
    ("acoperire_pe_zi", "acoperirea BTC pe zi: P&L, comision, funding",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd FROM jurnal_contabil "
     "WHERE mod = ? AND tip LIKE 'acoperire%' AND ts >= ? GROUP BY zi, tip ORDER BY zi", ("simulare", 0)),
    ("laborator_pe_strategie", "brațele laboratorului (pnl fără comisionul de intrare: −5 pb × noțional)",
     "SELECT s.nume, t.strategie, COUNT(*) AS n, SUM(t.side > 0) AS long, SUM(t.side < 0) AS short, "
     "ROUND(SUM(t.pnl), 2) AS pnl, ROUND(AVG(t.ret) * 10000, 1) AS ret_pb, ROUND(AVG(t.pnl > 0), 3) AS castig "
     "FROM lab_tranzactii t LEFT JOIN lab_strategii s ON s.id = t.strategie WHERE t.t1 >= ? GROUP BY t.strategie "
     "ORDER BY pnl DESC", (0,)),
    ("voci_7z", "fiecare voce: preziceri evaluate și media semnal × realizat",
     "SELECT voice, COUNT(*) AS n, AVG(signal * realized) * 10000 AS scor_pb FROM predictions "
     "WHERE evaluated = 1 AND realized IS NOT NULL AND ts >= ? GROUP BY voice ORDER BY scor_pb DESC", (0,)),
    ("stiri_legate_24h", "rata de legare a știrilor pe sursă",
     "SELECT sursa, COUNT(*) AS n, ROUND(AVG(legata), 3) AS legate FROM stiri_vazute WHERE first_seen >= ? "
     "GROUP BY sursa ORDER BY n DESC", (0,)),
    ("spread_pe_piata_24h", "spreadul mediu pe piață (fracție → pb), pentru costuri",
     "SELECT symbol, COUNT(*) AS bare, ROUND(AVG(spread) * 10000, 1) AS spread_pb, ROUND(AVG(vol24)) AS vol24_usd "
     "FROM inregistrari WHERE ts >= ? GROUP BY symbol ORDER BY spread_pb DESC", (0,)),
    ("avertismente_24h", "avertismentele din log (log.ts e în SECUNDE)",
     "SELECT ts * 1000 AS ts_ms, msg FROM log WHERE level = 'warn' AND ts >= ? ORDER BY ts DESC", (0,)),
]

CAPCANE = [
    "Timpul e în ms peste tot, cu 6 excepții în SECUNDE: equity.ts, log.ts, models.ts, lab_incercari.ts, "
    "lab_strategii.adaugat, studiu_piete.adaugat. Pentru o zi: date(ts / 1000, 'unixepoch') la ms, date(ts, 'unixepoch') la s.",
    "Latura e text în trades.side și jurnal_ai_tranzactii.side (long / short) și număr ±1 în lab_tranzactii, lab_mijloc, "
    "studiu_pozitii, retea_invatare, executii.sens.",
    "trades.pnl nu are comisionul de intrare și nici fundingul; netul pe tranzacție = Σ jurnal_contabil.suma_usd "
    "pe trade_id (interogarea net_pe_tranzactie).",
    "lab_tranzactii.pnl / ret nu au comisionul de intrare (5 pb); netul pe aceeași bază cu producția: "
    "contabilitate_lab.LaboratorPeAceeasiBaza (/api/pnl_lab).",
    "Spreadul e fracție relativă la mijloc în toate tabelele (0,0005 = 5 pb); *_pb sunt deja în puncte de bază.",
    "candles.c e ultima tranzacție, nu mijlocul cotației: pentru costuri și umpleri reale folosiți spread_istoric (bid/ask) "
    "sau executii.mijloc.",
    "acoperire.pnl / fee sunt rotunjite la cenți; sumele exacte sunt în jurnal_contabil.",
    "executii cu sursa_mijloc = 'ref' (până la 9.12 17:57 UTC) nu au mijlocul real: costul lor față de mijloc e 0 prin "
    "construcție.",
    "vol24 are două sensuri: în inregistrari e volumul pe 24 h în USD; în jurnal_ai și studiu_pozitii e volatilitatea "
    "(abaterea randamentelor orare pe 24 h, fracție).",
    "Citiți o copie: memorie.db + memorie.db-wal împreună (fără WAL lipsesc ultimele minute); niciodată scriere în date\\.",
]


# ---------------- verificarea pe baza reală ----------------
def _con(sursa):
    if isinstance(sursa, sqlite3.Connection):
        return sursa
    c = getattr(sursa, "conn", None)
    if isinstance(c, sqlite3.Connection):
        return c
    raise TypeError("verifica() primește un sqlite3.Connection sau un Store")


def _lock(sursa):
    lk = getattr(sursa, "_lock", None)
    return lk if lk is not None else _FaraLock()


class _FaraLock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def tabele_db(con) -> dict:
    """{tabel: (coloane, fără rowid)} din baza reală (fără tabelele interne sqlite_*)."""
    out = {}
    for nume, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{nume}")')]
        out[nume] = (cols, "WITHOUT ROWID" in (sql or "").upper())
    return out


def _unitate_gresita(unit, valori):
    """Prima valoare care nu se potrivește cu unitatea documentată (None = toate bune)."""
    if unit in UNITATI_TIMP:
        lo, hi = UNITATI_TIMP[unit]
        for v in valori:
            if v is None:
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                return v
            if not (lo <= x <= hi):
                return v
    elif unit == "zi":
        for v in valori:
            if v is not None and not RE_ZI.match(str(v)):
                return v
    return None


def verifica(sursa, esantion: int = ESANTION) -> dict:
    """Compară baza reală cu documentația: tabele / coloane nedocumentate, coloane dispărute, unitatea de timp pe
    ultimele `esantion` valori ale fiecărei coloane de timp, interogările standard (EXPLAIN QUERY PLAN). Doar citire."""
    con = _con(sursa)
    with _lock(sursa):
        db = tabele_db(con)
        nedoc_tab, nedoc_col, disparute, unitati, verificate = [], [], [], [], 0
        for t, (cols, fara_rowid) in sorted(db.items()):
            doc = TABELE.get(t)
            if doc is None:
                nedoc_tab.append(t)
                continue
            doc_cols = {c for c, _, _ in doc["coloane"]}
            nedoc_col += [f"{t}.{c}" for c in cols if c not in doc_cols]
            disparute += [f"{t}.{c}" for c, _, _ in doc["coloane"] if c not in cols]
            for c, unit, _ in doc["coloane"]:
                if c not in cols or unit not in ("ms", "s", "zi"):
                    continue
                ordine = "" if fara_rowid else " ORDER BY rowid DESC"
                try:
                    vals = [r[0] for r in con.execute(
                        f'SELECT "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL{ordine} LIMIT ?', (int(esantion),))]
                except sqlite3.Error:
                    continue
                if not vals:
                    continue
                verificate += 1
                rau = _unitate_gresita(unit, vals)
                if rau is not None:
                    unitati.append(f"{t}.{c}: {rau} nu e în {unit}")
        interogari = []
        # EXPLAIN nu verifică schema unei instrucțiuni deja pregătite (cache-ul sqlite3 al conexiunii): după o redenumire,
        # textul identic ar trece. Versiunea schemei în comentariu schimbă textul numai când se schimbă schema.
        try:
            ver = int(con.execute("PRAGMA schema_version").fetchone()[0])
        except sqlite3.Error:
            ver = 0
        for nume, _, sql, par in INTEROGARI:
            tabele_q = {x for x in re.findall(r"(?:FROM|JOIN)\s+([a-z_0-9]+)", sql)}
            if not tabele_q <= set(db):
                interogari.append({"nume": nume, "ok": None, "eroare": "tabel încă necreat"})
                continue
            try:
                con.execute(f"EXPLAIN QUERY PLAN {sql} -- schema {ver}", par).fetchall()
                interogari.append({"nume": nume, "ok": True, "eroare": None})
            except sqlite3.Error as e:
                interogari.append({"nume": nume, "ok": False, "eroare": str(e)})
    q_rele = [f"interogarea {q['nume']}: {q['eroare']}" for q in interogari if q["ok"] is False]
    n_col = sum(len(c) for c, _ in db.values())
    return {
        "tabele": len(db), "tabele_documentate": len(db) - len(nedoc_tab),
        "coloane": n_col, "coloane_documentate": n_col - len(nedoc_col) - sum(len(db[t][0]) for t in nedoc_tab),
        "tabele_nedocumentate": nedoc_tab, "coloane_nedocumentate": nedoc_col, "coloane_disparute": disparute,
        "coloane_timp_verificate": verificate, "unitati_gresite": unitati,
        "interogari": len(INTEROGARI), "interogari_ok": sum(1 for q in interogari if q["ok"]),
        "interogari_verificate": sum(1 for q in interogari if q["ok"] is not None),
        "interogari_rele": q_rele,
        "exceptii": ([f"tabel nedocumentat: {t}" for t in nedoc_tab] + [f"coloană nedocumentată: {c}" for c in nedoc_col]
                     + [f"coloană dispărută: {c}" for c in disparute] + [f"unitate: {u}" for u in unitati] + q_rele),
    }


# ---------------- SCHEMA_DATE.md ----------------
def genereaza_md(rezultat: dict = None) -> str:
    """Textul pentru SCHEMA_DATE.md, din aceeași sursă cu verificarea C11."""
    L = ["# SCHEMA_DATE — baza de date a aplicației (`date\\memorie.db`)", "",
         "Generat din `pariuai/contabilitate_schema.py` [CONT] P0.6. Aceeași descriere e verificată de controlul **C11** "
         "la fiecare bară: un tabel sau o coloană nouă fără descriere, o coloană dispărută, o unitate de timp greșită "
         "sau o interogare standard care nu mai rulează apar ca deficiență în log și în `controale_test`. "
         "Cine adaugă un tabel îl descrie în `TABELE` și regenerează fișierul: "
         "`python -c \"from pariuai import contabilitate_schema as s; open('SCHEMA_DATE.md','w',encoding='utf-8')"
         ".write(s.genereaza_md())\"`.", ""]
    if rezultat:
        L += [f"Ultima verificare pe baza reală: {rezultat['tabele_documentate']}/{rezultat['tabele']} tabele și "
              f"{rezultat['coloane_documentate']}/{rezultat['coloane']} coloane documentate; "
              f"{rezultat['coloane_timp_verificate']} coloane de timp verificate, {len(rezultat['unitati_gresite'])} greșite; "
              f"{rezultat['interogari_ok']}/{rezultat['interogari']} interogări standard rulează. Descrise în total: "
              f"{len(TABELE)} tabele (unele apar în bază abia la primul lor rând).", ""]
    L += ["## Unități", "", "| unitate | înseamnă |", "|---|---|"]
    L += [f"| {u} | {d} |" for u, d in UNITATI.items()]
    L += ["", "## Capcane (de citit înainte de orice interogare)", ""]
    L += [f"{i}. {c}" for i, c in enumerate(CAPCANE, 1)]
    L += ["", "## Tabele", "", "| tabel | culoar | cine scrie | regim | cheie | coloane |", "|---|---|---|---|---|---|"]
    for t, d in TABELE.items():
        L.append(f"| [{t}](#{t}) | {d['culoar']} | {d['scrie']} | {d['regim']} | {d['cheie']} | {len(d['coloane'])} |")
    for t, d in TABELE.items():
        L += ["", f"### {t}", "", d["scop"], "",
              f"Scrie: {d['scrie']}. Regim: {d['regim']}. Cheie: {d['cheie']}. Culoar: {d['culoar']}.", "",
              "| coloană | unitate | ce este |", "|---|---|---|"]
        L += [f"| `{c}` | {u} | {x} |" for c, u, x in d["coloane"]]
        if d["nota"]:
            L += ["", f"Notă: {d['nota']}"]
    L += ["", "## Interogările standard ale studiului orar", "",
          "Parametrii: `mod` = 'simulare'; un moment în ms (de ex. acum − 24 h); ziua 'AAAA-LL-ZZ'. "
          "Toate sunt doar citire și se compilează la fiecare bară (C11).", ""]
    for nume, scop, sql, par in INTEROGARI:
        L += [f"### {nume}", "", scop + f" (parametri de exemplu: {list(par)})", "", "```sql", sql, "```", ""]
    return "\n".join(L).rstrip() + "\n"
