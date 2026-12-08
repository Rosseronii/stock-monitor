import json
import os
import sys
import requests
from bs4 import BeautifulSoup

PRODUCT_URL = "https://www.nike.com/t/lunar-force-1-mens-winterized-duckboots-pE1lITj4/DZ5320-002"
TARGET_SIZES = ["9", "13", "14"]
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def send_discord_alert(available_sizes):
    sizes_str = ", ".join(available_sizes)
    message = (
        f"**Nike Restock Alert**\n"
        f"Lunar Force 1 Duckboots (`DZ5320-002`) in stock for size(s): **{sizes_str}**\n"
        f"{PRODUCT_URL}"
    )
    print(f"[ALERT] Sizes in stock: {sizes_str}")

    if not DISCORD_WEBHOOK_URL:
        print("DISCORD_WEBHOOK_URL is not set; skipping Discord post.")
        return

    resp = requests.post(DISCORD_WEBHOOK_URL, json={"content": message}, timeout=15)
    resp.raise_for_status()


def check_stock():
    response = requests.get(PRODUCT_URL, headers=HEADERS, timeout=15)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    next_data_script = soup.find("script", id="__NEXT_DATA__")
    if not next_data_script or not next_data_script.string:
        print("Could not locate __NEXT_DATA__ (possible bot block or page change).")
        return []

    data = json.loads(next_data_script.string)
    available_targets = []

    def find_skus(obj):
        if isinstance(obj, dict):
            size = str(obj.get("nikeSize") or obj.get("localizedSize") or "")
            is_available = obj.get("available")

            if size in TARGET_SIZES and is_available is True and size not in available_targets:
                available_targets.append(size)

            for value in obj.values():
                find_skus(value)
        elif isinstance(obj, list):
            for item in obj:
                find_skus(item)

    find_skus(data)
    return available_targets


def main():
    try:
        in_stock = check_stock()
    except requests.RequestException as exc:
        print(f"Request failed: {exc}")
        sys.exit(1)

    if in_stock:
        send_discord_alert(in_stock)
    else:
        print(f"No stock for target sizes {TARGET_SIZES}.")


if __name__ == "__main__":
    main()
