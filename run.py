"""Scan all venues once and build the static site into ./site."""
import json, os, shutil
from radar.fundscan import Scanner

os.makedirs("site", exist_ok=True)
snap = Scanner("data").scan()
shutil.copy("data/index.html", "site/index.html")
shutil.copy("data/latest.json", "site/latest.json")
print(json.dumps(snap["status"], indent=1))
