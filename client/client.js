const API_BASE = window.location.origin;
const WS_PROTOCOL = window.location.protocol === "https:" ? "wss:" : "ws:";
const WS_URL = `${WS_PROTOCOL}//${window.location.host}/ws`;
const STORAGE_KEY = "vq_my_token";
const DEFAULT_TITLE = document.title;

const joinView = document.getElementById("join-view");
const ticketView = document.getElementById("ticket-view");
const closedBanner = document.getElementById("queue-closed-banner");
const joinError = document.getElementById("join-error");
const ticketError = document.getElementById("ticket-error");

const joinForm = document.getElementById("join-form");
const inputName = document.getElementById("input-name");
const btnJoin = document.getElementById("btn-join");
const btnReady = document.getElementById("btn-ready");
const btnRejoin = document.getElementById("btn-rejoin");
const btnLeave = document.getElementById("btn-leave");

const clientGreeting = document.getElementById("client-greeting");
const ticketBox = document.getElementById("ticket-box");
const myTierText = document.getElementById("my-tier");
const myTokenText = document.getElementById("my-token");
const myStatusText = document.getElementById("my-status");
const myCountdownText = document.getElementById("my-countdown");
const aheadCountText = document.getElementById("ahead-count");
const etaTimeText = document.getElementById("eta-time");
const servingNowText = document.getElementById("serving-now");

let myToken = loadSavedToken();
let latestData = null;
let myCurrentState = null;
let activeExpiresAt = null;
let myConfirmCode = null;

function loadSavedToken() {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        return raw ? JSON.parse(raw) : null;
    } catch {
        return null;
    }
}

function saveToken(token) {
    myToken = token ? { id: token.id, tier: token.tier, disp_id: token.disp_id, name: token.name } : null;
    if (myToken) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(myToken));
    } else {
        localStorage.removeItem(STORAGE_KEY);
    }
}

function clearPrompt() {
    myConfirmCode = null;
    document.title = DEFAULT_TITLE;
}

function registerMyToken() {
    if (myToken && socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "REGISTER", token_id: myToken.id }));
    }
}

function showError(el, msg) {
    if (!msg) {
        el.innerText = "";
        el.classList.add("hidden");
        return;
    }
    el.innerText = msg;
    el.classList.remove("hidden");
}

async function readError(res, fallback) {
    try {
        const data = await res.json();
        return data.detail || fallback;
    } catch {
        return fallback;
    }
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

function renderCountdown() {
    if (!activeExpiresAt) {
        myCountdownText.classList.add("hidden");
        return;
    }
    const left = Math.max(0, activeExpiresAt - Math.floor(Date.now() / 1000));
    const prefix = myCurrentState === "GRACE" ? "Grace expires in" : "Confirm within";
    myCountdownText.innerText = `${prefix}: ${formatDuration(left)}`;
    myCountdownText.classList.remove("hidden");
}

setInterval(renderCountdown, 1000);

function findMyToken(data) {
    if (!myToken) return null;

    const serviceIdx = data.service_queue.findIndex(t => t.id === myToken.id);
    if (serviceIdx !== -1) {
        return { token: data.service_queue[serviceIdx], location: "SERVICE", serviceIdx };
    }

    const graceToken = data.grace_queue.find(t => t.id === myToken.id);
    if (graceToken) {
        return { token: graceToken, location: "GRACE" };
    }

    const queues = Array.isArray(data.queues) ? data.queues : [];
    for (let tier = 0; tier < queues.length; tier++) {
        const found = queues[tier].find(t => t.id === myToken.id);
        if (found) {
            return { token: found, location: "WAITING" };
        }
    }

    return null;
}

let socket = null;
function connectWebsocket() {
    socket = new WebSocket(WS_URL);

    socket.onopen = () => {
        console.log("Client WebSocket Connected");
        registerMyToken();
    };

    socket.onclose = () => {
        setTimeout(connectWebsocket, 3000);
    };

    socket.onerror = () => {
        socket.close();
    };

    socket.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "QUEUE_UPDATE") {
            latestData = msg.data;
            onQueueUpdate(latestData);
        } else if (msg.type === "READY_PROMPT") {
            if (!msg.data || !myToken || msg.data.token_id !== myToken.id) return;
            myConfirmCode = msg.data.confirm_code;
            document.title = "(!) Confirm Ready | Virtual Queue";
            if ("Notification" in window && Notification.permission === "granted") {
                new Notification("Virtual Queue", {
                    body: `${msg.data.disp_id}: Tap Ready to confirm your spot.`
                });
            }
            if (!btnReady.classList.contains("hidden")) {
                btnReady.disabled = false;
                btnReady.innerText = "I'm Ready — Confirm";
            }
        }
    };
}

