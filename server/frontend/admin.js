const API_BASE = window.location.origin;
const WS_PROTOCOL = window.location.protocol === "https:" ? "wss:" : "ws:";
const WS_URL = `${WS_PROTOCOL}//${window.location.host}/ws`;

const tableBody = document.getElementById("queue-table-body");
const graceBody = document.getElementById("grace-table-body");
const slotsContainer = document.getElementById("service-slots");
const currentBox = document.getElementById("current-box");
const currentToken = document.getElementById("current-token");
const customerName = document.getElementById("customer-name");
const wsBadge = document.getElementById("ws-badge");
const wsText = document.getElementById("ws-text");
const btnToggleQueue = document.getElementById("btn-toggle-queue");
const queueStatusPill = document.getElementById("queue-status-pill");
const btnNext = document.getElementById("btn-next");
const btnGenerate = document.getElementById("btn-generate");
const addForm = document.getElementById("add-token-form");
const inputName = document.getElementById("input-name");
const inputTier = document.getElementById("input-tier");

let latestData = null;
let selectedTier = "all";
let knownTokenIds = new Set();
let currentServingId = null;

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatDuration(secs) {
    if (secs === null || secs === undefined) return "--";
    if (secs < 60) return `${secs}s`;
    const mins = Math.floor(secs / 60);
    const rem = secs % 60;
    return rem === 0 ? `${mins}m` : `${mins}m ${rem}s`;
}

function formatEta(lower, upper) {
    if (lower === null || lower === undefined) return "Calc...";
    if (lower === 0 && upper === 0) return "0s";
    if (upper === null || upper === undefined || upper === lower) return formatDuration(lower);
    return `${formatDuration(lower)}–${formatDuration(upper)}`;
}

function secondsLeft(expiresAt) {
    if (!expiresAt) return null;
    return Math.max(0, expiresAt - Math.floor(Date.now() / 1000));
}

function updateCountdowns() {
    document.querySelectorAll("[data-pending-exp]").forEach(el => {
        const exp = Number(el.dataset.pendingExp);
        if (!exp) return;
        el.textContent = `PENDING (${formatDuration(secondsLeft(exp))})`;
    });
    document.querySelectorAll("[data-grace-exp]").forEach(el => {
        const exp = Number(el.dataset.graceExp);
        if (!exp) return;
        el.textContent = formatDuration(secondsLeft(exp));
    });
}

setInterval(updateCountdowns, 1000);

async function readError(res, fallback) {
    try {
        const body = await res.json();
        if (Array.isArray(body.detail)) {
            return body.detail.map(e => `${e.loc?.slice(-1)[0] || "field"}: ${e.msg}`).join(", ");
        }
        return body.detail || fallback;
    } catch {
        return fallback;
    }
}

let socket = null;
function connectWebsocket() {
    socket = new WebSocket(WS_URL);

    socket.onopen = () => {
        wsBadge.classList.add("connected");
        wsText.innerText = "Live";
    };

    socket.onclose = () => {
        wsBadge.classList.remove("connected");
        wsText.innerText = "Reconnecting...";
        setTimeout(connectWebsocket, 3000);
    };

    socket.onerror = () => {
        socket.close();
    };

    socket.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "QUEUE_UPDATE") {
            latestData = msg.data;
            render(latestData);
        }
    };
}

connectWebsocket();

