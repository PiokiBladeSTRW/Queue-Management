const API_BASE = window.location.origin;
const WS_PROTOCOL = window.location.protocol === "https:" ? "wss:" : "ws:";
const WS_URL = `${WS_PROTOCOL}//${window.location.host}/ws`;

// Views
const joinView = document.getElementById("join-view");
const ticketView = document.getElementById("ticket-view");

// Inputs & Buttons
const joinForm = document.getElementById("join-form");
const inputName = document.getElementById("input-name");
const btnJoin = document.getElementById("btn-join");
const btnLeave = document.getElementById("btn-leave");

// Display Fields
const clientGreeting = document.getElementById("client-greeting");
const ticketBox = document.getElementById("ticket-box");
const myTokenText = document.getElementById("my-token");
const myStatusText = document.getElementById("my-status");
const aheadCountText = document.getElementById("ahead-count");
const etaTimeText = document.getElementById("eta-time");
const servingNowText = document.getElementById("serving-now");

let myTokenId = null;
let waitingForNewToken = false;
let latestTokens = [];


// 1. WEBSOCKET CONNECTION
let socket = null;

function connectWebsocket() {
    socket = new WebSocket(WS_URL);

    socket.onopen = () => {
        console.log("Client WebSocket Connected");
    };

    socket.onclose = () => {
        console.log("Client WebSocket Disconnected, retrying in 3s...");
        setTimeout(connectWebsocket, 3000);
    };

    socket.onerror = () => {
        socket.close();
    };

    socket.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "QUEUE_UPDATE") {
            latestTokens = msg.data || [];
            onQueueUpdate(latestTokens);
        }
    };
}

connectWebsocket();


// 2. HANDLE LIVE QUEUE UPDATES
function onQueueUpdate(tokens) {
    // If the user just clicked Join and /create-token returned null, grab their newly added token
    if (waitingForNewToken && tokens.length > 0) {
        const newest = tokens[tokens.length - 1];
        waitingForNewToken = false;
        showTicketScreen(newest);
    }

    // Update "Now Serving"
    servingNowText.innerText = tokens.length > 0 ? tokens[0].disp_id : "--";

    if (myTokenId === null) return;

    const myIndex = tokens.findIndex(t => t.id === myTokenId);

    if (myIndex === -1) {
        // Token was completed or removed
        aheadCountText.innerText = "0";
        etaTimeText.innerText = "Nil";
        myStatusText.innerText = "Session completed";
        ticketBox.classList.remove("your-turn");
        return;
    }

    // Number of people ahead in line (0 means currently being served)
    aheadCountText.innerText = `${myIndex}`;

    // Dummy ETA placeholder (replace later with your ETA calculation)
    etaTimeText.innerText = "Nil";

    if (myIndex === 0) {
        myStatusText.innerText = "It's your turn! Head to the counter.";
        ticketBox.classList.add("your-turn");
    } else {
        myStatusText.innerText = "Waiting in queue...";
        ticketBox.classList.remove("your-turn");
    }
}


function showTicketScreen(token) {
    myTokenId = token.id;
    myTokenText.innerText = token.disp_id;
    clientGreeting.innerText = `Hello, ${token.name}!`;
    etaTimeText.innerText = "Nil";

    joinView.classList.add("hidden");
    ticketView.classList.remove("hidden");
}


// 3. JOIN QUEUE
joinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (btnJoin.disabled) return;

    const name = inputName.value.trim();
    const payload = name ? { user_name: name } : {};

    btnJoin.disabled = true;
    waitingForNewToken = true;

    try {
        const res = await fetch(`${API_BASE}/create-token`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        const data = await res.json();

        // Works both if /create-token returns the token object OR returns null
        if (data && data.id) {
            waitingForNewToken = false;
            showTicketScreen(data);
        } else if (waitingForNewToken && latestTokens.length > 0) {
            waitingForNewToken = false;
            showTicketScreen(latestTokens[latestTokens.length - 1]);
        }

        onQueueUpdate(latestTokens);
        joinForm.reset();
    } catch (err) {
        waitingForNewToken = false;
        console.error("Failed to join queue:", err);
    } finally {
        btnJoin.disabled = false;
    }
});


// 4. LEAVE QUEUE
btnLeave.addEventListener("click", async () => {
    if (myTokenId === null) return;

    try {
        await fetch(`${API_BASE}/cancel-token/${myTokenId}`, {
            method: "POST"
        });
    } catch (err) {
        console.error("Failed to leave queue:", err);
    }

    myTokenId = null;
    ticketBox.classList.remove("your-turn");
    ticketView.classList.add("hidden");
    joinView.classList.remove("hidden");
});