"""Créneaux libres pour le formulaire de rendez-vous : M3 -> M4 (lecture seule)."""
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

SLOT = {"date": "2026-12-30", "start": "2026-12-30T11:00:00+00:00", "end": "2026-12-30T11:30:00+00:00",
        "doctor": "Dr Demo 01", "specialty": "Cardiologie"}


@override_settings(M4_INTERNAL_TOKEN="only-link-34", M4_BASE_URL="http://m4:8004")
class Creneaux(TestCase):
    def get(self, query="date=2026-12-30&specialty=Cardiologie"):
        return self.client.get("/api/v1/availability?" + query, HTTP_X_REQUEST_ID="req-00000002")

    @patch("requests.get")
    def test_compte_requis(self, get):
        r = self.get()
        self.assertEqual(r.status_code, 401)
        get.assert_not_called()

    @patch("requests.get")
    def test_creneaux_projetes(self, get):
        self.client.force_login(get_user_model().objects.create_user("creneaux-fictif"))
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"status": "success", "request_id": "req-00000002",
                                              "data": {"slots": [dict(SLOT, doctor_day_id=13, extra="x")]}}
        r = self.get()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"]["slots"], [SLOT])
        self.assertEqual(get.call_args.args[0], "http://m4:8004/v1/availability")
        self.assertEqual(get.call_args.kwargs["params"],
                         {"date_from": "2026-12-30", "date_to": "2026-12-30", "limit": 100, "specialty": "Cardiologie"})
        self.assertEqual(get.call_args.kwargs["headers"]["X-Internal-Token"], "only-link-34")

    @patch("requests.get")
    def test_recherche_invalide(self, get):
        self.client.force_login(get_user_model().objects.create_user("creneaux-fictif"))
        for query in ("", "date=30/12/2026", "date=2026-12-30&doctor=" + "x" * 151, "date=2026-12-30&patient=1"):
            with self.subTest(query=query):
                self.assertEqual(self.get(query).status_code, 400)
        self.assertEqual(self.client.post("/api/v1/availability?date=2026-12-30").status_code, 400)
        get.assert_not_called()

    @patch("requests.get")
    def test_m4_en_panne_ou_reponse_invalide(self, get):
        self.client.force_login(get_user_model().objects.create_user("creneaux-fictif"))
        get.side_effect = requests.ConnectionError
        self.assertEqual(self.get().status_code, 503)
        get.side_effect = None
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"status": "success", "request_id": "req-00000002",
                                              "data": {"slots": [{"start": 1}]}}
        self.assertEqual(self.get().status_code, 502)
