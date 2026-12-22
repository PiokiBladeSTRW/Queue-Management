from server.app.token_model import Token
import server.app.database as db

from server.app.signal import Signal
from server.app.queue import Queue

class TokenManager:

    # -- SETUP --
    def __init__(self, db_name =None, tier_count=3):
        self.tier_count = tier_count
        self.queues: list[Queue] = []
        self.service_queue = []
        self.queue_changed = Signal()

        self.wrr_ratio = 3
        self.current_wrr = 0

        self.status = 0
        db.setup_database(db_name)

    def start_queue(self):
        self.status = 1
        for i in range(self.tier_count):
            q = Queue()
            self.queues.append(q)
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
        for i in range(self.tier_count):
            self.queues[i].clearQueue()
        self.queues = []

    # -- SERVICE QUEUE --
    def leave(self):
        leaving_token = self.service_queue[0]
        db.change_status(leaving_token.id, "Served")

        # Pull From Q0
        if(self.get_length(0) > 0 and self.current_wrr < self.wrr_ratio):
            head_token = self.queues[0].queue.pop(0)
            self.service_queue[0] = head_token
            self.current_wrr += 1

        # Pull From Q1..QN
        else:
            self.service_queue.pop(0)

            incoming_token = self.highest_priority_token()
            self.service_queue.append(incoming_token)

            # Reset to follow WRR
            if(self.current_wrr == self.wrr_ratio):
                self.current_wrr = 0


        # Reset WRR for half cases
        if(self.get_length(0) == 0 and self.current_wrr > 0):
            self.current_wrr = 0

        self.queue_changed.emit()


    # -- QUEUES MODIFICATION --
    def join(self, token: Token, queue_tier: int):
        pos = self.queues[queue_tier].join( token )
        token.join(queue_tier, pos, *db.add_token(token.user_name, queue_tier))

        if( pos == 0):
            db.change_status(token.id, "In Service")

        self.queue_changed.emit()
        return pos

    # def leave(self, queue_tier:int):

    #     leaving_token: Token = self.queues[queue_tier].leave()
    #     db.change_status(leaving_token.id, "Served")

    #     self.queue_changed.emit()

    def cancel(self, id:int, queue_tier:int):
        self.queues[queue_tier].cancel(id)       
        db.change_status(id, "Cancelled")

        self.queue_changed.emit()        

            

    # -- QUEUE DATA FETCH --
    def get_receiving_service_token(self, queue_tier:int):
        return self.queues[queue_tier].get_receiving_service_token()

    def get_info(self, disp_id: str, queue_tier: int):
        return self.queues[queue_tier].get_info(disp_id)

    def get_length(self, queue_tier: int):
        return self.queues[queue_tier].get_length()
    
    def is_empty(self, queue_tier:int):
        return self.queues[queue_tier].is_empty()

    def view(self, queue_tier:int):            
        return self.queues[queue_tier].view()


    # -- DANGER (USE WITH CAUTION) --
    def clear_history(self):
        #self.clearQueue()
        db.wipe_database()