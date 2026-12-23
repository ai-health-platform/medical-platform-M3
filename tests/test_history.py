"""Historique des conversations : enregistrement, propriété, lecture, suppression (données fictives)."""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db.models import F
from django.test import TestCase

from webapp.models import Conversation, Message

FLU = "Quels sont les symptômes de la grippe ?"


def answer(payload):
    return 200, {"status": "success", "type": "answer", "request_id": payload["request_id"],
                 "disclaimer_required": True,
                 "data": {"answer": "Réponse fictive.", "sources": [], "fallback": False}}


def question(payload):
    return 200, {"status": "success", "type": "question", "request_id": payload["request_id"],
                 "disclaimer_required": True,
                 "data": {"state": "in_progress", "diagnosis_state": "JETON-OPAQUE-SECRET",
                          "next_question": {"question_id": "q2", "text": "Avez-vous de la toux ?",
                                            "options": ["oui", "non"], "answer_type": "choice"}}}


@patch("webapp.services.intent_classifier.classify_intent",
       return_value={"intent": "general_question", "confidence": 1})
class Historique(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.alice = users.create_user("alice.fictive")
        self.bob = users.create_user("bob.fictif")
        self.client.force_login(self.alice)

    def post(self, **body):
        return self.client.post("/api/v1/messages", body, content_type="application/json")

    @patch("webapp.api.exchange", side_effect=answer)
    def test_premier_message_cree_la_conversation(self, exchange, classify):
        r = self.post(message=FLU)
        self.assertEqual(r.status_code, 200)
        cid = r.json()["conversation_id"]
        conv = Conversation.objects.get(id=cid)
        self.assertEqual(conv.user, self.alice)
        self.assertEqual(conv.title, FLU)
        self.assertEqual([(m.role, m.kind) for m in conv.messages.all()],
                         [("user", "text"), ("assistant", "answer")])
        self.assertEqual(conv.messages.first().content, {"text": FLU})
        self.assertEqual(conv.messages.last().content["data"]["answer"], "Réponse fictive.")
        # Un second message dans la même conversation.
        r = self.post(message="Et pour un enfant ?", conversation_id=cid)
        self.assertEqual(r.json()["conversation_id"], cid)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(conv.messages.count(), 4)

    @patch("webapp.api.exchange", side_effect=question)
    def test_jeton_de_diagnostic_jamais_enregistre(self, exchange, classify):
        r = self.post(message="J'ai de la fièvre")
        self.assertEqual(r.json()["data"]["diagnosis_state"], "JETON-OPAQUE-SECRET")
        cid = r.json()["conversation_id"]
        r = self.post(diagnosis_state="JETON-OPAQUE-SECRET", answer={"question_id": "q2", "value": "oui"},
                      conversation_id=cid)
        self.assertEqual(r.status_code, 200)
        conv = Conversation.objects.get(id=cid)
        self.assertEqual(conv.messages.count(), 4)
        self.assertEqual(conv.messages.all()[2].content, {"text": "oui"})
        for m in Message.objects.all():
            self.assertNotIn("JETON-OPAQUE-SECRET", str(m.content))
        detail = self.client.get(f"/api/v1/conversations/{cid}")
        self.assertNotIn(b"JETON-OPAQUE-SECRET", detail.content)

    @patch("webapp.api.exchange", side_effect=question)
    def test_reponse_de_diagnostic_sans_conversation_non_enregistree(self, exchange, classify):
        r = self.post(diagnosis_state="JETON", answer={"question_id": "q1", "value": "non"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("conversation_id", r.json())
        self.assertEqual(Conversation.objects.count(), 0)

    @patch("webapp.api.exchange", side_effect=answer)
    def test_conversation_d_un_autre_compte_refusee(self, exchange, classify):
        other = Conversation.objects.create(user=self.bob, title="Bob")
        for cid in (str(other.id), str(uuid.uuid4()), "pas-un-uuid"):
            with self.subTest(cid=cid):
                r = self.post(message=FLU, conversation_id=cid)
                self.assertEqual(r.status_code, 404)
                self.assertEqual(r.json()["error"]["code"], "NOT_FOUND")
                self.assertEqual(set(r.json()["error"]), {"code", "message", "details", "retryable"})
        exchange.assert_not_called()
        classify.assert_not_called()
        self.assertEqual(other.messages.count(), 0)
        self.assertEqual(self.post(message=FLU, conversation_id=123).status_code, 400)

    @patch("webapp.api.exchange", return_value=(503, {"status": "error"}))
    def test_echec_non_enregistre(self, exchange, classify):
        r = self.post(message=FLU)
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("conversation_id", r.json())
        self.assertEqual(Conversation.objects.count(), 0)

    def test_clarification_enregistree(self, classify):
        classify.return_value = {"intent": "unknown", "confidence": 1}
        r = self.post(message="Bonjour")
        self.assertEqual(r.json()["type"], "clarification")
        conv = Conversation.objects.get(id=r.json()["conversation_id"])
        self.assertEqual(conv.messages.last().kind, "clarification")

    @patch("webapp.history.record", side_effect=RuntimeError("base indisponible"))
    @patch("webapp.api.exchange", side_effect=answer)
    def test_echec_d_enregistrement_sans_effet_sur_la_reponse(self, exchange, record, classify):
        r = self.post(message=FLU)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"]["answer"], "Réponse fictive.")
        self.assertNotIn("conversation_id", r.json())

    @patch("webapp.api.exchange", side_effect=answer)
    def test_titre_raccourci(self, exchange, classify):
        r = self.post(message="Bonjour   " + "x" * 200)
        title = Conversation.objects.get(id=r.json()["conversation_id"]).title
        self.assertEqual(len(title), 60)
        self.assertTrue(title.startswith("Bonjour x") and title.endswith("…"))

    @patch("webapp.api.exchange", side_effect=answer)
    def test_liste_et_detail_limites_au_compte(self, exchange, classify):
        Conversation.objects.create(user=self.bob, title="Conversation de Bob")
        first = self.post(message="Première question").json()["conversation_id"]
        second = self.post(message="Deuxième question").json()["conversation_id"]
        # Horloge grossière sous Windows : garantit que la seconde est bien la plus récente.
        Conversation.objects.filter(id=second).update(updated_at=F("updated_at") + timedelta(seconds=1))
        r = self.client.get("/api/v1/conversations")
        self.assertEqual(r.status_code, 200)
        items = r.json()["data"]["conversations"]
        self.assertEqual([i["id"] for i in items], [second, first])
        self.assertEqual(set(items[0]), {"id", "title", "updated_at"})
        detail = self.client.get(f"/api/v1/conversations/{first}").json()["data"]
        self.assertEqual(detail["title"], "Première question")
        self.assertEqual([m["role"] for m in detail["messages"]], ["user", "assistant"])
        self.assertEqual(detail["messages"][1]["type"], "answer")
        self.assertEqual(detail["messages"][1]["content"]["type"], "answer")

    def test_detail_et_suppression_d_un_autre_compte(self, classify):
        other = Conversation.objects.create(user=self.bob, title="Bob")
        for method in ("get", "delete"):
            with self.subTest(method=method):
                r = getattr(self.client, method)(f"/api/v1/conversations/{other.id}")
                self.assertEqual(r.status_code, 404)
                self.assertEqual(r.json()["error"]["code"], "NOT_FOUND")
        self.assertTrue(Conversation.objects.filter(id=other.id).exists())
        self.assertEqual(self.client.get("/api/v1/conversations/pas-un-uuid").status_code, 404)

    @patch("webapp.api.exchange", side_effect=answer)
    def test_suppression(self, exchange, classify):
        cid = self.post(message=FLU).json()["conversation_id"]
        r = self.client.delete(f"/api/v1/conversations/{cid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"], {"deleted": True})
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(Message.objects.exists())
        self.assertEqual(self.client.get(f"/api/v1/conversations/{cid}").status_code, 404)

    def test_methodes_refusees(self, classify):
        self.assertEqual(self.client.post("/api/v1/conversations").status_code, 400)
        conv = Conversation.objects.create(user=self.alice, title="A")
        self.assertEqual(self.client.put(f"/api/v1/conversations/{conv.id}").status_code, 400)

    def test_anonyme_refuse(self, classify):
        conv = Conversation.objects.create(user=self.alice, title="A")
        self.client.logout()
        for method, url in (("get", "/api/v1/conversations"), ("get", f"/api/v1/conversations/{conv.id}"),
                            ("delete", f"/api/v1/conversations/{conv.id}")):
            with self.subTest(method=method, url=url):
                r = getattr(self.client, method)(url, HTTP_X_REQUEST_ID="req-0000beef")
                self.assertEqual(r.status_code, 401)
                self.assertEqual(r.json()["request_id"], "req-0000beef")
        self.assertTrue(Conversation.objects.filter(id=conv.id).exists())

    def test_suppression_du_compte_efface_l_historique(self, classify):
        Conversation.objects.create(user=self.alice, title="A")
        self.alice.delete()
        self.assertFalse(Conversation.objects.exists())


@patch("webapp.services.intent_classifier.classify_intent",
       return_value={"intent": "appointment", "confidence": 1})
class HistoriqueRendezVous(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("carla.fictive"))

    @patch("webapp.api.exchange", return_value=(200, {
        "status": "success", "type": "appointment", "request_id": "req-00000001", "disclaimer_required": False,
        "data": {"appointment": {"start": "2026-12-31T12:30:00", "doctor": "Dr Demo 03"}}}))
    def test_formulaire_enregistre_un_resume_lisible_sans_contact(self, exchange, classify):
        r = self.client.post("/api/v1/messages", {
            "message": "rendez vous",
            "parameters": {"patient_name": "Sara Test", "contact": "sara@example.invalid",
                           "preferred_date": "2026-12-31", "preferred_time": "12:30",
                           "doctor": "Dr Demo 03", "specialty": "Cardiologie"}}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        text = Message.objects.get(role="user").content["text"]
        self.assertEqual(text, "Nom : Sara Test · Rendez-vous : 2026-12-31 à 12:30 avec Dr Demo 03")
        self.assertNotIn("sara@example.invalid", text)
