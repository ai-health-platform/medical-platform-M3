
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

    // Libellés lisibles des réponses ; la valeur envoyée au serveur reste inchangée.
    const answerLabels = {oui: "Oui", non: "Non", ne_sait_pas: "Je ne sais pas"};
    const answerLabel = value => answerLabels[value] ||
        (String(value).charAt(0).toUpperCase() + String(value).slice(1)).replace(/_/g, " ");

    // Rappel médical : une seule fois par conversation, en note discrète
    // (il reste affiché en permanence sous la zone de saisie).
    let disclaimerShown = false;
    function medicalNote() {
        if (disclaimerShown) return;
        disclaimerShown = true;
        const note = document.createElement("p");
        note.className = "medical-note";
        note.textContent = "Ces informations ne remplacent pas un avis médical.";
        chat.append(note);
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

    // Conversation en cours (historique du compte), reprise depuis l'adresse /?c=<id>.
    let conversation = null;
    if (typeof location !== "undefined" && typeof URLSearchParams !== "undefined") {
        conversation = new URLSearchParams(location.search).get("c");
    }
    function remember(id) {
        if (!id || id === conversation) return;
        conversation = id;
        if (typeof history !== "undefined" && history.replaceState) history.replaceState(null, "", "/?c=" + id);
        loadConversations();
    }

    // Affiche une réponse publique. live=false : réponse relue depuis l'historique,
    // sans action possible (le jeton de diagnostic n'est jamais conservé).
    function render(result, body, live) {
        const d = result.data;
        if (result.type === "question") {
            const q = d.next_question;
            const node = bubble(q.text);
            node.className = "message-text is-question";
            const options = document.createElement("div");
            options.className = "diagnosis-options";
            for (const value of q.options) {
                const button = document.createElement("button");
                button.type = "button";
                button.className = "diagnosis-option";
                button.textContent = answerLabel(value);
                if (live) {
                    button.onclick = () => {
                        if (sendButton.disabled) return;
                        node.querySelectorAll("button").forEach(b => b.disabled = true);
                        button.className = "diagnosis-option is-chosen";
                        bubble(answerLabel(value), "user");
                        send({diagnosis_state:d.diagnosis_state, answer:{question_id:q.question_id, value}});
                    };
                } else {
                    button.disabled = true;
                }
                options.append(button);
            }
            node.append(options);
        } else if (result.type === "appointment") {
            if (d.appointment) bubble("Rendez-vous confirmé le " + new Date(d.appointment.start).toLocaleString("fr-FR") + " avec " + d.appointment.doctor);
            else if (d.missing_fields) {
                const labels = {patient_name:"nom du patient", contact:"téléphone ou courriel", preferred_date:"date", specialty:"spécialité", doctor:"médecin"};
                const node = bubble("Informations manquantes : " + d.missing_fields.map(k => labels[k] || k).join(", ") + ". ");
                if (live) {
                    const edit = document.createElement("button");
                    edit.type = "button";
                    edit.className = "diagnosis-option";
                    edit.textContent = "Compléter ma demande";
                    edit.onclick = () => review(messageInput.value.trim());
                    pending = {message: body.message, edit};
                    node.append(edit);
                }
            }
            else bubble("Ce créneau est indisponible.");
        } else {
            bubble(d.message || d.answer || d.emergency_message ||
                (d.hypotheses.length ? "Hypothèses indicatives : " + d.hypotheses.map(h => h.disease).join(", ") : "Consultez un professionnel de santé."));
        }
        if (result.disclaimer_required) medicalNote();
    }

    function expired(response) {
        if (response.status !== 401) return false;
        // Session expirée ou absente : retour à la page de connexion.
        bubble("Votre session a expiré. Veuillez vous reconnecter.");
        window.location.assign("/connexion?next=/");
        return true;
    }

    async function send(body) {
        if (sendButton.disabled) return;
        sendButton.disabled = true;
        loadingIndicator.hidden = false;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 40000);
        if (conversation) body = Object.assign({}, body, {conversation_id: conversation});
        try {
            const response = await fetch("/api/v1/messages", {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify(body), signal: controller.signal
            });
            if (expired(response)) return;
            const result = await response.json();
            if (result.error) return bubble(result.error.message);
            render(result, body, true);
            remember(result.conversation_id);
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

    // Historique : liste des conversations du compte dans la barre latérale.
    async function loadConversations() {
        try {
            const list = document.getElementById("conversation-list");
            const response = await fetch("/api/v1/conversations", {headers: {"Accept": "application/json"}});
            if (!response.ok) return;
            const items = (await response.json()).data.conversations;
            list.replaceChildren();
            for (const item of items) {
                const row = document.createElement("div");
                row.className = "conversation-item" + (item.id === conversation ? " current" : "");
                const link = document.createElement("a");
                link.href = "/?c=" + encodeURIComponent(item.id);
                link.textContent = item.title;
                if (item.id === conversation) link.setAttribute("aria-current", "page");
                const remove = document.createElement("button");
                remove.type = "button";
                remove.className = "conversation-delete";
                remove.textContent = "✕";
                remove.title = "Supprimer cette conversation";
                remove.setAttribute("aria-label", "Supprimer la conversation " + item.title);
                remove.onclick = () => deleteConversation(item.id);
                row.append(link, remove);
                list.append(row);
            }
            list.hidden = items.length === 0;
        } catch {
            // Liste indisponible : la conversation en cours reste utilisable.
        }
    }

    async function deleteConversation(id) {
        if (!confirm("Supprimer définitivement cette conversation ?")) return;
        try {
            const response = await fetch("/api/v1/conversations/" + encodeURIComponent(id), {method: "DELETE"});
            if (expired(response)) return;
            if (!response.ok) return bubble("La conversation n’a pas pu être supprimée.");
            if (id === conversation) return window.location.assign("/?new=1");
            loadConversations();
        } catch {
            bubble("La conversation n’a pas pu être supprimée.");
        }
    }

    // Recharge une conversation : même affichage, sans action possible sur les anciennes réponses.
    async function openConversation(id) {
        try {
            const response = await fetch("/api/v1/conversations/" + encodeURIComponent(id), {headers: {"Accept": "application/json"}});
            if (expired(response)) return;
            if (!response.ok) {
                conversation = null;
                if (typeof history !== "undefined" && history.replaceState) history.replaceState(null, "", "/");
                return bubble("Cette conversation est introuvable.");
            }
            const messages = (await response.json()).data.messages;
            const welcome = document.querySelector(".welcome");
            if (welcome && welcome.remove) welcome.remove();
            for (const m of messages) {
                if (m.role === "user") bubble(answerLabels[m.content.text] || m.content.text, "user");
                else render(m.content, {}, false);
            }
            const last = messages[messages.length - 1];
            if (last && last.role === "assistant" && last.type === "question") {
                bubble("Ce parcours de diagnostic a été interrompu. Décrivez à nouveau vos symptômes pour recommencer.");
            }
        } catch {
            bubble("L’historique n’a pas pu être chargé.");
        }
    }

    loadConversations();
    if (conversation) openConversation(conversation);
    resizeInput();
});
