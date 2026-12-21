# AgriAI AURA — CNN, administration et assistant RAG

## Lancer la plateforme

```bash
cd /home/abdelilah/AgriAI_AURA
./start.sh
```

- Dashboard et administration : http://127.0.0.1:8000
- Parcelle et survol virtuel : http://127.0.0.1:8000/explore
- Autre port : `./start.sh --port 8001`. Arrêt : Ctrl+C.

La plateforme a également été lancée pour la session courante comme service utilisateur `agriai-aura`. État : `systemctl --user status agriai-aura`. Arrêt : `systemctl --user stop agriai-aura`. Ce service temporaire ne configure pas de démarrage automatique au prochain démarrage du PC. Arrêtez-le avant de lancer manuellement le même port.

Le lanceur utilise `/home/abdelilah/nlp/bin/python` avec PyTorch, Pillow et NumPy déjà présents. Il ne faut pas utiliser `python -m http.server`, qui ne fournit pas l’API. Aucune compilation frontend n’est nécessaire.

## Premier accès et Gemini

1. Créer un mot de passe administrateur de 10 caractères minimum au premier accès.
2. Dans **Paramètres Gemini**, saisir une clé obtenue sur https://aistudio.google.com/apikey.
3. Choisir l’identifiant d’un modèle Gemini compatible avec les appels d’outils et disponible pour votre compte. Le modèle proposé est `gemini-3.1-flash-lite` ; il reste modifiable.
4. Enregistrer puis cliquer sur **Tester la connexion**.
5. Dans **Assistant AURA**, sélectionner éventuellement une détection et poser une question.

La clé est enregistrée dans `data/settings.json`, accessible seulement au compte système propriétaire (permissions 0600). Elle n’est jamais renvoyée par l’API. Le mot de passe est stocké sous forme de dérivation PBKDF2 avec sel, et les sessions expirent après 8 heures ou au redémarrage du serveur. Le serveur est lié uniquement à 127.0.0.1 ; cette installation est prévue pour un poste local, pas un déploiement public multi-utilisateur.

Variables facultatives : `GEMINI_API_KEY`, `GEMINI_MODEL`, `AGRIAI_PYTHON`, `PLANT_CNN_DIR`, `AGRIAI_DATA`. Une clé enregistrée dans l’interface prend priorité sur celle de l’environnement. Le bouton Retirer supprime uniquement la clé enregistrée, pas une variable d’environnement.

## Dashboard et détections

**Nouvelle analyse** accepte des photos JPG, PNG ou WebP (10 Mo et 25 millions de pixels maximum par image, jusqu’à 12 à la fois). Le modèle reste le CNN existant, sans réentraînement. L’interface affiche : plante prédite, maladie ou classe saine, score, trois premières classes, date, miniature et statut « À examiner / Examinée ».

L’historique est enregistré dans SQLite et survit aux rechargements et redémarrages. Les statistiques et graphiques proviennent exclusivement des analyses enregistrées ; aucune donnée de démonstration n’est ajoutée au dashboard. Recherche, filtres par culture/état, export CSV et discussion liée à une détection sont disponibles. Le statut « Examinée » indique un suivi manuel et ne valide pas le diagnostic.

L’exploration virtuelle reste disponible : le survol déclenche les analyses et celles-ci alimentent également le dashboard. Le mode sans photos conserve ses exemples explicitement simulés.

## RAG et sources

`knowledge.py` contient 9 synthèses françaises relues, avec liens et date de consultation (24 novembre 2026), à partir des services universitaires Minnesota Extension, UC IPM, UF/IFAS et UMass. Elles couvrent les maladies des 15 classes du CNN : tache bactérienne, alternariose, mildiou, cladosporiose, septoriose, acariens, taches cibles, TYLCV et mosaïque. Les classes saines sont traitées comme une absence de signe reconnu par le classifieur, pas une preuve d’absence de maladie.

