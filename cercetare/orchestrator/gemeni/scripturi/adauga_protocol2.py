import json, hashlib, time
f = '<lucru>/s_gemeni/livrare/protocol.json'; P = json.load(open(f))
P['adaugat_inainte_de_deschidere_2'] = {
 'cand': time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime()),
 'DEV_verii_W48_k2': 'imediat, net pe tranzacție: Coreea −17,0 pb (23), petrol −33,1 (14), MSTRX −60,8 (38), COINX −11,2 (44); în așteptare: −7,3 / −11,6 / −40,3 / +7,5. Niciun văr nu e pe plus la imediat. Observat, fără să schimb alegerea: COINX cu W 168 h e pe plus pe DEV (t 1,9).',
 'DEV_lung_orar_W48_k2': 'cotații adevărate la oră, până la 4.08.2026: GLDX–XAUT imediat +35,2 pb (32 de tranzacții, t 1,93), în așteptare +44,3 (44, t 2,78); XAUT–PAXG imediat +17,0 (19 în 11 luni, t 1,85), în așteptare +9,9 (39, t 1,93)',
 'eveniment_cunoscut': 'EWY: dividend de 11,5% pe 15.12.2026. Tranzacțiile EWY deschise peste 14–16.12 se scot din medie și se arată separat (banii dividendului nu sunt în preț).',
 'tranzactii_publice': 'la deschidere există pentru toți gemenii 1–4 și pentru EWY, SAMSUNG, BRENTOIL, MSTRX; lipsesc SKHY, WTIOIL, COINX, XBT: familiile 5–8 se execută la prima cotație de după semnal (5 minute mai târziu)',
 'H2_riscul': 'se raportează și oră cu oră: cea mai rea oră, cele mai rele 24 h, scăderea; plus ce s-ar fi întâmplat la expunere totală 2×, 5×, 10×'
}
s = json.dumps(P, ensure_ascii=False, indent=1); open(f, 'w').write(s); open('<lucru>/s_gemeni/livrare/protocol.sha256', 'a').write(hashlib.sha256(s.encode()).hexdigest() + '  protocol.json (ultima formă înainte de TEST)  ' + time.strftime('%d.%m.%Y %H:%M:%S UTC', time.gmtime()) + '\n'); print(open('<lucru>/s_gemeni/livrare/protocol.sha256').read())
