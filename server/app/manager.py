from server.app.token_model import Token
import server.app.database as db

from server.app.signal import Signal
from server.app.queue import Queue

class TokenManager:

    # -- SETUP --
    def __init__(self, tier_count=4, db_name =None):
        self.tier_count = tier_count
        self.queues: list[Queue] = []

        self.status = 0
        db.setup_database(db_name)

    def start_queue(self):
        self.status = 1
        for i in range(self.tier_count):
            self.queues.append([])

        self.getQueueFromDB()

    def stop_queue(self):
        self.status = 0
        self.clearQueue()

    def getQueueFromDB(self):
        receiving_token = db.get_receiving_token()
        tokens_in_queue = db.get_waiting_tokens()

        # stored_token -> (id, disp_id, user_name, queue_tier, isued_at)
        for stored_token in (receiving_token + tokens_in_queue):
            token = Token(stored_token[2])
            token.join(stored_token[3], self.join(token, stored_token[3]), stored_token[0], stored_token[1], stored_token[4])

    def clearQueue(self):
        self.queue= []


    # -- QUEUE MODIFICATION --
    def join(self, token: Token, queue_tier: int):
        pos = self.queues[queue_tier].join( token )
        token.join(pos, *db.add_token(token.user_name))

        if( pos == 0):
            db.change_status(token.id, "In Service")

        self.queue_changed.emit()
        return pos

    def leave(self):
        if(self.get_length() == 0):
            raise IndexError("Invalid Request! Queue is Empty!")
        
        leaving_token = self.queue.pop( 0 )
        db.change_status(leaving_token.id, "Served")

        for token in self.queue:
            token.update_pos()
        self.queue_changed.emit()

        if(self.get_length() != 0):
            db.change_status(self.get_receiving_service_token().id, "In Service")

    def cancel(self, id:int):
        cancel_pos = -1

        for elem in range(self.get_length()):
            if(self.queue[elem].id == id):
                self.queue.pop(elem)

                cancel_pos = elem
                break

        if(cancel_pos == -1):
            raise ValueError("Invalid Request! No user of such ID")


        for elem in range(cancel_pos, self.get_length()):
            self.queue[elem].update_pos()            

        db.change_status(id, "Cancelled")
        if(cancel_pos == 0):
            db.change_status(self.get_receiving_service_token().id, "In Service")

        self.queue_changed.emit()        

            

    # -- QUEUE DATA FETCH --
    def get_receiving_service_token(self):
        if(self.get_length() > 0):
            return self.queue[0]    

        raise IndexError("Invalid Request! Queue is Empty")

    def get_info(self, disp_id: str):

        for token in self.queue:
            if(token.display_id == disp_id):
                return {
                    "ID": token.id,
                    "Display ID": token.display_id,
                    "Position": token.pos,
                    "Status": token.status
                    #"Waiting For": time.time() - token.issued_at
                }

        raise ValueError("Invalid Request! No user of such ID")

    def get_length(self):
        return len(self.queue)
    
    def is_empty(self):
        return self.get_length() == 0

    def view(self):
        queue_data = []

        for i in range(self.get_length()):
            queue_dict= {
                "id": self.queue[i].id,
                "disp_id": self.queue[i].display_id,
                "name": self.queue[i].user_name
            }
            queue_data.append(queue_dict)
            
        return queue_data


    # -- DANGER (USE WITH CAUTION) --
    def clear_history(self):
        self.queue = []
        db.wipe_database()