import json
import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import requests
import websocket

# Windows sound
try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

from config import (
    DISCORD_WEBHOOK_URL, DISCORD_BUY_WEBHOOK_URL,
    MIN_MC_USD, MAX_MC_USD, TARGET_MULT_WITH_SOCIALS, TARGET_MULT_NO_SOCIALS,
    MIN_MC_NO_SOCIALS, REQUIRE_BOTH_SOCIALS, PRE_MIGRATE_USD, GRADUATION_USD,
    TTL_WITH_SOCIALS, TTL_NO_SOCIALS, MAX_WATCHED, ENABLE_SOUND_ALARM,
    WS_URL, SIMULATION_MODE, INITIAL_CAPITAL_USD, MIGRATION_ENABLED
)

from utils.logger import logger
from utils.api_client import fetch_socials_fast, get_token_data
from monitors.btc_monitor import btc_monitor
from monitors.price_monitor import price_monitor
from core.portfolio import portfolio
from core.strategy_engine import process_buy_signal
from core.migration_monitor import migration_monitor
from risk.circuit_breaker import CircuitBreaker
import risk.circuit_breaker as cb_module

# Initialisation Circuit Breaker
cb_module.circuit_breaker = CircuitBreaker(INITIAL_CAPITAL_USD)

# État interne du scanner
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WATCHLIST_FILE = os.path.join(BASE_DIR, "watchlist.json")

watchlist = {}
state_lock = threading.RLock()
send_lock = threading.Lock()
alarm_lock = threading.Lock()
candidates = queue.Queue(maxsize=2000)
sol_price = 150.0
ws_app = None

executor = ThreadPoolExecutor(max_workers=12, thread_name_prefix="AsyncWorker")
http_session = requests.Session()

# Filet de sécurité anti-déconnexion WS
RECHECK_INTERVAL = 15
RECHECK_BATCH = 25
TOO_LATE_MC_USD = GRADUATION_USD * 2


# ==============================================================================
# GESTION DES NOTIFICATIONS DISCORD (ASYNCHRONE)
# ==============================================================================
def _post_discord(payload, webhook_url):
    if not webhook_url or "discord.com" not in webhook_url:
        return
    try:
        http_session.post(webhook_url, json=payload, timeout=4)
    except Exception:
        pass

def send_discord_status(message):
    executor.submit(_post_discord, {"content": message}, DISCORD_WEBHOOK_URL)
    executor.submit(_post_discord, {"content": message}, DISCORD_BUY_WEBHOOK_URL)

