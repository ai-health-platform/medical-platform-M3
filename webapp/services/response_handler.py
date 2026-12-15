
import logging

logger = logging.getLogger("webapp")


def normalize_m4_response(response: dict, request_id: str) -> dict:
    """
    Vérifie et normalise la réponse reçue de M4.
    """

    if not isinstance(response, dict):
        raise ValueError("Réponse M4 invalide.")

    if response.get("request_id") != request_id:
        raise ValueError("RequestId M4 invalide.")

    status = response.get("status")

    if status not in {"success", "error"}:
        raise ValueError("Statut M4 invalide.")

    if status == "error":
        return {
            "request_id": request_id,
            "status": "error",
            "message": "Le service est temporairement indisponible.",
            "data": None,
        }

    return {
        "request_id": request_id,
        "status": "success",
        "message": str(response.get("message", "")),
        "data": response.get("data"),
    }
