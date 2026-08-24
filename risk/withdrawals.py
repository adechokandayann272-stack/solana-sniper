from config import WITHDRAWAL_LEVELS
from utils.logger import logger

class WithdrawalManager:
    def __init__(self):
        self.withdrawn_levels = set()
        self.total_withdrawn = 0.0

    def check_and_withdraw(self, capital_usd: float) -> float:
        to_withdraw = 0.0
        for level, amount in WITHDRAWAL_LEVELS:
            if capital_usd >= level and level not in self.withdrawn_levels:
                to_withdraw += amount
                self.withdrawn_levels.add(level)
                self.total_withdrawn += amount
                logger.info(f"💰 RETRAIT AUTOMATIQUE : ${amount:.2f} sécurisés (palier ${level} atteint)")
        return to_withdraw

withdrawal_manager = WithdrawalManager()