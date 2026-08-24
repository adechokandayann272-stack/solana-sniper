import threading
import time
import requests
from utils.logger import logger

class BTCMonitor:
    def __init__(self):
        self.price_now = 0
        self.price_1h_ago = 0
        self.price_history = []
        self.lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()
        logger.info("📡 BTC Monitor démarré")

    def _loop(self):
        while True:
            try:
                r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=4)
                if r.status_code == 200:
                    price = float(r.json()["price"])
                    with self.lock:
                        now = time.time()
                        self.price_now = price
                        self.price_history.append((now, price))
                        self.price_history = [p for p in self.price_history if p[0] > now - 7200]
                        old = [p for p in self.price_history if p[0] <= now - 3600]
                        if old:
                            self.price_1h_ago = old[-1][1]
            except Exception:
                pass
            time.sleep(60)

    def get_change_1h(self):
        with self.lock:
            if self.price_1h_ago > 0 and self.price_now > 0:
                return ((self.price_now - self.price_1h_ago) / self.price_1h_ago) * 100
        return 0.0

btc_monitor = BTCMonitor()