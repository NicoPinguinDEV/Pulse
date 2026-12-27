(() => {
    "use strict";

    const dialog = document.getElementById("pulseAppearance");
    if (!dialog) return;

    const root = document.documentElement;
    const key = `pulse:appearance:${dialog.dataset.account}`;
    const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
    const fields = [...dialog.querySelectorAll("select[name], input[name=effects]")];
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
    const scroll = dialog.querySelector(".pulse-appearance-scroll");
    const nav = dialog.querySelector(".pulse-appearance-nav");
    const search = dialog.querySelector("[data-appearance-search]");
    const noResults = dialog.querySelector("[data-appearance-no-results]");
    const sections = [...dialog.querySelectorAll("[data-appearance-section]")];
    const preview = dialog.querySelector("[data-appearance-demo]");
    const previewDetail = dialog.querySelector("[data-appearance-preview-detail]");
    const views = [...dialog.querySelectorAll("[data-appearance-view]")];
    const templateKey = `${key}:templates`;
    const templateLimit = 12;
    const templateForm = dialog.querySelector("[data-appearance-template-form]");
    const templateName = templateForm.elements.namedItem("templateName");
    const savedTemplate = dialog.querySelector("[data-appearance-saved-template]");
    const templateSelect = dialog.querySelector("[data-appearance-templates]");
    const deleteTemplate = dialog.querySelector("[data-appearance-template-delete]");

    let preferences;
    let before;
    let previousView = false;
    let previewField;
    let templates = [];

    function isDark(theme) {
        return theme === "dark" || (theme === "system" && systemDark.matches);
    }

    function renderPreview() {
        const design = previousView ? before : preferences;
        for (const name of Object.keys(defaults)) {
            preview.dataset[name] = String(design[name]);
        }
        preview.dataset.theme = isDark(design.theme) ? "dark" : "light";
        for (const button of views) {
            button.setAttribute("aria-pressed", String((button.dataset.appearanceView === "before") === previousView));
        }
        const state = previousView ? "Design beim Öffnen" : "Aktuelles Design";
        if (!previewField) {
            previewDetail.textContent = state;
            return;
        }
        const value = design[previewField.name];
        const description = previewField.type === "checkbox"
            ? (value ? "Saisoneffekte an" : "Saisoneffekte aus")
            : [...previewField.options].find(option => option.value === value)?.text;
        previewDetail.textContent = description ? `${state} · ${description}` : state;
    }

    function searchText(value) {
        return value.toLocaleLowerCase("de").trim();
    }

    function filterSettings() {
        const query = searchText(search.value);
        let matches = 0;
        for (const section of sections) {
            const heading = searchText(section.querySelector("h3").textContent);
            const items = section.querySelectorAll(".pulse-appearance-grid > label, :scope > :is(label, button, a, form, div[data-appearance-saved-template])");
            let sectionMatches = 0;
            for (const item of items) {
                if (item === savedTemplate && templates.length === 0) continue;
                item.hidden = !heading.includes(query) && !searchText(item.textContent).includes(query);
                if (!item.hidden) sectionMatches += 1;
            }
            section.hidden = sectionMatches === 0;
            const link = nav.querySelector(`a[href="#${section.id}"]`);
            link.hidden = section.hidden;
            matches += sectionMatches;
        }
        noResults.hidden = matches > 0;
    }

    function loadTemplates() {
        try {
            const stored = JSON.parse(localStorage.getItem(templateKey));
            if (!Array.isArray(stored)) return [];
            return stored.filter(template => typeof template?.name === "string" && template.name.trim()
                && template.name.length <= 40 && template.design && typeof template.design === "object").slice(0, templateLimit);
        } catch (_) {
            return [];
        }
    }

    function renderTemplates(selected = "") {
        templateSelect.replaceChildren(new Option("Vorlage auswählen", ""));
        templates.forEach((template, index) => templateSelect.add(new Option(template.name, String(index))));
        templateSelect.value = selected;
        deleteTemplate.disabled = !templateSelect.value;
        savedTemplate.hidden = templates.length === 0;
        filterSettings();
    }

    function saveTemplates(next) {
        try {
            localStorage.setItem(templateKey, JSON.stringify(next));
        } catch (_) {
            status.textContent = "Die eigenen Vorlagen konnten nicht im Browser gespeichert werden.";
            return false;
        }
        templates = next;
        return true;
    }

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
        root.classList.toggle("dark", isDark(theme));
        root.dataset.appearanceEffects = dialog.querySelector("[name=effects]").checked ? "on" : "off";
        preset.value = Object.keys(presets).find(name =>
            fields.every(field => preferences[field.name] === presets[name][field.name])) || "";
        renderPreview();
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
        button.addEventListener("click", () => {
            before = { ...preferences };
            previousView = false;
            previewField = null;
            search.value = "";
            status.textContent = "";
            renderTemplates();
            renderPreview();
            dialog.showModal();
            scroll.scrollTop = 0;
        });
    }
    for (const field of fields) {
        field.addEventListener("change", () => {
            preferences[field.name] = field.type === "checkbox" ? field.checked : field.value;
            previousView = false;
            previewField = field;
            save();
            if (templateSelect.value) renderTemplates();
        });
        field.addEventListener("focus", () => {
            previewField = field;
            renderPreview();
        });
    }
    preset.addEventListener("change", () => {
        if (!Object.hasOwn(presets, preset.value)) {
            render();
            return;
        }
        preferences = { ...presets[preset.value] };
        previousView = false;
        previewField = null;
        save();
        if (templateSelect.value) renderTemplates();
    });
    dialog.querySelector("[data-appearance-reset]").addEventListener("click", () => {
        preferences = { ...defaults };
        previousView = false;
        previewField = null;
        save();
        if (templateSelect.value) renderTemplates();
        if (!status.textContent) status.textContent = "Das Standarddesign ist wieder aktiv.";
    });
    for (const button of views) {
        button.addEventListener("click", () => {
            previousView = button.dataset.appearanceView === "before";
            renderPreview();
        });
    }
    search.addEventListener("input", filterSettings);
    nav.addEventListener("click", event => {
        const link = event.target.closest("a");
        if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        const section = dialog.querySelector(link.hash);
        section.focus({ preventScroll: true });
        section.scrollIntoView({ block: "start" });
    });
    templateForm.addEventListener("submit", event => {
        event.preventDefault();
        const name = templateName.value.trim();
        if (!name) {
            status.textContent = "Gib deiner Vorlage einen Namen.";
            return;
        }
        if (templates.some(template => searchText(template.name) === searchText(name))) {
            status.textContent = "Diesen Vorlagennamen gibt es schon.";
            return;
        }
        if (templates.length >= templateLimit) {
            status.textContent = "Du kannst bis zu zwölf eigene Vorlagen speichern.";
            return;
        }
        if (!saveTemplates([...templates, { name, design: { ...preferences } }])) return;
        templateForm.reset();
        renderTemplates(String(templates.length - 1));
        status.textContent = `Vorlage „${name}“ gespeichert.`;
    });
    templateSelect.addEventListener("change", () => {
        deleteTemplate.disabled = !templateSelect.value;
        if (!templateSelect.value) return;
        preferences = { ...defaults, ...templates[Number(templateSelect.value)].design };
        previousView = false;
        previewField = null;
        save();
    });
    deleteTemplate.addEventListener("click", () => {
        const selected = Number(templateSelect.value);
        if (!templateSelect.value || !saveTemplates(templates.filter((_, index) => index !== selected))) return;
        renderTemplates();
        templateName.focus({ preventScroll: true });
        status.textContent = "Eigene Vorlage gelöscht.";
    });
    document.addEventListener("pulse:toggle-seasonal-effects", () => {
        preferences.effects = root.dataset.appearanceEffects === "off";
        save();
    });
    systemDark.addEventListener("change", render);
    window.addEventListener("storage", event => {
        if (event.key === templateKey || event.key === null) {
            templates = loadTemplates();
            renderTemplates();
        }
        if (event.key === key || event.key === null) {
            preferences = loadPreferences();
            render();
        }
    });
    templates = loadTemplates();
    preferences = loadPreferences();
    render();
})();