La récupération est **lexicale**, avec normalisation des accents, synonymes français/anglais et correspondance exacte entre classe CNN et thème. Ce petit corpus est indexé en mémoire ; il n’utilise pas d’embeddings ni de base vectorielle. La bibliothèque affiche les synthèses et les liens originaux. Il s’agit d’un corpus préparé et consultable hors ligne, pas d’une navigation web autonome en temps réel.

Avec Gemini configuré, `rag.py` exécute une boucle d’outils limitée à quatre appels au modèle :

1. Recherche initiale utilisant la question et la détection sélectionnée.
2. Gemini peut appeler `search_knowledge`, `read_source` ou `get_detection`, reformuler sa recherche et consulter d’autres fiches.
3. Réponse en français avec références `[S1]` à `[S9] et liens consultables.
4. Contrôle des identifiants cités et des URL par rapport aux documents récupérés. Réponse sans citation attendue ou avec référence inconnue : retour aux fiches documentaires.

Ce contrôle vérifie l’existence des références, **pas automatiquement la validité de chaque phrase**. Le prompt interdit les doses inventées, les prétentions d’homologation locale et les traitements curatifs des viroses. Les sources proviennent de contextes américains et nécessitent une adaptation agronomique locale.

Sans clé, en cas de quota ou de panne, l’interface indique **Mode documentaire** et affiche les fiches pertinentes ; elle ne prétend pas qu’un LLM a répondu.

Gemini reçoit la question, les six derniers messages, les métadonnées de la détection sélectionnée (dont le nom du fichier) et les sources récupérées. Les images et miniatures ne lui sont pas envoyées. Les appels consomment le quota et éventuellement les crédits de votre compte Gemini.

## Modèle CNN

- Modèle : `PlantCNN`, CNN conçu pour le projet et entraîné à partir de zéro (5 blocs convolutifs, 4,85 M de paramètres). 99,71 % d'accuracy et 0,9973 de macro-F1 sur les 3 095 images de test. Détails dans `archive/plant_cnn/README.md`.
- Poids : `archive/plant_cnn/runs/main/best_model.pt` (modifiable avec `PLANT_CNN_DIR`).
- Architecture importée depuis `archive/plant_cnn/train_cnn.py`, chargement unique sur CPU en mode évaluation (~0,4 s par image).
- Architecture, ordre des classes et taille lus dans le checkpoint.
- Orientation EXIF, RGB, redimensionnement bilinéaire 224 × 224, CHW, normalisation `x / 127.5 - 1`, softmax.

Un score élevé n’est pas une confirmation de maladie. Le modèle ne rejette pas automatiquement les images hors domaine. Le drone et la parcelle restent virtuels.

## Données et fichiers

- `dashboard.html`, `dashboard.css`, `dashboard.js` : nouvelle administration responsive.
- `index.html`, `style.css`, `app.js` : exploration virtuelle.
- `server.py` : API, routes statiques explicitement autorisées, CNN.
- `storage.py` : authentification, configuration et historique SQLite.
- `rag.py`, `knowledge.py` : agent Gemini, récupération et corpus sourcé.
- `data/aura.sqlite3` : résultats et miniatures JPEG (360 px maximum). Les originaux ne sont pas conservés.
- `data/settings.json` : paramètres privés. Ne pas partager ce fichier.

La navigation et les discussions restent dans la session du navigateur ; les détections et leurs miniatures sont persistantes. Les routes administrateur exigent une session. Le contrôle d’origine bloque les requêtes provenant d’un autre site et le contrôle d’hôte limite l’accès aux noms locaux attendus.

## Validation

```bash
cd /home/abdelilah/AgriAI_AURA
/home/abdelilah/nlp/bin/python -m unittest discover -s tests -v
```

12 tests couvrent récupération par maladie, couverture des classes, manque de sources, mode sans clé, boucle d’outils simulée, citations inconnues, quotas, limite de boucle, détection saine, authentification et persistance.

Un test navigateur est disponible dans `tests/browser.cjs`, avec Playwright et Chrome. Il doit être exécuté contre une **base de test vide**, jamais votre historique réel :

```bash
AGRIAI_DATA=/tmp/aura-test-neuf ./start.sh --port 8002
# Dans un autre terminal, avec Playwright installé :
PLAYWRIGHT_PATH=/chemin/vers/node_modules/playwright node tests/browser.cjs
```

Le test crée son administrateur de test, effectue six inférences réelles, vérifie les filtres, la revue, le chat documentaire, les sources, le masquage de la clé, les protections d’accès, le CSV, la persistance après rechargement et les vues mobile/ordinateur. Le flux Gemini réel requiert votre clé ; les tests unitaires de l’agent utilisent des réponses simulées.


## Joystick Logitech Extreme 3D Pro

Sur la page `/explore`, le navigateur lit le joystick via Gamepad API. Reliez le joystick avant d’ouvrir la page, cliquez dans l’exploration, puis appuyez sur un bouton ou bougez le manche pour que le navigateur le détecte. Le statut en haut indique la connexion. Le manche déplace le drone dans la parcelle virtuelle ; la glissière ajuste son altitude. Quand des photos sont chargées, bouton 2 bascule entre le trajet automatique et le pilotage manuel ; le bouton 1 analyse la photo la plus proche du drone (distance maximale 1,35 unité). Sans photos, bouton 1 lance ou met en pause la mission et bouton 2 revient au point de départ. Boutons 3 et 4 : tourner la vue. Glisser sur la scène tourne la caméra ; la molette ajuste le zoom. Le pilotage manuel est désactivé quand des photos sont chargées pour préserver le parcours de capture. Cette commande agit uniquement sur le drone illustré dans le navigateur, aucun appareil physique n’est piloté. Si l’API navigateur n’expose pas le joystick, utiliser Chrome/Chromium récent sur localhost et vérifier l’axe affiché par le navigateur.

## Rapports PDF rédigés par Gemini

- **Rapport d’une analyse** : bouton « Rapport PDF · Gemini » dans la fiche d’une analyse. Contient la photo, la classe prédite par le CNN, le top 3, puis un résumé, une interprétation, les symptômes à vérifier, des recommandations et les points à confirmer, rédigés par Gemini, avec les sources citées.
- **Bilan global** : bouton « Rapport global PDF · Gemini » dans Historique. Contient les chiffres clés, les maladies suspectées, une synthèse, des constats, des recommandations, des priorités et le tableau de toutes les analyses.
- **Configuration** (Paramètres → Rapports PDF · Gemini) : les rapports utilisent la clé Gemini de l’assistant (Paramètres → Assistant). Modèle des rapports facultatif (vide = modèle de l’assistant, vérifiable avec « Tester Gemini »), URL de l’endpoint, jeton facultatif envoyé en `Authorization: Bearer`. Variables d’environnement possibles : `GEMINI_API_KEY`, `AURA_REPORT_MODEL`, `AURA_REPORT_ENDPOINT`, `AURA_REPORT_TOKEN`.
- **Envoi** : `POST` en `multipart/form-data` vers l’endpoint, fichier dans le champ `file`, plus les champs `report_type` (`detection` ou `summary`), `generated_at`, `filename`, `source`, et pour une analyse `detection_id`, `class_name`, `confidence` (ou `detections_count` pour le bilan). Une réponse 2xx compte comme un envoi réussi.
- Chaque PDF est aussi enregistré dans `data/reports/`, même si l’endpoint n’est pas configuré ou refuse l’envoi. Gemini reçoit les résultats du CNN et des fiches documentaires, jamais les photos. Chaque génération consomme un appel Gemini (quota de la clé).
- API : `POST /api/v1/reports/detections/{id}`, `POST /api/v1/reports/summary`, `GET|POST /api/v1/reports/settings`, `POST /api/v1/reports/settings/test`, `GET /api/v1/reports/files/{nom}.pdf`. Code : `report.py` (PDF avec fpdf2).
