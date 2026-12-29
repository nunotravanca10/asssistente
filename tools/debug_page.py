from playwright.sync_api import sync_playwright
import os

html_path = os.path.abspath('resumo_semanal.html')
url = f"file:///{html_path.replace(os.sep, '/')}"

print(f"Loading {url}...")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    
    console_logs = []
    page.on("console", lambda msg: console_logs.append(f"[{msg.type}] {msg.text}"))
    page.on("pageerror", lambda err: console_logs.append(f"[PAGE_ERROR] {err}"))
    
    page.goto(url)
    page.wait_for_timeout(2000)
    
    print("\n--- CONSOLE LOGS & ERRORS ---")
    for log in console_logs:
        print(log)
    print("-----------------------------\n")
    
    # Test clicking a tab
    print("Testing click on #btn-tab-emails...")
    try:
        page.click("#btn-tab-emails")
        page.wait_for_timeout(500)
        emails_active = page.eval_on_selector("#tab-emails", "el => el.classList.contains('active')")
        print(f"Tab emails active after click: {emails_active}")
    except Exception as e:
        print(f"Error clicking tab: {e}")
        
    browser.close()
