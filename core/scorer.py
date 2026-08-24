from utils.api_client import get_token_data

def score_token(mint: str, signal_data: dict) -> int:
    data = get_token_data(mint)
    if not data:
        return 0

    score = 0
    mc = data["market_cap"] or signal_data.get("current_mc", 0)

    # 1. Market Cap sain (15 pts)
    if 20_000 <= mc <= 60_000:
        score += 15
    elif 15_000 <= mc <= 80_000:
        score += 10
    elif mc > 100_000:
        score += 3

    # 2. Volume (15 pts)
    vol_1h = data["volume_1h"]
    if vol_1h > 100_000:
        score += 15
    elif vol_1h > 50_000:
        score += 10
    elif vol_1h > 20_000:
        score += 5

    # 3. Ratio Volume / Market Cap (10 pts)
    if mc > 0:
        ratio = vol_1h / mc
        if ratio > 1.5:
            score += 10
        elif ratio > 0.8:
            score += 7
        elif ratio > 0.4:
            score += 4

    # 4. Momentum prix (15 pts)
    change_1h = data["price_change_1h"]
    if 30 <= change_1h <= 150:
        score += 15
    elif 15 <= change_1h < 30:
        score += 10
    elif change_1h > 150:
        score += 5

    # 5. Liquidité (10 pts)
    liq = data["liquidity_usd"]
    if liq > 30_000:
        score += 10
    elif liq > 15_000:
        score += 7
    elif liq > 5_000:
        score += 3

    # 6. Validation Réseaux Sociaux (15 pts)
    if signal_data.get("has_twitter") and signal_data.get("has_telegram"):
        score += 15
    elif signal_data.get("has_twitter") or signal_data.get("has_telegram"):
        score += 8

    # 7. Bonus Validation Bot Maître (10 pts)
    if signal_data.get("validated_by_master"):
        score += 10

    # 8. Bonus Breakout confirmé (10 pts)
    if signal_data.get("mult", 1.0) >= 2.5:
        score += 10

    return min(score, 100)