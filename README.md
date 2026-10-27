# medical-platform — M3 — Plateforme web : frontend et backend

> **Squelette d'architecture** : ce dépôt contient l'arborescence, le rôle de chaque fichier et les contrats à respecter. **Aucune logique n'est écrite** : c'est au responsable (Membre 3) de l'implémenter.

## 1. Rôle
Seul composant exposé au navigateur : afficher l'interface, valider chaque demande, créer l'identifiant de requête, détecter l'intention UNE seule fois, la transmettre à M4 et présenter un résultat lisible (réponse, clarification ou erreur).

**Pile technique :** Django 5.2 + DRF (API), gabarit HTML + JavaScript natif et CSS servis par Django (aucun framework JS imposé), requests/httpx pour appeler M4

**Port :** 8003

## 2. Responsabilités
- Frontend : saisie, affichage distinct des trois états (réponse / clarification / erreur), indicateur d'attente, anti double-envoi, avertissement médical
- Conversation de diagnostic : afficher la question et ses options, conserver `diagnosis_state` dans le navigateur, le renvoyer avec `answer`, afficher les hypothèses finales ou la consigne d'urgence, permettre d'abandonner
- Backend : valider (non vide, ≤ 2000, types), créer X-Request-ID, détecter l'intention (appointment | symptom_question | general_question | unknown) avec indicateur de confiance
- Si `diagnosis_state` présent : AUCUNE détection, intention = symptom_question, `answer` obligatoire ; un texte libre sans état est une nouvelle demande (fin du diagnostic)
- unknown ou confiance < seuil → clarification sans appel à M4 (DV-05 option A)
- Transformer la réponse normalisée de M4 en réponse affichable (answer, appointment, clarification, question, diagnosis) ; déduire disclaimer_required
- Traduire les erreurs en messages affichables, sans trace technique ; journaliser l'intention et la confiance sans le texte
- Posséder la liste fermée des intentions, le jeu d'évaluation et l'évaluation de la détection (DV-07)

