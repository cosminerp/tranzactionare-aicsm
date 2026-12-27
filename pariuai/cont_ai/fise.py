"""Fișele surselor, versiunea 2: numele, familia, partea de risc, starea și dovada fiecăreia, plus ce e de așteptat de la cont. Nu intră în amprentă, fiindcă orice schimbare de stare sau de mărime se scrie oricum în registru. surse.json e versiunea 1, neatinsă, pentru drumul înapoi."""
import json

FISE = json.loads(r"""
{
 "nota": "Starea și mărimea se pot schimba fără instalare din date/cont_ai/surse.json, de exemplu {'model2': {'stare': 'in_cont', 'reducere': 0.5}, 'model': 'in_cont'}, cu ghilimele duble. Dovezile: net pe an până la 31.12.2024, la expunerea naturală a sursei, după costuri și finanțare; la modele, numai pe contracte Kraken. Modelul 2: ca în aplicație, cu pragul de volum și spread pus după portofoliu (măsurat de judecător, 25.12.2026).",
 "cont": {
  "sharpe": 1.06,
  "ani": 4.45,
  "asteptari": {
   "de_unde": "proba din 27.12.2026: 20.000 de drumuri simulate din contul cu poziții de cel puțin 200 USD, cu jumătate din câștigul din trecut, cu frâna și cu oprirea la -20%; 8 din 100 ajung la oprire într-un an",
   "an_pct": 12.5,
   "sharpe": 0.73,
   "sapt": {
    "4": {"minus_pct": 42, "de_la_pct": -4.7, "pana_la_pct": 7.6},
    "13": {"minus_pct": 36, "de_la_pct": -7.8, "pana_la_pct": 15.1},
    "26": {"minus_pct": 32, "de_la_pct": -9.1, "pana_la_pct": 22.9},
    "52": {"minus_pct": 26, "de_la_pct": -9.9, "pana_la_pct": 36.2}
   }
  }
 },
 "surse": [
  {
   "id": "trend_btc_eth",
   "nume": "Trend Bitcoin și Ethereum",
   "familie": "trend",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_cont",
   "reguli": "Se mută numai joia.",
   "ce_face": "Merge în sensul în care Bitcoin și Ethereum s-au mișcat în ultimele 2–16 săptămâni; se mută o dată pe săptămână.",
   "castiga_cand": "Bitcoin și Ethereum au o direcție clară, în sus sau în jos",
   "dovada": {
    "net_an_pct": 44.7,
    "sharpe": 0.99,
    "t": 2.44,
    "inchis_net_an_pct": null,
    "scadere_max_pct": 56.0,
    "ani": 6.88
   },
   "vol_zi": 0.02052
  },
  {
   "id": "trend_saptamanal",
   "nume": "Trend săptămânal",
   "familie": "trend",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_cont",
   "reguli": "Se mută numai joia.",
   "ce_face": "Cumpără ce urcă și vinde ce coboară, pe cele mai tranzacționate 40 de piețe Kraken, o dată pe săptămână.",
   "castiga_cand": "piețele au direcție",
   "dovada": {
    "net_an_pct": 29.6,
    "sharpe": 0.79,
    "t": 2.02,
    "inchis_net_an_pct": null,
    "scadere_max_pct": 41.4,
    "ani": 6.63
   },
   "vol_zi": 0.01711
  },
  {
   "id": "model2",
   "nume": "Modelul zilnic 2",
   "familie": "model",
   "parte": 1.0,
   "reducere": 0.5,
   "stare": "in_cont",
   "reguli": "Verdictul judecătorului: real, dar fragil. De aceea intră la jumătate din mărime, iar restul rămâne neinvestit. Mărimea devine întreagă după 26 de săptămâni, numai dacă netul e pe plus și execuția de la 13 săptămâni e bună: cost pe latură cel mult 1,5 × studiul și corelație zilnică de cel puțin 0,9 cu fluxul calculat.",
   "ce_face": "În fiecare noapte ordonează cele mai lichide 100 de piețe după câștigul calculat pe 7 zile. Cumpără puțin din multe și vinde puțin din multe, fără să depindă de încotro merge piața.",
   "castiga_cand": "monedele se despart între ele; în lunile de urcare puternică stă aproape pe zero",
   "dovada": {
    "net_an_pct": 6.9,
    "sharpe": 0.75,
    "t": 1.26,
    "inchis_net_an_pct": 16.6,
    "scadere_max_pct": 7.6,
    "ani": 2.47
   },
   "vol_zi": 0.00481,
   "baza": {
    "sharpe": 1.03,
    "ani": 4.45
   }
  },
  {
   "id": "model",
   "nume": "Modelul zilnic A",
   "familie": "model",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_exercitiu",
   "reguli": "Regula e înghețată la 24.12.2026. Lucrează numai în exercițiu.",
   "ce_face": "Ordonează zilnic cele mai tranzacționate 40 de piețe după ce a învățat din tot istoricul: LONG în frunte, SHORT în coadă, fiecare alegere ținută 7 zile.",
   "castiga_cand": "piața stă sau scade; pierde de obicei când urcă totul",
   "dovada": {
    "net_an_pct": 9.0,
    "sharpe": 0.46,
    "t": 0.7,
    "inchis_net_an_pct": null,
    "scadere_max_pct": 21.8,
    "ani": 1.9
   },
   "vol_zi": 0.01198
  },
  {
   "id": "finantare",
   "nume": "Finanțarea",
   "familie": "finantare",
   "parte": 0.5,
   "reducere": 1.0,
   "stare": "in_exercitiu",
   "reguli": "Verdictul judecătorului: real, dar fragil. Lucrează numai în exercițiu; dacă intră în cont, ia jumătate din partea unei surse.",
   "ce_face": "Ține LONG unde poziția e plătită sau costă puțin și SHORT unde mulțimea plătește mult, fără risc de piață.",
   "castiga_cand": "mulțimea e înghesuită într-un sens; contează puțin încotro merge piața",
   "dovada": {
    "net_an_pct": -6.1,
    "sharpe": -0.47,
    "t": -0.64,
    "inchis_net_an_pct": 21.6,
    "scadere_max_pct": 52.5,
    "ani": 2.7
   },
   "vol_zi": 0.00485,
   "baza": {
    "sharpe": 0.48,
    "ani": 4.68
   }
  },
  {
   "id": "formator",
   "nume": "Plasa adâncă",
   "familie": "formator",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_exercitiu",
   "reguli": "Lucrează în procesul ei, cu 10.000 USD virtuali ai ei și cu regula ei de oprire: la −5% se oprește definitiv. Contul numai o citește. Verdictul vine după cel puțin 30 de zile bune.",
   "ce_face": "Ține ordine virtuale departe de preț, de ambele părți, și prinde vânzările și cumpărările grăbite.",
   "castiga_cand": "cineva cumpără sau vinde în grabă, iar prețul revine",
   "dovada": {
    "net_an_pct": null,
    "sharpe": null,
    "t": null,
    "inchis_net_an_pct": null,
    "scadere_max_pct": null,
    "ani": null
   },
   "vol_zi": null
  },
  {
   "id": "pereche_neutra",
   "nume": "Perechea neutră",
   "familie": "pereche",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_exercitiu",
   "alaturi": true,
   "reguli": "Verdictul judecătorului (25.12.2026): trece numai pentru exercițiu. Lucrează cu banii ei: cel mult 35% din 10.000 USD, cel mult 10% pe o acțiune. Se închid toate când finanțarea medie pe 30 de zile a perechilor deschise scade sub 10% pe an. O pereche se închide când finanțarea pe 14 zile o plătim noi, când perpetuul stă o zi la peste 3% de acțiune sau înaintea unui dividend de peste 1% din preț. Intră în cont numai după 13 săptămâni, peste 7% pe an pe capitalul folosit, cu un nou verdict.",
   "ce_face": "Cumpără acțiunea tokenizată și vinde perpetuul aceleiași acțiuni, la fel de mare. Încasează finanțarea plătită de cei care vor LONG pe levier.",
   "castiga_cand": "mulțimea plătește ca să țină LONG pe acțiuni; încotro merge prețul nu contează",
   "dovada": {
    "net_an_pct": null,
    "sharpe": null,
    "t": null,
    "inchis_net_an_pct": 3.3,
    "scadere_max_pct": 0.5,
    "ani": null
   },
   "vol_zi": null
  },
  {
   "id": "doua_burse",
   "nume": "Două burse",
   "familie": "burse",
   "parte": 1.0,
   "reducere": 1.0,
   "stare": "in_exercitiu",
   "alaturi": true,
   "reguli": "Numai în exercițiu; judecătorul nu a judecat-o încă. Folosește 25% din 10.000 USD, împărțiți între Kraken și OKX, cel mult 25 de perechi. Marja se verifică în fiecare oră: sub 20% la o bursă, banii se egalează; sub 5% se închide tot, definitiv. O pereche se închide când diferența de finanțare s-a întors sau când prețurile celor două burse stau o zi la peste 3% unul de altul. Dacă netul pe 8 săptămâni e sub zero, se închide tot.",
   "ce_face": "Ține aceeași monedă sau acțiune LONG la o bursă și SHORT la cealaltă, la fel de mare, și încasează diferența dintre finanțările lor.",
   "castiga_cand": "cele două burse plătesc diferit pentru același lucru; încotro merge prețul nu contează",
   "dovada": {
    "net_an_pct": null,
    "sharpe": null,
    "t": null,
    "inchis_net_an_pct": null,
    "scadere_max_pct": null,
    "ani": null
   },
   "vol_zi": null
  }
 ]
}
""")
