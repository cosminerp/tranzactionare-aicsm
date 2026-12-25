import json, hashlib, time
f = '<lucru>/s_gemeni/livrare/protocol.json'; P = json.load(open(f))
P['adaugat_dupa_DEV_inainte_de_TEST'] = {
 'cand': time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime()),
 '1_cotatii_absurde': 'DEV a arătat cotații-fantomă (GLDX 0,3% din timp, US100 4% din timp cu spread de peste 300 pb, unele de 60–100%). Regulă nouă, valabilă peste tot: când spreadul total e peste 100 pb, piața se socotește închisă; nu se intră și nu se iese până la prima cotație bună.',
 '2_varianta_aleasa': 'W = 48 h, k = 2, pentru toate familiile. DEV 5.08–30.09.2026, gemenii 1–4, imediat: +26,6 pb pe tranzacție, t 1,36, 32 de tranzacții (W168 k2: t 1,41, sub pragul de 0,3 diferență, deci W mijlociu); în așteptare (formula): +24,4 pb, t 2,44, 66 de tranzacții, cel mai mare din șase.',
 '3_ce_a_aratat_DEV': 'Închiderea depărtării aduce 20–50 pb, mai puțin decât costul; plusul vine din finanțare, aproape numai la GLDX (SHORT GLDX, LONG XAU). Aurul fără GLDX pierde în toate variantele.',
 '4_ipoteza_a_doua_H2': {
  'ce': 'Purtarea finanțării între gemeni: regula C4 din studiul TRADIȚIONAL, neschimbată (nicio cifră aleasă de mine): media finanțării pe 14 zile încheiate; SHORT cel mai scump, LONG cel mai ieftin, 0,5 + 0,5; intră dacă jumătate din diferență × 30 de zile depășește costul celor două picioare; iese când diferența devine negativă; se schimbă numai dacă plusul acoperă costul. Decizie la 00:00 UTC.',
  'grupe': ['aur, 4 contracte (XAU, XAUT, PAXG, GLDX): PRINCIPALA', 'aur, 3 contracte (fără GLDX)', 'Nasdaq (US100, QQQX)'],
  'de_ce_acum': 'DEV mi-a arătat că plusul gemenilor e finanțare. Regula exista deja, scrisă de altcineva înainte, iar perioada ei închisă (1.09–23.12) nu a fost deschisă de nimeni.',
  'DEV_vazut': 'aur 4: +47% pe an la expunere totală 1 (preț +0,4, finanțare +48,1, cost 1,3), t 3,8, 55 de zile; aur 3: −1,9%; Nasdaq: +17%, t 1,0, 21 de zile',
  'criteriul': 'pe TEST: net pe an pe plus cu t (Newey–West, 5 zile) >= 2,5; pe plus la cost ×1,5; pe plus în fiecare din cele trei luni; scădere maximă sub 3% la expunere 1; piciorul GLDX executabil la cel puțin 2.000 USD (din tranzacțiile și cotațiile reale)',
  'incercari_in_plus': 3},
 '5_ce_NU_am_vazut': 'niciun preț, nicio finanțare și niciun rezultat al gemenilor de după 30.09.2026 (familia 5: după 14.11)'
}
s = json.dumps(P, ensure_ascii=False, indent=1); open(f, 'w').write(s); open('<lucru>/s_gemeni/livrare/protocol.sha256', 'a').write(hashlib.sha256(s.encode()).hexdigest() + '  protocol.json (după DEV, înainte de TEST)  ' + time.strftime('%d.%m.%Y %H:%M:%S UTC', time.gmtime()) + '\n')
