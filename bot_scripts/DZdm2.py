import os
import requests
import time
import random
import argparse
from typing import Optional, Tuple

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

BASE_TARGET_URL = "https://pl.datezone.com/userpanel/messages/conversations"
STRICT_SINGLE_TAB = True
KEEP_BROWSER_OPEN = True

def load_message(message_file: str) -> Optional[str]:
    file_path = f"funell/{message_file}"
    if not os.path.exists(file_path):
        print(f"[ERROR] Brak pliku {file_path}!")
        return None
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
            if not lines: return None
            return random.choice(lines)
    except Exception as e:
        print(f"[ERROR] Błąd wczytywania {file_path}: {e}")
        return None

def get_blacklist_filename(profile_id: str) -> str:
    return f"messages/{profile_id}_adspower_convo.txt"

def load_blacklist(profile_id: str) -> set:
    filename = get_blacklist_filename(profile_id)
    if not os.path.exists(filename):
        with open(filename, "w", encoding="utf-8") as f: pass
        return set()
    with open(filename, "r", encoding="utf-8") as f:
        processed = set(line.strip() for line in f if line.strip())
    return processed

def save_to_blacklist(profile_id: str, convo_id: str):
    filename = get_blacklist_filename(profile_id)
    with open(filename, "a", encoding="utf-8") as f:
        f.write(f"{convo_id}\n")

def prepare_browser(profile_id: str, api_url: str):
    print(f"[INFO] Uruchamiam profil {profile_id}")
    start_url = f"{api_url}/api/v1/browser/start?user_id={profile_id}"
    try:
        response = requests.get(start_url).json()
        if response.get("code") != 0:
            print(f"[ERROR] Nie można uruchomić przeglądarki: {response.get('msg')}")
            return None
    except Exception as e:
        print(f"[ERROR] Błąd połączenia z AdsPower API: {e}")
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

def close_browser(profile_id: str, api_url: str):
    print(f"[INFO] Zamykam profil {profile_id} na Adspower")
    stop_url = f"{api_url}/api/v1/browser/stop?user_id={profile_id}"
    try: requests.get(stop_url)
    except Exception: pass

def ensure_single_tab(driver, target_url: Optional[str] = None):
    if not STRICT_SINGLE_TAB: return
    try:
        handles = driver.window_handles
        if not handles: return
        target_handle = None
        if target_url:
            for h in handles:
                try:
                    driver.switch_to.window(h)
                    if driver.current_url == target_url:
                        target_handle = h
                        break
                except Exception: continue
        if target_handle:
            for h in list(handles):
                if h != target_handle:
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
            try:
                if driver.current_url != target_url: driver.get(target_url)
            except Exception: pass
    except Exception: pass

def process_single_page(driver, profile_id: str, blacklist: set, page_num: int, message_file: str) -> Tuple[int, int]:
    url = BASE_TARGET_URL if page_num == 1 else f"{BASE_TARGET_URL}/{page_num}"
    print(f"\n[INFO] Skanuję stronę {page_num}: {url}")
    driver.get(url)
    time.sleep(3)
    ensure_single_tab(driver, url)

    if "/login" in driver.current_url or "/signin" in driver.current_url:
        print("[ERROR] Profil nie jest zalogowany! Zatrzymuję zadanie.")
        return -1, 0

    for _ in range(4):
        driver.execute_script("window.scrollBy(0, document.body.scrollHeight);")
        time.sleep(1.0)

    links = driver.find_elements(By.CSS_SELECTOR, "a[href*='/userpanel/messages/show/']")
    hrefs = []
    for link in links:
        try:
            href = link.get_attribute("href")
            if href and href not in hrefs: hrefs.append(href)
        except Exception: pass

    print(f"[INFO] Na stronie {page_num} znaleziono {len(hrefs)} konwersacji.")
    if len(hrefs) == 0: return 0, 0

    new_messages_sent = 0
    for href in hrefs:
        convo_id = href.split('/')[-1]
        if convo_id in blacklist: continue

        print(f"[INFO] ---> Znaleziono NOWĄ konwersację: {convo_id}")
        msg = load_message(message_file)
        if not msg:
            print("[ERROR] Przerwano wysyłanie z powodu braku wiadomości.")
            return -1, len(hrefs)

        try:
            driver.get(href)
            time.sleep(1)
            ensure_single_tab(driver, href)

            textarea = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[contenteditable='true']")))
            textarea.click()
            time.sleep(0.2)
            ActionChains(driver).send_keys(msg).perform()
            time.sleep(0.5)
            ActionChains(driver).send_keys(Keys.ENTER).perform()

            print(f"[SUKCES] Wiadomość wysłana do {convo_id}!")
            new_messages_sent += 1
            save_to_blacklist(profile_id, convo_id)
            blacklist.add(convo_id)
            time.sleep(1.5)
        except Exception as e:
            print(f"[ERROR] Błąd podczas wysyłania do {convo_id}: {e}")

    return new_messages_sent, len(hrefs)

def process_existing_conversations(driver, profile_id: str, message_file: str):
    blacklist = load_blacklist(profile_id)
    pass_number = 1
    while True:
        print(f"\n==================================================")
        print(f"[INFO] ROZPOCZYNAM PRZEBIEG SKANOWANIA NR {pass_number}")
        print(f"==================================================")
        total_sent_in_pass = 0
        for page_num in range(1, 11):
            sent, found = process_single_page(driver, profile_id, blacklist, page_num, message_file)
            if sent == -1: return
            total_sent_in_pass += sent
            if found == 0:
                print(f"[INFO] Strona {page_num} jest pusta. Przerywam skanowanie kolejnych stron w tym przebiegu.")
                break
        print(f"\n[INFO] Zakończono przebieg nr {pass_number}. Wysłano w nim {total_sent_in_pass} nowych wiadomości.")
        if total_sent_in_pass == 0:
            print("[INFO] Skrzynka w 100% obsłużona!")
            break
        pass_number += 1
        time.sleep(3)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-id", required=True)
    parser.add_argument("--message-file", required=True)
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args()

    driver = prepare_browser(args.profile_id, args.api_url)
    if driver:
        try: process_existing_conversations(driver, args.profile_id, args.message_file)
        finally:
            if not KEEP_BROWSER_OPEN:
                try: driver.quit()
                except Exception: pass
                close_browser(args.profile_id, args.api_url)

if __name__ == "__main__":
    main()
