(() => {
    "use strict";

    const dialog = document.getElementById("pulseAppearance");
    if (!dialog) return;

    const root = document.documentElement;
    const key = `pulse:appearance:${dialog.dataset.account}`;
    const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
    const fields = [...dialog.querySelectorAll("select[name], input[name=effects]")];
    const colorFields = [...dialog.querySelectorAll(".pulse-color-field")].map(group => ({
        input: group.querySelector("[data-appearance-color]"),
        picker: group.querySelector("[data-appearance-picker]"),
        error: group.querySelector("[data-appearance-color-error]"),
    }));
    const status = dialog.querySelector("[data-appearance-status]");
    const defaults = {
        theme: "dark", accent: "pulse", cards: "classic", width: "standard",
        density: "standard", effects: true,
        cursor: "ring", type: "sans", backdrop: "standard",
        cardSurface: "standard", sidebarSurface: "standard", headerSurface: "standard", bannerSurface: "standard",
        navigation: "standard", header: "sticky", sidebar: "left", motion: "on", particles: "on",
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

    function normalizeHex(value) {
        if (typeof value !== "string") return "";
        let hex = value.trim().replace(/^#/, "").toLowerCase();
        if (!/^(?:[0-9a-f]{3}|[0-9a-f]{6})$/.test(hex)) return "";
        if (hex.length === 3) hex = [...hex].map(digit => digit.repeat(2)).join("");
        return "#" + hex;
    }

    function applyColors(target, palette) {
        for (const { input } of colorFields) {
            const name = input.dataset.appearanceColor;
            // Explicitly reset inheritance in the comparison preview.
            target.style.setProperty("--user-" + name, palette[name] || "initial");
        }
        target.dataset.appearanceColors = Object.keys(palette).join(" ");
        const channels = palette.accent?.slice(1).match(/../g).map(pair => parseInt(pair, 16));
        if (!channels) {
            target.style.setProperty("--user-accent-rgb", "initial");
            target.style.setProperty("--user-accent-ink", "initial");
            return;
        }
        const linear = channels.map(channel => {
            const srgb = channel / 255;
            return srgb <= 0.04045 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
        });
        const luminance = linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
        target.style.setProperty("--user-accent-rgb", channels.join(","));
        target.style.setProperty("--user-accent-ink", luminance > 0.179 ? "#000000" : "#ffffff");
    }

    function isDark(theme) {
        return theme === "dark" || (theme === "system" && systemDark.matches);
    }

    function renderPreview() {
        const design = previousView ? before : preferences;
        for (const { name } of fields) preview.dataset[name] = String(design[name]);
        preview.dataset.theme = isDark(design.theme) ? "dark" : "light";
        applyColors(preview, design.palette || {});
        for (const button of views) {
            button.setAttribute("aria-pressed", String((button.dataset.appearanceView === "before") === previousView));
        }
        const state = previousView ? "Design beim Öffnen" : "Aktuelles Design";
        if (!previewField) {
            previewDetail.textContent = state;
            return;
        }
        const color = previewField.dataset.appearanceColor;
        const value = design[previewField.name];
        const description = previewField.type === "checkbox"
            ? (value ? "Saisoneffekte an" : "Saisoneffekte aus")
            : color ? design.palette?.[color] : [...previewField.options].find(option => option.value === value)?.text;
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
            const items = section.querySelectorAll(".pulse-appearance-grid > :is(label, .pulse-color-field), :scope > :is(label, button, a, form, div[data-appearance-saved-template])");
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
            return normalizeDesign(JSON.parse(localStorage.getItem(key)), initial);
        } catch (_) {
            return initial;
        }
    }

    function normalizeDesign(stored, base = defaults) {
        const design = { ...base };
        if (!stored || typeof stored !== "object") return design;

        const legacySurface = stored.surfaces;
        if (legacySurface === "solid" || legacySurface === "glass") {
            design.cardSurface = design.sidebarSurface = design.headerSurface = legacySurface;
            if (legacySurface === "solid") design.bannerSurface = "solid";
        }
        if (stored.backdrop === "plain" || stored.backdrop === "grid") design.particles = "off";
        for (const name of Object.keys(defaults)) {
            if (Object.hasOwn(stored, name)) design[name] = stored[name];
        }
        design.palette = {};
        for (const { input } of colorFields) {
            const name = input.dataset.appearanceColor;
            const color = normalizeHex(stored.palette?.[name]);
            if (color) design.palette[name] = color;
        }
        return design;
    }

    function defaultPickerColor(demoStyle, name) {
        return normalizeHex(demoStyle.getPropertyValue("--demo-" + name)) || "#808080";
    }

    function renderColorFields() {
        const palette = preferences.palette || {};
        // Use the current preview's resolved defaults to seed empty color pickers.
        const demo = getComputedStyle(preview);
        for (const { input, picker, error } of colorFields) {
            const name = input.dataset.appearanceColor;
            input.value = palette[name] || "";
            picker.value = input.value || defaultPickerColor(demo, name);
            input.removeAttribute("aria-invalid");
            error.hidden = true;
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
        applyColors(root, preferences.palette || {});
        renderPreview();
        renderColorFields();
        document.dispatchEvent(new Event("pulse:appearance-change"));
    }

    function persist() {
        try {
            localStorage.setItem(key, JSON.stringify(preferences));
            status.textContent = "";
        } catch (_) {
            status.textContent = "Der Browser speichert keine Einstellungen. Deine Auswahl gilt bis zum Neuladen.";
        }
    }

    function save() {
        render();
        persist();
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
            renderColorFields();
            dialog.showModal();
            scroll.scrollTop = 0;
        });
    }
    for (const { input, picker, error } of colorFields) {
        const name = input.dataset.appearanceColor;
        function updateColor(value) {
            const color = normalizeHex(value);
            const invalid = !!value.trim() && !color;
            if (invalid) input.setAttribute("aria-invalid", "true");
            else input.removeAttribute("aria-invalid");
            error.hidden = !invalid;
            if (invalid) return;
            const palette = { ...preferences.palette };
            if (color) palette[name] = color;
            else delete palette[name];
            preferences.palette = palette;
            previousView = false;
            previewField = input;
            applyColors(root, palette);
            renderPreview();
            picker.value = color || defaultPickerColor(getComputedStyle(preview), name);
            document.dispatchEvent(new Event("pulse:appearance-change"));
            persist();
            if (templateSelect.value) renderTemplates();
        }
        input.addEventListener("input", () => updateColor(input.value));
        input.addEventListener("change", () => {
            if (input.getAttribute("aria-invalid") !== "true") input.value = normalizeHex(input.value);
        });
        picker.addEventListener("input", () => {
            input.value = picker.value;
            updateColor(input.value);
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
    function resetFields(selectedFields, message) {
        for (const field of selectedFields) preferences[field.name] = defaults[field.name];
        previousView = false;
        previewField = null;
        save();
        if (templateSelect.value) renderTemplates();
        if (!status.textContent) status.textContent = message;
    }
    dialog.querySelector("[data-appearance-reset]").addEventListener("click", () => {
        preferences.palette = {};
        resetFields(fields, "Pulse Original ist wieder aktiv.");
    });
    dialog.querySelector("[data-appearance-reset-colors]").addEventListener("click", () => {
        preferences.palette = {};
        resetFields([], "Eigene Farben wurden zurückgesetzt.");
    });
    for (const button of dialog.querySelectorAll("[data-appearance-reset-section]")) {
        button.addEventListener("click", () => {
            const section = button.closest("[data-appearance-section]");
            resetFields(fields.filter(field => section.contains(field)), "Dieser Bereich wurde zurückgesetzt.");
        });
    }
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
        preferences = normalizeDesign(templates[Number(templateSelect.value)].design);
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
