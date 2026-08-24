from core.portfolio import portfolio
from core.scorer import score_token
from core.diamond_scorer import check_diamond_hands
from core.migration_scorer import score_migration
from core.trader import buy_token
from risk.position_sizer import calculate_position_size
from config import MIGRATION_SCORE_MIN, MIGRATION_POSITION_PCT
import risk.circuit_breaker as cb_module
from utils.logger import logger

def process_buy_signal(signal: dict, sol_price: float):
    """Exécution directe en mémoire dès validation du bot maître (0 ms de latence)"""
    mint = signal["mint"]
    symbol = signal["symbol"]

    if mint in portfolio.get_open_positions():
        return

    # 1. Vérification Diamond Hands
    is_diamond, diamond_score = check_diamond_hands(mint, signal)

    # 2. Vérification Mode Normal
    normal_score = score_token(mint, signal)

    # 3. Choix de la stratégie
    if is_diamond and diamond_score >= 80:
        score = diamond_score
        use_diamond = True
        logger.info(f"💎 MODE DIAMOND HANDS ACTIVÉ pour {symbol} (Score: {diamond_score}/100)")
    elif normal_score >= 80:
        score = normal_score
        use_diamond = False
        logger.info(f"🎯 MODE NORMAL VALIDÉ pour {symbol} (Score: {normal_score}/100)")
    else:
        logger.info(f"⛔ Signal {symbol} ignoré par la stratégie V10 (Normal: {normal_score}, Diamond: {diamond_score})")
        return

    # 4. Circuit Breakers
    has_diamond_pos = any(p.get("is_diamond") for p in portfolio.get_open_positions().values())
    if not cb_module.circuit_breaker.check(portfolio.capital_usd, has_diamond_pos):
        logger.warning(f"🚫 Circuit Breaker actif : Achat {symbol} annulé.")
        return

    # 5. Vérification Capacité Portefeuille
    can_buy, reason = portfolio.can_buy(use_diamond)
    if not can_buy:
        logger.info(f"⏭️ Achat de {symbol} impossible : {reason}")
        return

    # 6. Calcul de la taille de position
    amount_usd = calculate_position_size(portfolio.capital_usd, score, use_diamond)
    if amount_usd < 0.5:
        return

    # 7. Exécution immédiate
    result = buy_token(mint, amount_usd, sol_price, use_diamond)
    if not result["success"]:
        logger.error(f"❌ Échec de la transaction d'achat pour {symbol}")
        return

    # 8. Sauvegarde de la position
    portfolio.open_position(
        mint=mint,
        symbol=symbol,
        amount_usd=amount_usd,
        entry_price=result["entry_price"],
        score=score,
        is_diamond=use_diamond,
        tokens_bought=result["tokens_bought"]
    )


def process_migration_signal(signal: dict, sol_price: float) -> dict:
    """Achat d'un token APRÈS sa migration sur Raydium (stratégie post-listing).
    Retourne un dict de statut pour que le MigrationMonitor puisse notifier."""
    mint = signal["mint"]
    symbol = signal["symbol"]

    if mint in portfolio.get_open_positions():
        return {"success": False, "reason": "already_open"}

    score = score_migration(mint, signal)
    if score < MIGRATION_SCORE_MIN:
        logger.info(f"⛔ Migration {symbol} ignorée (Score: {score} < {MIGRATION_SCORE_MIN})")
        return {"success": False, "reason": "low_score", "score": score}

    has_diamond_pos = any(p.get("is_diamond") for p in portfolio.get_open_positions().values())
    if not cb_module.circuit_breaker.check(portfolio.capital_usd, has_diamond_pos):
        logger.warning(f"🚫 Circuit Breaker actif : Achat migration {symbol} annulé.")
        return {"success": False, "reason": "circuit_breaker"}

    can_buy, reason = portfolio.can_buy(False)
    if not can_buy:
        logger.info(f"⏭️ Achat migration {symbol} impossible : {reason}")
        return {"success": False, "reason": reason}

    amount_usd = round(portfolio.capital_usd * MIGRATION_POSITION_PCT, 4)
    if amount_usd < 0.5:
        return {"success": False, "reason": "too_small"}

    result = buy_token(mint, amount_usd, sol_price, False)
    if not result["success"]:
        logger.error(f"❌ Échec achat migration pour {symbol}")
        return {"success": False, "reason": "tx_failed"}

    portfolio.open_position(
        mint=mint,
        symbol=symbol,
        amount_usd=amount_usd,
        entry_price=result["entry_price"],
        score=score,
        is_diamond=False,
        tokens_bought=result["tokens_bought"],
    )
    logger.info(f"🌉 [ACHAT MIGRATION EFFECTUÉ] {symbol} | ${amount_usd:.2f} | Score: {score}")
    return {"success": True, "amount_usd": amount_usd, "score": score}