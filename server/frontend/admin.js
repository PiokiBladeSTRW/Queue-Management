const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws";

const tableBody = document.getElementById("queue-table-body");
const currentToken = document.getElementById("current-token");
const customerName = document.getElementById("customer-name");


// SOCKET HANDLING

let socket = null;
function connectWebsocket() {
    socket = new WebSocket(WS_URL);

    socket.onopen = () => {
        console.log("WebSocket Connected");
    }

    socket.onclose = () => {
        console.log("WebSocket Disconnected, Retrying in 3s");
        setTimeout(connectWebsocket, 3000);
    }

    socket.onerror = () => {
        socket.close()
        console.log("Failed to Reconnect")
    }

    socket.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        console.log("Received ", msg);

        if (msg.type == "QUEUE_UPDATE") {
            update(msg.data);
        }
    }

}

connectWebsocket()


function update(tokens) {
    tableBody.innerHTML = "" ;

    if( !tokens ) {
        return;
    }

    if(tokens.length == 0) {
        tableBody.innerHTML = `<tr><td colspan="4" style="text-align: center;"> Queue is empty</td></tr>`;
        currentToken.innerText = "---";
        customerName.innerText = "Waiting for next";
        return;
    }

    if( tokens.length == 1) {
        tableBody.innerHTML = `<tr><td colspan="4" style="text-align: center;"> Queue is empty</td></tr>`;
    } else {
        updateQueue(tokens);
    }

    if ( tokens.length == 0 ) {
        currentToken.innerText = "---";
        customerName.innerText = "Waiting for next";
    } else {
        updateServing(tokens);
    }

    
    updateStats(tokens);

}


function updateQueue(tokens) {
    for(let i=1; i< tokens.length; i++) {
        const row = document.createElement("tr");
        row.innerHTML = `
            <td class="token"> ${tokens[i].id} </td>
            <td>${tokens[i].disp_id}</td>
            <td>${tokens[i].name}</td>
            </td>`;
        tableBody.appendChild(row);
    }
}

function updateServing(tokens) {
    currentToken.innerText = `${tokens[0].id}: ${tokens[0].disp_id}`
    customerName.innerText = `${tokens[0].name}`
}

function updateStats(tokens) {
    document.getElementById("waiting-count").innerText = `${tokens.length -1}`
}


// API HANDLING

// Generate Token
document.getElementById("add-token-form").addEventListener("submit", async (e) => {
    e.preventDefault();

    const name = document.getElementById("input-name").value.trim();

    const payload = {};
    if(name !== "") {
        payload.user_name = name;
    }

    try {

        await fetch(`${API_BASE}/create-token`, {
            method: "POST",
            headers: { "Content-Type" : "application/json"},
            body: JSON.stringify(payload)
        });

        document.getElementById("add-token-form").reset();

    } catch (error) {
        console.error("Error adding token:", error);
    }  
})

// Call Next
document.getElementById("btn-next").addEventListener("click", async() => {
    try {
        const response = await fetch(`${API_BASE}/exit-token`, {
            method: "POST"
        });

        if(! response.ok) {
            alert("Queue is empty!");
        }

    } catch (error) {
        console.error("Error Calling next:", error);
    }
})