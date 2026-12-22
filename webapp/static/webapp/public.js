// Animations des pages publiques. Sans ce script (ou en mouvement réduit), tout reste visible et immobile.
(() => {
    "use strict";

    const root = document.documentElement;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    root.classList.add("js");

    const clamp = (v, min = 0, max = 1) => Math.min(max, Math.max(min, v));
    const wide = window.matchMedia("(min-width: 992px) and (min-height: 640px)");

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

    // Carte du bandeau : trois scénarios d'orientation qui se relaient en boucle.
    const loop = document.querySelector("[data-loop]");
    if (loop) {
        const scenarios = [
            { chip: "Fièvre et toux", question: "Avez-vous des difficultés à respirer\u00a0?", options: ["Non", "Oui"], pick: 0 },
            { chip: "Mal de gorge", question: "Depuis combien de temps\u00a0?", options: ["Moins d'un jour", "1 à 3 jours"], pick: 1 },
            { chip: "Rendez-vous", question: "Quelle spécialité souhaitez-vous\u00a0?", options: ["Cardiologie", "Dermatologie"], pick: 0 },
        ];
        const swap = loop.querySelector(".loop-swap");
        const chip = loop.querySelector("[data-loop-chip]");
        const question = loop.querySelector("[data-loop-question]");
        const options = Array.from(loop.querySelectorAll("[data-loop-option]"));
        let current = 0;
        const play = () => {
            current = (current + 1) % scenarios.length;
            const next = scenarios[current];
            swap.classList.add("is-swapping");
            options.forEach((option) => option.classList.remove("is-picked"));
            window.setTimeout(() => {
                chip.textContent = next.chip;
                question.textContent = next.question;
                options.forEach((option, i) => { option.querySelector("b").textContent = next.options[i]; });
                swap.classList.remove("is-swapping");
            }, 380);
            window.setTimeout(() => options[next.pick].classList.add("is-picked"), 1300);
        };
        window.setTimeout(() => window.setInterval(play, 4500), 2600);
    }

    // Galerie des engagements : la carte active s'élargit (survol, focus ou rotation automatique).
    const gallery = document.querySelector("[data-gallery]");
    if (gallery) {
        const items = Array.from(gallery.querySelectorAll("[data-gallery-item]"));
        let paused = false;
        let active = 0;
        const select = (i) => {
            active = i;
            items.forEach((item, k) => item.classList.toggle("is-active", k === i));
        };
        items.forEach((item, i) => {
            item.addEventListener("mouseenter", () => select(i));
            item.addEventListener("focus", () => select(i));
            item.addEventListener("click", () => select(i));
        });
        gallery.addEventListener("mouseenter", () => { paused = true; });
        gallery.addEventListener("mouseleave", () => { paused = false; });
        gallery.addEventListener("focusin", () => { paused = true; });
        gallery.addEventListener("focusout", () => { paused = false; });
        window.setInterval(() => {
            const box = gallery.getBoundingClientRect();
            const visible = box.top < window.innerHeight && box.bottom > 0;
            if (!paused && visible && wide.matches) select((active + 1) % items.length);
        }, 4200);
    }

    const header = document.querySelector(".site-header");
    const darkZones = Array.from(document.querySelectorAll("[data-header='dark']"));
    const heroPin = document.querySelector("[data-hero-pin]");
    const chaptersBox = document.querySelector("[data-chapters]");
    const chapters = chaptersBox ? Array.from(chaptersBox.querySelectorAll("[data-chapter]")) : [];
    const chapterLinks = chaptersBox ? Array.from(chaptersBox.querySelectorAll("[data-chapter-link]")) : [];
    const steps = document.querySelector("[data-steps]");
    const stepCards = steps ? Array.from(steps.querySelectorAll("[data-step-card]")) : [];
    const stepNodes = steps ? Array.from(steps.querySelectorAll("[data-step-node]")) : [];
    const phoneMsgs = Array.from(document.querySelectorAll("[data-phone-msg]"));

    // Progression (0 à 1) d'un bloc épinglé : 0 quand il touche le haut, 1 quand il le quitte.
    const pinProgress = (el) => {
        const box = el.getBoundingClientRect();
        const run = box.height - window.innerHeight;
        return run > 0 ? clamp(-box.top / run) : 1;
    };

    const setSteps = (step, progress) => {
        if (!steps) return;
        steps.style.setProperty("--progress", progress.toFixed(3));
        stepCards.forEach((card, i) => card.classList.toggle("is-on", i < step));
        stepNodes.forEach((node, i) => node.classList.toggle("is-on", i < step));
    };

    let scheduled = false;
    const update = () => {
        scheduled = false;
        const pinned = wide.matches;

        // En-tête : passe en marine au-dessus des zones sombres (rideau compris).
        if (header) {
            const line = header.getBoundingClientRect().top + 34;
            const dark = darkZones.some((zone) => {
                const box = zone.getBoundingClientRect();
                return box.top <= line && box.bottom >= line;
            });
            header.classList.toggle("is-dark", dark);
        }

        // Rideau : le bandeau reste en place, le panneau marine monte et l'efface.
        if (heroPin) {
            // Montée lente au début puis rapide à la fin : l'écran n'est presque jamais tout marine sans contenu.
            const c = pinned ? Math.pow(clamp((pinProgress(heroPin) - 0.08) / 0.92), 1.7) : 0;
            heroPin.style.setProperty("--c", c.toFixed(4));
            heroPin.classList.toggle("is-covered", pinned && c >= 1);
        }

        if (!chaptersBox) return;
        if (!pinned) {
            chapters.forEach((chapter) => chapter.classList.add("is-active"));
            phoneMsgs.forEach((msg) => msg.classList.add("is-shown"));
            setSteps(3, 1);
            return;
        }

        // Chapitres : chacun occupe une part égale du défilement de la scène.
        const p = pinProgress(chaptersBox);
        const n = chapters.length;
        // Tant que la scène n'est pas en haut de l'écran, aucun chapitre n'est actif :
        // le premier entre en animation au moment où le rideau achève de monter.
        const started = chaptersBox.getBoundingClientRect().top <= 1;
        const index = started ? Math.min(n - 1, Math.floor(p * n)) : -1;
        const local = clamp(p * n - index);
        chaptersBox.style.setProperty("--g", clamp(0.25 + p * 6).toFixed(3));
        chapters.forEach((chapter, i) => chapter.classList.toggle("is-active", i === index));
        chapterLinks.forEach((link, i) => {
            link.classList.toggle("is-active", i === index);
            link.style.setProperty("--lp", i === index ? local.toFixed(3) : "0");
        });

        const stepsChapter = steps ? chapters.indexOf(steps.closest("[data-chapter]")) : -1;
        if (index === stepsChapter) {
            const progress = clamp((local - 0.08) / 0.75);
            setSteps(progress < 0.34 ? 1 : progress < 0.75 ? 2 : 3, progress);
        } else {
            setSteps(index > stepsChapter ? 3 : 1, index > stepsChapter ? 1 : 0);
        }

        const phoneChapter = phoneMsgs.length ? chapters.indexOf(phoneMsgs[0].closest("[data-chapter]")) : -1;
        const shown = index === phoneChapter ? 1 + Math.floor(clamp(local / 0.7) * (phoneMsgs.length - 1)) : 0;
        phoneMsgs.forEach((msg, i) => msg.classList.toggle("is-shown", i < shown));
    };

    const schedule = () => {
        if (scheduled) return;
        scheduled = true;
        window.requestAnimationFrame(update);
    };

    // Liens vers un chapitre : défilement jusqu'à sa part de la scène épinglée.
    if (chaptersBox) {
        document.querySelectorAll("a[href^='#']").forEach((link) => {
            const target = chapters.findIndex((chapter) => "#" + chapter.id === link.getAttribute("href"));
            if (target < 0) return;
            link.addEventListener("click", (event) => {
                if (!wide.matches) return;
                event.preventDefault();
                const run = chaptersBox.offsetHeight - window.innerHeight;
                const top = chaptersBox.getBoundingClientRect().top + window.scrollY;
                window.scrollTo({ top: top + run * ((target + 0.12) / chapters.length), behavior: "smooth" });
            });
        });
    }

    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    wide.addEventListener?.("change", schedule);
    update();
})();
