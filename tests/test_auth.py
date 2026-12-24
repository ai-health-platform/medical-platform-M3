"""Authentification de M3 : accès protégé, inscription, connexion, déconnexion, compte de démo."""
import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

PASSWORD = "Synthetique-2026!"


class AccesProtege(TestCase):
    @patch("webapp.services.intent_classifier.classify_intent")
    @patch("webapp.api.exchange")
    def test_api_anonyme_refusee_sans_traitement(self, exchange, classify):
        r = self.client.post("/api/v1/messages", {"message": "Quels sont les symptômes de la grippe ?"},
                             content_type="application/json", HTTP_X_REQUEST_ID="req-0000abcd")
        self.assertEqual(r.status_code, 401)
        body = r.json()
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["request_id"], "req-0000abcd")
        self.assertEqual(r["X-Request-ID"], "req-0000abcd")
        self.assertEqual(set(body["error"]), {"code", "message", "details", "retryable"})
        self.assertEqual(body["error"]["code"], "UNAUTHORIZED")
        self.assertFalse(body["error"]["retryable"])
        self.assertEqual(r["Cache-Control"], "no-store")
        exchange.assert_not_called()
        classify.assert_not_called()

    def test_api_anonyme_identifiant_invalide_remplace(self):
        r = self.client.post("/api/v1/messages", {"message": "x"}, content_type="application/json",
                             HTTP_X_REQUEST_ID="mauvais id!")
        self.assertEqual(r.status_code, 401)
        self.assertRegex(r.json()["request_id"], r"^req-[0-9a-f]{8}$")

    def test_accueil_public_pour_les_visiteurs(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, "webapp/accueil.html")
        self.assertContains(r, 'href="/inscription"')
        self.assertContains(r, 'href="/connexion"')
        self.assertNotContains(r, 'id="conversation-list"')
        self.assertNotContains(r, "csrfmiddlewaretoken")

    def test_nom_de_plateforme_configurable(self):
        with self.settings(PLATFORM_NAME="Nom Fictif"):
            for url in ("/", "/connexion", "/inscription"):
                r = self.client.get(url)
                self.assertContains(r, "Nom Fictif")
                self.assertContains(r, "webapp/marque/logo.svg")

    def test_envoi_anonyme_sur_accueil_redirige_vers_connexion(self):
        r = self.client.post("/", {"message": "x"})
        self.assertRedirects(r, "/connexion?next=/", fetch_redirect_response=False)

    def test_sante_reste_publique(self):
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_pages_publiques(self):
        for url, texte in (("/connexion", "Se connecter"), ("/inscription", "Créer mon compte")):
            r = self.client.get(url)
            self.assertContains(r, texte)
            self.assertContains(r, "csrfmiddlewaretoken")


class Inscription(TestCase):
    def test_inscription_cree_le_compte_et_connecte(self):
        r = self.client.post("/inscription", {"username": "patient.fictif", "password1": PASSWORD,
                                              "password2": PASSWORD})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        user = get_user_model().objects.get(username="patient.fictif")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        page = self.client.get("/")
        self.assertTemplateUsed(page, "webapp/home.html")
        self.assertContains(page, 'id="conversation-list"')

    def test_mot_de_passe_faible_refuse(self):
        for mdp in ("court1", "12345678", "password"):
            with self.subTest(mdp=mdp):
                r = self.client.post("/inscription", {"username": "faible", "password1": mdp,
                                                      "password2": mdp})
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, 'role="alert"')
        self.assertFalse(get_user_model().objects.filter(username="faible").exists())

    def test_confirmation_differente_refusee(self):
        r = self.client.post("/inscription", {"username": "autre", "password1": PASSWORD,
                                              "password2": PASSWORD + "x"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="autre").exists())

    def test_identifiant_deja_pris(self):
        get_user_model().objects.create_user("pris", password=PASSWORD)
        r = self.client.post("/inscription", {"username": "pris", "password1": PASSWORD,
                                              "password2": PASSWORD})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(get_user_model().objects.filter(username="pris").count(), 1)

    def test_utilisateur_connecte_renvoye_vers_accueil(self):
        self.client.force_login(get_user_model().objects.create_user("deja"))
        self.assertRedirects(self.client.get("/inscription"), "/", fetch_redirect_response=False)


    def test_accueil_reste_accessible_une_fois_connecte(self):
        self.assertEqual(self.client.get("/accueil").status_code, 200)
        self.client.force_login(get_user_model().objects.create_user("visite.fictive"))
        r = self.client.get("/accueil")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Ce que vous pouvez faire")
        self.assertContains(r, "Ouvrir le chatbot")
        self.assertNotContains(r, 'href="/inscription"')
        self.assertContains(self.client.get("/"), 'href="/accueil"')


