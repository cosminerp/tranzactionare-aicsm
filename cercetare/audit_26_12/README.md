# Verificarea auditului Pascal

Versiunea este [cbd641a2c1f5ac2ad24f22e761d71ddf0f48860d](https://github.com/cosminerp/tranzactionare-aicsm/tree/cbd641a2c1f5ac2ad24f22e761d71ddf0f48860d). Arhiva nu include depozitul și nici datele private. Raportul în format Markdown conține trimiterile la liniile verificate.

## Reproducere în mediu de test

Se folosește o copie separată a reviziei indicate, cu dependențele din requirements.txt. Rularea documentată s-a făcut pe Linux cu Python 3.12.16, NumPy 2.3.5, pandas 2.2.3 și Node.js 24.24.0. E suficient un mediu de analiză separat de calculatorul de tranzacționare. Probele locale nu au nevoie de conectare la burse sau de un model de limbaj pornit.

Dezarhivează separat, apoi din rădăcina copiei de test rulează cu interpretul mediului de test, adaptând calea către script.

```sh
python /cale/catre/audit/ruleaza.py
```

Scriptul setează simularea, izolează datele într-un director temporar și rulează probele în procese separate. Fără Node.js se omite proba de afișare. Păstrează rezultatele din arhivă pentru comparație. Orele, numele copiilor de siguranță și ultimele zecimale pot varia. Codul zero la probe înseamnă că scenariile s-au executat. Compară valorile cu raportul pentru a vedea efectul. Unele verificări afirmă explicit comportamentul eronat al acestei versiuni și trebuie inversate după reparație. Fragmentele citite pe numere de linie sunt strict pentru revizia indicată.

## Ce verifică fiecare probă

| Fișier | Constatări și rezultate urmărite |
|---|---|
| bani_directie.py și bani.py | 1–6, 8, 9. Primul importă al doilea. Proba completă de rotație a Direcției este linia «after second filled», 5,9892×. Linia «second» este proba separată cu ținte date direct executantului. Testul direct al unei cotații suspendate izolează o funcție și nu dovedește singur că fluxul exterior i-ar transmite acel mesaj. |
| prudent.py | 7, 14, 15, A11. Aplică funcții și fragmentele originale de calcul cu intrări sintetice, apoi ponderarea și frâna pe seriile publice. |
| geo.py | 10–12, 19. Cazuri la limita de lungime, salt de preț, examen incomplet, calculul la 12 teste. |
| geo2.py și geo3.py | 19 și 10. Dependența în timp și efectul duratei finale asupra selecției. |
| geo6.py și geo7.py | 16 și 13. Corecții de bare și numărarea cazurilor recuperate. |
| probe_control.py | 17, 18, 20 și bănuiala 5. Baze temporare, intervenții simulate asupra fișierelor și a procesului copil, calcul binomial exact. |
| probe_ecran.js | 20. Fragmente originale din ai.js, cu ceas și afișaj simulate. |

## Documente în arhivă

- rezultate.txt cu ieșirea efectivă a probelor suplimentare, păstrată pentru comparație.
- teste.tsv cu cele 17 programe din depozit rulate separat și codurile de ieșire din ultima rundă. Fiecare se rulează individual din rădăcina proiectului, de exemplu `python tests/test_geometrie.py`.
- fisiere.tsv cu inventarul local de 340 de fișiere și identificatorii Git calculați pe conținut. Fișierele suplimentare preluate ca suport sunt marcate separat.
- Audit_Pascal_cbd641a.md cu raportul integral, inclusiv condițiile în care fiecare constatare ar fi retrasă.
