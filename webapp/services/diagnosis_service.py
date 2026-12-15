
def validate_question_view(data: dict) -> dict:
    """
    Vérifie les données d'une question reçue de M4.
    Le DiagnosisState reste opaque pour M3.
    """

    if not isinstance(data, dict):
        raise ValueError("Données de question invalides.")

    question = data.get("question")
    options = data.get("options")
    diagnosis_state = data.get("diagnosis_state")

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question invalide.")

    if not isinstance(options, list) or not options:
        raise ValueError("Options de réponse invalides.")

    if not isinstance(diagnosis_state, str) or not diagnosis_state:
        raise ValueError("DiagnosisState invalide.")

    for option in options:
        if not isinstance(option, dict):
            raise ValueError("Option invalide.")

        if not isinstance(option.get("id"), str) or not option["id"]:
            raise ValueError("Identifiant d'option invalide.")

        if not isinstance(option.get("label"), str) or not option["label"]:
            raise ValueError("Libellé d'option invalide.")

    return {
        "view": "question",
        "question": question,
        "options": options,
        "diagnosis_state": diagnosis_state,
    }


def build_diagnosis_answer_request(
    request_id: str,
    diagnosis_state: str,
    answer: str,
) -> dict:
    """
    Prépare la réponse à transmettre à M4.
    Le token DiagnosisState est transmis sans modification.
    """

    if not request_id or not isinstance(request_id, str):
        raise ValueError("RequestId invalide.")

    if not diagnosis_state or not isinstance(diagnosis_state, str):
        raise ValueError("DiagnosisState invalide.")

    if not answer or not isinstance(answer, str):
        raise ValueError("Réponse invalide.")

    return {
        "request_id": request_id,
        "intent": "symptom_question",
        "diagnosis_state": diagnosis_state,
        "answer": answer,
    }


def validate_hypothesis_view(data: dict) -> dict:
    """
    Vérifie les hypothèses reçues de M4.
    M3 ne réalise aucun diagnostic ni calcul.
    """

    if not isinstance(data, dict):
        raise ValueError("Données d'hypothèses invalides.")

    hypotheses = data.get("hypotheses")

    if not isinstance(hypotheses, list) or not hypotheses:
        raise ValueError("Liste des hypothèses invalide.")

    for hypothesis in hypotheses:

        if not isinstance(hypothesis, dict):
            raise ValueError("Hypothèse invalide.")

        if not isinstance(hypothesis.get("label"), str):
            raise ValueError("Libellé d'hypothèse invalide.")

        if not hypothesis["label"].strip():
            raise ValueError("Libellé d'hypothèse vide.")

        estimate = hypothesis.get("estimate")

        if estimate is not None and not isinstance(
            estimate, (int, float, str)
        ):
            raise ValueError("Estimation invalide.")

    return {
        "view": "hypothesis",
        "hypotheses": hypotheses,
        "warning": (
            "Ces hypothèses ne constituent pas un diagnostic médical."
        ),
    }
