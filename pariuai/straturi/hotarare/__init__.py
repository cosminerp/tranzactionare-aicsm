"""Stratul 3, hotărârea: ce se face cu ce știu simțurile. Aici se judecă o singură dată costul.

  `parere.py`    ce ne așteptăm să facă fiecare piață, în pb: simțurile dovedite, adunate simplu, fiecare pe măsura ei (nimic învățat aici)
  `iesirea.py`   cât ținem o poziție după ce s-a umplut: cât părerea e de partea ei, ordinul de ieșire se retrage; altfel stă la 3 jumătăți de spread și se strânge în două ore
  `plasa.py`     de ce parte și cât de adânc stau ordinele: la câștigul așteptat al fiecărei lățimi se adună părerea
  `ceasul.py`    încercarea „ceasul de 4 ore”: suratele contează numai în jurul orelor fixe (numai umbră; judecată de `protocol_ceas.json`)
  `sageata.py`   intrarea imediată: numai când părerea trece de costul întreg, cu margine (azi tace: niciun simț nu e atât de bun)

De ce așa (Arena, 25.12.2026, simțuri artificiale cu legătură știută, 39 de zile ascunse, condiții aspre): o informație mică despre direcție nu plătește costul unei intrări imediate; pusă numai în
partea plasei nu aduce nimic; banii vin din cât ținem o poziție care oricum s-a deschis cu ordin în repaus, fiindcă așteptarea nu costă comision.
Regula de siguranță: m = 0 sau ok = 0 înseamnă exact contul de azi, bit cu bit (test).

Fișierele cu `pas(modele, S, L, c)` sunt creierele de pe ecran (VIU.md, „Stratul 2 și 3”); celelalte sunt unelte."""
