from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import pandas as pd
import time
import re

# =====================================
# CONFIGURATION (EDIT THIS)
# =====================================
TARGET_URL = "https://srmistvdp.edu.in/liquid-portfolio/cse-dr-golda-dilip/"
SCROLL_PAUSE = 2
MAX_SCROLLS = 10

# =====================================
# BROWSER SETUP
# =====================================
options = Options()
options.add_argument("--start-maximized")
options.add_argument("--disable-blink-features=AutomationControlled")

driver = webdriver.Chrome(
    service=Service(ChromeDriverManager().install()),
    options=options
)

driver.get(TARGET_URL)

# =====================================
# HUMAN-LIKE SCROLLING
# =====================================
last_height = driver.execute_script("return document.body.scrollHeight")

for i in range(MAX_SCROLLS):
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(SCROLL_PAUSE)

    new_height = driver.execute_script("return document.body.scrollHeight")
    if new_height == last_height:
        break
    last_height = new_height

# =====================================
# OPTIONAL: CLICK "LOAD MORE" BUTTONS
# =====================================
buttons = driver.find_elements(By.XPATH, "//button")
for btn in buttons:
    try:
        if "load" in btn.text.lower() or "more" in btn.text.lower():
            btn.click()
            time.sleep(2)
    except:
        pass

# =====================================
# GET FINAL RENDERED HTML
# =====================================
html = driver.page_source
driver.quit()

# =====================================
# PARSE HTML
# =====================================
soup = BeautifulSoup(html, "html.parser")
text = soup.get_text(separator=" ")

# =====================================
# EMAIL EXTRACTION (NORMAL + OBFUSCATED)
# =====================================
normal = re.findall(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    text
)

obfuscated = re.findall(
    r'([A-Za-z0-9._%+-]+)\s*(?:\(at\)|AT|\[at\])\s*'
    r'([A-Za-z0-9.-]+)\s*(?:\(dot\)|DOT|\[dot\])\s*'
    r'([A-Za-z]{2,})',
    text,
    flags=re.IGNORECASE
)

decoded = [f"{u}@{d}.{t}" for u, d, t in obfuscated]

# =====================================
# CLEAN + EXPORT
# =====================================
emails = sorted(set(normal + decoded))

df = pd.DataFrame(emails, columns=["Email"])
df.to_excel("BOSS_LEVEL_EMAILS.xlsx", index=False)

print(f"Extracted {len(df)} emails")
print("Saved to BOSS_LEVEL_EMAILS.xlsx")
