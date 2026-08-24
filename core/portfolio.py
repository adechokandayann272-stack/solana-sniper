import time
import json
import os
import threading
from config import (
    INITIAL_CAPITAL_USD, MAX_POSITIONS_SIMULTANEOUS,
    MAX_DIAMOND_POSITIONS, COOLDOWN_BETWEEN_BUYS, MIN_CAPITAL_STOP
)
from utils.logger import logger

PORTFOLIO_FILE = "portfolio_state.json"

class Portfolio:
    def __init__(self):
        self.capital_usd = INITIAL_CAPITAL_USD
        self.positions = {}
        self.last_buy_time = 0
        self.trade_history = []
        self.lock = threading.RLock()
        self._load()

    def _load(self):
        if os.path.exists(PORTFOLIO_FILE):
            try:
                with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.capital_usd = data.get("capital_usd", INITIAL_CAPITAL_USD)
                self.positions = data.get("positions", {})
                self.trade_history = data.get("trade_history", [])
                logger.info(f"📂 Portfolio restauré : ${self.capital_usd:.2f} | {len(self.positions)} position(s) ouverte(s)")
            except Exception as e:
                logger.error(f"Erreur chargement portfolio: {e}")

    def save(self):
        with self.lock:
            try:
                with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
                    json.dump({
                        "capital_usd": self.capital_usd,
                        "positions": self.positions,
                        "trade_history": self.trade_history[-100:],
                    }, f, indent=2)
            except Exception as e:
                logger.error(f"Erreur sauvegarde portfolio: {e}")

    def can_buy(self, is_diamond: bool = False) -> tuple:
        with self.lock:
            if self.capital_usd < MIN_CAPITAL_STOP:
                return False, f"Capital trop faible (${self.capital_usd:.2f})"
            if len(self.positions) >= MAX_POSITIONS_SIMULTANEOUS:
                return False, "Nombre max de positions atteint (3)"
            if is_diamond:
                diamond_count = sum(1 for p in self.positions.values() if p.get("is_diamond"))
                if diamond_count >= MAX_DIAMOND_POSITIONS:
                    return False, "Position Diamond déjà active"
            if time.time() - self.last_buy_time < COOLDOWN_BETWEEN_BUYS:
                remaining = COOLDOWN_BETWEEN_BUYS - (time.time() - self.last_buy_time)
                return False, f"Cooldown d'achat ({remaining:.0f}s restantes)"
            return True, "OK"

    def open_position(self, mint: str, symbol: str, amount_usd: float,
                       entry_price: float, score: int, is_diamond: bool, tokens_bought: float):
        with self.lock:
            self.positions[mint] = {
                "mint": mint,
                "symbol": symbol,
                "amount_usd": amount_usd,
                "entry_price": entry_price,
                "entry_time": time.time(),
                "score": score,
                "is_diamond": is_diamond,
                "tokens_bought": tokens_bought,
                "tokens_remaining": tokens_bought,
                "sold_levels": [],
            }
            self.capital_usd -= amount_usd
            self.last_buy_time = time.time()
            self.save()
            logger.info(f"🟢 [ACHAT EFFECTUÉ] {symbol} | Montant: ${amount_usd:.2f} | Score: {score} | Diamond: {is_diamond}")

    def close_position_partial(self, mint: str, tokens_sold: float, sold_usd: float, level_pct: int):
        with self.lock:
            if mint not in self.positions:
                return
            pos = self.positions[mint]
            pos["tokens_remaining"] -= tokens_sold
            pos["sold_levels"].append(level_pct)
            self.capital_usd += sold_usd
            logger.info(f"💵 [TP PARTIEL] {pos['symbol']} @ +{level_pct}% | Gain: +${sold_usd:.2f} | Nouveau Capital: ${self.capital_usd:.2f}")

            if pos["tokens_remaining"] <= 0.0001:
                self.close_position(mint, sold_usd)
            else:
                self.save()

    def close_position(self, mint: str, final_usd: float = 0):
        with self.lock:
            if mint not in self.positions:
                return
            pos = self.positions[mint]
            pnl = final_usd - pos["amount_usd"]
            pnl_pct = (pnl / pos["amount_usd"]) * 100 if pos["amount_usd"] > 0 else 0
            
            self.trade_history.append({
                "symbol": pos["symbol"],
                "mint": mint,
                "amount": pos["amount_usd"],
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "closed_at": time.time(),
            })
            del self.positions[mint]
            self.save()
            emoji = "🟢" if pnl >= 0 else "🔴"
            logger.info(f"{emoji} [POSITION FERMÉE] {pos['symbol']} | PnL: ${pnl:+.2f} ({pnl_pct:+.1f}%) | Capital Actuel: ${self.capital_usd:.2f}")

    def get_open_positions(self):
        with self.lock:
            return dict(self.positions)

portfolio = Portfolio()