function render(data) {
    if (!data) return;

    const running = Boolean(data.running);
    queueStatusPill.innerText = running ? "Running" : "Stopped";
    queueStatusPill.classList.toggle("running", running);
    btnToggleQueue.innerText = running ? "Stop Queue" : "Start Queue";
    btnToggleQueue.classList.toggle("running", running);
    btnNext.disabled = !running || data.service_queue.length === 0;
    btnGenerate.disabled = !running;

    const queues = Array.isArray(data.queues) ? data.queues : [];
    const totalWaiting = queues.reduce((sum, q) => sum + q.length, 0);
    document.getElementById("waiting-count").innerText = `${totalWaiting}`;
    document.getElementById("serving-count").innerText = `${data.service_queue.length} / 3`;
    document.getElementById("grace-count").innerText = `${data.grace_queue.length}`;

    document.getElementById("metric-shat").innerText = data.s_hat === null ? "--" : `${data.s_hat}s`;
    document.getElementById("metric-jitter").innerText = `${data.jitter}s`;
    document.getElementById("metric-lambda").innerText = `${data.arrival_rate}/s`;
    document.getElementById("metric-wrr").innerText = `${data.current_wrr} / ${data.wrr_ratio}`;
    document.getElementById("metric-notifs").innerText = `${data.accepted_notifs} / ${data.max_renege_notifs}`;

    renderServiceSlots(data.service_queue);
    renderTables(data);
}

function renderServiceSlots(serviceQueue) {
    if (serviceQueue.length === 0) {
        currentToken.innerText = "--";
        customerName.innerText = "Waiting for next...";
        currentServingId = null;
    } else {
        const active = serviceQueue[0];
        currentToken.innerText = `${active.disp_id}`;
        customerName.innerText = `${active.name} (Q${active.tier})`;

        if (currentServingId !== active.id) {
            currentServingId = active.id;
            currentBox.classList.remove("serving-pop");
            void currentBox.offsetWidth;
            currentBox.classList.add("serving-pop");
        }
    }

    slotsContainer.innerHTML = "";
    for (let i = 0; i < 3; i++) {
        const slot = document.createElement("div");
        const token = serviceQueue[i];
        slot.className = token ? "slot-card filled" : "slot-card";
        slot.innerHTML = token
            ? `Slot ${i} · Q${token.tier}<strong>${escapeHtml(token.disp_id)}</strong>${escapeHtml(token.name)}`
            : `Slot ${i}<strong>Empty</strong>`;
        slotsContainer.appendChild(slot);
    }
}

function renderTables(data) {
    const queues = Array.isArray(data.queues) ? data.queues : [];
    let rows = [];

    if (selectedTier === "all") {
        queues.forEach(q => {
            rows = rows.concat(q);
        });
    } else {
        const idx = parseInt(selectedTier, 10);
        rows = queues[idx] || [];
    }

    const nextKnown = new Set();
    if (rows.length === 0) {
        tableBody.innerHTML = `<tr class="empty-row"><td colspan="6">${data.running ? "No waiting tokens" : "Queue is stopped — click Start Queue"}</td></tr>`;
    } else {
        tableBody.innerHTML = rows.map(t => {
            nextKnown.add(t.id);
            const enterClass = !knownTokenIds.has(t.id) ? "row-enter" : "";
            const renege = t.renege_status;

            let renegeBadge = `<span class="badge badge-null">WAITING</span>`;
            if (renege === "PENDING") {
                const left = secondsLeft(t.pending_expires_at);
                renegeBadge = `<span class="badge badge-pending" data-pending-exp="${t.pending_expires_at ?? ""}">PENDING (${formatDuration(left)})</span>`;
            } else if (renege === "READY") {
                renegeBadge = `<span class="badge badge-ready">READY</span>`;
            }

            const readyBtn = renege === "PENDING"
                ? `<button class="btn-mini btn-mini-ready" data-action="ready" data-id="${t.id}" data-tier="${t.tier}">Ready</button>`
                : "";

            return `
                <tr class="${enterClass}">
                    <td class="token">${escapeHtml(t.disp_id)}</td>
                    <td>${escapeHtml(t.name)}</td>
                    <td><span class="badge badge-q${t.tier}">Q${t.tier}</span></td>
                    <td>${renegeBadge}</td>
                    <td>${formatEta(t.lower_eta, t.upper_eta)}</td>
                    <td>
                        ${readyBtn}
                        <button class="btn-mini btn-mini-cancel" data-action="cancel" data-id="${t.id}" data-tier="${t.tier}">Cancel</button>
                    </td>
                </tr>
            `;
        }).join("");
    }
    knownTokenIds = nextKnown;

    if (data.grace_queue.length === 0) {
        graceBody.innerHTML = `<tr class="empty-row"><td colspan="5">No tokens in grace queue</td></tr>`;
    } else {
        graceBody.innerHTML = data.grace_queue.map(t => {
            const left = secondsLeft(t.grace_expires_at);
            return `
                <tr>
                    <td class="token">${escapeHtml(t.disp_id)}</td>
                    <td>${escapeHtml(t.name)}</td>
                    <td><span class="badge badge-q${t.tier}">Q${t.tier}</span></td>
                    <td><span class="badge badge-grace" data-grace-exp="${t.grace_expires_at ?? ""}">${formatDuration(left)}</span></td>
                    <td>
                        <button class="btn-mini btn-mini-rejoin" data-action="rejoin" data-id="${t.id}">Rejoin → Q1</button>
                    </td>
                </tr>
            `;
        }).join("");
    }
}

