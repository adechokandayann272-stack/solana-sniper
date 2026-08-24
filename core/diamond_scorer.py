import time
from utils.api_client import get_token_data
from monitors.btc_monitor import btc_monitor
from config import DIAMOND_FILTERS

def check_diamond_hands(mint: str, signal_data: dict, position_age_sec: int = 0) -> tuple:
    data = get_token_data(mint)
    if not data:
        return False, 0

    # CONDITIONS STRICTES OBLIGATOIRES
    vol_1h_ok = data["volume_1h"] >= DIAMOND_FILTERS["min_volume_1h"]
    vol_6h_ok = data["volume_6h"] >= DIAMOND_FILTERS["min_volume_6h"]
    if not (vol_1h_ok and vol_6h_ok):
        return False, 0

    created_ms = data.get("created_at", 0)
    age_sec = (time.time() - (created_ms / 1000)) if created_ms else position_age_sec
    if age_sec < DIAMOND_FILTERS["min_age_sec"]:
        return False, 0

    btc_change = btc_monitor.get_change_1h()
    if btc_change <= DIAMOND_FILTERS["btc_correction_threshold"]:
        if data["price_change_1h"] < DIAMOND_FILTERS["min_pump_when_btc_dumps"]:
            return False, 0

    if data["price_change_1h"] <= -15:
        return False, 0

    # SCORING DIAMOND (/100)
    score = 0
    if data["volume_1h"] > 500_000: score += 20
    elif data["volume_1h"] > 250_000: score += 15

    if data["volume_6h"] > 2_000_000: score += 15
    elif data["volume_6h"] > 1_000_000: score += 10

    if data["volume_1h"] > 400_000: score += 20
    elif data["volume_1h"] > 200_000: score += 15

    if btc_change < -3 and data["price_change_1h"] > 10: score += 15
    if data["dex_id"] == "raydium" and data["price_change_6h"] > 0: score += 10
    if data["market_cap"] > 0 and (data["volume_1h"] / data["market_cap"]) > 2: score += 10
    if data["price_change_1h"] > -5: score += 5
    if age_sec > 7200: score += 3
    if data["market_cap"] > 0 and (data["volume_1h"] / data["market_cap"]) > 1.5: score += 2

    is_diamond = score >= 80
    return is_diamond, min(score, 100)