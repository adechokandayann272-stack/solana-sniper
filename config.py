import os
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CLÉS & RPC
# ==============================================================================
HELIUS_API_KEY = os.getenv("HELIUS_API_KEY", "")
PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
PUBKEY = os.getenv("PUBKEY", "")

DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
DISCORD_BUY_WEBHOOK_URL = os.getenv("DISCORD_BUY_WEBHOOK_URL", "")

SIMULATION_MODE = os.getenv("SIMULATION_MODE", "true").lower() == "true"

# ==============================================================================
# FILTRES RADAR DU BOT MAÎTRE
# ==============================================================================
MIN_MC_USD = 7000               # Market Cap minimum à la création
MAX_MC_USD = 47500              # Market Cap maximum à la création

# Réglages pour attraper les coins "extraordinaires"
TARGET_MULT_WITH_SOCIALS = 3.0  # avec réseaux : achat à ~1.5x (sous la migration)
TARGET_MULT_NO_SOCIALS  = 6.0   # sans réseaux : achat à ~3x OU plancher
MIN_MC_NO_SOCIALS       = 50000 # plancher pour attraper les x5/x6 des petits coins
REQUIRE_BOTH_SOCIALS = True     # Exiger Twitter ET Telegram

PRE_MIGRATE_USD = 55000         # Seuil pré-migration
GRADUATION_USD = 69000          # Seuil listing Raydium (repère "trop tard" : 2x = 138k)

TTL_WITH_SOCIALS = 90 * 60      # 1 heure
TTL_NO_SOCIALS = 15 * 60         # 8 minutes
MAX_WATCHED = 350

ENABLE_SOUND_ALARM = True
WS_URL = "wss://pumpportal.fun/api/data"

# ==============================================================================
# GESTION DU CAPITAL V10
# ==============================================================================
INITIAL_CAPITAL_USD = 10.0
MIN_CAPITAL_STOP = 2.0          # Arrêt de sécurité sous 2$

# Position sizing Normal
POSITION_SIZING_NORMAL = {
    95: 0.15,   # Conviction max (15%)
    90: 0.10,   # High confidence (10%)
    85: 0.07,   # Bon signal (7%)
    80: 0.05,   # Signal moyen (5%)
}
MIN_SCORE_BUY = 77              # 80 -> 65 pour ouvrir des positions sur les "extraordinaires"

# Position sizing Diamond Hands
POSITION_SIZING_DIAMOND = {
    90: 0.25,   # Legendary (25%)
    80: 0.18,   # Diamond (18%)
}
MIN_SCORE_DIAMOND = 80

MAX_POSITIONS_SIMULTANEOUS = 5  # 3 -> 5 pour laisser de la place aux trades de migration
MAX_DIAMOND_POSITIONS = 1
COOLDOWN_BETWEEN_BUYS = 5 * 60  # 15min -> 5min (les migrations arrivent souvent rapprochées)

# Retraits automatiques
WITHDRAWAL_LEVELS = [
    (20, 6),
    (35, 10),
    (60, 20),
    (100, 30),
    (200, 60),
    (500, 150),
    (1000, 400),
]

# Exécution
NORMAL_SLIPPAGE = 12
NORMAL_JITO_TIP = 0.0008
NORMAL_TIMEOUT = 3

DIAMOND_SLIPPAGE = 20
DIAMOND_JITO_TIP = 0.002
DIAMOND_TIMEOUT = 5

# Stop-loss
STOP_LOSS_NORMAL = [
    {"max_age_sec": 60, "stop_pct": -15},
    {"max_age_sec": 180, "stop_pct": -12},
    {"profit_trigger": 30, "stop_pct": 0},
    {"profit_trigger": 80, "stop_pct": -15, "trailing": True},
    {"profit_trigger": 300, "stop_pct": -25, "trailing": True},
    {"profit_trigger": 900, "stop_pct": -40, "trailing": True},
]

STOP_LOSS_DIAMOND = [
    {"max_age_sec": 1800, "stop_pct": -40},
    {"max_age_sec": 14400, "stop_pct": -35},
    {"profit_trigger": 100, "stop_pct": 0},
    {"profit_trigger": 500, "stop_pct": -30, "trailing": True},
    {"profit_trigger": 2000, "stop_pct": -40, "trailing": True},
    {"profit_trigger": 5000, "stop_pct": -50, "trailing": True},
    {"profit_trigger": 10000, "stop_pct": -60, "trailing": True},
]

# Paliers de Take-Profit
SELL_LEVELS_NORMAL_HIGH = [(80, 30), (300, 20), (900, 20), (2500, 15), (5000, 10), (9900, 5)]
SELL_LEVELS_NORMAL_LOW = [(50, 60), (150, 20), (400, 15), (1000, 5)]
SELL_LEVELS_DIAMOND = [(900, 10), (2500, 10), (5000, 15), (9900, 20), (29900, 20), (99900, 25)]

# Circuit Breakers
MAX_CONSECUTIVE_LOSSES = 5
MAX_TOTAL_LOSS_PCT = -25
DAILY_LOSS_PAUSE_HOURS = 12

DIAMOND_FILTERS = {
    "min_volume_1h": 250_000,
    "min_volume_6h": 1_000_000,
    "min_age_sec": 2 * 3600,
    "btc_correction_threshold": -3.0,
    "min_pump_when_btc_dumps": 10.0,
}

# ==============================================================================
# MIGRATION TRADING (achat post-listing Raydium)
# ==============================================================================
MIGRATION_ENABLED = True

MIGRATION_MIN_VOLUME_1H = 200_000    # volume 1h minimum post-listing
MIGRATION_MIN_LIQUIDITY = 100_000    # liquidité Raydium min
MIGRATION_MIN_PRICE_CHANGE_1H = 30   # momentum 1h min (%)
MIGRATION_MIN_MC_USD = 70_000        # MC min post-migration (juste après graduate)
MIGRATION_MAX_MC_USD = 2_000_000     # MC max (au-delà, trop tard / trop cher)

MIGRATION_MAX_TRACKED = 50           # nb max de tokens post-migration suivis
MIGRATION_TTL_SEC = 4 * 3600         # surveiller 4h après migration

MIGRATION_POSITION_PCT = 0.06        # 6% du capital par trade de migration
MIGRATION_SCORE_MIN = 70             # score min pour acheter post-migration

HELIUS_RPC = f"https://mainnet.helius-rpc.com/?api-key={HELIUS_API_KEY}"
JUPITER_QUOTE_API = "https://quote-api.jup.ag/v6/quote"
JUPITER_SWAP_API = "https://quote-api.jup.ag/v6/swap"
DEXSCREENER_API = "https://api.dexscreener.com/latest/dex/tokens"
SOL_MINT = "So11111111111111111111111111111111111111112"