import json
import os
import re
import sys
from bs4 import BeautifulSoup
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


def check_via_nike_api():
    """Query Nike's public product feed API directly by styleColor."""
    api_url = (
        "https://api.nike.com/product_feed/threads/v2"
        f"?filter=marketplace(US)&filter=language(en)&filter=channelId(d9a5bc42-4b9c-4976-858a-f159cf99c647)"
        f"&filter=productInfo.merchProduct.styleColor({STYLE_COLOR})"
    )
    resp = requests.get(api_url, impersonate="chrome", timeout=20)
    print(f"Nike API status: {resp.status_code}")
    if resp.status_code != 200:
        return {}

    data = resp.json()
    size_status = {}

    for obj in data.get("objects", []):
        for info in obj.get("productInfo", []):
            if info.get("merchProduct", {}).get("styleColor") != STYLE_COLOR:
                continue

            skus = info.get("skus", [])
            avail_list = info.get("availableGtins", [])
            avail_by_gtin = {
                item["gtin"]: bool(item.get("available"))
                for item in avail_list
                if "gtin" in item
            }

            for sku in skus:
                size = str(sku.get("nikeSize") or sku.get("localizedSize") or "").strip()
                gtin = sku.get("gtin")
                if size and gtin:
                    size_status[size] = avail_by_gtin.get(gtin, False)

    return size_status


def check_via_html():
    """Fallback: scrape embedded JSON from the product webpage."""
    resp = requests.get(PRODUCT_URL, impersonate="chrome", timeout=20)
    print(f"Nike HTML status: {resp.status_code}, length: {len(resp.text)}")
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    blobs = []

    next_script = soup.find("script", id="__NEXT_DATA__")
    if next_script and next_script.string:
        blobs.append(json.loads(next_script.string))

    for script in soup.find_all("script"):
        text = script.string or ""
        if "availableGtins" in text or "nikeSize" in text:
            for match in re.findall(r"(\{.*\"nikeSize\".*\})", text):
                try:
                    blobs.append(json.loads(match))
                except json.JSONDecodeError:
                    pass

    id_to_size = {}
    id_to_avail = {}
    size_status = {}

    def walk(obj):
        if isinstance(obj, dict):
            size = str(obj.get("nikeSize") or obj.get("localizedSize") or "").strip()
            gtin = str(obj.get("gtin") or "").strip()
            avail = obj.get("available")
            if size and gtin:
                id_to_size[gtin] = size
            if isinstance(avail, bool):
                if gtin:
                    id_to_avail[gtin] = avail
                if size:
                    size_status[size] = avail
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for i in obj:
                walk(i)

    for b in blobs:
        walk(b)

    for gtin, size in id_to_size.items():
        if gtin in id_to_avail:
            size_status[size] = id_to_avail[gtin]

    return size_status


def main():
    size_status = {}
    try:
        size_status = check_via_nike_api()
    except Exception as exc:
        print(f"API check error: {exc}")

    if not size_status:
        try:
            size_status = check_via_html()
        except Exception as exc:
            print(f"HTML check error: {exc}")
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
