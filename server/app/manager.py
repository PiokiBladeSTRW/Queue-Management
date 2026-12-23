from server.app.token_model import Token
import server.app.database as db

import time, threading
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
        self.deadlines = [10, 40]
        self.accepted_notifs = 0
        self.max_renege_notifs = 5

        self.lock = threading.Lock()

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
        self.service_queue = []

    # -- SERVICE QUEUE --
    def leave(self):
        with self.lock:
            if not self.service_queue:
                raise IndexError("Invalid Request! Queue is Empty!")
            
            leaving_token = self.service_queue.pop(0)
            db.change_status(leaving_token.id, "Served")

            self.promote_to_service()
            self.queue_changed.emit()

    def in_service_status(self, token: Token):
        token.status = "In Service"
        db.change_status(token.id, "In Service")

    def service_pos_update(self, token: Token, pos: int):
        token.pos = pos
        db.change_service_pos(token.id, pos)

    def first_ready_token(self, queue_tier:int):
        for token in self.queues[queue_tier].queue:
            if (token.renege_status == "READY"):
                return token

        return None

    def promote_to_service(self):
        promoted = False

        while (len(self.service_queue) < 3):
            q0_token = self.first_ready_token(0)

            if(q0_token != None and self.current_wrr < self.wrr_ratio):
                self.queues[0].cancel(q0_token.id)
                self.service_queue.insert(0, q0_token)
                self.current_wrr += 1
                promoted = True
                continue

            incoming_token = self.highest_priority_token()

            if(incoming_token != None):
                self.queues[incoming_token.queue_tier].cancel(incoming_token.id)
                self.service_queue.append(incoming_token)
                promoted = True

                # Reset WRR
                if (self.current_wrr == self.wrr_ratio):
                    self.current_wrr = 0

            # WRR hit but rest queue empty
            elif(q0_token != None):
                self.queues[0].cancel(q0_token.id)
                self.service_queue.insert(0, q0_token)
                self.current_wrr = 1
                promoted = True
            else:
                break

        if (not promoted):
            return None

        for indx, token in enumerate(self.service_queue):
            self.service_pos_update(token, indx)
            if(token.status != "In Service"):
                self.in_service_status(token)

        # Reset WRR when Q0 has no ready token left
        if (self.first_ready_token(0)== None and self.current_wrr > 0):
            self.current_wrr = 0

    def renege_notif_broadcast(self):
        if(self.accepted_notifs >= self.max_renege_notifs):
            return None

        now = int(time.time())
        notif_count = self.max_renege_notifs - self.accepted_notifs
        tokens_notified: list[Token] = []
        pos =0

        def eff_priority_key(token:Token):
            return (self.eff_priority(token, now), token.issued_at)

        while( len(tokens_notified) < notif_count):
            raw_candidates = [
                que.queue[pos]
                for que in self.queues
                if pos < que.get_length()
            ]

            candidates = [
                token 
                for token in raw_candidates
                if token.renege_status == "NULL"]

            if(not raw_candidates):
                break
            elif(not candidates):
                continue

            candidates.sort(key=eff_priority_key)

            remaining = notif_count - len(tokens_notified)
            for token in candidates[:remaining]:
                tokens_notified.append(token)

            pos += 1


        for token in tokens_notified:
            token.renege_status = "PENDING"
            # SEND NOTIFICATION TO PER TOKEN SOMEHOW

    # -- QUEUES MODIFICATION --
    def join(self, token: Token, queue_tier: int):
        with self.lock:
            pos = self.queues[queue_tier].join( token )
            token.join(queue_tier, pos, *db.add_token(token.user_name, queue_tier))

            self.promote_to_service()
            self.queue_changed.emit()
            return pos

    def eff_priority(self, token: Token, now:int):
        waited_time = now - token.issued_at
        eff_tier = token.queue_tier

        while(eff_tier > 0 and waited_time > self.deadlines[eff_tier-1]*60):

            waited_time -= self.deadlines[eff_tier-1] * 60
            eff_tier -= 1

        return eff_tier

    def highest_priority_token(self):
        head_tokens = [self.queues[i].get_receiving_service_token() for i in range(1, self.tier_count)]
        head_tokens= [t for t in head_tokens if t != None]

        if not head_tokens:
            return None

        now = time.time()
        eff_tiers = [self.eff_priority(token, now) for token in head_tokens]

        highest_tier = min(eff_tiers)
        highest_tier_index = eff_tiers.index(highest_tier)
        highest_token = head_tokens[highest_tier_index]

        # Tie
        if( eff_tiers.count(highest_tier) > 1):
            last_index = highest_tier_index

            for i in range(eff_tiers.count(highest_tier) - 1):
                tie_token_index = eff_tiers.index(highest_tier, last_index+ 1)
                tie_token = head_tokens[tie_token_index]

                if(tie_token.issued_at < highest_token.issued_at):
                    highest_token = tie_token

                last_index = tie_token_index
        
        return highest_token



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


    # -- TOKEN MODIFICATION --
    def set_token_ready(self, id:int, queuer_tier:int):
        token: Token = self.queues[queuer_tier].get_token(id)
        token.renege_status = "READY"

        self.accepted_notifs += 1
    
    # -- DANGER (USE WITH CAUTION) --
    def clear_history(self):
        #self.clearQueue()
        db.wipe_database()
