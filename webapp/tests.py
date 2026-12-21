from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

class UserResquestTests(TestCase):
    def setUp(self):
        transport = patch("webapp.services.orchestration_client.exchange",
            side_effect=lambda p: (200, {"status":"success","type":"appointment",
                                        "request_id":p["request_id"],"data":{}}))
        transport.start()
        self.addCleanup(transport.stop)
        self.client.force_login(get_user_model().objects.create_user("test-fictif"))

    def test_home_page_is_displayed(self):
        response=self.client.get(reverse("home"))
        
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Votre demande")
        self.assertNotContains(response, chr(96)*3)
  
    @patch("webapp.views.classify_intent")  
    def test_valid_request_is_received(self, mock_classify):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }
        
        response=self.client.post(
            reverse("home"),
            {"message":"Je voudrais prendre un rendez-vous."}
        )
        
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "bien été reçue")
        self.assertContains(response, "Identifiant")

        mock_classify.assert_called_once()
    
    def test_empty_request_is_rejected(self):
        response=self.client.post(
            reverse("home"),
            {"message":"  "}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Veuillez saisir une demande")
        
    def test_request_too_long_is_rejected(self):
        response=self.client.post(
            reverse("home"),
            {"message":"a"*2001}
        )
        
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "2000 caractères")
        
    # ------------------------------------------------
    # TESTS USER STORY 02 : GESTION DE L'AMBIGUÏTÉ
    # ------------------------------------------------

    @patch("webapp.views.classify_intent")
    def test_unknown_intent_triggers_clarification(self, mock_classify):
        mock_classify.return_value = {
            "intent": "unknown",
            "confidence": 0.90,
            "is_ambiguous": True,
            "clarification_question": "Pouvez-vous préciser votre besoin ?",
        }

        response = self.client.post(
            reverse("home"),
            {"message": "Je voudrais faire quelque chose."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pouvez-vous préciser votre besoin ?")

        self.assertTrue(
            self.client.session.get("pending_clarification")
        )

    @patch("webapp.views.classify_intent")
    def test_low_confidence_triggers_clarification(self, mock_classify):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.50,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        response = self.client.post(
            reverse("home"),
            {"message": "Je voudrais consulter."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pouvez-vous préciser votre demande ?")

        self.assertTrue(
            self.client.session.get("pending_clarification")
        )

    @patch("webapp.views.classify_intent")
    def test_clarification_can_resolve_intent(self, mock_classify):
        # Première demande : incertaine
        mock_classify.side_effect = [
            {
                "intent": "unknown",
                "confidence": 0.40,
                "is_ambiguous": True,
                "clarification_question": "Quel est votre besoin ?",
            },
            {
                "intent": "appointment",
                "confidence": 0.95,
                "is_ambiguous": False,
                "clarification_question": None,
            },
        ]

        first_response = self.client.post(
            reverse("home"),
            {"message": "Je souhaite obtenir de l'aide."}
        )

        self.assertContains(first_response, "Quel est votre besoin ?")

        # Deuxième message : précision
        second_response = self.client.post(
            reverse("home"),
            {"message": "Je voudrais prendre un rendez-vous."}
        )

        self.assertContains(second_response, "bien été reçue")
        self.assertContains(second_response, "Identifiant")

        # Le cycle doit être terminé.
        self.assertFalse(
            self.client.session.get("pending_clarification", False)
        )

        self.assertEqual(mock_classify.call_count, 2)

    @patch("webapp.views.classify_intent")
    def test_fallback_after_maximum_clarifications(self, mock_classify):
        uncertain_result = {
            "intent": "unknown",
            "confidence": 0.30,
            "is_ambiguous": True,
            "clarification_question": "Pouvez-vous préciser votre demande ?",
        }

        # Trois classifications incertaines :
        # demande initiale + deux précisions.
        mock_classify.return_value = uncertain_result

        # Demande initiale
        self.client.post(
            reverse("home"),
            {"message": "Je veux de l'aide."}
        )

        # Première précision
        self.client.post(
            reverse("home"),
            {"message": "C'est concernant ma santé."}
        )

        # Deuxième précision
        response = self.client.post(
            reverse("home"),
            {"message": "Je ne sais pas exactement."}
        )

        self.assertContains(
            response,
            "Veuillez reformuler votre demande"
        )

        # Le cycle doit être terminé.
        self.assertFalse(
            self.client.session.get("pending_clarification", False)
        )

        self.assertEqual(mock_classify.call_count, 3)
        
    
    @patch("webapp.views.classify_intent")
    def test_request_id_is_present_in_logs(self, mock_classify):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        with self.assertLogs("webapp", level="INFO") as captured:
            response = self.client.post(
                reverse("home"),
                {"message": "Je voudrais prendre un rendez-vous."}
            )

        request_id = response.context["request_id"]
        logs = "\n".join(captured.output)

        self.assertIn(request_id, logs)
        self.assertIn("Intent=appointment", logs)
        self.assertIn("ClassifierVersion=", logs)
        self.assertIn("IntentListVersion=", logs)
        self.assertIn("ProcessingTime=", logs)
        self.assertIn("ServiceStatus=success", logs)

    @patch("webapp.views.classify_intent")
    def test_user_message_is_not_present_in_logs(self, mock_classify):
        mock_classify.return_value = {
            "intent": "symptom_question",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        private_message = (
            "J'ai une douleur abdominale depuis trois jours."
        )

        with self.assertLogs("webapp", level="INFO") as captured:
            self.client.post(
                reverse("home"),
                {"message": private_message}
            )

        logs = "\n".join(captured.output)

        self.assertNotIn(private_message, logs)
        self.assertNotIn("douleur abdominale", logs)
    
    
    @patch("webapp.views.classify_intent")
    def test_unexpected_error_does_not_expose_sensitive_details(
        self, mock_classify
    ):
        mock_classify.side_effect = Exception(
            "Sensitive medical information"
        )

        with self.assertLogs("webapp", level="ERROR") as captured:
            response = self.client.post(
                reverse("home"),
                {"message": "Demande confidentielle"}
            )

        logs = "\n".join(captured.output)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Une erreur est survenue")
        self.assertNotIn("Sensitive medical information", logs)
        self.assertNotIn("Demande confidentielle", logs)
        self.assertIn("UnexpectedError=1", logs)
        self.assertIn(response.context["request_id"], logs)

    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_m4_is_not_called_for_unknown_intent(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "unknown",
            "confidence": 0.30,
            "is_ambiguous": True,
            "clarification_question": "Pouvez-vous préciser votre demande ?",
        }

        response = self.client.post(
            reverse("home"),
            {"message": "Une demande imprécise"}
        )

        mock_m4.assert_not_called()
        self.assertEqual(response.status_code, 200)    

    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_same_request_id_is_sent_to_m4(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        def simulate_m4(orchestration_request):
            return {
                "request_id": orchestration_request["request_id"],
                "status": "success",
                "message": "Demande reçue",
                "data": {},
            }

        mock_m4.side_effect = simulate_m4

        response = self.client.post(
            reverse("home"),
            {"message": "Je souhaite prendre un rendez-vous."}
        )

        sent_request = mock_m4.call_args[0][0]

        self.assertEqual(
            sent_request["request_id"],
            response.context["request_id"]
        )
        self.assertEqual(sent_request["intent"], "appointment")
        self.assertEqual(
            sent_request["message"],
            "Je souhaite prendre un rendez-vous."
        )
        
    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_invalid_m4_response_is_handled_safely(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        mock_m4.return_value = {
            "request_id": "invalid-id",
            "status": "success",
            "message": "Réponse incorrecte",
            "data": {},
        }

        response = self.client.post(
            reverse("home"),
            {"message": "Je souhaite prendre un rendez-vous."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Une erreur est survenue")
        self.assertEqual(response.context["response_type"], "error")
        
        @patch("webapp.views.send_to_m4")
        @patch("webapp.views.classify_intent")
        def test_diagnosis_abandonment_does_not_call_classifier(
            self, mock_classify, mock_m4
        ):
            response = self.client.post(
                reverse("home"),
                {"abandon_diagnosis": "1"},
            )

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "parcours médical a été abandonné")
            mock_classify.assert_not_called()
            mock_m4.assert_not_called()

    def test_diagnosis_abandonment_clears_session_state(self):
        session = self.client.session
        session["diagnosis_state"] = "test-token"
        session["pending_clarification"] = True
        session["original_user_message"] = "Question médicale"
        session["clarification_turns"] = 1
        session.save()

        self.client.post(
            reverse("home"),
            {"abandon_diagnosis": "1"},
        )

        session = self.client.session

        self.assertNotIn("diagnosis_state", session)
        self.assertNotIn("pending_clarification", session)
        self.assertNotIn("original_user_message", session)
        self.assertNotIn("clarification_turns", session)
        

    def test_old_diagnosis_state_cannot_be_reused_after_abandonment(self):
        session = self.client.session
        session["diagnosis_state"] = "old-token"
        session.save()

        self.client.post(
            reverse("home"),
            {"abandon_diagnosis": "1"},
        )

        response = self.client.post(
            reverse("home"),
            {
                "diagnosis_answer": "pain",
                "diagnosis_state": "old-token",
            },
        )

        self.assertEqual(response.status_code, 200) 
        self.assertContains(
            response,
            "Veuillez commencer une nouvelle demande."
        )   
    
    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_question_view_is_displayed(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "symptom_question",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        def simulate_m4(data):
            return {
                "request_id": data["request_id"],
                "status": "success",
                "message": "Question reçue",
                "data": {
                    "view": "question",
                    "question": "Depuis quand ressentez-vous ce symptôme ?",
                    "options": [
                        {"id": "1", "label": "Depuis aujourd'hui"},
                        {"id": "2", "label": "Depuis plusieurs jours"},
                    ],
                    "diagnosis_state": "test-token",
                },
            }

        mock_m4.side_effect = simulate_m4

        response = self.client.post(
            reverse("home"),
            {"message": "J'ai un symptôme."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Depuis quand ressentez-vous ce symptôme ?"
        )
        self.assertEqual(response.context["response_type"], "question")
        self.assertEqual(
            self.client.session.get("diagnosis_state"),
            "test-token"
        )     
        
    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_hypothesis_view_is_displayed(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "symptom_question",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        def simulate_m4(data):
            return {
                "request_id": data["request_id"],
                "status": "success",
                "message": "Hypothèses reçues",
                "data": {
                    "view": "hypothesis",
                    "hypotheses": [
                        {"label": "Hypothèse A", "estimate": "Faible"},
                        {"label": "Hypothèse B", "estimate": "Modérée"},
                    ],
                },
            }

        mock_m4.side_effect = simulate_m4

        response = self.client.post(
            reverse("home"),
            {"message": "J'ai un symptôme."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Hypothèse A")
        self.assertContains(response, "Hypothèse B")
        self.assertEqual(response.context["response_type"], "hypothesis")
    
    @patch("webapp.views.send_to_m4")
    @patch("webapp.views.classify_intent")
    def test_m4_error_response_is_handled(
        self, mock_classify, mock_m4
    ):
        mock_classify.return_value = {
            "intent": "appointment",
            "confidence": 0.95,
            "is_ambiguous": False,
            "clarification_question": None,
        }

        def simulate_m4(data):
            return {
                "request_id": data["request_id"],
                "status": "error",
                "message": "Erreur interne",
                "data": None,
            }

        mock_m4.side_effect = simulate_m4

        response = self.client.post(
            reverse("home"),
            {"message": "Je souhaite prendre un rendez-vous."}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["response_type"], "error")
        self.assertContains(
            response,
            "Le service est temporairement indisponible."
        )