class Token:

    def __init__(self, user_name: str):
        self.id: int = None
        self.display_id: str = None
        
        self.queue_no: int = None
        self.pos: int = None

        self.user_name = user_name
        self.status = "Waiting"

        
    def join(self, queue_no:int, position: int, main_id: int, display_id: int):
        self.queue_no = queue_no
        self.pos = position
        self.id = main_id
        self.display_id = 'T-' + str(display_id)

        if(self.pos == 0):
            self.status = "In Service"


    def update_pos(self):
        self.pos -= 1
        if(self.pos == 0):
            self.status = "In Service"