document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        selectedTier = btn.dataset.tier;
        if (latestData) renderTables(latestData);
    });
});

btnToggleQueue.addEventListener("click", async () => {
    const running = latestData && latestData.running;
    const endpoint = running ? "/admin/stop" : "/admin/start";
    btnToggleQueue.disabled = true;
    try {
        const res = await fetch(`${API_BASE}${endpoint}`, { method: "POST" });
        if (!res.ok) alert(await readError(res, "Failed to toggle queue."));
    } catch (err) {
        console.error(err);
    } finally {
        btnToggleQueue.disabled = false;
    }
});

addForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (btnGenerate.disabled) return;

    const name = inputName.value.trim() || "Guest";
    const tier = parseInt(inputTier.value, 10);

    btnGenerate.disabled = true;
    try {
        const res = await fetch(`${API_BASE}/create-token`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_name: name, tier })
        });
        if (!res.ok) {
            alert(await readError(res, "Failed to create token."));
            return;
        }
        addForm.reset();
        inputTier.value = "2";
    } catch (err) {
        console.error("Error adding token:", err);
    } finally {
        btnGenerate.disabled = latestData ? !latestData.running : false;
    }
});

btnNext.addEventListener("click", async () => {
    if (btnNext.disabled) return;
    btnNext.disabled = true;
    try {
        const res = await fetch(`${API_BASE}/exit-token`, { method: "POST" });
        if (!res.ok) alert(await readError(res, "Queue is empty!"));
    } catch (err) {
        console.error("Error calling next:", err);
    } finally {
        btnNext.disabled = latestData ? (!latestData.running || latestData.service_queue.length === 0) : false;
    }
});

tableBody.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn) return;
    const { action, id, tier } = btn.dataset;
    const endpoint = action === "ready" ? `/admin/force-ready/${id}` : `/cancel-token/${id}`;

    btn.disabled = true;
    try {
        const res = await fetch(`${API_BASE}${endpoint}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ tier: parseInt(tier, 10) })
        });
        if (!res.ok) alert(await readError(res, "Action failed."));
    } catch (err) {
        console.error(err);
    } finally {
        btn.disabled = false;
    }
});

graceBody.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-action='rejoin']");
    if (!btn) return;
    btn.disabled = true;
    try {
        const res = await fetch(`${API_BASE}/rejoin/${btn.dataset.id}`, { method: "POST" });
        if (!res.ok) alert(await readError(res, "Failed to rejoin token."));
    } catch (err) {
        console.error(err);
    } finally {
        btn.disabled = false;
    }
});

const clientJoinUrl = `${window.location.origin}/client/client.html`;
document.getElementById("qr-img").src = `https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=${encodeURIComponent(clientJoinUrl)}`;
document.getElementById("qr-url").innerText = clientJoinUrl;
if (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") {
    document.getElementById("qr-tip").classList.remove("hidden");
}