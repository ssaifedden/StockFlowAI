# Achno khassek dir nta (machi l-code)

> Had l-fichier fih ghir l-7wayej li ma n9derch ndirhom ana: l-ma3loumat dyalek, l-9rarat, o l-livrables dyal PFA.
> L-code o l-plan technique kaynin f `docs/PFA_PLAN.md`. Kol ma tsali chi 7aja, dir ✅ 7daha.

## 1. Daba (sahlin, 30 d9i9a)

- [ ] **Smiytek f git.** 15 commit l-lekhrin tsjjlo b smiya `MDX`, o l-commits l-9dam b `salah saifeddene`.
  Bach ikono kamlin b nafs smiya: `git config --global user.name "Salah Saifeddine"` (ktebha kif bghiti tban l-jury).
- [ ] **Ma3loumat dyal PFA f `README.md`:** smiytek, l-école, l-encadrant, l-3am (2026), o l-filière. Kayn blasa f l-lowl dyal l-fichier.
- [ ] **Jerreb l-site b l-3 comptes** (Admin, Manager, Employé) men `test-users-credentials.txt`.
  Dor f ga3 l-pages b français o b l-3arbiya. Ila l9iti chi kelma ma 3jbatkch wla chi bug, kteb liya smiya dyal l-page o achno l9iti.
- [ ] **Ra3i l-tarjama:** nta li kat3ref achno katgol charikat f l-Maghrib (matalan "Bon de livraison", "Avoir", "Délai de paiement").
  Ila bghiti tbddel chi kelma, rah kayna f `frontend/src/locales/pages/<page>.ts`.

## 2. 9bel l-soutenance

- [ ] **Rapport dyal PFA.** Ana n9der nktb lik brouillon dyal kol chapitre men l-code (architecture, microservices, sagas, AI),
  walakin khassek t9rah, tzid l-contexte dyalek, o tbddel l-uslub bach iban dyalek. Golli "dir brouillon dyal rapport".
  Plan mo9tara7:
  1. Introduction o contexte (ERP l-charikat sghar f l-Maghrib)
  2. Étude de l'existant (Odoo, ERPNext, Zoho Inventory: kayn f `docs/PFA_PLAN.md` §2)
  3. Analyse des besoins (acteurs: Admin, Manager, Employé; cas d'utilisation)
  4. Architecture (9 microservices + AI, gateway, RabbitMQ, outbox/inbox, sagas)
  5. Réalisation (captures d'écran dyal kol module)
  6. Intelligence artificielle (prévision, point de commande, OCR; m3a les chiffres dyal précision)
  7. Tests o sécurité
  8. Conclusion o perspectives
- [ ] **Captures d'écran** dyal kol page (b français), l-rapport o l-slides. Khddem `python scripts/demo/seed_demo.py` 9bel bach tkon data zwina.
- [ ] **Slides dyal soutenance** (15–20 slide). Golli ila bghitini ndir lik brouillon.
- [ ] **Vidéo démo** (3–5 d9aye9) ila l-école katsm7: login → commande → facture TTC → paiement → dashboard → page AI.
  Hadi katn9dk ila l-réseau wla Docker t7bsso nhar l-soutenance.
- [ ] **Wrri l-encadrant l-scope:** 9 microservices + AI service. Tfahmo bli l-AI hiya "réapprovisionnement explicable" o OCR, machi chatbot.

## 3. 9rarat khasshom nta

- [ ] **Déploiement (phase 6, optionnel):** wach bghiti l-projet ikon online nhar l-soutenance (VPS, domain), wla ghir f l-PC dyalek?
  Ila online, khassek tkhtar wa7ed VPS (≈ 5–10 €/chhar) o tkhllsou nta.
- [ ] **GitHub:** wach l-repo ib9a privé wla public? Ila public, ra ma kayn 7tta secret f l-code (`.env` ma tsjjelch),
  walakin chouf wach l-école katsm7.
- [ ] **OCR:** l-provider `tesseract` kaykhdem f l-container, bla internet. Ila bghiti chi service cloud (Google, Azure), hadak kaykhllas o katsifto lih les factures.
  L-mo9tara7 dyali: n-b9aw b Tesseract.

## 4. 9bel ma t3rd l-projet l-chi 7ed

- [ ] Bddel les mots de passe: `docker compose ... exec auth-service python manage.py seed_demo_company --reset-passwords > test-users-credentials.txt`.
- [ ] Ma tsift l-7ad `.env` wla `test-users-credentials.txt`. Bjouj ma kaytsjjlouch f git.
- [ ] Ila bddelti PC: `docs/` + `README.md` fihom kifach tkhddem kolchi men zéro.