class ConnexionDeconnexion(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("patient.fictif", password=PASSWORD)

    def test_connexion_valide(self):
        r = self.client.post("/connexion", {"username": "patient.fictif", "password": PASSWORD})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        page = self.client.get("/")
        self.assertContains(page, "patient.fictif")
        self.assertContains(page, "Se déconnecter")

    def test_connexion_respecte_next_interne_seulement(self):
        r = self.client.post("/connexion?next=/", {"username": "patient.fictif", "password": PASSWORD,
                                                    "next": "https://exemple.invalid/"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)

    def test_connexion_invalide(self):
        r = self.client.post("/connexion", {"username": "patient.fictif", "password": "mauvais"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Identifiant ou mot de passe incorrect.")
        self.assertEqual(self.client.post("/api/v1/messages", {"message": "x"},
                                          content_type="application/json").status_code, 401)

    def test_compte_desactive_refuse(self):
        self.user.is_active = False
        self.user.save()
        r = self.client.post("/connexion", {"username": "patient.fictif", "password": PASSWORD})
        self.assertEqual(r.status_code, 200)

    @patch("webapp.api.exchange", return_value=(200, {"status": "success"}))
    def test_deconnexion_invalide_la_session(self, exchange):
        self.client.post("/connexion", {"username": "patient.fictif", "password": PASSWORD})
        cookie = self.client.cookies["sessionid"].value
        self.assertEqual(self.client.get("/deconnexion").status_code, 405)
        r = self.client.post("/deconnexion")
        self.assertRedirects(r, "/connexion", fetch_redirect_response=False)
        # Rejouer l'ancien cookie ne doit plus donner accès.
        self.client.cookies["sessionid"] = cookie
        self.assertEqual(self.client.post("/api/v1/messages", {"message": "x"},
                                          content_type="application/json").status_code, 401)
        exchange.assert_not_called()

    def test_cookie_de_session_protege(self):
        self.client.post("/connexion", {"username": "patient.fictif", "password": PASSWORD})
        cookie = self.client.cookies["sessionid"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")


class CompteDemo(TestCase):
    def run_command(self, **env):
        out = StringIO()
        with patch.dict(os.environ, env, clear=False):
            call_command("creer_compte_demo", stdout=out)
        return out.getvalue()

    def test_sans_configuration_rien_nest_cree(self):
        out = self.run_command(M3_DEMO_USERNAME="", M3_DEMO_PASSWORD="")
        self.assertIn("non configuré", out)
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_creation_puis_mise_a_jour_sans_afficher_le_mot_de_passe(self):
        out = self.run_command(M3_DEMO_USERNAME="demo", M3_DEMO_PASSWORD=PASSWORD)
        self.assertIn("créé", out)
        self.assertNotIn(PASSWORD, out)
        self.assertTrue(get_user_model().objects.get(username="demo").check_password(PASSWORD))
        out = self.run_command(M3_DEMO_USERNAME="demo", M3_DEMO_PASSWORD=PASSWORD + "2")
        self.assertIn("mis à jour", out)
        self.assertNotIn(PASSWORD, out)
        user = get_user_model().objects.get(username="demo")
        self.assertTrue(user.check_password(PASSWORD + "2"))
        self.assertEqual(get_user_model().objects.count(), 1)


class NomAffiche(TestCase):
    def test_salutation_avec_la_partie_avant_l_arobase(self):
        self.client.force_login(get_user_model().objects.create_user("sara.test@example.invalid"))
        r = self.client.get("/")
        self.assertContains(r, "Bonjour sara.test<")
        self.assertNotContains(r, "Bonjour sara.test@")

    def test_identifiant_simple_inchange(self):
        self.client.force_login(get_user_model().objects.create_user("demo.prof"))
        self.assertContains(self.client.get("/"), "Bonjour demo.prof<")


class VersionStatique(TestCase):
    def test_liens_css_et_js_versionnes(self):
        r = self.client.get("/inscription")
        self.assertRegex(r.content.decode(), r'public\.css\?v=[0-9a-f]{10}"')
        self.assertRegex(r.content.decode(), r'public\.js\?v=[0-9a-f]{10}"')