connectWebsocket();

if (myToken) {
    showTicketScreen(myToken);
}

function showTicketScreen(token) {
    myTokenText.innerText = token.disp_id;
    myTierText.innerText = `Q${token.tier}`;
    clientGreeting.innerText = `Hello, ${token.name}!`;
    showError(joinError, "");
    showError(ticketError, "");

    ticketBox.className = "ticket-box";
    btnReady.classList.add("hidden");
    btnRejoin.classList.add("hidden");
    btnLeave.innerText = "Leave Queue";
    btnLeave.classList.remove("hidden");

    joinView.classList.add("hidden");
    ticketView.classList.remove("hidden");
}

function resetToJoinScreen() {
    saveToken(null);
    clearPrompt();
    myCurrentState = null;
    activeExpiresAt = null;
    ticketBox.className = "ticket-box";
    btnReady.classList.add("hidden");
    btnRejoin.classList.add("hidden");
    btnLeave.innerText = "Leave Queue";
    btnLeave.classList.remove("hidden");
    myCountdownText.classList.add("hidden");
    showError(ticketError, "");

    ticketView.classList.add("hidden");
    joinView.classList.remove("hidden");
}

function onQueueUpdate(data) {
    closedBanner.classList.toggle("hidden", data.running);
    btnJoin.disabled = !data.running;

    servingNowText.innerText = data.service_queue.length > 0 ? data.service_queue[0].disp_id : "--";

    if (!myToken) return;

    const match = findMyToken(data);
    ticketBox.className = "ticket-box";
    btnReady.classList.add("hidden");
    btnRejoin.classList.add("hidden");
    activeExpiresAt = null;

    if (!match) {
        clearPrompt();
        myCurrentState = "DONE";
        aheadCountText.innerText = "-";
        etaTimeText.innerText = "--";
        myStatusText.innerText = data.running
            ? "Session completed or expired."
            : "Queue is stopped.";
        btnLeave.innerText = "Join Again";
        btnLeave.classList.remove("hidden");
        renderCountdown();
        return;
    }

    saveToken(match.token);
    myTokenText.innerText = match.token.disp_id;
    myTierText.innerText = `Q${match.token.tier}`;
    clientGreeting.innerText = `Hello, ${match.token.name}!`;

    if (match.location === "SERVICE") {
        clearPrompt();
        myCurrentState = "IN_SERVICE";
        ticketBox.classList.add("your-turn");
        aheadCountText.innerText = `${match.serviceIdx}`;
        etaTimeText.innerText = "0s";
        myStatusText.innerText = match.serviceIdx === 0
            ? "It's your turn! Head to the counter."
            : `Called up (slot ${match.serviceIdx + 1}) — get ready!`;
        btnLeave.classList.add("hidden");
        renderCountdown();
        return;
    }

    if (match.location === "GRACE") {
        clearPrompt();
        myCurrentState = "GRACE";
        ticketBox.classList.add("grace-state");
        aheadCountText.innerText = "-";
        etaTimeText.innerText = "--";
        myStatusText.innerText = "You missed your ping. Rejoin before time runs out.";
        activeExpiresAt = match.token.grace_expires_at;
        btnRejoin.classList.remove("hidden");
        btnLeave.innerText = "Dismiss";
        btnLeave.classList.remove("hidden");
        renderCountdown();
        return;
    }

    const queues = Array.isArray(data.queues) ? data.queues : [];
    let ahead = match.token.pos;
    for (let t = 0; t < match.token.tier; t++) {
        ahead += (queues[t] || []).length;
    }
    aheadCountText.innerText = `${ahead}`;
    etaTimeText.innerText = formatEta(match.token.lower_eta, match.token.upper_eta);
    btnLeave.innerText = "Leave Queue";
    btnLeave.classList.remove("hidden");

    if (match.token.renege_status === "PENDING") {
        myCurrentState = "PENDING";
        ticketBox.classList.add("action-needed");
        myStatusText.innerText = "Your turn is close! Confirm you're ready.";
        activeExpiresAt = match.token.pending_expires_at;
        btnReady.classList.remove("hidden");
        btnReady.disabled = !myConfirmCode;
        btnReady.innerText = myConfirmCode ? "I'm Ready — Confirm" : "Receiving prompt...";
    } else if (match.token.renege_status === "READY") {
        clearPrompt();
        myCurrentState = "READY";
        myStatusText.innerText = "Confirmed! Waiting for an open service slot.";
    } else {
        clearPrompt();
        myCurrentState = "WAITING";
        myStatusText.innerText = "Waiting in queue...";
    }

    renderCountdown();
}

joinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (btnJoin.disabled) return;

    const name = inputName.value.trim() || "Guest";
    const tier = 2;

    if ("Notification" in window && Notification.permission === "default") {
        try {
            Notification.requestPermission().catch(() => {});
        } catch {
            // ignore on browsers that disallow Notification prompts over HTTP
        }
    }

    btnJoin.disabled = true;
    showError(joinError, "");

    try {
        const res = await fetch(`${API_BASE}/create-token`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_name: name, tier })
        });

        if (!res.ok) {
            showError(joinError, await readError(res, "Failed to join queue."));
            return;
        }

        const data = await res.json();
        clearPrompt();
        saveToken(data);
        registerMyToken();
        showTicketScreen(data);

        if (latestData && findMyToken(latestData)) {
            onQueueUpdate(latestData);
        } else if (data.renege_status === "PENDING") {
            myCurrentState = "PENDING";
            ticketBox.className = "ticket-box action-needed";
            myStatusText.innerText = "Your turn is close! Confirm you're ready.";
            activeExpiresAt = data.pending_expires_at || null;
            btnReady.classList.remove("hidden");
            btnReady.disabled = !myConfirmCode;
            btnReady.innerText = myConfirmCode ? "I'm Ready — Confirm" : "Receiving prompt...";
            renderCountdown();
        }

        joinForm.reset();
    } catch (err) {
        console.error("Failed to join queue:", err);
        showError(joinError, "Could not reach server.");
    } finally {
        btnJoin.disabled = latestData ? !latestData.running : false;
    }
});

btnReady.addEventListener("click", async () => {
    if (!myToken || !myConfirmCode || btnReady.disabled) return;
    btnReady.disabled = true;
    showError(ticketError, "");

    try {
        const res = await fetch(`${API_BASE}/set-ready/${myToken.id}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ tier: myToken.tier, confirm_code: myConfirmCode })
        });

        if (!res.ok) {
            showError(ticketError, await readError(res, "Could not confirm ready."));
            return;
        }

        clearPrompt();
    } catch (err) {
        console.error("Failed to confirm ready:", err);
        showError(ticketError, "Could not reach server.");
    } finally {
        btnReady.disabled = !myConfirmCode;
    }
});

btnRejoin.addEventListener("click", async () => {
    if (!myToken || btnRejoin.disabled) return;
    btnRejoin.disabled = true;
    showError(ticketError, "");

    try {
        const res = await fetch(`${API_BASE}/rejoin/${myToken.id}`, {
            method: "POST"
        });

        if (!res.ok) {
            showError(ticketError, await readError(res, "Could not rejoin queue."));
            return;
        }

        const updated = await res.json();
        saveToken(updated);
    } catch (err) {
        console.error("Failed to rejoin:", err);
        showError(ticketError, "Could not reach server.");
    } finally {
        btnRejoin.disabled = false;
    }
});

btnLeave.addEventListener("click", async () => {
    if (!myToken) {
        resetToJoinScreen();
        return;
    }

    if (myCurrentState === "WAITING" || myCurrentState === "PENDING" || myCurrentState === "READY") {
        btnLeave.disabled = true;
        try {
            const res = await fetch(`${API_BASE}/cancel-token/${myToken.id}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ tier: myToken.tier })
            });
            if (!res.ok) {
                showError(ticketError, await readError(res, "Could not leave queue."));
                return;
            }
        } catch (err) {
            console.error("Failed to leave queue:", err);
            showError(ticketError, "Could not reach server.");
            return;
        } finally {
            btnLeave.disabled = false;
        }
    }

    resetToJoinScreen();
});