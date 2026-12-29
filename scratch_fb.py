import urllib.request
import re

url = "https://www.facebook.com/share/r/1Q8ZBKtMyt/"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8"
}

req = urllib.request.Request(url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=12) as resp:
        final_url = resp.geturl()
        print("Final URL:", final_url)
        content = resp.read().decode("utf-8", errors="ignore")
        print("Length:", len(content))
        with open("fb_page.html", "w", encoding="utf-8") as f_out:
            f_out.write(content)
        m_title = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE)
        if m_title:
            print("Title:", m_title.group(1))
        for m in re.finditer(r'<meta\s+property=["\']og:(.*?)["\']\s+content=["\'](.*?)["\']', content, re.IGNORECASE):
            print(f"og:{m.group(1)} = {m.group(2)}")
except Exception as e:
    print("Error:", e)
