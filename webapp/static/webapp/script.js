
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

    // Formulaire de rendez-vous : les informations manquantes sont saisies champ par champ
    // et envoyées telles quelles dans "parameters", sans extraction depuis le texte.
    // Spécialités, médecins et créneaux : planning fictif de démonstration de M1.
    const DOCTORS = {
        "Cardiologie": ["Dr Demo 01"],
        "Généraliste": ["Dr Demo 02", "Dr Demo 07", "Dr Demo 08"],
        "IRM": ["Dr Demo 04", "Dr Demo 10"],
        "Ophtalmologie": ["Dr Demo 06", "Dr Demo 12"],
        "Pédiatrie": ["Dr Demo 05", "Dr Demo 11"],
        "Scannerie": ["Dr Demo 03", "Dr Demo 09"]
    };
    const SLOTS = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "12:00", "12:30", "13:00", "13:30", "14:00", "14:30"];
    const FIELD_LABELS = {patient_name: "Nom du patient", contact: "Téléphone ou courriel", specialty: "Spécialité",
        doctor: "Médecin", preferred_date: "Date", preferred_time: "Heure"};

    function choice(name, values, first) {
        const select = document.createElement("select");
        select.name = name;
        const fill = list => {
            select.replaceChildren && select.replaceChildren();
            if (first) {
                const option = document.createElement("option");
                option.value = "";
                option.textContent = first;
                select.append(option);
            }
            for (const value of list) {
                const option = document.createElement("option");
                option.value = value;
                option.textContent = value;
                select.append(option);
            }
        };
        fill(values);
        select.refill = fill;
        return select;
    }

    function appointmentForm(node, body, fields) {
        const known = Object.assign({}, body.parameters || {});
        const form = document.createElement("form");
        form.className = "appointment-form";
        const controls = {};
        function field(key, control, wide) {
            const label = document.createElement("label");
            label.className = "appointment-field" + (wide ? " is-wide" : "");
            const caption = document.createElement("span");
            caption.textContent = FIELD_LABELS[key];
            control.name = key;
            label.append(caption, control);
            form.append(label);
            controls[key] = control;
        }
        const wanted = new Set(fields);
        if (wanted.has("preferred_date")) wanted.add("preferred_time");
        if (wanted.has("patient_name")) {
            const input = document.createElement("input");
            input.type = "text";
            input.required = true;
            input.maxLength = 150;
            input.autocomplete = "off";
            input.placeholder = "Ex. : Patient Fictif";
            field("patient_name", input, true);
        }
        if (wanted.has("contact")) {
            const input = document.createElement("input");
            input.type = "text";
            input.required = true;
            input.maxLength = 254;
            input.autocomplete = "off";
            input.placeholder = "Ex. : patient@example.com ou 06 00 00 00 00";
            input.pattern = "[^@\\s]+@[^@\\s]+\\.[^@\\s]+|\\+?[0-9 .\\-]{8,20}";
            input.title = "Un courriel ou un numéro de téléphone (fictifs).";
            field("contact", input, true);
        }
        if (wanted.has("specialty")) {
            const select = choice("specialty", Object.keys(DOCTORS), "Choisir une spécialité");
            select.required = true;
            field("specialty", select);
        }
        if (wanted.has("doctor")) {
            const specialty = known.specialty || null;
            const all = specialty && DOCTORS[specialty] ? DOCTORS[specialty] : [].concat(...Object.values(DOCTORS));
            const select = choice("doctor", all, "Choisir un médecin");
            select.required = true;
            field("doctor", select);
            if (controls.specialty) controls.specialty.onchange = () => select.refill(DOCTORS[controls.specialty.value] || all);
        }
        if (wanted.has("preferred_date")) {
            const input = document.createElement("input");
            input.type = "date";
            input.required = true;
            const today = new Date();
            const pad = n => String(n).padStart(2, "0");
            input.min = today.getFullYear() + "-" + pad(today.getMonth() + 1) + "-" + pad(today.getDate());
            field("preferred_date", input);
        }
        if (wanted.has("preferred_time")) field("preferred_time", choice("preferred_time", SLOTS, "Peu importe"));

        const submit = document.createElement("button");
        submit.type = "submit";
        submit.className = "appointment-submit";
        submit.textContent = "Réserver ce rendez-vous";
        form.append(submit);
        form.onsubmit = event => {
            event.preventDefault();
            if (sendButton.disabled) return;
            const parameters = Object.assign({}, known);
            const summary = [];
            for (const [key, control] of Object.entries(controls)) {
                const value = String(control.value || "").trim();
                if (!value) continue;
                parameters[key] = value;
                summary.push(FIELD_LABELS[key] + " : " + (key === "preferred_date"
                    ? new Date(value + "T00:00").toLocaleDateString("fr-FR") : value));
            }
            Object.values(controls).forEach(control => control.disabled = true);
            submit.disabled = true;
            pending = null;
            bubble(summary.join(" · "), "user");
            send({message: body.message, parameters});
        };
        node.append(form);
        pending = {message: body.message, edit: submit};
        return form;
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
            if (d.appointment) {
                const start = new Date(d.appointment.start);
                const node = bubble("Rendez-vous confirmé");
                node.className = "message-text is-confirmed";
                const detail = document.createElement("span");
                detail.className = "confirmed-detail";
                detail.textContent = start.toLocaleDateString("fr-FR", {weekday: "long", day: "numeric", month: "long", year: "numeric"}) +
                    " à " + start.toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"}) + " · " + d.appointment.doctor;
                node.append(detail);
            }
            else if (d.missing_fields) {
                const labels = {patient_name:"nom du patient", contact:"téléphone ou courriel", preferred_date:"date", specialty:"spécialité", doctor:"médecin"};
                if (live && body.message) {
                    appointmentForm(bubble("Pour réserver, complétez ces informations :"), body, d.missing_fields);
                } else {
                    bubble("Informations manquantes : " + d.missing_fields.map(k => labels[k] || k).join(", ") + ". ");
                }
            }
            else if (live && body.message) {
                appointmentForm(bubble("Ce créneau est indisponible. Choisissez une autre date ou une autre heure :"), body, ["preferred_date"]);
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
