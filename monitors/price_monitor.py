import threading
import time
from core.portfolio import portfolio
from core.trader import sell_token
from core.diamond_scorer import check_diamond_hands
from risk.stop_loss import stop_loss_manager
from risk.withdrawals import withdrawal_manager
from config import SELL_LEVELS_NORMAL_HIGH, SELL_LEVELS_NORMAL_LOW, SELL_LEVELS_DIAMOND
from utils.api_client import get_token_data
from utils.logger import logger

class PriceMonitor:
    def __init__(self):
        self.running = False
        self.sol_price = 150.0

    def start(self, sol_price_getter):
        self.running = True
        self.sol_price_getter = sol_price_getter
        threading.Thread(target=self._loop, daemon=True).start()
        logger.info("📈 Price Monitor démarré (Gestion TP/SL)")

    def _loop(self):
        while self.running:
            sol_price = self.sol_price_getter()
            positions = portfolio.get_open_positions()
            for mint, pos in positions.items():
                try:
                    self._check_position(mint, pos, sol_price)
                except Exception as e:
                    logger.error(f"Erreur PriceMonitor sur {mint[:8]}: {e}")
            
            # Retraits automatiques de profits
            to_withdraw = withdrawal_manager.check_and_withdraw(portfolio.capital_usd)
            if to_withdraw > 0:
                portfolio.capital_usd -= to_withdraw
                portfolio.save()

            time.sleep(4)

    def _check_position(self, mint, pos, sol_price):
        data = get_token_data(mint)
        if not data or data["price_usd"] <= 0:
            return

        current_price = data["price_usd"]
        entry_price = pos["entry_price"]
        pct_change = ((current_price - entry_price) / entry_price) * 100
        is_diamond = pos.get("is_diamond", False)

        # 1. Stop-Loss
        should_exit, reason = stop_loss_manager.should_exit(pos, current_price)
        if should_exit:
            logger.warning(f"🚨 [STOP-LOSS] {pos['symbol']} : {reason} @ {pct_change:+.1f}%")
            result = sell_token(mint, pos["tokens_remaining"], sol_price, is_diamond)
            if result["success"]:
                portfolio.close_position(mint, result["usd_received"])
                stop_loss_manager.cleanup(mint)
            return

        # 2. Take-Profit Paliers
        levels = self._get_sell_levels(pos)
        for level_pct, sell_pct in levels:
            if level_pct in pos["sold_levels"]:
                continue
            if pct_change >= level_pct:
                tokens_to_sell = pos["tokens_bought"] * (sell_pct / 100)
                if tokens_to_sell > pos["tokens_remaining"]:
                    tokens_to_sell = pos["tokens_remaining"]
                
                logger.info(f"🎯 [TAKE-PROFIT] {pos['symbol']} @ +{level_pct}% -> Vente de {sell_pct}%")
                result = sell_token(mint, tokens_to_sell, sol_price, is_diamond)
                if result["success"]:
                    portfolio.close_position_partial(mint, tokens_to_sell, result["usd_received"], level_pct)
                break

        # 3. Upgrade potentiel vers Diamond Hands après 1h
        if not is_diamond:
            age_sec = time.time() - pos["entry_time"]
            if age_sec > 3600:
                is_diamond_now, score = check_diamond_hands(mint, {}, age_sec)
                if is_diamond_now:
                    pos["is_diamond"] = True
                    portfolio.save()
                    logger.info(f"💎 UPGRADE vers DIAMOND HANDS confirmé pour {pos['symbol']}")

    def _get_sell_levels(self, pos):
        if pos.get("is_diamond"):
            return SELL_LEVELS_DIAMOND
        if pos["score"] >= 90:
            return SELL_LEVELS_NORMAL_HIGH
        return SELL_LEVELS_NORMAL_LOW

price_monitor = PriceMonitor()