def send_discord_new_token(symbol, start_mc_usd, mint, twitter="", telegram=""):
    pump_url = f"https://pump.fun/{mint}"
    socials_text = f"[Twitter]({twitter}) " if twitter else ""
    socials_text += f"[Telegram]({telegram})" if telegram else ""
    embed = {
        "title": f"👀 [RADAR] Nouveau Token Détecté : {symbol}",
        "url": pump_url,
        "color": 3447003,
        "fields": [
            {"name": "💰 MC Entrée", "value": f"${start_mc_usd:,.0f}", "inline": True},
            {"name": f"🎯 Cible (X{TARGET_MULT_WITH_SOCIALS:.1f})", "value": f"${(start_mc_usd * TARGET_MULT_WITH_SOCIALS):,.0f}", "inline": True},
            {"name": "🌐 Réseaux", "value": socials_text or "Vérifiés", "inline": False},
        ],
        "footer": {"text": "Salon Radar • Surveillance active"},
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    executor.submit(_post_discord, {"embeds": [embed]}, DISCORD_WEBHOOK_URL)

def send_discord_buy_signal(symbol, start_mc_usd, current_mc_usd, mult, mint, has_socials, twitter="", telegram=""):
    pump_url = f"https://pump.fun/{mint}"
    dex_url = f"https://dexscreener.com/solana/{mint}"
    embed = {
        "title": f"🟢 SIGNAL D'ACHAT VALIDÉ : {symbol} (x{mult:.2f}) !",
        "url": pump_url,
        "color": 5763719 if has_socials else 15105570,
        "description": f"**{'💎 PROJET CERTIFIÉ' if has_socials else '🔥 MEME VIRAL'}**\n👉 **Ordre d'achat envoyé instantanément au Sniper.**",
        "fields": [
            {"name": "💰 MC Entrée", "value": f"${start_mc_usd:,.0f}", "inline": True},
            {"name": "🚀 MC Actuel", "value": f"**${current_mc_usd:,.0f}**", "inline": True},
            {"name": "📈 Performance", "value": f"**x{mult:.2f}**", "inline": True},
            {"name": "🔗 Liens", "value": f"[Pump.fun]({pump_url}) | [DexScreener]({dex_url})", "inline": False}
        ],
        "footer": {"text": "🎯 SNIPER V10 • Exécution Instantanée"},
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    executor.submit(_post_discord, {"embeds": [embed]}, DISCORD_BUY_WEBHOOK_URL)

def send_discord_graduation_alert(symbol, final_mc_usd, mint):
    dex_url = f"https://dexscreener.com/solana/{mint}"
    embed = {
        "title": f"🏆 GRADUATION : {symbol} SUR RAYDIUM !",
        "url": dex_url,
        "color": 15844367,
        "fields": [{"name": "💰 MC Final", "value": f"${final_mc_usd:,.0f}", "inline": True}],
        "footer": {"text": "Migration Complète"},
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    executor.submit(_post_discord, {"embeds": [embed]}, DISCORD_BUY_WEBHOOK_URL)


# ==============================================================================
# ALARME SONORE
# ==============================================================================
def play_alarm(series=2):
    if not ENABLE_SOUND_ALARM or not HAS_WINSOUND:
        return
    if not alarm_lock.acquire(blocking=False):
        return

    def _run():
        try:
            for _ in range(series):
                for freq, dur in ((700, 80), (1000, 80), (1400, 120)):
                    winsound.Beep(freq, dur)
                time.sleep(0.08)
        finally:
            alarm_lock.release()

    threading.Thread(target=_run, daemon=True).start()


# ==============================================================================
# WATCHLIST & PRIX SOL
# ==============================================================================
def save_watchlist():
    try:
        with state_lock:
            data = dict(watchlist)
        with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

def load_watchlist():
    global watchlist
    if not os.path.exists(WATCHLIST_FILE):
        return
    try:
        with open(WATCHLIST_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        now = time.time()
        with state_lock:
            for mint, entry in data.items():
                ttl = TTL_WITH_SOCIALS if entry.get("has_socials") else TTL_NO_SOCIALS
                if now - entry.get("ts", 0) <= ttl:
                    watchlist[mint] = entry
    except Exception:
        pass

def sol_price_updater():
    global sol_price
    while True:
        try:
            r = http_session.get("https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd", timeout=4)
            if r.status_code == 200:
                sol_price = float(r.json()["solana"]["usd"])
        except Exception:
            pass
        time.sleep(120)

def get_current_sol_price():
    return sol_price


# ==============================================================================
# SCANNER PUMPPORTAL & ANALYSE
# ==============================================================================
def ws_send(payload):
    if ws_app is not None:
        try:
            with send_lock:
                ws_app.send(json.dumps(payload))
        except Exception:
            pass

def subscribe_tokens(mints):
    m = list(mints)
    for i in range(0, len(m), 50):
        ws_send({"method": "subscribeTokenTrade", "keys": m[i:i + 50]})

def unsubscribe_tokens(mints):
    m = list(mints)
    for i in range(0, len(m), 50):
        ws_send({"method": "unsubscribeTokenTrade", "keys": m[i:i + 50]})

def async_check_socials(mint, uri, symbol, mc_usd):
    socials = fetch_socials_fast(uri)
    tw = socials.get("twitter", "")
    tg = socials.get("telegram", "")
    has_socials = bool(tw and tg) if REQUIRE_BOTH_SOCIALS else bool(tw or tg)

    with state_lock:
        if mint not in watchlist:
            return
        watchlist[mint]["twitter"] = tw
        watchlist[mint]["telegram"] = tg
        watchlist[mint]["has_socials"] = has_socials
        watchlist[mint]["socials_checked"] = True

    if has_socials:
        send_discord_new_token(symbol, mc_usd, mint, twitter=tw, telegram=tg)

def handle_create(data):
    mint = data.get("mint")
    mc_sol = data.get("marketCapSol")
    if not mint or mc_sol is None:
        return

    mc_usd = mc_sol * sol_price
    if not (MIN_MC_USD <= mc_usd <= MAX_MC_USD):
        return

    symbol = data.get("symbol", "???")
    with state_lock:
        if mint in watchlist or len(watchlist) >= MAX_WATCHED:
            return
        watchlist[mint] = {
            "symbol": symbol,
            "start_mc_sol": mc_sol,
            "start_mc_usd": mc_usd,
            "twitter": "",
            "telegram": "",
            "has_socials": False,
            "socials_checked": False,
            "pump_alerted": False,
            "ts": time.time(),
        }

    subscribe_tokens([mint])
    logger.info(f"👀 [NOUVEAU TOKEN] {symbol} | MC: ${mc_usd:,.0f}")
    executor.submit(async_check_socials, mint, data.get("uri"), symbol, mc_usd)

def candidate_worker():
    while True:
        data = candidates.get()
        try:
            handle_create(data)
        except Exception:
            pass
        finally:
            candidates.task_done()


# ==============================================================================
# LOGIQUE D'ACHAT CORRIGÉE + FILET DE SÉCURITÉ
# ==============================================================================
def _buy_eligible(entry, current_mc_usd, mc_sol):
    if entry.get("pump_alerted", False):
        return False
    has_soc = entry.get("has_socials", False)
    socials_checked = entry.get("socials_checked", False)
    start_mc_sol = entry.get("start_mc_sol") or 1
    if socials_checked and has_soc:
        return mc_sol >= start_mc_sol * TARGET_MULT_WITH_SOCIALS
    if socials_checked and not has_soc:
        return mc_sol >= start_mc_sol * TARGET_MULT_NO_SOCIALS or current_mc_usd >= MIN_MC_NO_SOCIALS
    return current_mc_usd >= MIN_MC_NO_SOCIALS

def _fire_buy_signal(info, mint, current_mc_usd):
    mult = current_mc_usd / info["start_mc_usd"] if info["start_mc_usd"] > 0 else 2.0
    logger.info(f"🎯 [SIGNAL ACHAT DÉCLENCHÉ] {info['symbol']} (x{mult:.2f})")
    play_alarm(series=2)

    signal_payload = {
        "mint": mint,
        "symbol": info["symbol"],
        "start_mc": info["start_mc_usd"],
        "current_mc": current_mc_usd,
        "mult": mult,
        "has_twitter": bool(info.get("twitter")),
        "has_telegram": bool(info.get("telegram")),
        "validated_by_master": True,
    }
    executor.submit(process_buy_signal, signal_payload, sol_price)

    send_discord_buy_signal(
        symbol=info['symbol'],
        start_mc_usd=info['start_mc_usd'],
        current_mc_usd=current_mc_usd,
        mult=mult,
        mint=mint,
        has_socials=info.get('has_socials', False),
        twitter=info.get('twitter', ''),
        telegram=info.get('telegram', '')
    )

def handle_trade(data):
    mint = data.get("mint")
    mc_sol = data.get("marketCapSol")
    tx_type = data.get("txType")

    if not mint or mc_sol is None:
        return

    current_mc_usd = mc_sol * sol_price
    to_alert_buy = False
    to_alert_grad = False
    info = None

    with state_lock:
        entry = watchlist.get(mint)
        if entry is None:
            return

        if not entry.get("has_socials", False) and current_mc_usd >= 12000:
            entry["ts"] = time.time()

        info = dict(entry)

        if tx_type != "complete" and _buy_eligible(entry, current_mc_usd, mc_sol):
            entry["pump_alerted"] = True
            to_alert_buy = True

        if tx_type == "complete" or (current_mc_usd >= TOO_LATE_MC_USD and not to_alert_buy):
            to_alert_grad = True
            watchlist.pop(mint, None)

    if to_alert_grad:
        unsubscribe_tokens([mint])
        logger.info(f"🏆 [GRADUATION] {info['symbol']} sur Raydium")
        play_alarm(series=3)
        send_discord_graduation_alert(info['symbol'], current_mc_usd, mint)
        # 🌉 EXPLOITER LA MIGRATION : si pas déjà acheté, on le suit post-listing
        if MIGRATION_ENABLED:
            migration_monitor.track(mint, info)
        return

    if to_alert_buy:
        _fire_buy_signal(info, mint, current_mc_usd)

def evaluate_watchlist_price(mint, current_mc_usd):
    with state_lock:
        entry = watchlist.get(mint)
        if entry is None or entry.get("pump_alerted"):
            return
        mc_sol = current_mc_usd / (sol_price or 150.0)
        if not entry.get("has_socials", False) and current_mc_usd >= 12000:
            entry["ts"] = time.time()
        if not _buy_eligible(entry, current_mc_usd, mc_sol):
            return
        entry["pump_alerted"] = True
        info = dict(entry)
    _fire_buy_signal(info, mint, current_mc_usd)

def recheck_from_dexscreener():
    now = time.time()
    with state_lock:
        batch = [
            (mint, entry) for mint, entry in list(watchlist.items())
            if not entry.get("pump_alerted", False)
            and now - entry.get("ts", 0) <= (TTL_WITH_SOCIALS if entry.get("has_socials") else TTL_NO_SOCIALS)
        ]
    for mint, _ in batch[:RECHECK_BATCH]:
        try:
            data = get_token_data(mint)
            if not data:
                continue
            mc = data.get("market_cap") or 0
            if mc <= 0:
                continue
            evaluate_watchlist_price(mint, mc)
        except Exception:
            pass
        time.sleep(0.05)

def recheck_loop():
    while True:
        time.sleep(RECHECK_INTERVAL)
        try:
            recheck_from_dexscreener()
        except Exception:
            pass


# ==============================================================================
# PRUNER
# ==============================================================================
def pruner():
    while True:
        time.sleep(15)
        now = time.time()
        expired = []
        with state_lock:
            for mint, entry in list(watchlist.items()):
                ttl = TTL_WITH_SOCIALS if entry.get("has_socials") else TTL_NO_SOCIALS
                if now - entry["ts"] > ttl:
                    expired.append(mint)
                    del watchlist[mint]
        if expired:
            unsubscribe_tokens(expired)


# ==============================================================================
# CALLBACKS WEBSOCKET
# ==============================================================================
def on_message(ws, message):
    try:
        data = json.loads(message)
    except Exception:
        return
    tx = data.get("txType")
    if tx == "create":
        try:
            candidates.put_nowait(data)
        except queue.Full:
            pass
    elif tx in ("buy", "sell", "complete"):
        try:
            handle_trade(data)
        except Exception:
            pass

def on_open(ws):
    global ws_app
    ws_app = ws
    logger.info("🔌 Connecté au flux WebSocket PumpPortal")
    send_discord_status("🟢 **Sniper V10 Connecté & Prêt !**")
    ws_send({"method": "subscribeNewToken"})
    with state_lock:
        mints = list(watchlist.keys())
    if mints:
        subscribe_tokens(mints)

def on_error(ws, error):
    logger.warning(f"WS Error: {error}")

def on_close(ws, code, msg):
    global ws_app
    ws_app = None
    logger.warning("🔌 Déconnexion WebSocket. Reconnexion...")


# ==============================================================================
# POINT D'ENTRÉE PRINCIPAL
# ==============================================================================
if __name__ == "__main__":
    logger.info("╔═══════════════════════════════════════════════════╗")
    logger.info("║  🚀 SOLANA SNIPER BOT V10 - ZERO-LATENCY DIRECT  ║")
    logger.info("╚═══════════════════════════════════════════════════╝")
    logger.info(f"Mode: {'⚡ SIMULATION (Paper Trading)' if SIMULATION_MODE else '⚠️ LIVE TRADING RÉEL ⚠️'}")
    logger.info(f"Capital Actuel: ${portfolio.capital_usd:.2f}")

    load_watchlist()

    # Démarrage des threads de fond
    threading.Thread(target=sol_price_updater, daemon=True).start()
    threading.Thread(target=pruner, daemon=True).start()
    threading.Thread(target=recheck_loop, daemon=True).start()
    migration_monitor.start(get_current_sol_price)
    btc_monitor.start()
    price_monitor.start(get_current_sol_price)

    for _ in range(4):
        threading.Thread(target=candidate_worker, daemon=True).start()

    backoff = 2
    while True:
        try:
            app = websocket.WebSocketApp(
                WS_URL,
                on_message=on_message,
                on_open=on_open,
                on_error=on_error,
                on_close=on_close,
            )
            app.run_forever(ping_interval=20, ping_timeout=10)
            backoff = 2
        except KeyboardInterrupt:
            logger.info("Arrêt demandé par l'utilisateur.")
            save_watchlist()
            portfolio.save()
            migration_monitor.stop()
            break
        except Exception as e:
            logger.error(f"Erreur boucle WebSocket: {e}")

        time.sleep(backoff)
        backoff = min(backoff * 2, 30)