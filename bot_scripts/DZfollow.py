import requests
import time
import traceback
import argparse
from typing import List, Optional

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    TimeoutException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.action_chains import ActionChains

URL = ("https://pl.datezone.com/search/poland?age_from=&age_to=&distance=50&drinking=&education=&figure_type=&hair=&height_from=&height_to=&kids=&language_search=&nick=&only=&page=1&preferences=&purpose=32&relationship=&sex=man&sex_couple=&sex_couple_partner=&smoking=&sort=all&who_search=&who_search_age=&zodiac=")

SCROLL_PAUSE = 1.0
STRICT_SINGLE_TAB = True
KEEP_BROWSER_OPEN = True
FOLLOW_DELAY = 1.0

def start_profile(profile_id: str, api_url: str) -> webdriver.Chrome:
    print(f"[INFO] Uruchamiam profil {profile_id}")
    resp = requests.get(f"{api_url}/api/v1/browser/start?user_id={profile_id}").json()
    if resp.get("code") != 0:
        raise RuntimeError(resp.get("msg"))
    chrome_driver_path = resp["data"]["webdriver"]
    debugger_address = resp["data"]["ws"]["selenium"]

    opts = Options()
    opts.add_experimental_option("debuggerAddress", debugger_address)
    try:
        opts.page_load_strategy = "eager"
    except Exception:
        pass

    service = Service(chrome_driver_path)
    driver = webdriver.Chrome(service=service, options=opts)
    driver.set_window_size(1440, 900)
    driver.implicitly_wait(0)
    return driver

def ensure_single_tab(driver, target_url: Optional[str] = None):
    if not STRICT_SINGLE_TAB: return
    try:
        handles = driver.window_handles
        if not handles: return
        first = handles[0]
        for h in handles[1:]:
            try:
                driver.switch_to.window(h); driver.close()
            except Exception: pass
        driver.switch_to.window(first)
        if target_url:
            cur = ""
            try: cur = driver.current_url
            except Exception: pass
            if cur != target_url: driver.get(target_url)
    except Exception: pass

def hide_toasts_and_banners(driver):
    driver.execute_script("""
        const c = document.querySelector('.Toastify__toast-container');
        if (c) { c.style.pointerEvents = 'none'; c.style.opacity = '0'; c.style.display = 'none'; }
        const t = document.querySelectorAll('.Toastify__toast');
        t.forEach(e => { e.style.pointerEvents='none'; e.style.opacity='0'; e.style.display='none'; });
    """)
    for xp in [
        "//button[contains(translate(.,'AKCEPTUJZGADZAMOK','akceptujzgadzamok'),'akcept')]",
        "//button[contains(translate(.,'ZGADZAM','zgadzam'),'zgadz')]",
        "//button[contains(translate(.,'ACCEPTOK','acceptok'),'accept')]",
        "//button[contains(translate(.,'OK','ok'),'ok')]",
    ]:
        try:
            els = driver.find_elements(By.XPATH, xp)
            for e in els:
                if e.is_displayed():
                    driver.execute_script("arguments[0].click();", e)
        except Exception: pass

def wait_loaded(driver):
    WebDriverWait(driver, 20).until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "body")))
    try:
        WebDriverWait(driver, 10).until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#main")))
    except TimeoutException: pass
    time.sleep(0.3)

def is_logged_in(driver) -> bool:
    url = driver.current_url
    if "/login" in url or "/signin" in url: return False
    if driver.find_elements(By.CSS_SELECTOR, "input[type='password']"): return False
    return True

def find_user_cards(driver) -> List:
    xps = ["//section//div[.//button]", "//*[@id='main']//div[.//button]"]
    cards = []
    for xp in xps:
        try: cards.extend([c for c in driver.find_elements(By.XPATH, xp) if c.is_displayed()])
        except Exception: pass
    seen, uniq = set(), []
    for c in cards:
        if c.id not in seen:
            seen.add(c.id); uniq.append(c)
    return uniq

def find_follow_in_card(card) -> Optional[webdriver.remote.webelement.WebElement]:
    try:
        xpath = ".//button[.//span[contains(@class, 'icon-star-regular')]]"
        btns = card.find_elements(By.XPATH, xpath)
        for b in btns:
            if b.is_displayed(): return b
    except Exception: pass
    return None

def hover_then_click(driver, card) -> bool:
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
        time.sleep(0.1)
        ActionChains(driver).move_to_element(card).perform()
        time.sleep(0.05)
    except Exception: pass

    btn = find_follow_in_card(card)
    if not btn: return False

    tries = 0
    while tries < 3:
        tries += 1
        hide_toasts_and_banners(driver)
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            time.sleep(0.05)
            try: btn.click()
            except ElementClickInterceptedException:
                hide_toasts_and_banners(driver)
                try: btn.click()
                except (ElementClickInterceptedException, StaleElementReferenceException):
                    driver.execute_script("arguments[0].click();", btn)
            return True
        except StaleElementReferenceException:
            btn = find_follow_in_card(card)
            if not btn: return False
        except Exception:
            time.sleep(0.05)
    return False

def click_follow_buttons(driver, max_follows: int):
    driver.get(URL)
    ensure_single_tab(driver, URL)
    wait_loaded(driver)

    if not is_logged_in(driver):
        print("[ERROR] Niezalogowany profil — zatrzymuję.")
        return

    total = 0
    no_growth_rounds = 0
    last_height = 0

    while total < max_follows:
        ensure_single_tab(driver)
        hide_toasts_and_banners(driver)
        cards = find_user_cards(driver)

        for card in cards:
            if total >= max_follows: break
            if not find_follow_in_card(card): continue
            ok = hover_then_click(driver, card)
            if ok:
                total += 1
                print(f"[INFO] FOLLOW #{total} wykonany.")
                time.sleep(FOLLOW_DELAY)

        if total >= max_follows: break

        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        print("[INFO] Skroluję w dół, żeby załadować nowe profile...")
        time.sleep(SCROLL_PAUSE)

        new_h = driver.execute_script("return document.body.scrollHeight || document.documentElement.scrollHeight;")
        if new_h <= last_height: no_growth_rounds += 1
        else: no_growth_rounds = 0
        last_height = new_h

        if no_growth_rounds >= 5:
            print("[INFO] Koniec listy / brak nowych elementów – stop.")
            break

    print(f"[INFO] SUMA FOLLOW: {total}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-id", required=True)
    parser.add_argument("--max-follows", type=int, required=True)
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args()

    driver = None
    try:
        driver = start_profile(args.profile_id, args.api_url)
        try:
            click_follow_buttons(driver, args.max_follows)
        except Exception:
            print("[ERROR] Wyjątek w click_follow_buttons:")
            traceback.print_exc()
    finally:
        if not KEEP_BROWSER_OPEN:
            try: driver.quit()
            except Exception: pass
            try: requests.get(f"{args.api_url}/api/v1/browser/stop?user_id={args.profile_id}", timeout=5)
            except Exception: pass

if __name__ == "__main__":
    main()
