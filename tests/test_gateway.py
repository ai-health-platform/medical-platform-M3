from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from unittest.mock import patch
import requests


@override_settings(M4_INTERNAL_TOKEN="only-link-34")
class Gateway(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test-fictif"))

    def send(self, **body):
        return self.client.post("/api/v1/messages", body, content_type="application/json",
                                HTTP_X_REQUEST_ID="req-00000001")

    @patch("requests.post")
    def test_validation(self, post):
        for body in [{}, {"message":" "}, {"message":"x"*2001},
                     {"diagnosis_state":"token"}, {"message":"x","answer":{}},
                     {"message":"x","parameters":{"contact":[]}}]:
            self.assertEqual(self.send(**body).status_code, 400)
        post.assert_not_called()
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)

    @patch("requests.post")
    @patch("webapp.services.intent_classifier.classify_intent")
    def test_salutation_presente_les_services(self, classify, post):
        classify.return_value = dict(intent="unknown", confidence=1)
        for message in ["bonjour", "Bonsoir Orya !", "Salut à tous"]:
            text = self.send(message=message).json()["data"]["message"]
            self.assertTrue(text.startswith("Bonjour et bienvenue ! 👋 Je suis votre assistant de santé."))
            for service in ["Prendre un rendez-vous", "Décrire des symptômes", "Poser une question de santé"]:
                self.assertIn(service, text)
        classify.assert_not_called()  # salutation seule : aucun appel au modèle
        text = self.send(message="azerty").json()["data"]["message"]
        self.assertIn("je n'ai pas bien compris", text)
        self.assertIn("Prendre un rendez-vous", text)
        post.assert_not_called()

    @patch("requests.post")
    @patch("webapp.services.intent_classifier.classify_intent")
    def test_discussion_avec_historique(self, classify, post):
        reply = "Je suis désolé que vous ne vous sentiez pas bien. 😔 Quels symptômes ressentez-vous ?"
        classify.return_value = dict(intent="unknown", confidence=0.9, is_ambiguous=True,
                                     clarification_question=reply, reply=reply)
        first = self.send(message="Je suis malade").json()
        self.assertEqual(first["data"]["message"], reply)
        self.assertEqual(classify.call_args.kwargs["context"], [])
        self.send(message="je ne sais pas trop", conversation_id=first["conversation_id"])
        self.assertEqual(classify.call_args.kwargs["context"],
                         [("user", "Je suis malade"), ("assistant", reply)])
        post.assert_not_called()

    @patch("requests.post")
    @patch("webapp.services.intent_classifier.classify_intent")
    def test_classification(self, classify, post):
        for intent, confidence in [("unknown",1), ("appointment",0.01)]:
            classify.return_value = dict(intent=intent, confidence=confidence)
            self.assertEqual(self.send(message="xyz").json()["type"], "clarification")
        self.assertEqual(classify.call_count, 2)
        post.assert_not_called()
        classify.reset_mock()
        post.side_effect = requests.Timeout()
        r = self.send(diagnosis_state="opaque",answer={"question_id":"q","value":"oui"})
        classify.assert_not_called()
        self.assertEqual(r.status_code, 504)
        self.assertEqual(post.call_args.kwargs["json"]["diagnosis_state"],"opaque")

    @patch("requests.post")
    @patch("webapp.services.intent_classifier.classify_intent")
    def test_transport(self, classify, post):
        classify.return_value = dict(intent="general_question",confidence=1)
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"status":"success","request_id":"req-00000001",
            "type":"answer","service":"private","data":{"data":{"answer":"ok","sources":[],
            "fallback":False,"disclaimer_required":False,"secret":"private"}}}
        r = self.send(message="test",request_id="body")
        classify.assert_called_once()
        self.assertEqual(r.json()["request_id"],r["X-Request-ID"])
        self.assertTrue(r.json()["disclaimer_required"])
        self.assertNotIn(b"private", r.content)
        self.assertEqual(post.call_args.kwargs["headers"]["X-Internal-Token"],"only-link-34")
        self.assertEqual(post.call_args.kwargs["timeout"],30)
        post.return_value.json.return_value = {}
        self.assertEqual(self.send(message="x").status_code,502)
        post.side_effect = requests.ConnectionError("private")
        self.assertEqual(self.send(message="x").status_code,503)

    def test_wsgi(self):
        from config.wsgi import application
        self.assertTrue(callable(application))

    @patch("requests.post")
    @patch("webapp.services.intent_classifier.classify_intent")
    def test_reject_malformed_and_opaque_input(self, classify, post):
        for body in [{"diagnosis_state":"abc","answer":{"question_id":"q","value":"oui"},"message":[]},
                     {"message":"x","request_id":[]}, {"message":"x","parameters":{"preferred_date":"20261231"}}]:
            r = self.client.post("/api/v1/messages", body, content_type="application/json")
            self.assertEqual(r.status_code,400)
        classify.assert_not_called()
        post.assert_not_called()

    def test_no_technical_fields(self):
        from webapp.services.orchestration_client import project
        for key, data in [("answer", {"answer":"ok","sources":[],"fallback":False,"disclaimer_required":{}}),
                          ("appointment", {"outcome":"needs_information","missing_fields":[{"service":"private"}]})]:
            with self.assertRaises(ValueError):
                project(key, data)
