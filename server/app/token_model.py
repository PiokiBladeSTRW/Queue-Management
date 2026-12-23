class Token:

    def __init__(self, user_name: str):
        self.id: int = None
        self.display_id: str = None
        self.issued_at: int = None
        self.called_at: int = None
        
        self.queue_tier: int = None
        self.pos: int = None

        self.user_name = user_name
        self.status = "Waiting"
        self.renege_status = None

        self.prompt_time :int = None
        self.grace_time: int = None

        self.lower_eta = None
        self.upper_eta = None

        self.confirm_code: str = None
        
    def join(self, queue_tier:int, position: int, main_id: int, display_id: int, issued_at:int):
        self.queue_tier= queue_tier
        self.pos = position
        self.issued_at = issued_at
        self.id = main_id
        self.display_id = 'T-' + str(display_id)


    def update_pos(self):
        self.pos -= 1