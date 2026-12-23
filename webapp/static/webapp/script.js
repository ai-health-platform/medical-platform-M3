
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

    // Entrée envoie le message ; Maj+Entrée ajoute une ligne. Pendant une saisie composée
    // (accents, clavier IME), Entrée valide le caractère et n'envoie rien.
    messageInput.addEventListener("keydown", event => {
        if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
        event.preventDefault();
        composer.requestSubmit(sendButton);
    });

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

    // Mise en forme des réponses générales (Markdown simple renvoyé par le modèle) :
    // titres, listes, gras et paragraphes. Tout est inséré comme texte, jamais comme HTML.
    function inline(parent, text) {
        String(text).split(/(\*\*[^*\n]+?\*\*|__[^_\n]+?__)/).forEach((part, i) => {
            if (!part) return;
            if (i % 2) {
                const strong = document.createElement("strong");
                strong.textContent = part.slice(2, -2);
                parent.append(strong);
            } else parent.append(part.replace(/`([^`]*)`/g, "$1"));
        });
    }
    // Tableau Markdown : | a | b | puis |---|---| ; la ligne de séparation est retirée.
    const cells = line => line.replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
    const isSeparator = line => /^\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?$/.test(line);
    function table(rows) {
        const wrap = document.createElement("div");
        wrap.className = "answer-table";
        const t = document.createElement("table");
        const header = rows.length > 1 && isSeparator(rows[1]);
        const width = cells(rows[0]).length;
        rows.forEach((row, i) => {
            if (isSeparator(row)) return;
            const tr = document.createElement("tr");
            const values = cells(row);
            for (let c = 0; c < Math.max(width, values.length); c++) {
                const cell = document.createElement(header && i === 0 ? "th" : "td");
                inline(cell, (values[c] || "").replace(/<br\s*\/?>/gi, " "));
                tr.append(cell);
            }
            t.append(tr);
        });
        wrap.append(t);
        return wrap;
    }
    function richText(node, text) {
        node.textContent = "";
        node.classList && node.classList.add("is-rich");
        let list = null, listTag = "", para = null;
        const close = () => { list = null; para = null; };
        const lines = String(text).replace(/\r\n?/g, "\n").split("\n");
        for (let n = 0; n < lines.length; n++) {
            const line = lines[n].trim();
            if (line.startsWith("|") && n + 1 < lines.length && isSeparator(lines[n + 1].trim())) {
                close();
                const rows = [];
                while (n < lines.length && lines[n].trim().startsWith("|")) rows.push(lines[n++].trim());
                n--;
                node.append(table(rows));
                continue;
            }
            if (!line || /^(?:-{3,}|\*{3,}|_{3,})$/.test(line)) { close(); continue; }
            const heading = line.match(/^#{1,6}\s+(.*)$/);
            const bullet = line.match(/^(?:[-*•+])\s+(.*)$/);
            const numbered = line.match(/^(\d+)[.)]\s+(.*)$/);
            if (heading) {
                close();
                const h = document.createElement("p");
                h.className = "answer-heading";
                inline(h, heading[1].replace(/\*\*/g, ""));
                node.append(h);
            } else if (bullet || numbered) {
                const tag = bullet ? "ul" : "ol";
                if (!list || listTag !== tag) {
                    para = null;
                    list = document.createElement(tag);
                    listTag = tag;
                    if (numbered && numbered[1] !== "1") list.start = +numbered[1];
                    node.append(list);
                }
                const li = document.createElement("li");
                inline(li, bullet ? bullet[1] : numbered[2]);
                list.append(li);
            } else {
                list = null;
                if (para) para.append(document.createElement("br"));
                else { para = document.createElement("p"); node.append(para); }
                inline(para, line);
            }
        }
        return node;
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
    // Les créneaux proposés sont les créneaux libres lus dans M1 (via M4) pour la date choisie.
    const SPECIALTIES = ["Cardiologie", "Généraliste", "IRM", "Ophtalmologie", "Pédiatrie", "Scannerie"];
    const FIELD_LABELS = {patient_name: "Nom du patient", contact: "Téléphone ou courriel", specialty: "Spécialité",
        preferred_date: "Date", slot: "Créneau libre"};
    const plain = text => String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    // Les heures de M1 sont des heures de planning : affichées telles quelles, sans conversion.
    const hour = iso => String(iso).slice(11, 16);
    const longDate = day => new Date(day + "T12:00:00Z").toLocaleDateString("fr-FR",
        {weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC"});

    function option(select, value, text) {
        const item = document.createElement("option");
        item.value = value;
        item.textContent = text;
        select.append(item);
        return item;
    }

    async function freeSlots(day, specialty) {
        const query = "date=" + encodeURIComponent(day) + (specialty ? "&specialty=" + encodeURIComponent(specialty) : "");
        const response = await fetch("/api/v1/availability?" + query, {headers: {"Accept": "application/json"}});
        if (expired(response)) return null;
        if (!response.ok) throw new Error("indisponible");
        const slots = (await response.json()).data.slots;
        if (!Array.isArray(slots)) throw new Error("invalide");
        return slots;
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
            return label;
        }
        const wanted = new Set(fields);
        const scheduling = ["preferred_date", "preferred_time", "doctor"].some(k => wanted.has(k));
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
        if (wanted.has("specialty") || scheduling) {
            const select = document.createElement("select");
            select.required = wanted.has("specialty");
            option(select, "", "Toutes les spécialités");
            const guess = known.specialty || SPECIALTIES.find(name => plain(body.message || "").includes(plain(name)));
            for (const name of SPECIALTIES) option(select, name, name).selected = name === guess;
            if (guess) select.value = guess;
            field("specialty", select);
        }
        let status = null;
        if (scheduling) {
            const input = document.createElement("input");
            input.type = "date";
            input.required = true;
            const today = new Date();
            const pad = n => String(n).padStart(2, "0");
            input.min = today.getFullYear() + "-" + pad(today.getMonth() + 1) + "-" + pad(today.getDate());
            if (known.preferred_date) input.value = known.preferred_date;
            field("preferred_date", input);
            const slot = document.createElement("select");
            slot.required = true;
            slot.disabled = true;
            option(slot, "", "Choisissez d'abord une date");
            field("slot", slot, true);
            status = document.createElement("small");
            status.className = "appointment-status";
            form.append(status);

            let generation = 0;
            const load = async () => {
                const day = input.value;
                const turn = ++generation;
                slot.replaceChildren && slot.replaceChildren();
                slot.disabled = true;
                if (!day) {
                    option(slot, "", "Choisissez d'abord une date");
                    status.textContent = "";
                    return;
                }
                option(slot, "", "Recherche des créneaux libres…");
                status.textContent = "";
                try {
                    const slots = await freeSlots(day, controls.specialty && controls.specialty.value);
                    if (turn !== generation || slots === null) return;
                    slot.replaceChildren && slot.replaceChildren();
                    if (!slots.length) {
                        option(slot, "", "Aucun créneau libre ce jour-là");
                        status.textContent = "Essayez une autre date ou une autre spécialité.";
                        return;
                    }
                    option(slot, "", "Choisir un créneau (" + slots.length + " libre" + (slots.length > 1 ? "s" : "") + ")");
                    for (const item of slots) {
                        const label = hour(item.start) + " · " + item.doctor + (controls.specialty && controls.specialty.value ? "" : " · " + item.specialty);
                        option(slot, JSON.stringify([hour(item.start), item.doctor, item.specialty]), label);
                    }
                    slot.disabled = false;
                } catch {
                    if (turn !== generation) return;
                    slot.replaceChildren && slot.replaceChildren();
                    option(slot, "", "Créneaux indisponibles pour le moment");
                    status.textContent = "Le service de rendez-vous ne répond pas. Réessayez dans un instant.";
                }
            };
            input.addEventListener("change", load);
            if (controls.specialty) controls.specialty.addEventListener("change", load);
            if (input.value) load();
        }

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
            for (const key of ["patient_name", "contact"]) {
                const value = controls[key] ? String(controls[key].value || "").trim() : "";
                if (!value) continue;
                parameters[key] = value;
                summary.push(FIELD_LABELS[key] + " : " + value);
            }
            if (controls.slot && controls.slot.value) {
                const [time, doctor, specialty] = JSON.parse(controls.slot.value);
                Object.assign(parameters, {preferred_date: controls.preferred_date.value, preferred_time: time, doctor, specialty});
                summary.push("Rendez-vous : " + longDate(controls.preferred_date.value) + " à " + time + " avec " + doctor);
            } else if (controls.specialty && controls.specialty.value) {
                parameters.specialty = controls.specialty.value;
                summary.push("Spécialité : " + controls.specialty.value);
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
                const node = bubble("Rendez-vous confirmé");
                node.className = "message-text is-confirmed";
                const detail = document.createElement("span");
                detail.className = "confirmed-detail";
                detail.textContent = longDate(String(d.appointment.start).slice(0, 10)) +
                    " à " + hour(d.appointment.start) + " · " + d.appointment.doctor;
                node.append(detail);
            }
            else if (d.missing_fields) {
                const labels = {patient_name:"nom du patient", contact:"téléphone ou courriel", preferred_date:"date", specialty:"spécialité", doctor:"médecin"};
                if (live && body.message) {
                    appointmentForm(bubble("Pour réserver, complétez ces informations :"), body, d.missing_fields);
                } else {
                    bubble("Formulaire de rendez-vous proposé (" + d.missing_fields.map(k => labels[k] || k).join(", ") + ").");
                }
            }
            else if (live && body.message) {
                appointmentForm(bubble("Ce créneau est indisponible. Choisissez une autre date ou une autre heure :"), body, ["preferred_date"]);
            }
            else bubble("Ce créneau est indisponible.");
        } else {
            const text = d.message || d.answer || d.emergency_message ||
                (d.hypotheses.length ? "Hypothèses indicatives : " + d.hypotheses.map(h => h.disease).join(", ") : "Consultez un professionnel de santé.");
            richText(bubble(""), text);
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
