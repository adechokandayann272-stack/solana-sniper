import base64
import requests
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction
from solana.rpc.api import Client
from config import (
    HELIUS_RPC, JUPITER_QUOTE_API, JUPITER_SWAP_API, SOL_MINT,
    PRIVATE_KEY, PUBKEY, SIMULATION_MODE,
    NORMAL_SLIPPAGE, NORMAL_JITO_TIP,
    DIAMOND_SLIPPAGE, DIAMOND_JITO_TIP
)
from utils.logger import logger
from utils.api_client import get_token_data

client = Client(HELIUS_RPC)

def _get_keypair():
    try:
        import base58
        return Keypair.from_bytes(base58.b58decode(PRIVATE_KEY))
    except Exception as e:
        logger.error(f"Erreur décodage clé privée: {e}")
        return None

def buy_token(mint: str, amount_usd: float, sol_price: float, is_diamond: bool = False) -> dict:
    slippage = DIAMOND_SLIPPAGE if is_diamond else NORMAL_SLIPPAGE
    amount_sol = amount_usd / (sol_price or 150.0)
    amount_lamports = int(amount_sol * 1e9)

    if SIMULATION_MODE:
        data = get_token_data(mint)
        price = data["price_usd"] if data and data["price_usd"] > 0 else (amount_usd / 1000)
        tokens = amount_usd / price
        logger.info(f"⚡ [SIMULATION ACHAT] {mint[:8]} : {tokens:,.2f} tokens @ ${price:.8f}")
        return {"success": True, "tokens_bought": tokens, "entry_price": price, "tx_sig": "SIMULATED_TX"}

    try:
        params = {"inputMint": SOL_MINT, "outputMint": mint, "amount": amount_lamports, "slippageBps": slippage * 100}
        r = requests.get(JUPITER_QUOTE_API, params=params, timeout=5)
        if r.status_code != 200:
            return {"success": False}
        quote = r.json()

        tip = DIAMOND_JITO_TIP if is_diamond else NORMAL_JITO_TIP
        swap_payload = {
            "quoteResponse": quote,
            "userPublicKey": PUBKEY,
            "wrapAndUnwrapSol": True,
            "prioritizationFeeLamports": int(tip * 1e9),
        }
        r = requests.post(JUPITER_SWAP_API, json=swap_payload, timeout=8)
        if r.status_code != 200:
            return {"success": False}
        swap_data = r.json()

        kp = _get_keypair()
        raw_tx = base64.b64decode(swap_data["swapTransaction"])
        tx = VersionedTransaction.from_bytes(raw_tx)
        tx.sign([kp])
        result = client.send_raw_transaction(bytes(tx))
        sig = str(result.value)

        tokens_out = int(quote["outAmount"]) / (10 ** quote.get("outputDecimals", 6))
        price = amount_usd / tokens_out if tokens_out > 0 else 0
        return {"success": True, "tokens_bought": tokens_out, "entry_price": price, "tx_sig": sig}
    except Exception as e:
        logger.error(f"Erreur achat Jupiter: {e}")
        return {"success": False}

def sell_token(mint: str, tokens_amount: float, sol_price: float, is_diamond: bool = False) -> dict:
    slippage = DIAMOND_SLIPPAGE if is_diamond else NORMAL_SLIPPAGE

    if SIMULATION_MODE:
        data = get_token_data(mint)
        price = data["price_usd"] if data and data["price_usd"] > 0 else 0.0001
        usd = tokens_amount * price
        logger.info(f"⚡ [SIMULATION VENTE] {mint[:8]} : {tokens_amount:,.2f} tokens = ${usd:.2f}")
        return {"success": True, "usd_received": usd}

    try:
        amount_raw = int(tokens_amount * (10 ** 6))
        params = {"inputMint": mint, "outputMint": SOL_MINT, "amount": amount_raw, "slippageBps": slippage * 100}
        r = requests.get(JUPITER_QUOTE_API, params=params, timeout=5)
        if r.status_code != 200:
            return {"success": False}
        quote = r.json()

        tip = DIAMOND_JITO_TIP if is_diamond else NORMAL_JITO_TIP
        swap_payload = {
            "quoteResponse": quote,
            "userPublicKey": PUBKEY,
            "wrapAndUnwrapSol": True,
            "prioritizationFeeLamports": int(tip * 1e9),
        }
        r = requests.post(JUPITER_SWAP_API, json=swap_payload, timeout=8)
        if r.status_code != 200:
            return {"success": False}
        swap_data = r.json()

        kp = _get_keypair()
        raw_tx = base64.b64decode(swap_data["swapTransaction"])
        tx = VersionedTransaction.from_bytes(raw_tx)
        tx.sign([kp])
        result = client.send_raw_transaction(bytes(tx))
        
        sol_out = int(quote["outAmount"]) / 1e9
        usd_out = sol_out * (sol_price or 150.0)
        return {"success": True, "usd_received": usd_out}
    except Exception as e:
        logger.error(f"Erreur vente Jupiter: {e}")
        return {"success": False}