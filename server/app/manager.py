from server.app.token_model import Token
from server.app.eta import ETA_Handler
import server.app.database as db

import time, threading, secrets
from server.app.signal import Signal
from server.app.queue import Queue

class TokenManager:

    # -- SETUP --
    def __init__(self, db_name =None, tier_count=3):
        self.tier_count = tier_count
        self.queues: list[Queue] = []
        self.service_queue: list[Token] = []
        self.grace_queue: list[Token] = []
        self.queue_changed = Signal()
        self.token_notified = Signal()

        self.wrr_ratio = 3
        self.current_wrr = 0
        self.deadlines = [10, 40]
        self.accepted_notifs = 0
        self.max_renege_notifs = 5
        self.pending_timeout = 180
        self.grace_timeout = 300

        self.ETA= ETA_Handler()
        self.cached_arrival_rate: float = None
        self.last_rate_check:int = None
        self.priority_count:int = 0

        self.lock = threading.Lock()

        self.status = 0
        db.setup_database(db_name)

    def start_queue(self):
        self.status = 1
        self.queues = [Queue() for _ in range(self.tier_count)]
        self.service_queue: list[Token] = []
        self.grace_queue: list[Token] = []
        self.current_wrr = 0
        self.accepted_notifs = 0
        self.last_rate_check = int(time.time())
        self.getQueueFromDB()
        self.renege_notif_broadcast()
        self.update_eta_tokens()
        self.queue_changed.emit()

    def stop_queue(self):
        self.status = 0
        self.clearQueue()
        self.queue_changed.emit()

    def clearQueue(self):
        for q in self.queues:
            q.clearQueue()
        self.queues = []
        self.service_queue = []
        self.grace_queue = []
        self.current_wrr = 0
        self.accepted_notifs = 0

    def getQueueFromDB(self):
        receiving_tokens = db.get_receiving_token()
        waiting_tokens = db.get_waiting_tokens()

        # stored_token -> (id, disp_id, user_name, queue_tier, isued_at)
        for row in receiving_tokens:
            token_id, disp_id, user_name, tier, issued_at = row
            if(tier <0 or tier >=self.tier_count):
                continue

            token = Token(user_name)
            pos = len(self.service_queue)
            token.join(tier, pos, token_id, disp_id, issued_at)
            token.status = "In Service"
            token.renege_status = "READY"
            self.service_queue.append(token)


        for row in waiting_tokens:
            token_id, disp_id, user_name, tier, issued_at = row
            if(tier <0 or tier >=self.tier_count):
                continue

            token = Token(user_name)
            pos = self.queues[tier].join(token)
            token.join(tier, pos, token_id, disp_id, issued_at)

    # -- SERVICE QUEUE --
    def leave(self):
        self.pending_timeout_scan()
        self.grace_timeout_scan()
        self.renege_notif_broadcast()
        
        with self.lock:
            if not self.service_queue:
                raise IndexError("Invalid Request! Queue is Empty!")
            
            leaving_token = self.service_queue.pop(0)
            db.change_status(leaving_token.id, "Served")
            self.eta_update(leaving_token, int(time.time()))

            self.promote_to_service()
            
        self.update_eta_tokens()
        self.queue_changed.emit()

    def in_service_status(self, token: Token):
        token.status = "In Service"
        db.change_status(token.id, "In Service")

    def service_pos_update(self, token: Token, pos: int):
        if(token.pos != pos or token.called_at == None):
            token.pos = pos
            db.change_service_pos(token.id, pos)

            if(pos == 0):
                token.called_at = int(time.time())

    def first_ready_token(self, queue_tier:int):
        for token in self.queues[queue_tier].queue:
            if (token.renege_status == "READY"):
                return token

        return None

    def pending_timeout_scan(self):
        now = int(time.time())

        for tier in range(self.tier_count):
            cancel_ids : list[int] = []
            for token in self.queues[tier].queue:

                if(token.renege_status == None):
                    break

                if(token.renege_status == "PENDING"):
                    if(now - token.prompt_time > self.pending_timeout):
                        cancel_ids.append(token.id)
                        self.grace_queue.append(token)
                        token.grace_time = now
                        token.renege_status = "GRACE"

            for id in cancel_ids:
                self.queues[tier].cancel(id)

    def grace_timeout_scan(self):
        now = int(time.time())

        removal_tokens: list[Token] = []
        for token in self.grace_queue:
            if(now - token.grace_time > self.grace_timeout):
                removal_tokens.append(token)
                db.change_status(token.id, "Reneged")
            else:
                break

        for token in removal_tokens:
            self.grace_queue.remove(token)


    def promote_to_service(self):
        promoted = False

        def promote_q0_token(q0_token: Token):
            self.queues[0].cancel(q0_token.id)

            if(len(self.service_queue) >= 1 and self.service_queue[0].queue_tier == 0):

                if(len(self.service_queue) >= 2 and self.service_queue[1].queue_tier == 0):
                    self.service_queue.append(q0_token)
                else:
                    self.service_queue.insert(1, q0_token)

            else:
                self.service_queue.insert(0, q0_token)

        while (len(self.service_queue) < 3):
            q0_token = self.first_ready_token(0)

            if(q0_token != None and self.current_wrr < self.wrr_ratio):
                promote_q0_token(q0_token)
                self.current_wrr += 1
                self.accepted_notifs -= 1
                promoted = True
                continue

            incoming_token = self.highest_ready_token()

            if(incoming_token != None):
                self.queues[incoming_token.queue_tier].cancel(incoming_token.id)
                self.service_queue.append(incoming_token)
                self.accepted_notifs -= 1
                promoted = True

                # Reset WRR
                if (self.current_wrr == self.wrr_ratio):
                    self.current_wrr = 0

            # WRR hit but rest queue empty
            elif(q0_token != None):
                promote_q0_token(q0_token)
                self.current_wrr = 1
                self.accepted_notifs -= 1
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
                if token.renege_status == None]

            if(not raw_candidates):
                break
            elif(not candidates):
                pos += 1
                continue

            candidates.sort(key=eff_priority_key)

            remaining = notif_count - len(tokens_notified)
            for token in candidates[:remaining]:
                tokens_notified.append(token)

            pos += 1


        for token in tokens_notified:
            token.prompt_time = now
            token.renege_status = "PENDING"
            token.confirm_code = secrets.token_hex(3)
            self.token_notified.emit({
                "token_id": token.id,
                "disp_id": token.display_id,
                "tier": token.queue_tier,
                "confirm_code": token.confirm_code,
                "pending_expires_at": token.prompt_time + self.pending_timeout
            })

    def get_pending_prompt(self, token_id: int):
        for q in self.queues:
            for token in q.queue:
                if (
                    token.id == token_id
                    and token.renege_status == "PENDING"
                    and token.confirm_code
                    and token.prompt_time is not None
                ):
                    return {
                        "token_id": token.id,
                        "disp_id": token.display_id,
                        "tier": token.queue_tier,
                        "confirm_code": token.confirm_code,
                        "pending_expires_at": token.prompt_time + self.pending_timeout
                    }
        return None

    # -- ETA --
    def eta_update(self, served_token: Token, served_at:int):
        if(served_token.called_at != None):
            s_act = max(1,served_at - served_token.called_at)
            self.ETA.update(s_act)
        self.arrival_rate_calc()

    def arrival_rate_calc(self):
        now = int(time.time())
        dt = (now - self.last_rate_check)

        if(dt < 30):
            if(self.cached_arrival_rate == None):
                self.cached_arrival_rate =0

            return None

        current_rate = self.priority_count / dt

        if(self.cached_arrival_rate == None):
            self.cached_arrival_rate = current_rate
        else:
            self.cached_arrival_rate = 0.7* current_rate + 0.3 * self.cached_arrival_rate

        self.priority_count = 0
        self.last_rate_check = now

    def update_eta_tokens(self):
        for tier in range(self.tier_count):
            for token in self.queues[tier].queue:
                (token.lower_eta, token.upper_eta) = self.eta_calc(token)

    def eta_calc(self, checking_token: Token):
        rate = 0.0  if (checking_token.queue_tier == 0 or self.cached_arrival_rate == None)  else self.cached_arrival_rate
        ahead = checking_token.pos
        for tier in range(checking_token.queue_tier):
            ahead += self.get_length(tier)

        return self.ETA.eta_calc(rate, ahead)

    # -- QUEUES MODIFICATION --
    def join(self, token: Token, queue_tier: int):
        self.pending_timeout_scan()
        self.grace_timeout_scan()        
        if(queue_tier < self.tier_count-1):
            self.priority_count += 1

        with self.lock:
            pos = self.queues[queue_tier].join( token )
            token.join(queue_tier, pos, *db.add_token(token.user_name, queue_tier))

            self.promote_to_service()
            self.queue_changed.emit()
            
        self.renege_notif_broadcast()
        self.update_eta_tokens()
        return pos

    def rejoin_from_grace(self, id:int):
        chosen_token= None

        for token in self.grace_queue:
            if(token.id == id):
                chosen_token = token
                break

        if(chosen_token == None):
            raise ValueError("Invalid Request! No user of such ID")

        self.grace_queue.remove(chosen_token)
        chosen_token.grace_time = None
        chosen_token.status = "Waiting"
        chosen_token.renege_status = "READY"
        chosen_token.queue_tier = 1

        pos = self.queues[1].join(chosen_token)
        chosen_token.pos = pos

        self.renege_notif_broadcast()
        self.promote_to_service()
        self.queue_changed.emit()
        return chosen_token

    def eff_priority(self, token: Token, now:int):
        waited_time = now - token.issued_at
        eff_tier = token.queue_tier

        while(eff_tier > 0 and waited_time > self.deadlines[eff_tier-1]*60):

            waited_time -= self.deadlines[eff_tier-1] * 60
            eff_tier -= 1

        return eff_tier

    def highest_ready_token(self):
        now = int(time.time())
        best_token = None
        best_eff_tier = None

        for tier in range(1, self.tier_count):
            token = self.first_ready_token(tier)
            if(token is None):
                continue

            eff_tier = self.eff_priority(token, now)

            # Tie Handle
            if(
                best_token == None
                or eff_tier < best_eff_tier
                or (eff_tier == best_eff_tier and token.issued_at < best_token.issued_at)
            ):
                best_token = token
                best_eff_tier = eff_tier

        return best_token


    # def leave(self, queue_tier:int):

    #     leaving_token: Token = self.queues[queue_tier].leave()
    #     db.change_status(leaving_token.id, "Served")

    #     self.queue_changed.emit()

    def cancel(self, id:int, queue_tier:int):
        self.queues[queue_tier].cancel(id)       
        db.change_status(id, "Cancelled")

        self.renege_notif_broadcast()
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

    def _token_dict(self, t: Token):
        return {
            "id": t.id,
            "disp_id": t.display_id,
            "name": t.user_name,
            "tier": t.queue_tier,
            "pos": t.pos,
            "status": t.status,
            "renege_status": t.renege_status,
            "pending_expires_at": (t.prompt_time + self.pending_timeout) if t.renege_status == "PENDING" else None,
            "grace_expires_at": (t.grace_time + self.grace_timeout) if t.renege_status == "GRACE" else None,
            "lower_eta": round(t.lower_eta) if t.lower_eta is not None else None,
            "upper_eta": round(t.upper_eta) if t.upper_eta is not None else None,
        }

    def view_all(self):
        return {
            "running": bool(self.status),
            "wrr_ratio": self.wrr_ratio,
            "current_wrr": self.current_wrr,
            "accepted_notifs": self.accepted_notifs,
            "max_renege_notifs": self.max_renege_notifs,
            "s_hat": round(self.ETA.s_hat, 1) if self.ETA.s_hat is not None else None,
            "jitter": round(self.ETA.jitter, 1),
            "arrival_rate": round(self.cached_arrival_rate or 0.0, 4),
            "service_queue": [self._token_dict(t) for t in self.service_queue],
            "grace_queue": [self._token_dict(t) for t in self.grace_queue],
            "queues": [[self._token_dict(t) for t in q.queue] for q in self.queues],
        }

    # -- TOKEN MODIFICATION --
    def set_token_ready(self, id:int, queuer_tier:int, confirm_code: str|None, force:bool = False):
        token: Token = self.queues[queuer_tier].get_token(id)

        if(not force and (token.confirm_code == None or token.confirm_code != confirm_code)):
            raise ValueError("Invalid Confirmation Code")

        token.renege_status = "READY"
        token.confirm_code = None
        self.accepted_notifs += 1

        self.promote_to_service()
        self.update_eta_tokens()
        self.queue_changed.emit()
    
    # -- DANGER (USE WITH CAUTION) --
    def clear_history(self):
        #self.clearQueue()
        db.wipe_database()
