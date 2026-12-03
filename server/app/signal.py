import asyncio

class Signal:
    def __init__(self):
        self.callback = None

    def connect(self, callback):
        self.callback = callback

    def emit(self):
        if(self.callback):
            asyncio.create_task(self.callback())