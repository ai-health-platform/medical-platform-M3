
INTENTS = [
    "appointment",
    "image_generation",
    "symptom_question",
    "general_question",
    "unknown",
]


def evaluate_predictions(expected, predicted):
    total = len(expected)

    if total == 0 or len(expected) != len(predicted):
        raise ValueError("Les listes doivent avoir la même taille et ne pas être vides.")

    confusion = {
        intent: {pred: 0 for pred in INTENTS}
        for intent in INTENTS
    }

    for real, prediction in zip(expected, predicted):
        if real not in INTENTS or prediction not in INTENTS:
            raise ValueError("Intention inconnue dans les données.")
        confusion[real][prediction] += 1

    correct = sum(
        confusion[intent][intent]
        for intent in INTENTS
    )

    accuracy = correct / total

    per_intent = {}

    for intent in INTENTS:
        true_positive = confusion[intent][intent]

        false_positive = sum(
            confusion[other][intent]
            for other in INTENTS if other != intent
        )

        false_negative = sum(
            confusion[intent][other]
            for other in INTENTS if other != intent
        )

        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive else 0
        )

        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative else 0
        )

        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0
        )

        per_intent[intent] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
        }

    # Mauvais routage : une intention métier est envoyée
    # vers une autre intention métier incorrecte.
    actionable_total = sum(
        1 for intent in expected if intent != "unknown"
    )

    misrouted = sum(
        1 for real, pred in zip(expected, predicted)
        if real != "unknown"
        and pred != "unknown"
        and real != pred
    )

    misrouting_rate = (
        misrouted / actionable_total
        if actionable_total else 0
    )

    rejected = sum(
        1 for real, pred in zip(expected, predicted)
        if real != "unknown" and pred == "unknown"
    )

    rejection_rate = (
        rejected / actionable_total
        if actionable_total else 0
    )

    return {
        "total": total,
        "accuracy": round(accuracy, 4),
        "per_intent": per_intent,
        "confusion_matrix": confusion,
        "misrouted": misrouted,
        "misrouting_rate": round(misrouting_rate, 4),
        "rejected": rejected,
        "rejection_rate": round(rejection_rate, 4),
    }
