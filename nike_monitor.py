import os
import re
import sys
from curl_cffi import requests
from playwright.sync_api import sync_playwright

STYLE_COLOR = "DZ5320-002"
PRODUCT_URL = "https://www.nike.com/t/lunar-force-1-mens-winterized-duckboots-pE1lITj4/DZ5320-002"
TARGET_SIZES = ["13", "14"]  # Change back to ["13", "14"] once Discord test passes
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
    """Fetch SKUs from product_feed and query deliver/available_gtins/v3 by style color."""
    feed_url = (
        "https://api.nike.com/product_feed/threads/v2"
        "?filter=marketplace(US)&filter=language(en)&filter=channelId(d9a5bc42-4b9c-4976-858a-f159cf99c647)"
        f"&filter=productInfo.merchProduct.styleColor({STYLE_COLOR})"
    )
    resp = requests.get(feed_url, impersonate="chrome", timeout=20)
    if resp.status_code != 200:
        return {}

    data = resp.json()
    gtin_to_size = {}

    for obj in data.get("objects", []):
        for info in obj.get("productInfo", []):
            if info.get("merchProduct", {}).get("styleColor") != STYLE_COLOR:
                continue
            for sku in info.get("skus", []):
                size = str(sku.get("nikeSize") or "").strip()
                gtin = str(sku.get("gtin") or "").strip()
                if size and gtin:
                    gtin_to_size[gtin] = size

    if not gtin_to_size:
        return {}

    # This endpoint filters by style color and merch group, not by a GTIN list
    avail_url = (
        "https://api.nike.com/deliver/available_gtins/v3"
        f"?filter=styleColor({STYLE_COLOR})&filter=merchGroup(US)"
    )
    avail_resp = requests.get(avail_url, impersonate="chrome", timeout=20)
    print(f"Nike available_gtins/v3 status: {avail_resp.status_code}")
    if avail_resp.status_code != 200:
        print(f"Response body: {avail_resp.text[:500]}")
        return {}

    avail_data = avail_resp.json()
    size_status = {size: False for size in gtin_to_size.values()}

    for item in avail_data.get("objects", []):
        gtin = str(item.get("gtin") or "").strip()
        level = str(item.get("level") or "").upper()
        in_stock = item.get("available", True) and level and level != "OOS"
        if gtin in gtin_to_size and in_stock:
            size_status[gtin_to_size[gtin]] = True

    return size_status


def check_via_browser():
    """Render the product page in headless Chromium and read enabled size buttons."""
    print("Falling back to headless browser check...")
    size_status = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()
        response = page.goto(PRODUCT_URL, wait_until="domcontentloaded", timeout=30000)

        # Nike renders each size as a grid item holding an input and a "M 9 / W 10.5" label
        items = page.locator("[data-testid='pdp-grid-selector-item']")
        try:
            items.first.wait_for(state="attached", timeout=15000)
        except Exception:
            status = response.status if response else "none"
            print(f"No size grid. HTTP {status}, page title: {page.title()!r}")
        count = items.count()
        print(f"Found {count} sizes in DOM.")

        for i in range(count):
            item = items.nth(i)
            inp = item.locator("input")
            is_disabled = "disabled" in (item.get_attribute("class") or "") or (
                inp.count() > 0 and inp.first.is_disabled()
            )
            label_text = item.inner_text().strip()

            # Extract Men's size from "M 9 / W 10.5" or "9"
            match = re.search(r"\bM\s*(\d+(?:\.\d+)?)\b", label_text) or re.match(
                r"^(\d+(?:\.\d+)?)$", label_text
            )
            if match:
                size_num = match.group(1)
                size_status[size_num] = not is_disabled

        browser.close()

    return size_status


def main():
    size_status = {}
    try:
        size_status = check_via_nike_api()
    except Exception as exc:
        print(f"API check error: {exc}")

    # If API failed or returned all False, verify with headless browser
    if not any(size_status.values()):
        try:
            browser_status = check_via_browser()
            if browser_status:
                size_status = browser_status
        except Exception as exc:
            print(f"Browser check error: {exc}")
            if not size_status:
                sys.exit(1)

    print(f"Final size map: {size_status}")

    # An empty map means the check itself failed, which is not the same as sold out
    if not size_status:
        print("ERROR: could not read stock from the API or the browser.")
        sys.exit(1)

    available_targets = [
        s for s in TARGET_SIZES if size_status.get(s) is True
    ]

    if available_targets:
        send_discord_alert(available_targets)
    else:
        print(f"No stock for target sizes {TARGET_SIZES}.")


if __name__ == "__main__":
    main()
