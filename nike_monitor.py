import json
import os
import sys
import requests
from bs4 import BeautifulSoup

PRODUCT_URL = "https://www.nike.com/t/lunar-force-1-mens-winterized-duckboots-pE1lITj4/DZ5320-002"
TARGET_SIZES = ["9"]  # Change back to ["13", "14"] 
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
        print("ERROR: DISCORD_WEBHOOK_URL secret is empty or missing!")
        return

    resp = requests.post(DISCORD_WEBHOOK_URL, json={"content": message}, timeout=15)
    resp.raise_for_status()
    print("Discord webhook notification sent successfully.")


def check_stock():
    response = requests.get(PRODUCT_URL, headers=HEADERS, timeout=15)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    next_data_script = soup.find("script", id="__NEXT_DATA__")
    if not next_data_script or not next_data_script.string:
        print("Could not locate __NEXT_DATA__ (possible bot block or layout change).")
        return []

    data = json.loads(next_data_script.string)

    id_to_size = {}
    id_to_available = {}
    direct_stock = {}

    def walk(obj):
        if isinstance(obj, dict):
            size = str(obj.get("nikeSize") or obj.get("localizedSize") or "").strip()
            gtin = str(obj.get("gtin") or "").strip()
            sku_id = str(obj.get("skuId") or obj.get("id") or "").strip()
            avail = obj.get("available")

            # Map GTIN / SKU ID -> size
            if size:
                if gtin:
                    id_to_size[gtin] = size
                if sku_id:
                    id_to_size[sku_id] = size

            # Map GTIN / SKU ID -> availability boolean
            if isinstance(avail, bool):
                if gtin:
                    id_to_available[gtin] = avail
                if sku_id:
                    id_to_available[sku_id] = avail
                if size:
                    direct_stock[size] = avail

            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)

    # Combine mapped IDs with any direct matches
    size_status = dict(direct_stock)
    for key, size in id_to_size.items():
        if key in id_to_available:
            size_status[size] = id_to_available[key]

    print(f"Parsed size map from Nike: {size_status}")

    available_targets = [
        s for s in TARGET_SIZES if size_status.get(s) is True
    ]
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
