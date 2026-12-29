from playwright.sync_api import sync_playwright
import os

html_path = os.path.abspath('resumo_semanal.html')
url = f"file:///{html_path.replace(os.sep, '/')}"

print(f"Launching Edge on {url}...")

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        headless=True
    )
    page = browser.new_page()
    
    console_logs = []
    errors = []
    
    page.on("console", lambda msg: console_logs.append(f"[{msg.type}] {msg.text}"))
    page.on("pageerror", lambda err: errors.append(f"PAGE_ERROR: {err}"))
    
    page.goto(url)
    page.wait_for_timeout(1000)
    
    print("\n=== ERRORS ===")
    for e in errors:
        print(e)
    print("\n=== CONSOLE LOGS ===")
    for l in console_logs:
        print(l)
        
    browser.close()
