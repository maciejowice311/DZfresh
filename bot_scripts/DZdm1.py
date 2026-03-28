import requests
import time
import random
import argparse
import os
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

MESSAGE_FILES = ["messages/msg1.txt", "messages/msg2.txt", "messages/msg3.txt"]
STRICT_SINGLE_TAB = True
KEEP_BROWSER_OPEN = True

def load_random_messages():
    selected = []
    for file_name in MESSAGE_FILES:
        try:
            with open(file_name, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
                if not lines: raise ValueError(f"{file_name} jest pusty.")
                msg = random.choice(lines)
                selected.append(msg)
        except Exception as e:
            print(f"[ERROR] Nie udało się wczytać {file_name}: {e}")
            selected.append(f"[BŁĄD: brak treści z {file_name}]")
    return selected

def prepare_browser(profile_id, api_url):
    print(f"[INFO] Uruchamiam profil {profile_id}")
    start_url = f"{api_url}/api/v1/browser/start?user_id={profile_id}"
    response = requests.get(start_url).json()
    if response["code"] != 0:
        print(f"[ERROR] Nie można uruchomić przeglądarki: {response['msg']}")
        return None

    chrome_driver_path = response["data"]["webdriver"]
    debugger_address = response["data"]["ws"]["selenium"]

    chrome_options = Options()
    chrome_options.add_experimental_option("debuggerAddress", debugger_address)
    try: chrome_options.page_load_strategy = "eager"
    except Exception: pass

    service = Service(chrome_driver_path)
    driver = webdriver.Chrome(service=service, options=chrome_options)
    try: driver.set_window_size(1440, 900)
    except Exception: pass
    return driver

def close_browser(profile_id, api_url):
    print(f"[INFO] Zamykam profil {profile_id} na Adspower")
    stop_url = f"{api_url}/api/v1/browser/stop?user_id={profile_id}"
    try: requests.get(stop_url)
    except Exception as e: print(f"[ERROR] Nie udało się zamknąć przeglądarki przez API: {e}")

def ensure_single_tab(driver, target_url: str | None = None):
    if not STRICT_SINGLE_TAB: return
    try:
        handles = driver.window_handles
        if not handles: return
        target_handle = None
        if target_url:
            for h in handles:
                try:
                    driver.switch_to.window(h)
                    cur = driver.current_url
                except Exception: continue
                if cur == target_url:
                    target_handle = h
                    break
        if target_handle:
            for h in list(handles):
                if h == target_handle: continue
                try: driver.switch_to.window(h); driver.close()
                except Exception: pass
            driver.switch_to.window(target_handle)
            return
        first = handles[0]
        for h in handles[1:]:
            try: driver.switch_to.window(h); driver.close()
            except Exception: pass
        driver.switch_to.window(first)
        if target_url:
            try: cur = driver.current_url
            except Exception: cur = ""
            if cur != target_url: driver.get(target_url)
    except Exception as e: print(f"[WARN] ensure_single_tab wyjątek: {e}")

def send_messages_on_datezone(driver):
    inbox_url = "https://www.datezone.com/userpanel/messages/new"
    driver.get(inbox_url)
    time.sleep(3)
    ensure_single_tab(driver, inbox_url)

    if "/login" in driver.current_url or "/signin" in driver.current_url:
        print("[ERROR] Profil nie jest zalogowany! Zatrzymuję zadanie dla tego profilu.")
        return

    processed = set()
    refresh_attempt = 0

    while True:
        ensure_single_tab(driver, inbox_url)
        print(f"[INFO] Odswieżenie #{refresh_attempt + 1}")
        try:
            WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, "tr[data-tablerowid]")))
        except Exception: pass

        rows = driver.find_elements(By.CSS_SELECTOR, "tr[data-tablerowid]")
        if not rows:
            if refresh_attempt == 0:
                print("[INFO] Brak konwersacji, odświeżam stronę ostatni raz...")
                refresh_attempt += 1
                driver.refresh()
                time.sleep(5)
                ensure_single_tab(driver, inbox_url)
                continue
            else:
                print("[INFO] Koniec – brak nowych konwersacji.")
                break

        print(f"[INFO] Znaleziono {len(rows)} konwersacji.")
        idx = 0
        just_refreshed = False

        while idx < len(rows):
            if idx > 0 and idx % 5 == 0 and not just_refreshed:
                print(f"[INFO] Odświeżam stronę po {idx} konwersacjach...")
                driver.get(inbox_url)
                time.sleep(3)
                ensure_single_tab(driver, inbox_url)
                try: WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, "tr[data-tablerowid]")))
                except Exception: pass
                rows = driver.find_elements(By.CSS_SELECTOR, "tr[data-tablerowid]")
                just_refreshed = True
                continue
            else: just_refreshed = False

            try:
                rows = driver.find_elements(By.CSS_SELECTOR, "tr[data-tablerowid]")
                if idx >= len(rows): break
                row = rows[idx]
                row_id = row.get_attribute("data-tablerowid")
                if row_id: row_id = row_id.strip()
                else: row_id = str(idx)

                if row_id in processed:
                    idx += 1
                    continue

                print(f"[INFO] Otwieram konwersację #{idx + 1} (ID: {row_id})")
                message_link = row.find_element(By.CSS_SELECTOR, "a[href*='/userpanel/messages/show']")
                href = message_link.get_attribute("href")

                driver.get(href)
                time.sleep(3)
                ensure_single_tab(driver, href)

                messages = load_random_messages()
                for i, msg in enumerate(messages):
                    textarea = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[contenteditable='true']")))
                    textarea.click()
                    time.sleep(0.5)
                    ActionChains(driver).send_keys(msg).perform()
                    time.sleep(1)
                    ActionChains(driver).send_keys(Keys.ENTER).perform()
                    print(f"[INFO] Wiadomość {i + 1}/{len(messages)} wysłana przez ENTER.")
                    if i < len(messages) - 1:
                        delay = random.randint(10, 30)
                        print(f"[INFO] Czekam {delay} sekund...")
                        time.sleep(delay)

                processed.add(row_id)
                print("[INFO] Pauza 5 sekund po ostatniej wiadomości...")
                time.sleep(5)

                driver.get(inbox_url)
                time.sleep(3)
                ensure_single_tab(driver, inbox_url)
                idx += 1
            except Exception as e:
                print(f"[ERROR] Nie udało się przetworzyć konwersacji: {e}")
                try: driver.get(inbox_url); time.sleep(3); ensure_single_tab(driver, inbox_url)
                except Exception: pass
                idx += 1

        refresh_attempt += 1
        driver.get(inbox_url)
        time.sleep(5)
        ensure_single_tab(driver, inbox_url)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-id", required=True)
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args()

    driver = prepare_browser(args.profile_id, args.api_url)
    if driver:
        try: send_messages_on_datezone(driver)
        finally:
            if not KEEP_BROWSER_OPEN:
                try: driver.quit()
                except Exception: pass
                close_browser(args.profile_id, args.api_url)

if __name__ == "__main__":
    main()
