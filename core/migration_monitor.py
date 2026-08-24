import json
import os
import threading
import time
import requests
from concurrent.futures import ThreadPoolExecutor

from config import (
    MIGRATION_ENABLED, MIGRATION_MIN_VOLUME_1H, MIGRATION_MIN_LIQUIDITY,
    MIGRATION_MIN_PRICE_CHANGE_1H, MIGRATION_MIN_MC_USD, MIGRATION_MAX_MC_USD,
    MIGRATION_MAX_TRACKED, MIGRATION_TTL_SEC, MIGRATION_SCORE_MIN,
    DISCORD_BUY_WEBHOOK_URL
)
from utils.api_client import get_token_data
from utils.logger import logger
from core.portfolio import portfolio
from core.strategy_engine import process_migration_signal

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACK_FILE = os.path.join(BASE_DIR, "migration_track.json")


class MigrationMonitor:
    def __init__(self):
        self.track = {}
        self.lock = threading.RLock()
        self.running = False
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="MigrationBuy")
        self.sol_price_getter = lambda: 150.0
        self._load()

    def _load(self):
        if not os.path.exists(TRACK_FILE):
            return
        try:
            with open(TRACK_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self.lock:
                self.track = data.get("track", {})
        except Exception:
            pass

    def _save(self):
        try:
            with self.lock:
                data = {"track": self.track}
            with open(TRACK_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def start(self, sol_price_getter=None):
        if not MIGRATION_ENABLED:
            logger.info("⏸️ Migration Trading désactivé (MIGRATION_ENABLED=False)")
            return
        if sol_price_getter:
            self.sol_price_getter = sol_price_getter
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()
        logger.info("🌉 Migration Monitor démarré (achat post-Raydium)")

    def stop(self):
        self.running = False
        self._save()

    def track(self, mint: str, info: dict):
        with self.lock:
            if not MIGRATION_ENABLED:
                return
            if mint in portfolio.get_open_positions():
                return
            if mint in self.track:
                return
            if len(self.track) >= MIGRATION_MAX_TRACKED:
                return
            self.track[mint] = {
                "symbol": info.get("symbol", "???"),
                "start_mc_usd": info.get("start_mc_usd", 0),
                "twitter": info.get("twitter", ""),
                "telegram": info.get("telegram", ""),
                "has_socials": info.get("has_socials", False),
                "migrated_at": time.time(),
                "bought": False,
                "pending": False,
            }
            self._save()
            logger.info(f"🌉 [SUIVI MIGRATION] {info.get('symbol')} ajouté au radar post-listing")

    def mark_bought(self, mint: str):
        with self.lock:
            if mint in self.track:
                self.track[mint]["bought"] = True
                self.track[mint]["pending"] = False
                self._save()

    def _loop(self):
        while self.running:
            try:
                self._check_all()
            except Exception:
                pass
            time.sleep(8)

    def _check_all(self):
        now = time.time()
        with self.lock:
            snapshot = dict(self.track)

        for mint, entry in snapshot.items():
            if now - entry.get("migrated_at", now) > MIGRATION_TTL_SEC:
                with self.lock:
                    self.track.pop(mint, None)
                    self._save()
                continue

            if mint in portfolio.get_open_positions():
                self.mark_bought(mint)
                continue

            if entry.get("bought") or entry.get("pending"):
                continue

            try:
                data = get_token_data(mint)
                if not data:
                    continue
                if self._passes_filters(data):
                    self._try_buy(mint, entry, data)
            except Exception:
                continue

    def _passes_filters(self, data) -> bool:
        mc = data["market_cap"] or 0
        vol = data["volume_1h"]
        liq = data["liquidity_usd"]
        chg = data["price_change_1h"]
        return (
            MIGRATION_MIN_MC_USD <= mc <= MIGRATION_MAX_MC_USD
            and vol >= MIGRATION_MIN_VOLUME_1H
            and liq >= MIGRATION_MIN_LIQUIDITY
            and chg >= MIGRATION_MIN_PRICE_CHANGE_1H
        )

    def _try_buy(self, mint, entry, data):
        mc = data["market_cap"] or 0
        with self.lock:
            # Marque 'pending' pour empêcher une seconde soumission avant le résultat
            entry["pending"] = True
            self._save()
        signal = {
            "mint": mint,
            "symbol": entry.get("symbol", "???"),
            "is_migration": True,
            "current_mc": mc,
            "start_mc": entry.get("start_mc_usd", 0),
            "has_twitter": bool(entry.get("twitter")),
            "has_telegram": bool(entry.get("telegram")),
        }
        logger.info(f"🌉 [CANDIDAT MIGRATION] {entry['symbol']} | MC ${mc:,.0f} | évaluation en cours...")
        sol_price = self.sol_price_getter()
        self.executor.submit(self._execute_buy, mint, signal, sol_price)

    def _execute_buy(self, mint, signal, sol_price):
        try:
            result = process_migration_signal(signal, sol_price)
            if result.get("success"):
                self.mark_bought(mint)
                self._notify_buy(signal, result)
            elif result.get("reason") == "already_open":
                self.mark_bought(mint)
            else:
                # Échec (score insuffisant, circuit breaker, cooldown...)
                # On laisse le token être réévalué plus tard (pending -> False)
                with self.lock:
                    if mint in self.track:
                        self.track[mint]["pending"] = False
                        self._save()
        except Exception as e:
            logger.error(f"Erreur achat migration {signal['symbol']}: {e}")
            with self.lock:
                if mint in self.track:
                    self.track[mint]["pending"] = False
                    self._save()

    def _notify_buy(self, signal, result):
        if not DISCORD_BUY_WEBHOOK_URL or "discord.com" not in DISCORD_BUY_WEBHOOK_URL:
            return
        try:
            embed = {
                "title": f"🌉 ACHAT MIGRATION : {signal['symbol']} sur Raydium !",
                "color": 5763719,
                "fields": [
                    {"name": "💰 MC", "value": f"${signal.get('current_mc', 0):,.0f}", "inline": True},
                    {"name": "💵 Montant", "value": f"${result.get('amount_usd', 0):,.2f}", "inline": True},
                    {"name": "🎯 Score Migration", "value": f"{result.get('score', 0)}/100", "inline": True},
                ],
                "footer": {"text": "🌉 POST-LISTING RAYDIUM • Suivi TP/SL actif"},
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            requests.post(DISCORD_BUY_WEBHOOK_URL, json={"embeds": [embed]}, timeout=4)
        except Exception:
            pass


migration_monitor = MigrationMonitor()