const API_BASE = window.location.origin;
const WS_PROTOCOL = window.location.protocol == "https:" ? "wss:" : "ws:";
const WS_URL = `${WS_PROTOCOL}//${window.location.host}/ws`;

const tableBody = document.getElementById("queue-table-body");
const currentBox = document.getElementById("current-box");
const currentToken = document.getElementById("current-token");
const customerName = document.getElementById("customer-name");
const wsBadge = document.getElementById("ws-badge");
const wsText = document.getElementById("ws-text");

let knownTokenIds = new Set();
let currentServingId = null;

// SOCKET HANDLING

let socket = null;
function connectWebsocket() {
    socket = new WebSocket(WS_URL);

    socket.onopen = () => {
        console.log("WebSocket Connected");
        wsBadge.classList.add("connected");
        wsText.innerText = "Live";
    };

    socket.onclose = () => {
        console.log("WebSocket Disconnected, Retrying in 3s");
        wsBadge.classList.remove("connected");
        wsText.innerText = "Reconnecting...";
        setTimeout(connectWebsocket, 3000);
    };

    socket.onerror = () => {
        socket.close();
        console.log("Failed to Reconnect");
    };

    socket.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        console.log("Received ", msg);

        if (msg.type == "QUEUE_UPDATE") {
            update(msg.data);
        }
    };
}

connectWebsocket();


function update(tokens) {
    tableBody.innerHTML = "";

    if (!tokens) {
        return;
    }

    if (tokens.length == 0) {
        tableBody.innerHTML = `<tr class="empty-row"><td colspan="3">Queue is empty</td></tr>`;
        currentToken.innerText = "---";
        customerName.innerText = "Waiting for next...";
        currentServingId = null;
        knownTokenIds.clear();
        updateStats(tokens);
        return;
    }

    updateServing(tokens);

    if (tokens.length == 1) {
        tableBody.innerHTML = `<tr class="empty-row"><td colspan="3">Queue is empty</td></tr>`;
        knownTokenIds = new Set([tokens[0].id]);
    } else {
        updateQueue(tokens);
    }

    updateStats(tokens);
}


function updateQueue(tokens) {
    const nextKnownIds = new Set([tokens[0].id]);

    for (let i = 1; i < tokens.length; i++) {
        const t = tokens[i];
        nextKnownIds.add(t.id);

        const row = document.createElement("tr");
        if (!knownTokenIds.has(t.id)) {
            row.classList.add("row-enter");
        }

        row.innerHTML = `
            <td class="token">${t.id}</td>
            <td>${t.disp_id}</td>
            <td>${t.name}</td>
        `;
        tableBody.appendChild(row);
    }

    knownTokenIds = nextKnownIds;
}

function updateServing(tokens) {
    const active = tokens[0];
    currentToken.innerText = `${active.id}: ${active.disp_id}`;
    customerName.innerText = `${active.name}`;

    if (currentServingId !== active.id) {
        currentServingId = active.id;
        currentBox.classList.remove("serving-pop");
        void currentBox.offsetWidth; // Restarts CSS animation cleanly
        currentBox.classList.add("serving-pop");
    }
}

function updateStats(tokens) {
    document.getElementById("waiting-count").innerText = `${Math.max(0, tokens.length - 1)}`;
}


// API HANDLING

// Generate Token
const addForm = document.getElementById("add-token-form");
const btnGenerate = document.getElementById("btn-generate");

addForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (btnGenerate.disabled) return;

    const name = document.getElementById("input-name").value.trim();
    const payload = {};
    if (name !== "") {
        payload.user_name = name;
    }

    btnGenerate.disabled = true;
    try {
        await fetch(`${API_BASE}/create-token`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        addForm.reset();
    } catch (error) {
        console.error("Error adding token:", error);
    } finally {
        btnGenerate.disabled = false;
    }
});

// Call Next
const btnNext = document.getElementById("btn-next");

btnNext.addEventListener("click", async () => {
    if (btnNext.disabled) return;
    btnNext.disabled = true;

    try {
        const response = await fetch(`${API_BASE}/exit-token`, {
            method: "POST"
        });

        if (!response.ok) {
            alert("Queue is empty!");
        }
    } catch (error) {
        console.error("Error Calling next:", error);
    } finally {
        btnNext.disabled = false;
    }
});

const clientJoinUrl = `${window.location.origin}/client/client.html`;
document.getElementById("qr-img").src = `https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=${encodeURIComponent(clientJoinUrl)}`;
document.getElementById("qr-url").innerText = clientJoinUrl;