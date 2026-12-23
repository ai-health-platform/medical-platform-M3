# medical-platform — M3 — Plateforme web : frontend et backend

Entrée réelle dans webapp/api.py. Le formulaire utilise la même API JSON et conserve une soumission HTML de secours.

## 1. Rôle
Seul composant exposé au navigateur : afficher l'interface, valider chaque demande, créer l'identifiant de requête, détecter l'intention UNE seule fois, la transmettre à M4 et présenter un résultat lisible (réponse, clarification ou erreur).

**Pile technique :** Django 5.2, gabarit HTML + JavaScript natif et CSS servis par Django (aucun framework JS imposé), requests pour appeler M4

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
- Authentifier les utilisateurs : inscription, connexion, déconnexion ; l'interface et `/api/v1/messages` exigent une session
- Conserver l'historique des conversations de chaque compte : liste, reprise en lecture, suppression une par une

## 3. Hors périmètre (ne pas faire)
- Router vers M1/M2 (M4) ; exposer M4, un service ou un jeton au navigateur
- Calculer un diagnostic ou donner un conseil médical (il affiche ce qu'il reçoit)
- Lire, modifier ou conserver le jeton d'état (jamais enregistré dans l'historique)
- Transmettre l'identité de l'utilisateur à M4 ou aux services internes (étape ultérieure)
- Gérer plusieurs intentions dans un message (OPT-07, reporté)

## 4. Qui appelle qui
- **Appelé par :** Le navigateur (HTTP public de la plateforme)
- **Appelle :** M4 uniquement : POST /v1/orchestrate avec X-Request-ID et X-Internal-Token

## 5. Interfaces
| Méthode | Chemin | Accès | Contenu |
|---|---|---|---|
| GET | `/` | Aucun pour l'accueil public ; session pour le chatbot | Page d'accueil (visiteur) ou chatbot (utilisateur connecté) |
| GET, POST | `/connexion`, `/inscription` | Aucun (formulaires avec jeton CSRF) | Connexion, création de compte |
| POST | `/deconnexion` | Session + jeton CSRF | Fin de session côté serveur |
| GET | `/api/v1/health` | Aucun | 200, status ok |
| GET | `/api/v1/conversations` | Session | Conversations du compte (100 au plus, la plus récente d'abord) |
| GET, DELETE | `/api/v1/conversations/<id>` | Session | Messages d'une conversation ; suppression définitive. Conversation d'un autre compte : 404 NOT_FOUND |
| POST | `/api/v1/messages` | Cookie de session (sinon 401 UNAUTHORIZED, rien n'est transmis à M4) ; aucun jeton interne côté navigateur | Corps : `message` (nouvelle demande) OU `diagnosis_state` + `answer{question_id,value}`, et `conversation_id` facultatif. Réponse : status success ou error, request_id, type, data, data.diagnosis_state (si question), disclaimer_required |

Règles communes : JSON UTF-8 ; `X-Request-ID` ; `X-Internal-Token` ; format d'erreur commun ; dates ISO 8601 avec décalage.


## Authentification

- Comptes Django (`django.contrib.auth`) propres à M3. Mots de passe hachés, au moins 8 caractères, ni trop courants ni uniquement numériques.
- Sessions en base, cookie `HttpOnly` et `SameSite=Lax`, durée `SESSION_COOKIE_AGE_S` (8 h par défaut). La déconnexion invalide la session côté serveur.
- Base SQLite : `M3_DB_PATH` (dans l'image : `/app/var/db.sqlite3`). Monter un volume sur `/app/var` pour conserver les comptes. Le conteneur applique les migrations à chaque démarrage.
- Compte de démonstration optionnel : `M3_DEMO_USERNAME` et `M3_DEMO_PASSWORD` (valeurs fictives). Créé ou remis à jour au démarrage par `python manage.py creer_compte_demo`.
- L'identité reste dans M3 : rien de nouveau n'est envoyé à M4.

## Pages publiques et marque

- `/` affiche aux visiteurs une page d'accueil (services, fonctionnement, engagements) qui mène à `/inscription`, puis directement au chatbot. Connexion et inscription utilisent la même charte (`webapp/static/webapp/public.css`, animations dans `public.js`, sans dépendance externe ; tout reste visible sans JavaScript ou avec « réduire les animations »).
- Nom affiché : `M3_PLATFORM_NAME` (par défaut « Orya »). Logo : `webapp/static/webapp/marque/logo.svg`, une bulle de conversation et l'aiguille d'une boussole ; il sert aussi d'icône d'onglet. Les deux sont repris par `templates/webapp/_marque.html`.
- Polices Inter et Newsreader servies par M3 (`webapp/static/webapp/fonts/`, licence SIL OFL jointe) : aucune requête vers un tiers.

## Historique des conversations

- Chaque échange réussi de `/api/v1/messages` est enregistré pour le compte connecté (tables `webapp_conversation` et `webapp_message`, même base que les comptes, volume `/app/var`). La réponse porte alors `conversation_id`, que l'interface renvoie avec le message suivant.
- On enregistre le texte affiché : message de l'utilisateur et réponse publique. Jamais `diagnosis_state` : un diagnostic interrompu ne se reprend pas, l'interface invite à recommencer.
- Les échecs (4xx, 5xx) et une réponse de diagnostic sans `conversation_id` ne sont pas enregistrés. Un échec d'enregistrement n'empêche pas la réponse (journal `history_error=1`, sans texte).
- Une conversation d'un autre compte, inexistante ou mal formée répond 404 NOT_FOUND, sans appel à M4. Suppression une par une par l'utilisateur ; la suppression d'un compte efface ses conversations. Aucun effacement automatique. Les tables ne sont pas exposées dans l'admin Django.
- La soumission HTML de secours (sans JavaScript) n'alimente pas l'historique.

## Déploiement HTTPS

Derrière un proxy inverse qui termine TLS (Caddy dans `docker-compose.deploy.yml` de M5) :
`DJANGO_ALLOWED_HOSTS=<domaine>`, `CSRF_TRUSTED_ORIGINS=https://<domaine>` et `M3_HTTPS=1`.
M3 marque alors les cookies de session et CSRF `Secure`, lit `X-Forwarded-Proto` et envoie HSTS
(`SECURE_HSTS_SECONDS`, 3600 par défaut). La redirection HTTP vers HTTPS reste au proxy, pour que
la sonde de santé interne continue en HTTP. En local, rien ne change.

## Démarrage et vérification

Utiliser le dépôt medical-global-orchestration pour lancer les services ensemble. Copier .env.example en .env uniquement en local. INTENT_BACKEND=stub active une classification déterministe hors ligne pour les tests. Le mode groq nécessite une configuration distincte et transmet le message au fournisseur. Utiliser exclusivement des données synthétiques.

Le contrat figure dans docs/openapi.yaml. Le navigateur attend au maximum 40 secondes et M3 attend M4 pendant 30 secondes. Les réponses publiques ne contiennent ni route privée ni jeton de liaison. Le navigateur renvoie l’état opaque de la question suivante avec son identifiant et la réponse.

Sous Python 3.12, installer requirements.txt et définir DJANGO_SECRET_KEY avant python manage.py test. La CI construit ensuite le conteneur avec docker build -t integration-m3 .
