
import logging

logger = logging.getLogger("webapp")


def send_to_m4(orchestration_request: dict) -> dict:
    """
    Simulation temporaire de la communication avec M4.
    """

    request_id = orchestration_request.get("request_id")
    intent = orchestration_request.get("intent")

    logger.info(
        "M4Simulation RequestId=%s Intent=%s",
        request_id,
        intent,
    )

    # Réponse à une question déjà posée
    if "diagnosis_state" in orchestration_request:
        return {
            "request_id": request_id,
            "status": "success",
            "message": "Votre réponse a été transmise.",
            "data": {
                "view": "result",
                "message": "Votre réponse a bien été prise en compte. "
                           "Le service médical peut poursuivre le traitement.",
            },
        }

    # Première question du parcours symptomatique
    if intent == "symptom_question":
        return {
            "request_id": request_id,
            "status": "success",
            "message": "Question médicale reçue.",
            "data": {
                "view": "question",
                "question": "Quel symptôme ressentez-vous principalement ?",
                "options": [
                    {"id": "pain", "label": "Douleur"},
                    {"id": "fever", "label": "Fièvre"},
                    {"id": "fatigue", "label": "Fatigue"},
                ],
                "diagnosis_state": "simulation_token_123",
            },
        }
        
    
    # Simulation de la réponse finale de M4
    if orchestration_request.get("simulate_hypotheses"):
        return {
            "request_id": request_id,
            "status": "success",
            "message": "Hypothèses reçues.",
            "data": {
                "view": "hypothesis",
                "hypotheses": [
                    {
                        "label": "Hypothèse A",
                        "estimate": "60 %",
                    },
                    {
                        "label": "Hypothèse B",
                        "estimate": "30 %",
                    },
                    {
                        "label": "Autre hypothèse",
                        "estimate": "10 %",
                    },
                ],
            },
        }


    # Autres demandes
    return {
        "request_id": request_id,
        "status": "success",
        "message": "Votre demande a été transmise au service médical.",
        "data": {
            "intent": intent,
            "simulated": True,
        },
    }
