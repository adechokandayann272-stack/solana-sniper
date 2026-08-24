from config import POSITION_SIZING_NORMAL, POSITION_SIZING_DIAMOND

def calculate_position_size(capital_usd: float, score: int, is_diamond: bool = False) -> float:
    sizing = POSITION_SIZING_DIAMOND if is_diamond else POSITION_SIZING_NORMAL
    pct = 0.0
    for threshold in sorted(sizing.keys(), reverse=True):
        if score >= threshold:
            pct = sizing[threshold]
            break
    return round(capital_usd * pct, 4)