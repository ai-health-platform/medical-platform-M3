
import json
from pathlib import Path

from django.conf import settings

from webapp.services.intent_classifier import classify_intent
from .metrics import evaluate_predictions


BASE_DIR = Path(__file__).resolve().parent

DATASET_FILE = BASE_DIR / "intent_evaluation_set.json"
CACHE_FILE = BASE_DIR / "raw_predictions.json"
RESULT_FILE = BASE_DIR / "evaluation_results.json"
REPORT_FILE = BASE_DIR / "evaluation_report.md"

THRESHOLDS = [0.50, 0.60, 0.70, 0.80, 0.90]


def load_dataset():
    with open(DATASET_FILE, "r", encoding="utf-8") as file:
        dataset = json.load(file)

    if not dataset:
        raise ValueError("Le jeu d'évaluation est vide.")

    return dataset



def get_raw_predictions(dataset):
    predictions = []

    if CACHE_FILE.exists():
        with open(CACHE_FILE, "r", encoding="utf-8") as file:
            predictions = json.load(file)

        print(f"{len(predictions)} prédictions déjà disponibles.")

    completed_ids = {
        prediction["id"] for prediction in predictions
    }

    for index, sample in enumerate(dataset, start=1):
        if sample["id"] in completed_ids:
            continue

        print(f"Évaluation {index}/{len(dataset)}...")

        result = classify_intent(
            sample["message"],
            apply_threshold=False
        )

        predictions.append({
            "id": sample["id"],
            "intent": result["intent"],
            "confidence": result["confidence"],
            "is_ambiguous": result["is_ambiguous"],
        })

        # Sauvegarde immédiate après chaque requête.
        with open(CACHE_FILE, "w", encoding="utf-8") as file:
            json.dump(
                predictions,
                file,
                ensure_ascii=False,
                indent=4
            )

    # Respecter l'ordre du dataset.
    prediction_by_id = {
        prediction["id"]: prediction
        for prediction in predictions
    }

    return [
        prediction_by_id[sample["id"]]
        for sample in dataset
    ]


def apply_threshold(prediction, threshold):
    if (
        prediction["intent"] == "unknown"
        or prediction["is_ambiguous"]
        or prediction["confidence"] < threshold
    ):
        return "unknown"

    return prediction["intent"]


def generate_report(results):
    lines = [
        "# Rapport d'évaluation du classificateur d'intentions",
        "",
        f"Nombre d'exemples : {results['dataset_size']}",
        "",
        "## Comparaison des seuils",
        "",
        "| Seuil | Accuracy | Mauvais routage | Rejet |",
        "|---|---:|---:|---:|",
    ]

    for item in results["threshold_results"]:
        lines.append(
            f"| {item['threshold']:.2f} "
            f"| {item['accuracy']:.2%} "
            f"| {item['misrouting_rate']:.2%} "
            f"| {item['rejection_rate']:.2%} |"
        )

    lines.extend([
        "",
        "## Résultats détaillés par seuil",
    ])

    for item in results["threshold_results"]:
        lines.extend([
            "",
            f"### Seuil : {item['threshold']:.2f}",
            "",
            f"- Accuracy : {item['accuracy']:.2%}",
            f"- Mauvais routages : {item['misrouted']}",
            f"- Rejets : {item['rejected']}",
            "",
            "| Intention | Precision | Recall | F1-score |",
            "|---|---:|---:|---:|",
        ])

        for intent, metrics in item["per_intent"].items():
            lines.append(
                f"| {intent} "
                f"| {metrics['precision']:.2%} "
                f"| {metrics['recall']:.2%} "
                f"| {metrics['f1_score']:.2%} |"
            )

        lines.extend([
            "",
            "Matrice de confusion :",
            "",
            "| Réel / Prédit | "
            + " | ".join(item["confusion_matrix"].keys())
            + " |",
            "|---|"
            + "---:|" * len(item["confusion_matrix"]),
        ])

        for real, values in item["confusion_matrix"].items():
            lines.append(
                f"| {real} | "
                + " | ".join(str(values[p]) for p in values)
                + " |"
            )

    REPORT_FILE.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )


def run_evaluation():
    dataset = load_dataset()

    print(f"\nDataset chargé : {len(dataset)} exemples")

    predictions = get_raw_predictions(dataset)

    expected = [
        sample["expected_intent"]
        for sample in dataset
    ]

    threshold_results = []

    for threshold in THRESHOLDS:
        predicted = [
            apply_threshold(prediction, threshold)
            for prediction in predictions
        ]

        metrics = evaluate_predictions(expected, predicted)

        threshold_results.append({
            "threshold": threshold,
            **metrics,
        })

    results = {
        "dataset_size": len(dataset),
        "threshold_results": threshold_results,
    }

    with open(RESULT_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=4)

    generate_report(results)

    print("\nÉVALUATION TERMINÉE")
    print(f"Résultats : {RESULT_FILE}")
    print(f"Rapport : {REPORT_FILE}")

    print("\nComparaison des seuils :")

    for item in threshold_results:
        print(
            f"Seuil={item['threshold']:.2f} | "
            f"Accuracy={item['accuracy']:.2%} | "
            f"Mauvais routage={item['misrouting_rate']:.2%} | "
            f"Rejet={item['rejection_rate']:.2%}"
        )
