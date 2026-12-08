import os
import sys
from curl_cffi import requests

STYLE_COLOR = "DZ5320-002"
PRODUCT_URL = "https://www.nike.com/t/lunar-force-1-mens-winterized-duckboots-pE1lITj4/DZ5320-002"
TARGET_SIZES = ["9"]  # Change back to ["13", "14"] after testing
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()


def send_discord_alert(available_sizes):
    sizes_str = ", ".join(available_sizes)
    message = (
        f"**Nike Restock Alert**\n"
        f"Lunar Force 1 Duckboots (`{STYLE_COLOR}`) in stock for size(s): **{sizes_str}**\n"
        f"{PRODUCT_URL}"
    )
    print(f"[ALERT] Sizes in stock: {sizes_str}")

    if not DISCORD_WEBHOOK_URL:
        print("ERROR: DISCORD_WEBHOOK_URL secret is empty or missing!")
        sys.exit(1)

    resp = requests.post(
        DISCORD_WEBHOOK_URL,
        json={"content": message},
        impersonate="chrome",
        timeout=15,
    )
    resp.raise_for_status()
    print("Discord webhook notification sent successfully.")


def is_gtin_in_stock(item):
    if item.get("available") is True:
        return True
    level = str(item.get("level") or "").upper()
    if level and level != "OOS":
        return True
    return False


def check_via_nike_api():
    api_url = (
        "https://api.nike.com/product_feed/threads/v2"
        "?filter=marketplace(US)&filter=language(en)&filter=channelId(d9a5bc42-4b9c-4976-858a-f159cf99c647)"
        f"&filter=productInfo.merchProduct.styleColor({STYLE_COLOR})"
    )
    resp = requests.get(api_url, impersonate="chrome", timeout=20)
    print(f"Nike API status: {resp.status_code}")
    resp.raise_for_status()

    data = resp.json()
    size_status = {}

    for obj in data.get("objects", []):
        for info in obj.get("productInfo", []):
            if info.get("merchProduct", {}).get("styleColor") != STYLE_COLOR:
                continue

            skus = info.get("skus", [])
            avail_list = info.get("availableGtins", [])
            print(f"Raw availableGtins sample: {avail_list[:3]}")

            avail_by_gtin = {}
            for item in avail_list:
                gtin = item.get("gtin")
                if not gtin:
                    continue
                # Mark True if any fulfillment entry for this GTIN is in stock
                if is_gtin_in_stock(item):
                    avail_by_gtin[gtin] = True
                else:
                    avail_by_gtin.setdefault(gtin, False)

            for sku in skus:
                size = str(sku.get("nikeSize") or sku.get("localizedSize") or "").strip()
                gtin = sku.get("gtin")
                if size and gtin:
                    size_status[size] = avail_by_gtin.get(gtin, False)

    return size_status


def main():
    try:
        size_status = check_via_nike_api()
    except Exception as exc:
        print(f"API check error: {exc}")
        sys.exit(1)

    print(f"Parsed size map from Nike: {size_status}")

    available_targets = [
        s for s in TARGET_SIZES if size_status.get(s) is True
    ]

    if available_targets:
        send_discord_alert(available_targets)
    else:
        print(f"No stock for target sizes {TARGET_SIZES}.")


if __name__ == "__main__":
    main()
