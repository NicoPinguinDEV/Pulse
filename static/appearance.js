(() => {
    "use strict";

    const dialog = document.getElementById("pulseAppearance");
    if (!dialog) return;

    const root = document.documentElement;
    const key = `pulse:appearance:${dialog.dataset.account}`;
    const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
    const fields = [...dialog.querySelectorAll("select[name], input[type=checkbox]")];
    const preset = dialog.querySelector("[data-appearance-preset]");
    const status = dialog.querySelector("[data-appearance-status]");
    const defaults = {
        theme: "dark", accent: "pulse", cards: "classic", width: "standard",
        density: "standard", effects: true,
        cursor: "ring", type: "sans", surfaces: "standard", backdrop: "standard",
        navigation: "standard", header: "sticky", motion: "on",
    };
    const presets = {
        pulse: defaults,
        studio: {
            ...defaults, theme: "light", accent: "ocean", width: "focused", effects: false,
            cursor: "system", type: "serif", surfaces: "solid", backdrop: "plain",
            navigation: "soft", header: "static",
        },
        terminal: {
            ...defaults, accent: "forest", cards: "flat", width: "wide", density: "compact", effects: false,
            cursor: "system", type: "mono", surfaces: "solid", backdrop: "grid", navigation: "lined",
        },
        aurora: {
            ...defaults, accent: "violet", width: "wide", cursor: "dot", surfaces: "glass",
            backdrop: "glow", navigation: "soft",
        },
        paper: {
            ...defaults, theme: "light", accent: "ink", cards: "flat", effects: false,
            cursor: "system", type: "serif", surfaces: "paper", backdrop: "plain",
            navigation: "lined", header: "static", motion: "off",
        },
    };
    let preferences;

    function loadPreferences() {
        const initial = {
            ...defaults,
            theme: root.classList.contains("dark") ? "dark" : "light",
        };
        try {
            initial.theme = localStorage.getItem("theme") === "light" ? "light" : "dark";
            initial.effects = localStorage.getItem("pulse:seasonal-effects") !== "off";
            return { ...initial, ...JSON.parse(localStorage.getItem(key)) };
        } catch (_) {
            return initial;
        }
    }

    function render() {
        for (const field of fields) {
            const value = preferences[field.name];
            if (field.type === "checkbox") {
                field.checked = value !== false;
                preferences[field.name] = field.checked;
                continue;
            }
            field.value = value;
            if (!field.value) field.value = defaults[field.name];
            preferences[field.name] = field.value;
            root.dataset[`appearance${field.name[0].toUpperCase()}${field.name.slice(1)}`] = field.value;
        }
        const theme = root.dataset.appearanceTheme;
        root.classList.toggle("dark", theme === "dark" || (theme === "system" && systemDark.matches));
        root.dataset.appearanceEffects = dialog.querySelector("[name=effects]").checked ? "on" : "off";
        preset.value = Object.keys(presets).find(name =>
            fields.every(field => preferences[field.name] === presets[name][field.name])) || "";
        document.dispatchEvent(new Event("pulse:appearance-change"));
    }

    function save() {
        render();
        try {
            localStorage.setItem(key, JSON.stringify(preferences));
            status.textContent = "";
        } catch (_) {
            status.textContent = "Der Browser speichert keine Einstellungen. Deine Auswahl gilt bis zum Neuladen.";
        }
    }

    for (const button of document.querySelectorAll("[data-appearance-open]")) {
        button.addEventListener("click", () => dialog.showModal());
    }
    for (const field of fields) {
        field.addEventListener("change", () => {
            preferences[field.name] = field.type === "checkbox" ? field.checked : field.value;
            save();
        });
    }
    preset.addEventListener("change", () => {
        if (!Object.hasOwn(presets, preset.value)) {
            render();
            return;
        }
        preferences = { ...presets[preset.value] };
        save();
    });
    dialog.querySelector("[data-appearance-reset]").addEventListener("click", () => {
        preferences = { ...defaults };
        save();
        if (!status.textContent) status.textContent = "Das Standarddesign ist wieder aktiv.";
    });
    document.addEventListener("pulse:toggle-seasonal-effects", () => {
        preferences.effects = root.dataset.appearanceEffects === "off";
        save();
    });
    systemDark.addEventListener("change", render);
    window.addEventListener("storage", event => {
        if (event.key === key || event.key === null) {
            preferences = loadPreferences();
            render();
        }
    });
    preferences = loadPreferences();
    render();
})();
