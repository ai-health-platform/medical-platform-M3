"""Discussion avec le patient : catégorie conversation du classifieur et réponse vérifiée."""
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from webapp.services import intent_classifier as ic


def groq_returning(**result):
    content = json.dumps(dict(dict(confidence=0.9, is_ambiguous=False,
                                   clarification_question=None, reply=None), **result))
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: response)))
    return patch("webapp.services.intent_classifier.Groq", return_value=client)


@patch.dict(os.environ, INTENT_BACKEND="groq", GROQ_API_KEY="cle-fictive-de-test")
class Discussion(SimpleTestCase):
    def test_discussion_repondue_par_m3(self):
        reply = "Très bien, merci ! 😊 Et vous, comment vous sentez-vous ?"
        with groq_returning(intent="conversation", reply=reply):
            result = ic.classify_intent("Comment vas-tu ?")
        self.assertEqual(result["intent"], "unknown")
        self.assertTrue(result["is_ambiguous"])
        self.assertEqual(result["reply"], reply)

    def test_reponse_medicale_ecartee(self):
        for reply in ["Vous avez probablement une grippe.", "Prenez du paracétamol 500 mg.",
                      "x" * 700, "   "]:
            with groq_returning(intent="conversation", reply=reply):
                self.assertIsNone(ic.classify_intent("Je suis malade")["reply"])

    def test_symptome_transmis_sans_reponse(self):
        with groq_returning(intent="symptom_question", reply="Courage !"):
            result = ic.classify_intent("J'ai de la fièvre")
        self.assertEqual(result["intent"], "symptom_question")
        self.assertIsNone(result["reply"])

    def test_urgence_sans_modele(self):
        with patch("webapp.services.intent_classifier.Groq") as groq:
            self.assertEqual(ic.classify_intent("douleur dans la poitrine")["intent"], "symptom_question")
        groq.assert_not_called()

    def test_historique_transmis_comme_donnees(self):
        sent = {}
        def create(**kwargs):
            sent.update(kwargs)
            content = json.dumps(dict(intent="appointment", confidence=0.9, is_ambiguous=False,
                                      clarification_question=None, reply=None))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch("webapp.services.intent_classifier.Groq", return_value=client):
            ic.classify_intent("oui", context=[("user", "Je suis malade"),
                                               ("assistant", "Voulez-vous un rendez-vous ?")])
        user = sent["messages"][1]["content"]
        self.assertIn("Patient : Je suis malade", user)
        self.assertIn("Assistant : Voulez-vous un rendez-vous ?", user)
        self.assertTrue(user.endswith("Message du patient :\noui"))

    def test_modele_indisponible_mots_cles(self):
        def create(**kwargs):
            raise TimeoutError("quota")
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch("webapp.services.intent_classifier.Groq", return_value=client):
            self.assertEqual(ic.classify_intent("Je voudrais un rendez-vous")["intent"], "appointment")
            self.assertEqual(ic.classify_intent("J'ai de la fièvre")["intent"], "symptom_question")
