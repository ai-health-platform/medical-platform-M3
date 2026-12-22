// Animations des pages publiques. Sans ce script, tout le contenu reste visible et immobile.
(() => {
    "use strict";

    const root = document.documentElement;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;
    root.classList.add("js");

    const clamp = (v, min, max) => Math.min(max, Math.max(min, v));

    // Titres [data-split] : chaque mot monte depuis sous sa ligne, avec un léger décalage.
    document.querySelectorAll("[data-split]").forEach((title) => {
        let index = 0;
        const walk = (node) => {
            Array.from(node.childNodes).forEach((child) => {
                if (child.nodeType === Node.ELEMENT_NODE) {
                    walk(child);
                    return;
                }
                if (child.nodeType !== Node.TEXT_NODE) return;
                const fragment = document.createDocumentFragment();
                child.textContent.split(/(\s+)/).forEach((part) => {
                    if (!part) return;
                    if (/^\s+$/.test(part)) {
                        fragment.append(part);
                        return;
                    }
                    const word = document.createElement("span");
                    const inner = document.createElement("span");
                    word.className = "w";
                    inner.textContent = part;
                    inner.style.setProperty("--i", index++);
                    word.append(inner);
                    fragment.append(word);
                });
                child.replaceWith(fragment);
            });
        };
        title.setAttribute("aria-label", title.textContent.replace(/\s+/g, " ").trim());
        walk(title);
    });

    // Apparition au défilement [data-reveal] (délai facultatif via style="--d: .2s").
    const revealed = document.querySelectorAll("[data-reveal]");
    if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                entry.target.classList.add("is-in");
                observer.unobserve(entry.target);
            });
        }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
        revealed.forEach((el) => observer.observe(el));
    } else {
        revealed.forEach((el) => el.classList.add("is-in"));
    }

    const header = document.querySelector(".site-header");
    const darkZones = Array.from(document.querySelectorAll("[data-header='dark']"));
    const stage = document.querySelector("[data-stage]");
    const steps = document.querySelector("[data-steps]");
    const stepCards = steps ? Array.from(steps.querySelectorAll("[data-step-card]")) : [];
    const stepNodes = steps ? Array.from(steps.querySelectorAll("[data-step-node]")) : [];
    const pinned = window.matchMedia("(min-width: 992px)");

    let scheduled = false;
    const update = () => {
        scheduled = false;
        const vh = window.innerHeight;

        // En-tête : passe en marine au-dessus des sections sombres.
        if (header) {
            const line = header.getBoundingClientRect().top + 34;
            const dark = darkZones.some((zone) => {
                const box = zone.getBoundingClientRect();
                return box.top <= line && box.bottom >= line;
            });
            header.classList.toggle("is-dark", dark);
        }

        // Scène sombre : de carte arrondie à pleine largeur pendant son entrée.
        if (stage) {
            const top = stage.getBoundingClientRect().top;
            stage.style.setProperty("--p", clamp(1 - top / (vh * 0.9), 0, 1).toFixed(3));
        }

        // Étapes épinglées : la ligne se remplit et les cartes s'allument une à une.
        if (steps) {
            let step = 3;
            let progress = 1;
            if (pinned.matches) {
                const box = steps.getBoundingClientRect();
                const run = box.height - vh;
                progress = run > 0 ? clamp(-box.top / run, 0, 1) : 1;
                step = progress < 0.3 ? 1 : progress < 0.65 ? 2 : 3;
            }
            steps.style.setProperty("--progress", progress.toFixed(3));
            stepCards.forEach((card, i) => card.classList.toggle("is-on", i < step));
            stepNodes.forEach((node, i) => node.classList.toggle("is-on", i < step));
        }
    };

    const schedule = () => {
        if (scheduled) return;
        scheduled = true;
        window.requestAnimationFrame(update);
    };

    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    update();
})();
