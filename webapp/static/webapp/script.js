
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

            messageInput.value = button.dataset.message;

            resizeInput();
            messageInput.focus();

        });

    });

    // Gestion de l'envoi du formulaire
    composer.addEventListener("submit", function (event) {

        // Empêcher l'envoi d'une demande vide
        if (!messageInput.value.trim()) {

            event.preventDefault();
            messageInput.focus();

            return;
        }

        // Afficher l'indicateur de chargement
        loadingIndicator.hidden = false;

        // Empêcher les envois multiples
        sendButton.disabled = true;
        
        // Modifier le contenu du bouton
        sendButton.textContent = "Envoi...";
    });

    // Ajuster la hauteur au chargement de la page
    resizeInput();

});
