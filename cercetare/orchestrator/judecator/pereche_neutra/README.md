# Judecătorul: perechea neutră pe acțiuni (25.12.2026)

**Verdict: TRECE, dar numai pentru exercițiu, la 35% din capital.** Dividendele aproape nu contează (−0,05 puncte pe an). Cifra de folosit nu e +4,0%, ci **circa +3,3% pe an pe cont** (între 2,8 și 3,7, după cum se măsoară), **adică 8–10% pe capitalul folosit**, din august 2026. Sunt numai 5 luni bune, fără DEV, iar finanțarea scade: la nivelul din decembrie rămân circa +2,6% pe cont, puțin peste pragul de 7% pe capital.

## Cele cinci întrebări
1. **Dividendele, pe fluxul studiului** (10 pb, rezervă 35%): fără ele +3,72% pe cont; A (SHORT plătește brut) +3,67%; B (amândouă net) +3,69%; cel mai rău caz, în care spotul nu primește nimic, +3,64%. Au fost numai 6 date ex cu perechea deschisă, cu poziții de 2–4% din cont.
2. **Plățile nu sunt în istoricul de finanțare.** La nicio dată ex nu apare o oră cu o plată cât dividendul. Kraken scrie că SHORT-ul plătește „o singură plată” la data ex, separat. Studiul nu a scăzut-o.
3. **Prețurile spot sunt ajustate înapoi cu dividendul net.** Două măsurători: 0,67 din dividend e deja în preț (SPY: 0,70). Deci studiul are deja jetoanele la spot, dar nu și plata SHORT-ului.
   **Atenție la calcul:** pe istoric se scade tot dividendul (A) sau 0,7 din el (B). Pe cotații vii, în exercițiu, corecția rămâne 0,3 din dividend (A) sau zero (B).
4. **Cu 10 pb pe spot și rezerva de 35%:** +3,72%. Scăderea vine din rezervă; costul în plus e de numai 0,1 puncte și se pierde în zgomot.
5. **Trece?** Da, după pragurile fixate dinainte (tabelul de mai jos), dar nu poate primi mai mult decât exercițiul.

## Ce am găsit în plus: cele două părți erau la ore diferite
În studiu, prețul spot de la „deschidere” e prima tranzacție a zilei, iar al perpetuului e ultimul dinainte de 00:00. O parte din câștig vine din prețuri vechi.

| Execuția, cu 10 pb, 35%, dividende A | Pe cont | Pe capitalul folosit |
|---|---|---|
| Ca în studiu | +3,7% | 10,8% |
| Amândouă la închiderea zilei / la prețul mediu al zilei | +2,75 / +2,86% | 8,1 / 8,4% |
| **Baza la ordin, măsurată pe 5 zile (cel mai puțin zgomot)** | **+3,3%** | **9,7%** |

## Pragurile mele, pe execuția în aceeași clipă
| | Prag | Rezultat |
|---|---|---|
| Net pe capitalul folosit | ≥ 7% | 8,1–9,7% |
| La spread ×3 | ≥ 4% | 7,0–7,1% |
| Scădere pe cont | sub 1% | 0,47% |
| Acțiuni pe plus | 2 din 3 | 14–15 din 17; cea mai mare aduce 22% |
| Finanțare la jumătate (fără prag) | – | 1,0–1,6%, sub banii fără risc |

- **Refacere:** cod propriu, corelație 1,0000 cu fluxul studiului, +4,02% față de +4,01%.
- **Finanțarea pe valoarea SHORT-ului, pe an:** iulie 25%, august 21%, septembrie 17%, octombrie 17,5%, noiembrie 16%, decembrie 14,5%. Pentru 7% pe capital trebuie circa 14%; sub circa 10%, banii fără risc aduc mai mult.

## Capital și oprire
- **35% din cont e plafonul.** Rezerva e de 9,1% din cont; ziua de 09.04.2025 ar cere 6,6%, iar o acțiune cu +50% ar cere 3,0%. Un ordin ia cel mult 0,84% din volumul spot al unei zile, la 10.000 USD.
- **Rămân opririle lui MANAGER.** Adaug două: iese când finanțarea medie pe 30 de zile a perechilor deschise scade sub 10% pe an (frâna din modul, 4%, e prea jos: acolo perechea pierde), și nu se ține nicio pereche peste un dividend de peste 1% din preț.
- **De ce a doua:** la EWY (11,5% pe 15.12), SHORT-ul a plătit și 7,5 USD finanțare în 29 de ore, din care 7 la plafonul de 0,5% pe oră. O pereche ținută ar fi pierdut 6–8% din poziție. Studiul nu o ținea.

**În exercițiu, de măsurat:** baza la intrare și la ieșire, pe cotații din aceeași clipă; spreadul noaptea și în weekend. **Neacoperit:** emitentul tokenului și bursa.

**Fișiere:** `protocol.json`, `rezultat.json`, `flux_pereche_cu_dividende.csv`, `pereche_mea.py`, `executie_cinstita.py`, `baza_robusta.py`, `verdict_pereche.py`, `masoara_pereche.py`, `ore_pereche.py`, `dividende.py`, `plati_in_finantare.py`, `preturi_ajustate.py`, `cat_e_in_pret.py`.
