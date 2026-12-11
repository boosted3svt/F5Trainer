const inventoryElement = document.getElementById("live-inventory");
if (inventoryElement) {
    const inventory = JSON.parse(inventoryElement.dataset.inventory);
    const vip = document.querySelector('select[name="virtual"]');
    const traffic = vip.closest("form");
    const rate = traffic.querySelector('input[name="rate"]');
    const trafficButton = traffic.querySelector("button");
    vip.required = true;
    function trafficSelection() {
        const selected = Boolean(vip.value);
        traffic.querySelector("[data-traffic-details]").hidden = !selected;
        trafficButton.hidden = !selected;
        document.getElementById("vip-pool").textContent = selected ? "Default pool " + inventory.vips[vip.value] : "";
    }
    rate.addEventListener("input", () => {
        document.getElementById("rate-value").textContent = rate.value;
    });
    vip.addEventListener("change", () => {
        rate.value = inventory.rates[vip.value] ?? 50;
        document.getElementById("rate-value").textContent = rate.value;
        trafficSelection();
    });
    trafficSelection();

    const kind = document.querySelector('select[name="kind"]');
    const faultForm = kind.closest("form");
    const pool = faultForm.querySelector('[name="pool"]');
    const member = faultForm.querySelector('[name="member"]');
    const node = faultForm.querySelector('[name="node"]');
    const behavior = faultForm.querySelector('[name="behavior"]');
    kind.required = true;
    function reveal(selector, visible) {
        const container = faultForm.querySelector(selector);
        container.hidden = !visible;
        container.querySelectorAll("input,select").forEach(input => { input.disabled = !visible; });
    }
    function members() {
        const previous = member.value;
        member.replaceChildren(new Option("Choose a member…", ""));
        for (const name of inventory.pools[pool.value] || []) member.add(new Option(name, name));
        if ([...member.options].some(option => option.value === previous)) member.value = previous;
    }
    function faultSelection() {
        const isMember = kind.value === "member";
        reveal("[data-pool-step]", isMember);
        reveal("[data-node-step]", kind.value === "node");
        reveal("[data-member-step]", isMember && Boolean(pool.value));
        const ready = isMember ? Boolean(pool.value && member.value) : kind.value === "node" && Boolean(node.value);
        reveal("[data-behavior-step]", ready);
        reveal("[data-cycle-step]", ready && behavior.value === "flap");
        pool.required = isMember;
        member.required = isMember;
        node.required = kind.value === "node";
        faultForm.querySelector("button").hidden = !ready;
    }
    pool.addEventListener("change", () => { members(); faultSelection(); });
    for (const input of [kind, member, node, behavior]) input.addEventListener("change", faultSelection);
    faultForm.querySelectorAll('input[type="number"]').forEach(input => { input.min = 1; input.max = 3600; input.step = 1; });
    const submitted = document.getElementById("submitted");
    if (submitted) {
        const values = JSON.parse(submitted.dataset.values);
        for (const input of [vip, rate, kind, pool, node, behavior]) if (values[input.name] !== undefined) input.value = values[input.name];
        members();
        if (values.member) member.value = values.member;
        for (const name of ["down", "up"]) if (values[name]) faultForm.elements[name].value = values[name];
    }
    document.getElementById("rate-value").textContent = rate.value;
    trafficSelection();
    faultSelection();
}

    // Refresh read-only status on every tab without replacing unsaved inputs.
    let refreshing = false;
    setInterval(async () => {
        if (document.hidden || refreshing) return;
        refreshing = true;
        try {
            const response = await fetch(location.pathname + location.search, {cache: "no-store"});
            if (!response.ok) return;
            const documentCopy = new DOMParser().parseFromString(await response.text(), "text/html");
            const fresh = documentCopy.querySelector("[data-live-panels]");
            const current = document.querySelector("[data-live-panels]");
            if (fresh && current && !current.contains(document.activeElement)) current.replaceChildren(...fresh.childNodes);
            const nextMap = documentCopy.querySelector("[data-network-map]");
            const currentMap = document.querySelector("[data-network-map]");
            const selection = window.getSelection();
            const selectingMapText = selection?.toString() && currentMap?.contains(selection.anchorNode);
            if (nextMap && currentMap && !selectingMapText) {
                const expanded = new Set([...currentMap.querySelectorAll("details[open][data-map-key]")].map(item => item.dataset.mapKey));
                const focused = currentMap.contains(document.activeElement) ? document.activeElement.closest("details[data-map-key]")?.dataset.mapKey : null;
                for (const item of nextMap.querySelectorAll("details[data-map-key]")) item.open = expanded.has(item.dataset.mapKey);
                currentMap.replaceChildren(...nextMap.childNodes);
                if (focused) {
                    const replacement = [...currentMap.querySelectorAll("details[data-map-key]")].find(item => item.dataset.mapKey === focused);
                    replacement?.querySelector("summary").focus({preventScroll: true});
                }
            }
            for (const selector of [".summary", "[data-scheduled-events]", "[data-completion-status]", "[data-exercise-toolbar]", "[data-objectives]", "[data-review-history]", "[data-review-events]"]) {
                const next = documentCopy.querySelector(selector);
                const current = document.querySelector(selector);
                if (next && current) current.replaceChildren(...next.childNodes);
            }
        } catch {
            // The next refresh retries without interrupting an instructor's edits.
        } finally {
            refreshing = false;
        }
    }, 2000);
