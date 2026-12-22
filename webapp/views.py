import logging
import time
import uuid

from webapp.services.orchestration_client import send_to_m4
from webapp.services.response_handler import normalize_m4_response

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from django.conf import settings

from webapp.services.intent_classifier import (
    classify_intent,
    IntentClassificationError,
)

from webapp.services.diagnosis_service import (
    validate_question_view,
    build_diagnosis_answer_request,
    validate_hypothesis_view,
)

logger = logging.getLogger("webapp")

# Clés utilisées pour suivre le cycle de clarification
PENDING_KEY = "pending_clarification"
ORIGINAL_MESSAGE_KEY = "original_user_message"
CLARIFICATION_TURNS_KEY = "clarification_turns"


@require_http_methods(["GET", "POST"])
def home(request):
    """Accueil public pour les visiteurs, chatbot pour les utilisateurs connectés."""
    if not request.user.is_authenticated:
        if request.method == "GET":
            return render(request, "webapp/accueil.html")
        return redirect_to_login(request.get_full_path())
    return chat(request)


@require_http_methods(["GET"])
def accueil(request):
    """Page d'accueil publique, visible aussi une fois connecté."""
    return render(request, "webapp/accueil.html")


def chat(request):

    # Réinitialiser le cycle de clarification
    if request.method == "GET" and request.GET.get("new") == "1":
        request.session.pop(PENDING_KEY, None)
        request.session.pop(ORIGINAL_MESSAGE_KEY, None)
        request.session.pop(CLARIFICATION_TURNS_KEY, None)
        request.session.pop("diagnosis_state", None)

    context = {
        "user_message": "",
        "response_message": "",
        "request_id": None,
        "error_message": "",
        "response_type": "",
        "show_medical_warning": False,
        "question_view": None,
        "hypothesis_view": None,
    }

    start_time = time.perf_counter()

    request_id = None
    detected_intent = "not_detected"
    confidence = None
    service_status = "not_processed"

    if request.method == "POST":

        # Générer un identifiant unique pour la requête
        request_id = str(uuid.uuid4())
        context["request_id"] = request_id

        # Abandon du parcours médical (US10)
        if "abandon_diagnosis" in request.POST:

            request.session.pop("diagnosis_state", None)

            request.session.pop(PENDING_KEY, None)
            request.session.pop(ORIGINAL_MESSAGE_KEY, None)
            request.session.pop(CLARIFICATION_TURNS_KEY, None)

            context["response_message"] = (
                "Le parcours médical a été abandonné. "
                "Vous pouvez maintenant formuler une nouvelle demande."
            )
            context["response_type"] = "success"

            service_status = "diagnosis_abandoned"

            processing_time = time.perf_counter() - start_time

            logger.info(
                "RequestId=%s Intent=symptom_question "
                "ProcessingTime=%.4f ServiceStatus=%s",
                request_id,
                processing_time,
                service_status,
            )

            return render(request, "webapp/home.html", context)
                
        # Traitement direct d'une réponse au parcours médical.
        # Cette branche ne doit jamais appeler le classificateur.
        if "diagnosis_answer" in request.POST:

            diagnosis_state = request.POST.get(
                "diagnosis_state", ""
            )
            
            if diagnosis_state != request.session.get("diagnosis_state"):
                context["error_message"] = (
                    "Ce parcours médical n'est plus valide. "
                    "Veuillez commencer une nouvelle demande."
                )
                context["response_type"] = "error"

                return render(request, "webapp/home.html", context)

            answer = request.POST.get(
                "diagnosis_answer", ""
            ).strip()

            try:
                orchestration_request = build_diagnosis_answer_request(
                    request_id,
                    diagnosis_state,
                    answer,
                )

                orchestration_request["message"] = "Réponse"
                orchestration_request["answer"] = {"question_id": request.session.get("question_id"), "value": answer}
                m4_response = send_to_m4(orchestration_request)

                normalized_response = normalize_m4_response(
                    m4_response,
                    request_id,
                )

                if normalized_response["status"] == "success":
                    data = normalized_response.get("data") or {}
                    
                    if data.get("view") == "question":
                        request.session["question_id"] = data.get("question_id")
                        context["question_view"] = (
                            validate_question_view(data)
                        )
                        request.session["diagnosis_state"] = (
                                context["question_view"]["diagnosis_state"]
                        )
                        
                        context["response_message"] = "Quelques précisions sont nécessaires."

                        context["response_type"] = "question"
                        context["show_medical_warning"] = True
                        service_status = "question"

                    elif data.get("view") == "hypothesis":
                        context["hypothesis_view"] = (
                            validate_hypothesis_view(data)
                        )
                        
                        context["response_message"]= "Voici les hypothèses communiquées par le service médical."
                        context["response_type"] = "hypothesis"
                        context["show_medical_warning"] = True
                        service_status = "hypothesis"

                    else:
                        context["response_message"] = (
                            normalized_response.get("message") or "Votre demande a bien été reçue. "
                            "Elle a été transmise au service médical."
                        )
                        
                        context["response_type"] = "success"
                        service_status = "success"

                else:
                    context["error_message"] = normalized_response[
                        "message"
                    ]
                    context["response_type"] = "error"
                    service_status = "error"

            except Exception:
                context["error_message"] = (
                    "Une erreur est survenue. Veuillez réessayer."
                )
                context["response_type"] = "error"
                service_status = "error"

                logger.error(
                    "RequestId=%s DiagnosisAnswerError=1",
                    request_id,
                )

            processing_time = time.perf_counter() - start_time

            logger.info(
                "RequestId=%s Intent=symptom_question "
                "ClassifierVersion=%s IntentListVersion=%s "
                "ProcessingTime=%.4f ServiceStatus=%s",
                request_id,
                getattr(settings, "CLASSIFIER_VERSION", "unknown"),
                getattr(settings, "INTENT_LIST_VERSION", "unknown"),
                processing_time,
                service_status,
            )

            return render(request, "webapp/home.html", context)


        user_message = request.POST.get("message", "").strip()
        context["user_message"] = user_message

        # 1. Vérifier si le message est vide
        if not user_message:
            context["error_message"] = (
                "Veuillez saisir une demande."
            )
            service_status = "validation_error"

        # 2. Vérifier la longueur du message
        elif len(user_message) > 2000:
            context["error_message"] = (
                "Votre demande ne doit pas dépasser 2000 caractères."
            )
            service_status = "validation_error"

        else:
            # 3. Vérifier si une clarification est en cours
            is_clarification = request.session.get(PENDING_KEY, False)

            if is_clarification:
                original_message = request.session.get(
                    ORIGINAL_MESSAGE_KEY, ""
                )

                clarification_turns = request.session.get(
                    CLARIFICATION_TURNS_KEY, 0
                ) + 1

                message_to_classify = (
                    f"Demande initiale : {original_message}\n"
                    f"Précision de l'utilisateur : {user_message}"
                )

            else:
                original_message = user_message
                clarification_turns = 0
                message_to_classify = user_message

            try:
                result = classify_intent(message_to_classify)

                detected_intent = result["intent"]
                confidence = result["confidence"]
                
                context["show_medical_warning"] = (
                        detected_intent == "symptom_question"
                    )

                # 4. Déterminer si la demande est incertaine
                is_uncertain = (
                    result["intent"] == "unknown"
                    or result["is_ambiguous"]
                    or result["confidence"] < getattr(
                        settings,
                        "INTENT_CONFIDENCE_THRESHOLD",
                        0.70,
                    )
                )

                max_turns = getattr(
                    settings,
                    "MAX_CLARIFICATION_TURNS",
                    2,
                )

                if is_uncertain:

                    if clarification_turns >= max_turns:

                        context["response_message"] = (
                            "Je n'arrive pas à identifier clairement "
                            "votre besoin après plusieurs tentatives. "
                            "Veuillez reformuler votre demande "
                            "en apportant davantage de précisions."
                        )

                        context["response_type"] = "fallback"
                        service_status = "fallback"

                        # Terminer le cycle
                        request.session.pop(PENDING_KEY, None)
                        request.session.pop(
                            ORIGINAL_MESSAGE_KEY, None
                        )
                        request.session.pop(
                            CLARIFICATION_TURNS_KEY, None
                        )

                    else:
                        # Conserver le cycle de clarification
                        request.session[PENDING_KEY] = True
                        request.session[ORIGINAL_MESSAGE_KEY] = (
                            original_message
                        )
                        request.session[CLARIFICATION_TURNS_KEY] = (
                            clarification_turns
                        )

                        context["response_message"] = (
                            result["clarification_question"]
                            or "Pouvez-vous préciser votre demande ?"
                        )

                        context["response_type"] = "clarification"
                        service_status = "clarification"

                else:
                    # Construction de la requête destinée à M4
                    orchestration_request = {
                        "request_id": request_id,
                        "intent": detected_intent,
                        "message": original_message,
                        "parameters": {},
                    }

                    # Transmission à M4
                    m4_response = send_to_m4(orchestration_request)

                    # Normalisation de la réponse
                    normalized_response = normalize_m4_response(
                        m4_response,
                        request_id,
                    )

                    if normalized_response["status"] == "success":

                        data = normalized_response.get("data") or {}

                        if data.get("view") == "question":
                            request.session["question_id"] = data.get("question_id")
                            context["question_view"] = validate_question_view(data)

                            request.session["diagnosis_state"] = (
                                context["question_view"]["diagnosis_state"]
                            )

                            context["response_message"] = (
                                "Quelques précisions sont nécessaires."
                            )
                            context["response_type"] = "question"
                            context["show_medical_warning"] = True
                            service_status = "question"

                        elif data.get("view") == "hypothesis":
                            context["hypothesis_view"] = (
                                validate_hypothesis_view(data)
                            )

                            context["response_message"] = (
                                "Voici les hypothèses communiquées par le service médical."
                            )
                            context["response_type"] = "hypothesis"
                            context["show_medical_warning"] = True
                            service_status = "hypothesis"

                        else:
                            context["response_message"] = (
                                normalized_response.get("message") or "Votre demande a bien été reçue. "
                                "Elle a été transmise au service médical."
                            )
                            context["response_type"] = "success"
                            service_status = "success"

                    else:
                        context["error_message"] = normalized_response["message"]
                        context["response_type"] = "error"
                        service_status = "error"

                    request.session.pop(PENDING_KEY, None)
                    request.session.pop(ORIGINAL_MESSAGE_KEY, None)
                    request.session.pop(CLARIFICATION_TURNS_KEY, None)

           
            except IntentClassificationError:
                context["error_message"] = (
                    "La classification est temporairement indisponible. "
                    "Veuillez réessayer."
                )

                context["response_type"] = "error"
                service_status = "error"

            except Exception:
                # Ne jamais enregistrer le message utilisateur
                # ni le détail de l'exception dans les logs.
                context["error_message"] = (
                    "Une erreur est survenue. Veuillez réessayer."
                )

                context["response_type"] = "error"
                service_status = "error"

                logger.error(
                    "RequestId=%s UnexpectedError=1",
                    request_id,
                )
                   
    # 5. Journalisation sécurisée de la requête
    if request.method == "POST":

        processing_time = time.perf_counter() - start_time

        logger.info(
            "RequestId=%s Intent=%s Confidence=%s "
            "ClassifierVersion=%s IntentListVersion=%s "
            "ProcessingTime=%.4f ServiceStatus=%s",
            request_id,
            detected_intent,
            confidence,
            getattr(settings, "CLASSIFIER_VERSION", "unknown"),
            getattr(settings, "INTENT_LIST_VERSION", "unknown"),
            processing_time,
            service_status,
        )

    return render(request, "webapp/home.html", context)