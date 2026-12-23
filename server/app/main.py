# Imports
from fastapi import FastAPI, HTTPException, status, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server.app.token_model import Token
from server.app.manager import TokenManager

# -- SETUP --
class CreateTokenRequest(BaseModel):
    user_name: str = "Guest"
    tier: int = 2

class ReadyRequest(BaseModel):
    tier: int = 2
    confirm_code: str

class TierRequest(BaseModel):
    tier: int = 2

# Websocket Connection Handler
class WebsocketConnection:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.token_sockets: dict[int, WebSocket] = {}
        
        manager.token_notified.callback = self.send_ready_prompt
        manager.queue_changed.callback = self.update_queue

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active_connections.append(ws)
        print("Websocket Connected")

        manager.queue_changed.emit()

    def disconnect(self, ws: WebSocket):
        if ws in self.active_connections:
            self.active_connections.remove(ws)

        for t_id, socket in list(self.token_sockets.items()):
            if socket is ws:
                del self.token_sockets[t_id]

        print("Websocket Disconnected")

    # Register Token
    def register_token(self, token_id: int, ws:WebSocket):
        self.token_sockets[token_id] = ws

    # Send Reneging Ready Prompt
    async def send_ready_prompt(self, data:dict):
        ws = self.token_sockets.get(data["token_id"])
        if ws is None:
            return

        payload = {
            "type": "READY_PROMPT",
            "data": data
        }

        try:
            await ws.send_json(payload)
        except Exception:
            self.disconnect(ws)

    # Connected to Signal in manager, to send update to clients
    async def update_queue(self):
        payload = {
            "type": "QUEUE_UPDATE",
            "data": manager.view_all()
        }

        for conn in self.active_connections:
            try:
                await conn.send_json(payload)
            except Exception:
                self.disconnect(conn)

apiApp = FastAPI()
manager = TokenManager()
ws_conn = WebsocketConnection()

apiApp.add_middleware(
    CORSMiddleware,
    allow_origins = ["*"],
    allow_credentials= True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"]
)


# -- Websocket Connection --
@apiApp.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await ws_conn.connect(websocket)

    try:
        while True:
            msg = await websocket.receive_json()
            if(msg.get("type") == "REGISTER" and msg.get("token_id") != None):
                t_id = int(msg["token_id"])
                ws_conn.register_token(t_id, websocket)
                pending = manager.get_pending_prompt(t_id)
                if pending:
                    await ws_conn.send_ready_prompt(pending)

    except:
        ws_conn.disconnect(websocket)


# -- HELPER FUNCTIONS --
def handlePausedQueue():
    if(manager.status == 0):
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str("Queue not Currently Running!")) 


# -- POST REQUESTS --
@apiApp.post("/admin/start")
async def start_queue():
    manager.start_queue()

@apiApp.post("/admin/stop")
async def stop_queue():
    manager.stop_queue()


@apiApp.post("/create-token")
async def create_token(request: CreateTokenRequest = CreateTokenRequest()):
    handlePausedQueue()
    token = Token(request.user_name)
    manager.join(token, request.tier)
    return manager._token_dict(token)

@apiApp.post("/exit-token")
async def leave_token():
    handlePausedQueue()
    try:
        manager.leave()

    except IndexError as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))
    
@apiApp.post("/cancel-token/{id}")
async def cancel_token(id: int, request: TierRequest = TierRequest()):
    handlePausedQueue()
    try:
        manager.cancel(id, request.tier)

    except (IndexError, ValueError) as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))
    
@apiApp.post("/admin/force-ready/{id}")
async def ready_token(id: int, request: ReadyRequest):
    handlePausedQueue()
    try:
        manager.set_token_ready(id, request.tier, request.confirm_code, force=True)
        return {"ready_id": id}
      
    except (IndexError, ValueError) as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))  
    
@apiApp.post("/set-ready/{id}")
async def ready_token(id: int, request: ReadyRequest):
    handlePausedQueue()
    try:
        manager.set_token_ready(id, request.tier, request.confirm_code)
        return {"ready_id": id}
      
    except (IndexError, ValueError) as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))  

@apiApp.post("/rejoin/{id}")
async def ready_token(id: int):
    handlePausedQueue()
    try:
        return manager._token_dict(manager.rejoin_from_grace(id))
      
    except (IndexError, ValueError) as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))  



# -- GET REQUESTS --
@apiApp.get("/view", response_model=list[dict[str,str|int]])
def view_queue(tier: int | None = None):
    return manager.view(tier)

@apiApp.get("/get_length")
def get_length(tier: int | None = None):
    length = manager.get_length(tier)
    return {"length": length}

@apiApp.get("/info/{disp_id}")
def get_info(disp_id: str, tier: int | None = None):
    try:
        return manager.get_info(disp_id, tier)
    
    except ValueError as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))


# Mounting of Frontend (Admin & Client)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
CLIENT_DIR = Path(__file__).resolve().parent.parent.parent / "client"

apiApp.mount("/client", StaticFiles(directory=str(CLIENT_DIR), html=True), name="client")
apiApp.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")