## 3. Hors périmètre (ne pas faire)
- Router vers M1/M2 (M4) ; exposer M4, un service ou un jeton au navigateur
- Calculer un diagnostic ou donner un conseil médical (il affiche ce qu'il reçoit)
- Lire ou modifier le jeton d'état ; conserver l'historique ou authentifier (hors version de base)
- Gérer plusieurs intentions dans un message (OPT-07, reporté)

## 4. Qui appelle qui
- **Appelé par :** Le navigateur (HTTP public de la plateforme)
- **Appelle :** M4 uniquement : POST /v1/orchestrate avec X-Request-ID et X-Internal-Token

## 5. Interfaces
| Méthode | Chemin | Accès | Contenu |
|---|---|---|---|
| GET | `/` | Aucun | Interface web |
| GET | `/api/v1/health` | Aucun | 200/503 ; components.classifier loaded|missing, components.orchestrator up|down|unknown |
| POST | `/api/v1/messages` | Aucun jeton côté navigateur | Corps : `message` (nouvelle demande) OU `diagnosis_state` + `answer{question_id,value}`. Réponse : status success|clarification|error, request_id, intent, type answer|appointment|clarification|question|diagnosis, data, diagnosis_state (si question), disclaimer_required |

Règles communes (voir `00_LISEZ-MOI.md` à la racine du ZIP) : JSON UTF-8 ; `X-Request-ID` ; `X-Internal-Token` ; format d'erreur commun ; dates ISO 8601 avec décalage.

## 6. Arborescence commentée
```
medical-platform/
├── .github/
│   └── workflows/
│       └── ci.yml   # CI : checkout, Python 3
├── config/
│   ├── __init__.py   # Paquet de configuration
│   ├── asgi.py   # Point d'entrée ASGI (non utilisé en version de base)
│   ├── settings.py   # Configuration lue **uniquement** dans les variables d'environnement (v
│   ├── urls.py   # Routes racine : /health sans jeton, puis le préfixe versionné du servi
│   └── wsgi.py   # Point d'entrée gunicorn : config
├── data/
│   └── eval_intents.csv   # Jeu d'évaluation étiqueté (colonnes message,intent) ; commencer par le
├── docs/
│   └── openapi.yaml   # Contrat OpenAPI 3
├── simulators/
│   └── m4_stub.py   # Stub autonome de M4 (bibliothèque standard) qui répond selon le contra
├── static/
│   └── web/
│       ├── api.js   # fetch POST /api/v1/messages ; délai navigateur 40 s ; empêche le doubl
│       ├── app.js   # Point d'entrée : branche les événements, appelle api
│       ├── state.js   # Conservation en mémoire de diagnosis_state pendant le dialogue ; suppr
│       ├── style.css   # Styles ; états visuellement distincts ; lisible sur mobile
│       └── ui.js   # Rendu des trois états et des types (réponse + sources, rendez-vous, qu
├── templates/
│   └── web/
│       └── index.html   # Page unique : zone de saisie, fil des messages, zone d'état (réponse /
├── tests/
│   ├── __init__.py
│   ├── test_api_contract.py   # Schéma de /api/v1/messages et /api/v1/health, aucun champ interne expo
│   ├── test_errors.py   # M4 injoignable, lent, réponse hors contrat → erreurs affichables sans 
│   ├── test_intent.py   # Jeu de phrases commun et évaluation
│   ├── test_mapping.py   # Transformation de chaque type de réponse M4
│   ├── test_service_flow.py   # Bypass diagnostic, texte libre = nouvelle demande, clarification sans 
│   └── test_validation.py   # Entrées invalides rejetées avant tout appel sortant
├── web/
│   ├── intent/
│   │   ├── __init__.py   # Paquet de détection d'intention
│   │   ├── base.py   # Liste FERMÉE des 4 intentions ; interface IntentClassifier
│   │   ├── evaluate.py   # Calcul précision, rappel, F1 par intention, matrice de confusion, taux
│   │   └── rules.py   # Classifieur de base à règles (mots-clés pondérés) pour démarrer ; la m
│   ├── management/
│   │   ├── commands/
│   │   │   ├── __init__.py   # Paquet des commandes
│   │   │   └── evaluate_intents.py   # `manage
│   │   └── __init__.py   # Paquet des commandes
│   ├── __init__.py   # Paquet applicatif
│   ├── api_urls.py   # Routes /api/v1/messages et /api/v1/health
│   ├── apps.py   # Déclaration ; instancie le classifieur d'intention au démarrage
│   ├── disclaimer.py   # Texte de l'avertissement et règle disclaimer_required (vrai pour sympt
│   ├── errors.py   # ApiError et codes communs ; messages français affichables ; retryable
│   ├── m4_client.py   # Client HTTP vers M4 : POST /v1/orchestrate avec X-Request-ID et X-Inte
│   ├── mapping.py   # Transforme la réponse normalisée de M4 en réponse du navigateur selon 
│   ├── middleware.py   # X-Request-ID créé ici (M3 est l'origine), propagé à M4 ; pas de jeton 
│   ├── page_urls.py   # Route / (interface)
│   ├── serializers.py   # Validation du corps : message XOR (diagnosis_state + answer), longueur
│   ├── service.py   # Cas d'usage `handle_message` : valider → (bypass diagnostic ?) → détec
│   └── views.py   # MessageView, HealthView, IndexView : fines
├── .dockerignore   # Exclut 
├── .env.example   # Liste de toutes les variables avec des valeurs FACTICES (change-me-…)
├── .gitignore   # Ignore 
├── Dockerfile   # Image python:3
├── README.md   # Guide du dépôt
├── manage.py   # Point d'entrée Django (commandes : runserver, migrate, test, commandes
└── requirements.txt   # Django, djangorestframework, requests, gunicorn, whitenoise (fichiers 
```

### Détail du rôle de chaque fichier
- `manage.py` — Point d'entrée Django (commandes : runserver, migrate, test, commandes de gestion du dépôt).
- `config/__init__.py` — Paquet de configuration.
- `config/settings.py` — Configuration lue **uniquement** dans les variables d'environnement (voir .env.example).
    - DJANGO_SECRET_KEY obligatoire hors DJANGO_DEBUG=1 : le démarrage échoue explicitement s'il manque
    - ALLOWED_HOSTS lu dans DJANGO_ALLOWED_HOSTS (en Docker : le nom du service, ex. m1)
    - EXCEPTION_HANDLER DRF = gestionnaire d'erreurs du dépôt ; parseur JSON uniquement
    - journaux JSON corrélés par request_id, jamais de contenu de demande ni de donnée de santé
- `config/urls.py` — Routes racine : /health sans jeton, puis le préfixe versionné du service.
- `config/wsgi.py` — Point d'entrée gunicorn : config.wsgi:application.
- `config/asgi.py` — Point d'entrée ASGI (non utilisé en version de base).
- `.env.example` — Liste de toutes les variables avec des valeurs FACTICES (change-me-…). Le vrai .env n'est jamais committé.
- `.gitignore` — Ignore .env, environnements virtuels, caches Python, bases locales.
- `.dockerignore` — Exclut .git, .env, caches, docs lourds de l'image Docker.
- `Dockerfile` — Image python:3.12-slim, utilisateur non-root, installation des dépendances, ENTRYPOINT/CMD gunicorn sur le port 8003, HEALTHCHECK sur /health.
- `.github/workflows/ci.yml` — CI : checkout, Python 3.12, installation, `manage.py check`, `manage.py test`, puis job `docker build`.
- `requirements.txt` — Django, djangorestframework, requests, gunicorn, whitenoise (fichiers statiques).
- `docs/openapi.yaml` — Contrat OpenAPI 3.0 de M3 (/api/v1/messages, /api/v1/health).
- `web/__init__.py` — Paquet applicatif.
- `web/apps.py` — Déclaration ; instancie le classifieur d'intention au démarrage.
- `web/errors.py` — ApiError et codes communs ; messages français affichables ; retryable.
- `web/middleware.py` — X-Request-ID créé ici (M3 est l'origine), propagé à M4 ; pas de jeton interne exigé côté navigateur.
- `web/serializers.py` — Validation du corps : message XOR (diagnosis_state + answer), longueurs, types.
- `web/service.py` — Cas d'usage `handle_message` : valider → (bypass diagnostic ?) → détecter → clarification ou appel M4 → mapper. C'est le cœur testable, sans HTTP.
- `web/m4_client.py` — Client HTTP vers M4 : POST /v1/orchestrate avec X-Request-ID et X-Internal-Token ; délai M4_TIMEOUT_S ; traduit connexion refusée → SERVICE_UNAVAILABLE, délai → SERVICE_TIMEOUT, réponse hors contrat → INVALID_SERVICE_RESPONSE ; aucun réessai sur un rendez-vous.
- `web/mapping.py` — Transforme la réponse normalisée de M4 en réponse du navigateur selon le type (answer, appointment, question, diagnosis) ; masque `service` et tout champ interne.
- `web/disclaimer.py` — Texte de l'avertissement et règle disclaimer_required (vrai pour symptom_question, sinon valeur du service).
- `web/views.py` — MessageView, HealthView, IndexView : fines.
- `web/api_urls.py` — Routes /api/v1/messages et /api/v1/health.
- `web/page_urls.py` — Route / (interface).
- `web/intent/__init__.py` — Paquet de détection d'intention.
- `web/intent/base.py` — Liste FERMÉE des 4 intentions ; interface IntentClassifier.classify(text) → (intention, confiance) ; toute valeur hors liste devient unknown.
- `web/intent/rules.py` — Classifieur de base à règles (mots-clés pondérés) pour démarrer ; la méthode finale se décide sur le jeu d'évaluation (règles, supervisé, LLM ou hybride — DV-07).
- `web/intent/evaluate.py` — Calcul précision, rappel, F1 par intention, matrice de confusion, taux de unknown.
- `web/management/__init__.py` — Paquet des commandes.
- `web/management/commands/__init__.py` — Paquet des commandes.
- `web/management/commands/evaluate_intents.py` — `manage.py evaluate_intents` : évalue le classifieur sur data/eval_intents.csv.
- `data/eval_intents.csv` — Jeu d'évaluation étiqueté (colonnes message,intent) ; commencer par le jeu de phrases commun du README racine puis l'enrichir.
- `templates/web/index.html` — Page unique : zone de saisie, fil des messages, zone d'état (réponse / clarification / erreur), bandeau d'avertissement médical.
- `static/web/app.js` — Point d'entrée : branche les événements, appelle api.js, pilote ui.js.
- `static/web/api.js` — fetch POST /api/v1/messages ; délai navigateur 40 s ; empêche le double envoi.
- `static/web/state.js` — Conservation en mémoire de diagnosis_state pendant le dialogue ; supprimé à la fin, à l'abandon ou à la fermeture ; jamais écrit dans les journaux.
- `static/web/ui.js` — Rendu des trois états et des types (réponse + sources, rendez-vous, question + boutons d'options, hypothèses, consigne d'urgence).
- `static/web/style.css` — Styles ; états visuellement distincts ; lisible sur mobile.
- `simulators/m4_stub.py` — Stub autonome de M4 (bibliothèque standard) qui répond selon le contrat pour développer M3 sans M4 ni services : un scénario par intention, une question de diagnostic, une erreur forcée.
- `tests/test_validation.py` — Entrées invalides rejetées avant tout appel sortant.
- `tests/test_intent.py` — Jeu de phrases commun et évaluation.
- `tests/test_service_flow.py` — Bypass diagnostic, texte libre = nouvelle demande, clarification sans appel M4.
- `tests/test_mapping.py` — Transformation de chaque type de réponse M4.
- `tests/test_errors.py` — M4 injoignable, lent, réponse hors contrat → erreurs affichables sans trace.
- `tests/test_api_contract.py` — Schéma de /api/v1/messages et /api/v1/health, aucun champ interne exposé.
- `README.md` — Guide du dépôt.

## 7. Variables d'environnement
| Variable | Défaut | Rôle |
|---|---|---|
| `DJANGO_SECRET_KEY / DJANGO_DEBUG / DJANGO_ALLOWED_HOSTS` | — | Communs (ajouter `m3`) |
| `LOG_LEVEL` | INFO | Niveau des journaux |
| `M4_BASE_URL` | http://m4:8004 | Adresse de l'orchestrateur |
| `M4_INTERNAL_TOKEN` | — | Jeton envoyé à M4 (= INTERNAL_TOKEN de M4) ; jamais exposé au navigateur |
| `M4_TIMEOUT_S` | 30 | Délai d'appel de M4 (inférieur à celui du navigateur : 40 s) |
| `INTENT_CONFIDENCE_THRESHOLD` | 0.55 | Seuil de confiance (DV-09) |
| `CORS_ALLOWED_ORIGINS` | vide | Vide = même origine |
| `MEDICAL_DISCLAIMER_TEXT` | texte validé | Texte de l'avertissement médical (DV-11) |
| `MAX_MESSAGE_CHARS` | 2000 | Longueur maximale |

Aucun secret dans le dépôt : seul `.env.example` (valeurs factices) est committé.

## 8. Tests à écrire
- [ ] Message vide, blanc, trop long ou mal typé → 400 INVALID_REQUEST AVANT tout appel sortant
- [ ] diagnosis_state avec message, ou sans answer → 400 ; answer sans état valide → 400
- [ ] Détection : chaque phrase du jeu commun est classée comme attendu (voir README racine) ; confiance ≥ seuil ; évaluation chiffrée (précision, F1, matrice de confusion)
- [ ] Réponse à une question de diagnostic → détection non appelée ; texte libre sans état → détection appelée
- [ ] unknown et confiance faible → clarification, M4 non appelé
- [ ] Mapping M4 → navigateur pour chaque type (answer : sources{title,reference,passage} ; question : data.question et diagnosis_state au niveau supérieur ; diagnosis : state, hypotheses, questions_asked, stop_reason|emergency_message)
- [ ] disclaimer_required toujours vrai pour symptom_question
- [ ] M4 en panne ou lent → erreur affichable (503/504) sans trace ; aucun champ interne (service, chemins, jetons) exposé
- [ ] request_id identique dans la réponse et dans les journaux
- [ ] Frontend : trois états distincts, anti double-envoi, abandon du diagnostic

## 9. Intégration continue
`.github/workflows/ci.yml` : installation, `python manage.py check`, `python manage.py test`, puis `docker build`.

## 10. Définition de « terminé »
- [ ] POST /api/v1/messages respecte docs/openapi.yaml
- [ ] Le parcours complet fonctionne contre le STUB de M4 puis contre le vrai M4
- [ ] Évaluation de la détection d'intention documentée (méthode retenue, seuils, chiffres)
- [ ] Aucun secret dans le JavaScript ni dans le dépôt
- [ ] L'avertissement médical s'affiche pour toute réponse sur des symptômes

## 11. Ordre de travail conseillé
- 1. config + core du gabarit + validation
- 2. intent : interface + baseline à règles + jeu d'évaluation + commande d'évaluation
- 3. m4_client + mapping + service (flux, bypass diagnostic, clarification)
- 4. views + urls + openapi
- 5. frontend (3 états, diagnostic, avertissement)
- 6. stub de M4 pour travailler seul, puis tests
- 7. Dockerfile, CI

## 12. Règles de sécurité et de données
- Aucune donnée patient réelle, jamais (données fictives ou synthétiques uniquement).
- Aucun secret committé ; jetons et clés uniquement par variables d'environnement.
- Les journaux contiennent `request_id`, la route, la durée et le code, jamais le texte d'une demande, d'une réponse ou d'un jeton d'état.
- Chaque service garde ses données privées : pas de base partagée entre services.

