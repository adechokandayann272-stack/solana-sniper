import time
from config import MAX_CONSECUTIVE_LOSSES, MAX_TOTAL_LOSS_PCT, DAILY_LOSS_PAUSE_HOURS
from utils.logger import logger

class CircuitBreaker:
    def __init__(self, initial_capital):
        self.initial_capital = initial_capital
        self.consecutive_losses = 0
        self.pause_until = 0

    def register_trade(self, pnl_pct: float):
        if pnl_pct < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

    def check(self, current_capital: float, has_diamond_position: bool = False) -> bool:
        if time.time() < self.pause_until:
            return False

        total_loss_pct = ((current_capital - self.initial_capital) / self.initial_capital) * 100

        if total_loss_pct <= MAX_TOTAL_LOSS_PCT:
            if not has_diamond_position:
                self.pause_until = time.time() + DAILY_LOSS_PAUSE_HOURS * 3600
                logger.warning(f"🚨 CIRCUIT BREAKER : Perte totale {total_loss_pct:.1f}% -> Pause {DAILY_LOSS_PAUSE_HOURS}h")
                return False

        if self.consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
            if not has_diamond_position:
                self.pause_until = time.time() + 3600
                logger.warning(f"🚨 CIRCUIT BREAKER : {self.consecutive_losses} pertes consécutives -> Pause 1h")
                self.consecutive_losses = 0
                return False

        return True

circuit_breaker = None