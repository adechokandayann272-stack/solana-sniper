import time
from config import STOP_LOSS_NORMAL, STOP_LOSS_DIAMOND

class StopLossManager:
    def __init__(self):
        self.positions_state = {}

    def should_exit(self, position: dict, current_price: float) -> tuple:
        mint = position["mint"]
        entry_price = position["entry_price"]
        entry_time = position["entry_time"]
        is_diamond = position.get("is_diamond", False)

        if entry_price <= 0:
            return False, ""

        pct_change = ((current_price - entry_price) / entry_price) * 100
        age_sec = time.time() - entry_time

        state = self.positions_state.setdefault(mint, {"peak_pct": pct_change})
        state["peak_pct"] = max(state["peak_pct"], pct_change)

        rules = STOP_LOSS_DIAMOND if is_diamond else STOP_LOSS_NORMAL

        for rule in rules:
            if "max_age_sec" in rule and age_sec <= rule["max_age_sec"]:
                if pct_change <= rule["stop_pct"]:
                    return True, f"Stop-loss temporel ({rule['stop_pct']}%)"

            if "profit_trigger" in rule and state["peak_pct"] >= rule["profit_trigger"]:
                if rule.get("trailing"):
                    trailing_stop = state["peak_pct"] + rule["stop_pct"]
                    if pct_change <= trailing_stop:
                        return True, f"Trailing stop ({rule['stop_pct']}%) depuis pic +{state['peak_pct']:.0f}%"
                else:
                    if pct_change <= rule["stop_pct"]:
                        return True, "Break-even déclenché"

        return False, ""

    def cleanup(self, mint: str):
        self.positions_state.pop(mint, None)

stop_loss_manager = StopLossManager()