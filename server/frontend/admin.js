const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws";
const socket = new WebSocket(WS_URL);

const tableBody = document.getElementById("queue-table-body");
const currentToken = document.getElementById("current-token");
const customerName = document.getElementById("customer-name");


// SOCKET HANDLING
socket.onopen = () => {
    console.log("WebSocket Connected");
}

socket.onclose = () => {
    console.log("WebSocket Disconnected");
}

socket.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    console.log("Received ", msg);

    if (msg.type == "QUEUE_UPDATE") {
        renderQueue(msg.data);
    }
}

function renderQueue(tokens) {
    tableBody.innerHTML = "" ;

    if ( !tokens || tokens.length == 0) {
        tableBody.innerHTML = `<tr><td colspan="4" style="text-align: center;"> Queue is empty</td></tr>`;
        return;
    }tableBody.innerHTML = `<tr><td colspan="4" style="text-align: center;"> Queue is empty</td></tr>`;
        return;
        
    tokens.forEach(token => {
        const row = document.createElement("tr");
        row.innerHTML = `
            <td class="token"> ${token.id} </td>
            <td>${token.disp_id}</td>
            <td>${token.name}</td>
            </td>`;
        tableBody.appendChild(row);
    });
}


// API HANDLING


// Show Next
async function fetchFirst() {
    try {
        const response = await fetch(`${API_BASE}/get_first`);
        const data = await response.json();

        if(!response.ok || data.length == 0) {
            currentToken.innerText = "---";
            customerName.innerText = "Waiting for next";
        } else {
            currentToken.innerText = `${data.id} : ${data.disp_id}`;
            customerName.innerText = `${data.user_name}`;
        }


    } catch (error) {
        console.error("Error Fetching Serving Data: ", error);
    }
}

// Show Data
async function fetchData() {
    try {
        // Queue Lenggth
        const response = await fetch (`${API_BASE}/get_length`);
        const data = await response.json();

        document.getElementById("waiting-count").innerText = `${data.length}`

    } catch (error) {
        console.error("Error Fetching Data: ", error)
    }
}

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
        fetchQueue();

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

        if(response.ok) {
            const data = await response.json();
            currentToken.innerText = `${data.id} : ${data.disp_id}`;
            customerName.innerText = `${data.user_name}`;
            fetchQueue();
        } else {
            alert("Queue is empty!");
        }

    } catch (error) {
        console.error("Error Calling next:", error);
    }
})

fetchQueue();
fetchFirst();
fetchData();