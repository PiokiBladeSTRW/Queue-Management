from fastapi import FastAPI, HTTPException, status, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from server.app.token_model import Token
from server.app.token_manager import TokenManager

# Setup
apiApp = FastAPI()
manager = TokenManager()

apiApp.add_middleware(
    CORSMiddleware,
    allow_origins= ["http://127.0.0.1:5500", "http://127.0.0.1:5500"],
    allow_credentials= True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"]
)

# Request Format Specifiers
class CreateTokenRequest(BaseModel):
    user_name: str = "Guest"


class WebsocketConnection:
    def __init__(self):
        self.active_connection: WebSocket = None

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active_connection = ws
        print("Websocket Connected")

        manager.queue_changed.callback = self.update_queue

    async def update_queue(self):
        if(self.active_connection):
            await self.active_connection.send_json({
                "type": "QUEUE_UPDATE",
                "data": manager.view()
            })

ws_conn = WebsocketConnection()

@apiApp.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await ws_conn.connect(websocket)

    try:
        while True:
            await websocket.receive_text()

    except:
        ws_conn.active_connection = None
        print("Websocket Disconnected")



@apiApp.post("/create-token")
async def create_token(request: CreateTokenRequest):
    token = Token(request.user_name)
    manager.join(token)

@apiApp.post("/exit-token")
async def leave_token():

    try:
        manager.leave()
        receiving_token = manager.get_receiving_service_token()

        return {
            'id': receiving_token.id,
            'disp_id': receiving_token.display_id,
            'user_name': receiving_token.user_name
        }

    except IndexError as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))
    
@apiApp.post("/cancel-token/{id}")
async def cancel_token(id: int):
    try:
        manager.cancel(id)

    except (IndexError, ValueError) as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))




@apiApp.get("/view", response_model=list[dict[str,str|int]])
def view_queue():
    return manager.view()

@apiApp.get("/get_length")
def get_length():
    length = manager.get_length()
    return {"length": length}

@apiApp.get("/get_first")
def get_first_token():
    try:
        receiving_tok = manager.get_receiving_service_token()

        return {
            "id": receiving_tok.id,
            "disp_id": receiving_tok.display_id,
            "user_name": receiving_tok.user_name
        }
    
    except IndexError as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))

@apiApp.get("/info/{disp_id}")
def get_info(disp_id: str):
    try:
        return manager.get_info(disp_id)
    
    except ValueError as e:
        raise HTTPException(status_code= status.HTTP_400_BAD_REQUEST, detail=str(e))