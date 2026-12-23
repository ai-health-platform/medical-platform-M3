"""Régressions observées sur la pile locale de démonstration."""
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from webapp.services.intent_classifier import classify_intent

CHEST = "J'ai une douleur thoracique intense qui irradie dans le bras gauche"
SLOT = " en cardiologie demain à 13h30 au nom de Test Gamma, contact gamma@example.invalid."


@patch.dict(os.environ, INTENT_BACKEND="stub")
class Audit(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test-fictif"))

    @patch("webapp.api.exchange", return_value=(200, {"status": "success"}))
    def test_symptoms_take_priority(self, exchange):
        for text in (CHEST, "Que faire ? " + CHEST, "Je voudrais une consultation, " + CHEST,
                     "J'ai de la fievre", "Je tousse depuis 3 jours", "J’ai de la fièvre et je tousse"):
            with self.subTest(text=text):
                exchange.reset_mock()
                self.client.post("/api/v1/messages", {"message":text}, content_type="application/json")
                exchange.assert_called_once()
                payload = exchange.call_args.args[0]
                self.assertEqual(payload["intent"], "symptom_question")
                self.assertEqual(payload["message"], text)

    @patch("webapp.api.exchange", return_value=(200, {"type":"appointment"}))
    def test_no_booking_on_refusal_or_change(self, exchange):
        for phrase in ("Je voudrais annuler mon rendez-vous", "Je ne veux pas de rendez-vous",
                       "Annule le RDV", "Je ne souhaite plus réserver", "Déplacer ma consultation",
                       "Pas de rendez-vous", "Je veux modifier mon rdv", "Ne me réservez rien",
                       "Je ne veux aucun rendez-vous", "Reporter mon rendez-vous"):
            with self.subTest(phrase=phrase):
                exchange.reset_mock()
                r = self.client.post("/api/v1/messages", {"message":phrase+SLOT},
                                     content_type="application/json")
                self.assertEqual(r.json()["type"],"clarification")
                exchange.assert_not_called()

    def test_preserve_booking_and_general_questions(self):
        for text, kind in [("Je voudrais un rendez-vous"+SLOT,"appointment"),
                           ("Quels sont les symptômes de la grippe ?", "general_question"),
                           ("Je souhaite obtenir des informations générales sur la santé.", "general_question"),
                           ("Quelle est la capitale de la France ?", "general_question"),
                           ("Bonjour", "unknown")]:
            with self.subTest(text=text):
                self.assertEqual(classify_intent(text)["intent"],kind)

    def test_definition_questions_are_general_unless_personal_symptom(self):
        cases = [("c'est quoi la fiévre", "general_question"),
                 ("C’est quoi la fièvre ?", "general_question"),
                 ("La fièvre, c'est quoi ?", "general_question"),
                 ("Qu'est-ce que la toux ?", "general_question"),
                 ("Que signifie avoir de la fièvre ?", "general_question"),
                 ("Définition de la douleur chronique", "general_question"),
                 ("Explique-moi la fièvre", "general_question"),
                 ("Combien de temps dure une fièvre ?", "general_question"),
                 ("Pourquoi j'ai de la fièvre ?", "symptom_question"),
                 ("Est-ce grave si j'ai mal à la tête depuis hier ?", "symptom_question"),
                 ("Comment faire baisser ma fièvre ?", "symptom_question"),
                 ("J'ai de la fièvre", "symptom_question")]
        for text, kind in cases:
            with self.subTest(text=text):
                self.assertEqual(classify_intent(text)["intent"], kind)

    def test_real_backend_cannot_override_protected_cases(self):
        with patch.dict(os.environ, INTENT_BACKEND="groq", GROQ_API_KEY=""), patch("webapp.services.intent_classifier.Groq") as groq:
            self.assertEqual(classify_intent("Je souhaite une consultation, "+CHEST)["intent"], "symptom_question")
            self.assertEqual(classify_intent("Annuler mon rdv"+SLOT)["intent"], "unknown")
            groq.assert_not_called()
