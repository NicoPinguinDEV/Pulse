(() => {
    "use strict";

    const host = document.querySelector("[data-pulse-season-host]");
    if (!host) return;

    const root = document.documentElement;
    const berlinDate = new Intl.DateTimeFormat("en-GB", {
        timeZone: "Europe/Berlin", month: "numeric", day: "numeric",
    });
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const narrow = window.matchMedia("(max-width: 640px)");
    const storageKey = "pulse:seasonal-effects";
    let effectsEnabled = true;
    try { effectsEnabled = localStorage.getItem(storageKey) !== "off"; } catch (_) {}

    const banner = document.createElement("div");
    banner.className = "pulse-season-banner";
    const greeting = document.createElement("span");
    greeting.className = "pulse-season-greeting";
    const symbol = document.createElement("span");
    symbol.className = "pulse-season-symbol";
    symbol.setAttribute("aria-hidden", "true");
    const message = document.createElement("span");
    greeting.append(symbol, message);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pulse-season-toggle";
    banner.append(greeting, button);

    const particles = document.createElement("div");
    particles.className = "pulse-season-particles";
    particles.setAttribute("aria-hidden", "true");
    let phase = "";

    function currentPhase() {
        const parts = berlinDate.formatToParts(new Date());
        const month = Number(parts.find(part => part.type === "month").value);
        const day = Number(parts.find(part => part.type === "day").value);
        if (month === 12 && day >= 24 && day <= 30) return "christmas";
        if (month === 12 && day === 31) return "new-years-eve";
        if (month === 1 && day === 1) return "new-year";
        return "";
    }

    function updateEffects() {
        const preference = root.dataset.appearanceEffects;
        const motionDisabled = root.dataset.appearanceMotion === "off";
        button.disabled = motionDisabled || reducedMotion.matches;
        const enabled = (preference ? preference === "on" : effectsEnabled) && !button.disabled;
        if (motionDisabled) button.title = "Animationen sind in deinen persönlichen Einstellungen ausgeschaltet.";
        else if (reducedMotion.matches) button.title = "Dein Gerät hat reduzierte Bewegung aktiviert.";
        else button.removeAttribute("title");
        button.setAttribute("aria-pressed", String(enabled));
        if (!phase || !enabled) {
            particles.remove();
            return;
        }

        const snow = phase === "christmas";
        const count = narrow.matches ? 10 : 24;
        const flakes = ["❄", "❅", "❆", "•"];
        const confetti = ["✦", "✧", "◆", "·"];
        const pieces = document.createDocumentFragment();
        for (let index = 0; index < count; index += 1) {
            const piece = document.createElement("span");
            piece.textContent = (snow ? flakes : confetti)[index % 4];
            piece.style.setProperty("--x", `${((index + Math.random()) * 100 / count).toFixed(1)}%`);
            piece.style.setProperty("--size", `${(8 + Math.random() * 12).toFixed(1)}px`);
            const duration = 14 + Math.random() * 13;
            piece.style.setProperty("--duration", `${duration.toFixed(1)}s`);
            piece.style.setProperty("--delay", `${(-Math.random() * duration).toFixed(1)}s`);
            piece.style.setProperty("--drift", `${Math.round((Math.random() - 0.5) * 112)}px`);
            pieces.append(piece);
        }
        particles.replaceChildren(pieces);
        if (!particles.isConnected) document.body.append(particles);
    }

    function refresh() {
        const nextPhase = root.dataset.appearanceSurfaces === "paper" ? "" : currentPhase();
        if (nextPhase === phase) return false;
        phase = nextPhase;
        if (phase) {
            const snow = phase === "christmas";
            root.dataset.pulseSeason = snow ? "winter" : "new-year";
            symbol.textContent = snow ? "❄" : "✦";
            message.textContent = snow ? "Frohe Weihnachten!"
                : phase === "new-years-eve" ? "Guten Rutsch!" : "Frohes neues Jahr!";
            button.textContent = snow ? "Schneeflocken" : "Konfetti";
            if (!banner.isConnected) host.prepend(banner);
        } else {
            delete root.dataset.pulseSeason;
            banner.remove();
        }
        document.dispatchEvent(new Event("pulse:season-change"));
        updateEffects();
        return true;
    }

    button.addEventListener("click", () => {
        if (root.dataset.appearanceEffects) {
            document.dispatchEvent(new Event("pulse:toggle-seasonal-effects"));
            return;
        }
        effectsEnabled = !effectsEnabled;
        try { localStorage.setItem(storageKey, effectsEnabled ? "on" : "off"); } catch (_) {}
        updateEffects();
    });
    document.addEventListener("pulse:appearance-change", () => {
        if (!refresh()) updateEffects();
    });
    window.addEventListener("storage", event => {
        if (event.key !== storageKey) return;
        effectsEnabled = event.newValue !== "off";
        updateEffects();
    });
    reducedMotion.addEventListener("change", updateEffects);
    narrow.addEventListener("change", updateEffects);
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) refresh();
    });
    refresh();
    window.setInterval(refresh, 1000 * 15);
})();
