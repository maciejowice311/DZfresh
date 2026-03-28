import os
import requests
import time
import random
import argparse
from typing import Optional

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

STRICT_SINGLE_TAB = True
KEEP_BROWSER_OPEN = True
TARGET_URL = "https://pl.datezone.com/userpanel/gallery/add"

def load_random_post() -> Optional[str]:
    posts_file = "posty/posty.txt"
    if not os.path.exists(posts_file):
        print(f"[ERROR] Brak pliku {posts_file}!")
        return None
    try:
        with open(posts_file, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
            if not lines:
                return None
            return random.choice(lines)
    except Exception as e:
        print(f"[ERROR] Błąd wczytywania {posts_file}: {e}")
        return None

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
        except Exception:
            pass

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
    try:
        chrome_options.page_load_strategy = "eager"
    except Exception:
        pass

    service = Service(chrome_driver_path)
    driver = webdriver.Chrome(service=service, options=chrome_options)
    try:
        driver.set_window_size(1440, 900)
    except Exception:
        pass
    return driver

def close_browser(profile_id: str, api_url: str):
    print(f"[INFO] Zamykam profil {profile_id} na Adspower")
    stop_url = f"{api_url}/api/v1/browser/stop?user_id={profile_id}"
    try:
        requests.get(stop_url)
    except Exception:
        pass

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
                except Exception:
                    continue
        if target_handle:
            for h in list(handles):
                if h != target_handle:
                    try:
                        driver.switch_to.window(h)
                        driver.close()
                    except Exception:
                        pass
            driver.switch_to.window(target_handle)
            return
        first = handles[0]
        for h in handles[1:]:
            try:
                driver.switch_to.window(h)
                driver.close()
            except Exception:
                pass
        driver.switch_to.window(first)
        if target_url:
            try:
                if driver.current_url != target_url:
                    driver.get(target_url)
            except Exception:
                pass
    except Exception:
        pass

def add_post(driver):
    post_text = load_random_post()
    if not post_text:
        print("[ERROR] Przerwano dodawanie posta z powodu braku tekstu w posty.txt.")
        return

    print(f"[INFO] Wylosowany post do dodania: '{post_text}'")
    driver.get(TARGET_URL)
    time.sleep(4)
    ensure_single_tab(driver, TARGET_URL)

    if "/login" in driver.current_url or "/signin" in driver.current_url:
        print("[ERROR] Profil nie jest zalogowany! Zatrzymuję zadanie.")
        return

    hide_toasts_and_banners(driver)

    try:
        print("[INFO] Szukam pola do wpisania opisu...")
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div[contenteditable='true']"))
        )
        textareas = driver.find_elements(By.CSS_SELECTOR, "div[contenteditable='true']")
        textarea = None
        for ta in reversed(textareas):
            if ta.is_displayed():
                textarea = ta
                break
        if not textarea:
            textarea = textareas[0]

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", textarea)
        time.sleep(0.5)
        try:
            textarea.click()
        except Exception:
            driver.execute_script("arguments[0].click(); arguments[0].focus();", textarea)

        time.sleep(0.5)
        ActionChains(driver).send_keys(post_text).perform()
        print("[INFO] Tekst posta został wpisany.")
        time.sleep(1)

        print("[INFO] Szukam przycisku 'Dodaj'...")
        add_button = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, "//button[.//span[text()='Dodaj']]"))
        )
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", add_button)
        time.sleep(0.5)
        try:
            add_button.click()
        except Exception:
            driver.execute_script("arguments[0].click();", add_button)

        print("[SUKCES] Przycisk 'Dodaj' kliknięty! Post opublikowany.")
        time.sleep(5)
    except Exception as e:
        print(f"[ERROR] Wystąpił błąd podczas dodawania posta: {e}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-id", required=True)
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args()

    driver = prepare_browser(args.profile_id, args.api_url)
    if driver:
        try:
            add_post(driver)
        finally:
            if not KEEP_BROWSER_OPEN:
                try: driver.quit()
                except Exception: pass
                close_browser(args.profile_id, args.api_url)

if __name__ == "__main__":
    main()
