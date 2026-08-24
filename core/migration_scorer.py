import time
from utils.api_client import get_token_data


def score_migration(mint: str, signal_data: dict) -> int:
    """Score (0-100) d'un token APRÈS migration sur Raydium.
    Il faut de la force réelle (volume + liquidité + momentum), pas juste du hype."""
    data = get_token_data(mint)
    if not data:
        return 0

    score = 0
    mc = data["market_cap"] or signal_data.get("current_mc", 0)
    vol_1h = data["volume_1h"]
    liq = data["liquidity_usd"]
    change_1h = data["price_change_1h"]

    # 1. Volume 1h (30 pts)
    if vol_1h > 500_000:
        score += 30
    elif vol_1h > 250_000:
        score += 20
    elif vol_1h > 150_000:
        score += 12
    elif vol_1h > 80_000:
        score += 6

    # 2. Liquidité Raydium (20 pts)
    if liq > 300_000:
        score += 20
    elif liq > 150_000:
        score += 14
    elif liq > 80_000:
        score += 8

    # 3. Momentum 1h (25 pts)
    if 30 <= change_1h <= 150:
        score += 25
    elif 15 <= change_1h < 30:
        score += 18
    elif change_1h > 150:
        score += 12

    # 4. Ratio Volume / Market Cap (15 pts)
    if mc > 0:
        ratio = vol_1h / mc
        if ratio > 1.0:
            score += 15
        elif ratio > 0.5:
            score += 10
        elif ratio > 0.2:
            score += 5

    # 5. Fraîcheur du listing Raydium (10 pts)
    created_ms = data.get("created_at", 0)
    if created_ms:
        age_sec = time.time() - (created_ms / 1000)
        if age_sec < 1800:
            score += 10
        elif age_sec < 3600:
            score += 6
        elif age_sec < 14400:
            score += 3

    return min(score, 100)