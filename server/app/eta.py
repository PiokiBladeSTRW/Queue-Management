class ETA_Handler:
    def __init__(self):
        self.s_hat : int = None
        self.jitter: int = 0
        self.sens: float = 0.2


    def update(self, s_act:int):
        if(self.s_hat == None):
            self.s_hat = s_act
            return

        self.jitter_calc(s_act)
        self.s_hat_calc(s_act)
    
    def eta_calc(self, arrival_rate:int, customers_ahead: int):
        if(not self.s_hat):
            return (None, None)
        
        r = self.preem_time_calc(arrival_rate)
        lower = self.base_wait_calc(customers_ahead)
        upper = self.buffer_wait_calc(lower, customers_ahead, r)

        return (lower, upper)

    def s_hat_calc(self, s_act:int):
        if(not self.s_hat):
            self.s_hat = s_act
            return self.s_hat

        self.s_hat = self.sens * s_act + (1 - self.sens) * self.s_hat
        return self.s_hat

    def jitter_calc(self, s_act:int):
        self.jitter = self.sens* abs(s_act - self.s_hat) + (1-self.sens) * self.jitter
        return self.jitter

    def preem_time_calc(self, arrival_rate:int):
        return min(arrival_rate * self.s_hat, 0.85)

    def base_wait_calc(self, customers_ahead:int):
        return 0.5*self.s_hat + (customers_ahead * self.s_hat)

    def buffer_wait_calc(self, base_wait: int, customers_ahead:int, preem_time:int):
        return (base_wait + (customers_ahead+1)**(1/2)*self.jitter) / (1 - preem_time)