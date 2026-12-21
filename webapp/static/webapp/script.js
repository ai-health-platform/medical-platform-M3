
document.addEventListener("DOMContentLoaded", function () {

    // Récupération des éléments HTML
    const messageInput = document.getElementById("message");
    const composer = document.querySelector(".composer");
    const sendButton = composer.querySelector(".send-button");
    const loadingIndicator = document.getElementById("loading-indicator");

    // Ajustement automatique de la hauteur du textarea
    function resizeInput() {
        messageInput.style.height = "auto";

        messageInput.style.height =
            Math.min(messageInput.scrollHeight, 180) + "px";
    }

    messageInput.addEventListener("input", resizeInput);

    // Gestion des boutons de suggestion
    document.querySelectorAll(".suggestion").forEach((button) => {

        button.addEventListener("click", function () {

            clearDraft();
            messageInput.value = button.dataset.message;

            resizeInput();
            messageInput.focus();

        });

    });

    const chat = document.querySelector(".conversation");
    function bubble(text, role = "assistant") {
        const item = document.createElement("div");
        item.className = "message " + role + "-message";
        const content = document.createElement("div");
        content.className = "message-text";
        content.textContent = text;
        item.append(content);
        chat.append(item);
        item.scrollIntoView({block: "nearest"});
        return content;
    }

    // Un seul brouillon en mémoire, jamais envoyé sans relecture.
    let pending = null;
    function clearDraft() {
        if (pending) pending.edit.disabled = true;
        pending = null;
    }
    function review(extra = "") {
        const text = pending.message + " " + extra;
        clearDraft();
        messageInput.value = text;
        resizeInput();
        messageInput.focus();
        bubble("Relisez et complétez la demande, puis cliquez sur Envoyer pour la transmettre.");
    }

    async function send(body) {
        if (sendButton.disabled) return;
        sendButton.disabled = true;
        loadingIndicator.hidden = false;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 40000);
        try {
            const response = await fetch("/api/v1/messages", {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify(body), signal: controller.signal
            });
            if (response.status === 401) {
                // Session expirée ou absente : retour à la page de connexion.
                bubble("Votre session a expiré. Veuillez vous reconnecter.");
                window.location.assign("/connexion?next=/");
                return;
            }
            const result = await response.json();
            if (result.error) return bubble(result.error.message);
            const d = result.data;
            if (result.type === "question") {
                const q = d.next_question;
                const node = bubble(q.text);
                for (const value of q.options) {
                    const button = document.createElement("button");
                    button.className = "diagnosis-option";
                    button.textContent = value;
                    button.onclick = () => {
                        if (sendButton.disabled) return;
                        node.querySelectorAll("button").forEach(b => b.disabled = true);
                        bubble(value, "user");
                        send({diagnosis_state:d.diagnosis_state, answer:{question_id:q.question_id, value}});
                    };
                    node.append(button);
                }
            } else if (result.type === "appointment") {
                if (d.appointment) bubble("Rendez-vous confirmé le " + new Date(d.appointment.start).toLocaleString("fr-FR") + " avec " + d.appointment.doctor);
                else if (d.missing_fields) {
                    const labels = {patient_name:"nom du patient", contact:"téléphone ou courriel", preferred_date:"date", specialty:"spécialité", doctor:"médecin"};
                    const node = bubble("Informations manquantes : " + d.missing_fields.map(k => labels[k] || k).join(", ") + ". ");
                    const edit = document.createElement("button");
                    edit.type = "button";
                    edit.className = "diagnosis-option";
                    edit.textContent = "Compléter ma demande";
                    edit.onclick = () => review(messageInput.value.trim());
                    pending = {message: body.message, edit};
                    node.append(edit);
                }
                else bubble("Ce créneau est indisponible.");
            } else {
                bubble(d.message || d.answer || d.emergency_message ||
                    (d.hypotheses.length ? "Hypothèses indicatives : " + d.hypotheses.map(h => h.disease).join(", ") : "Consultez un professionnel de santé."));
            }
            if (result.disclaimer_required) bubble("Ces informations ne remplacent pas un avis médical.");
        } catch {
            bubble("La demande n’a pas abouti. Vérifiez la connexion.");
        } finally {
            clearTimeout(timer);
            sendButton.disabled = false;
            loadingIndicator.hidden = true;
        }
    }

    composer.addEventListener("submit", event => {
        event.preventDefault();
        const message = messageInput.value.trim();
        if (!message || sendButton.disabled) return;
        const supplement = /^(?:au nom de|mon nom|mon (?:numéro|adresse)|patient(?:e)?\s*:|contact|téléphone|courriel|demain|après-demain|à \d|\+?\d|\S+@\S+)/iu;
        if (pending && supplement.test(message) && !/rendez|rdv|consultation|annul|douleur|thoraci|poitrine|respir|souffle|bras gauche|urgent|urgence/i.test(message)) {
            review(message);
            return;
        }
        clearDraft();
        chat.querySelectorAll(".diagnosis-option").forEach(b => b.disabled = true);
        bubble(message, "user");
        messageInput.value = "";
        resizeInput();
        send({message});
    });
    resizeInput();
});
