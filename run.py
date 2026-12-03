"""Scan all venues once and build the static site into ./site."""
import json, os, shutil
from radar.fundscan import Scanner, VENUES

os.makedirs("site", exist_ok=True)
snap = Scanner("data", venues={k: v for k, v in VENUES.items() if k not in ("Binance", "Bybit")}).scan()   # US runners are geo-blocked there
shutil.copy("data/index.html", "site/index.html")
shutil.copy("data/latest.json", "site/latest.json")
print(json.dumps(snap["status"], indent=1))
