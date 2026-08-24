import requests
from config import DEXSCREENER_API
from utils.logger import logger

session = requests.Session()
IPFS_GATEWAYS = (
    "https://ipfs.io/ipfs/",
    "https://cloudflare-ipfs.com/ipfs/",
    "https://gateway.pinata.cloud/ipfs/",
)

def get_token_data(mint: str):
    try:
        r = session.get(f"{DEXSCREENER_API}/{mint}", timeout=4)
        if r.status_code == 200:
            data = r.json()
            pairs = data.get("pairs", [])
            if pairs:
                pair = pairs[0]
                return {
                    "price_usd": float(pair.get("priceUsd", 0) or 0),
                    "market_cap": float(pair.get("marketCap", 0) or pair.get("fdv", 0) or 0),
                    "volume_1h": float(pair.get("volume", {}).get("h1", 0) or 0),
                    "volume_6h": float(pair.get("volume", {}).get("h6", 0) or 0),
                    "volume_24h": float(pair.get("volume", {}).get("h24", 0) or 0),
                    "liquidity_usd": float(pair.get("liquidity", {}).get("usd", 0) or 0),
                    "price_change_1h": float(pair.get("priceChange", {}).get("h1", 0) or 0),
                    "price_change_6h": float(pair.get("priceChange", {}).get("h6", 0) or 0),
                    "created_at": pair.get("pairCreatedAt", 0),
                    "dex_id": pair.get("dexId", ""),
                }
    except Exception as e:
        logger.warning(f"DexScreener fetch error for {mint[:8]}: {e}")
    return None

def fetch_socials_fast(uri: str):
    if not uri:
        return {}
    urls = []
    if uri.startswith("http"):
        urls.append(uri)
    elif uri.startswith("ipfs://"):
        cid = uri[7:]
        urls.extend([g + cid for g in IPFS_GATEWAYS])
    else:
        urls.extend([g + uri for g in IPFS_GATEWAYS])

    for url in urls:
        try:
            r = session.get(url, timeout=2.5)
            if r.status_code == 200:
                meta = r.json()
                return {
                    "twitter": str(meta.get("twitter") or "").strip(),
                    "telegram": str(meta.get("telegram") or "").strip(),
                }
        except Exception:
            continue
    return {}