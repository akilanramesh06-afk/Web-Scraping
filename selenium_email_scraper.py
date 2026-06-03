from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import time
import re
import pandas as pd

# ----------------------------------
# Browser setup
# ----------------------------------
options = Options()
options.add_argument("--start-maximized")
options.add_argument("--disable-blink-features=AutomationControlled")

driver = webdriver.Chrome(
    service=Service(ChromeDriverManager().install()),
    options=options
)

# ----------------------------------
# Target URL
# ----------------------------------
url = "https://www.srmist.edu.in/staff-finder/"
driver.get(url)

# ----------------------------------
# Wait for JS to load
# ----------------------------------
time.sleep(5)  # simple wait, reliable for beginners

# ----------------------------------
# Get rendered HTML
# ----------------------------------
html = driver.page_source
driver.quit()

# ----------------------------------
# Parse HTML
# ----------------------------------
soup = BeautifulSoup(html, "html.parser")
text = soup.get_text(separator=" ")

# ----------------------------------
# Extract emails (normal + obfuscated)
# ----------------------------------
normal_emails = re.findall(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    text
)

obfuscated = re.findall(
    r'([A-Za-z0-9._%+-]+)\s*(?:\(at\)|AT)\s*([A-Za-z0-9.-]+)\s*(?:\(dot\)|DOT)\s*([A-Za-z]{2,})',
    text,
    flags=re.IGNORECASE
)

decoded = [f"{u}@{d}.{t}" for u, d, t in obfuscated]

emails = sorted(set(normal_emails + decoded))

# ----------------------------------
# Save to Excel
# ----------------------------------
df = pd.DataFrame(emails, columns=["Email"])
df.to_excel("selenium_real_emails.xlsx", index=False)

print(f"Extracted {len(df)} real emails")
print("Saved to selenium_real_emails.xlsx")
