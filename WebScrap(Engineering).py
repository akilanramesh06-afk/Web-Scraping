from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup
import pandas as pd
import re
import time
import os

# ============================================================
#   ONLY CHANGE THIS URL
# ============================================================
TARGET_URL = "https://www.ntu.edu.sg/nie/about-us/academic-departments"

# ============================================================
#   CHROMEDRIVER PATH
# ============================================================
CHROMEDRIVER_PATH = r"C:\Users\akila\Downloads\chromedriver-win64\chromedriver-win64\chromedriver.exe"

# ============================================================
#   ENGINEERING KEYWORDS
# ============================================================
ENGINEERING_KEYWORDS = [
    "engineering", "engineer", "technology", "technical",
    "electrical", "mechanical", "civil", "chemical",
    "computer", "computing", "software", "information technology",
    "electronics", "telecommunication", "aerospace", "structural",
    "environmental", "biomedical", "industrial", "materials",
    "petroleum", "robotics", "automation", "artificial intelligence",
    "data science", "cybersecurity", "network", "embedded"
]

# ============================================================
#   SETTINGS
# ============================================================
OUTPUT_FILE  = "engineering_emails.csv"
MAX_PAGES    = 500
TARGET_COUNT = 100000
# ============================================================

BASE_URL    = TARGET_URL.split("?")[0]
all_emails  = set()
all_records = []

# -------------------------------------------------------
# LOAD EXISTING EMAILS FROM CSV TO AVOID DUPLICATES
# -------------------------------------------------------
if os.path.exists(OUTPUT_FILE):
    try:
        existing_df = pd.read_csv(OUTPUT_FILE)
        for email in existing_df["Email"].dropna().tolist():
            all_emails.add(email.lower().strip())
        print(f"📂 Loaded {len(all_emails):,} existing emails from {OUTPUT_FILE}")
        print(f"   New emails from this run will be appended.\n")
    except Exception as e:
        print(f"⚠ Could not load existing CSV: {e}\n")
else:
    print(f"📄 No existing CSV found — a new file will be created: {OUTPUT_FILE}\n")

# --- Setup Chrome ---
options = Options()
options.add_argument("--headless")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--disable-gpu")
options.add_argument("--window-size=1920,1080")
options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/145.0.0.0 Safari/537.36")
driver = webdriver.Chrome(service=Service(CHROMEDRIVER_PATH), options=options)

# -------------------------------------------------------
# HELPERS
# -------------------------------------------------------

def is_engineering(name):
    """Check if faculty/department matches engineering keywords."""
    name_lower = name.lower()
    return any(keyword in name_lower for keyword in ENGINEERING_KEYWORDS)

def safe_get(driver, url, retries=5, delay=10):
    """Load URL with retry logic for internet drops."""
    for attempt in range(1, retries + 1):
        try:
            driver.get(url)
            return True
        except Exception as e:
            if "ERR_INTERNET_DISCONNECTED" in str(e) or "WebDriverException" in str(type(e).__name__):
                print(f"  ⚠ Internet disconnected. Retrying {attempt}/{retries} in {delay}s...")
                time.sleep(delay)
            else:
                print(f"  ⚠ Error loading {url}: {e}")
                return False
    print(f"  ✖ Failed after {retries} attempts: {url}")
    return False

def wait_for_page(driver, timeout=15):
    """Wait for page to load."""
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        time.sleep(2)
    except:
        pass

def get_page_title_and_heading(html, url):
    """
    Extract proper faculty and department names from page
    using title tag, h1, h2, h3 instead of URL parts.
    """
    soup = BeautifulSoup(html, "html.parser")

    # Try page <title>
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    # Try h1
    h1 = ""
    if soup.find("h1"):
        h1 = soup.find("h1").get_text(strip=True)

    # Try h2
    h2 = ""
    if soup.find("h2"):
        h2 = soup.find("h2").get_text(strip=True)

    # Try h3
    h3 = ""
    if soup.find("h3"):
        h3 = soup.find("h3").get_text(strip=True)

    # Use best available heading as faculty name
    faculty = h1 or h2 or title or "Unknown Faculty"

    # Use h2/h3 as department if different from faculty
    if h2 and h2 != faculty:
        department = h2
    elif h3 and h3 != faculty:
        department = h3
    else:
        # Fall back to last meaningful URL segment
        parts = [p for p in url.rstrip("/").split("/") if p and not p.startswith("http")]
        department = parts[-1].replace("-", " ").replace("_", " ").title() if parts else "Unknown Department"

    # Clean up — remove site name suffix from title (e.g. "Staff | NUS")
    if "|" in faculty:
        faculty = faculty.split("|")[0].strip()
    if "-" in faculty and len(faculty.split("-")) == 2:
        faculty = faculty.split("-")[0].strip()

    return faculty[:100], department[:100]

def extract_emails_from_page(html):
    """Extract emails using mailto links, regex, and attributes."""
    soup = BeautifulSoup(html, "html.parser")
    emails = set()

    # Method 1 — mailto links
    for a in soup.find_all("a", href=True):
        if a["href"].startswith("mailto:"):
            email = a["href"].replace("mailto:", "").strip().lower()
            email = email.split("?")[0]
            if "%" not in email and "@" in email:
                emails.add(email)

    # Method 2 — regex on full page text
    text = soup.get_text()
    for email in re.findall(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}', text):
        email = email.lower().strip()
        if "%" not in email:
            emails.add(email)

    # Method 3 — scan all tag attributes
    for tag in soup.find_all(True):
        for attr in tag.attrs.values():
            if isinstance(attr, str) and "@" in attr and "%" not in attr:
                for email in re.findall(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}', attr):
                    emails.add(email.lower().strip())

    return list(emails)

def save_progress():
    """Append new records to CSV — creates file if not exists."""
    global all_records
    if all_records:
        df = pd.DataFrame(all_records)
        if os.path.exists(OUTPUT_FILE):
            df.to_csv(OUTPUT_FILE, mode='a', header=False, index=False)
            print(f"  💾 Appended to existing CSV — {len(all_emails):,} total emails")
        else:
            df.to_csv(OUTPUT_FILE, mode='w', header=True, index=False)
            print(f"  💾 Created new CSV — {len(all_emails):,} total emails")
        all_records.clear()

def get_dropdown_options(driver, dropdown_name):
    """Get all non-empty options from a dropdown."""
    try:
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.NAME, dropdown_name))
        )
        select = Select(driver.find_element(By.NAME, dropdown_name))
        return [
            (o.get_attribute("value").strip(), o.text.strip())
            for o in select.options
            if o.get_attribute("value").strip()
        ]
    except:
        return []

def find_internal_links(html, base_url):
    """Find staff/faculty related internal links."""
    soup = BeautifulSoup(html, "html.parser")
    domain = "/".join(base_url.split("/")[:3])
    links  = set()
    keywords = [
        "faculty", "staff", "people", "academic", "lecturer",
        "professor", "researcher", "member", "team", "department",
        "engineering", "engineer", "technology", "computer",
        "electrical", "mechanical", "civil", "chemical", "software"
    ]
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = a.get_text().strip().lower()
        if href.startswith("http"):
            full_url = href
        elif href.startswith("/"):
            full_url = domain + href
        else:
            full_url = base_url.rstrip("/") + "/" + href
        if (domain in full_url
                and any(k in full_url.lower() or k in text for k in keywords)
                and full_url != base_url
                and "#" not in full_url
                and "mailto" not in full_url):
            links.add(full_url)
    return list(links)

def add_emails(emails, faculty_name, dept_name, url=""):
    """Add only new unique emails to records."""
    new_count = 0
    for email in emails:
        if email not in all_emails:
            all_emails.add(email)
            all_records.append({
                "Email"      : email,
                "Faculty"    : faculty_name,
                "Department" : dept_name,
                "Source URL" : url
            })
            new_count += 1
    return new_count

def navigate_and_scrape_um(ptj_value, ptj_name, jab_value=None, jab_name=None):
    """UM dropdown-based navigation and scraping."""
    success = safe_get(driver, BASE_URL)
    if not success:
        return
    wait_for_page(driver)

    # Select faculty
    try:
        ptj_select = Select(driver.find_element(By.NAME, "kodPTJ"))
        ptj_select.select_by_value(ptj_value)
        time.sleep(2)
    except Exception as e:
        print(f"  ⚠ Could not select faculty: {e}")
        return

    # Select department
    if jab_value:
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "kodJAB"))
            )
            jab_select = Select(driver.find_element(By.NAME, "kodJAB"))
            jab_select.select_by_value(jab_value)
            time.sleep(1)
        except Exception as e:
            print(f"  ⚠ Could not select department: {e}")
            return

    # Click submit
    try:
        submit_btn = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "input[type='submit'], button[type='submit']")
            )
        )
        submit_btn.click()
        wait_for_page(driver)
    except:
        pass

    emails    = extract_emails_from_page(driver.page_source)
    new_count = add_emails(emails, ptj_name, jab_name or "N/A", driver.current_url)
    print(f"     📧 {new_count} new | Total: {len(all_emails):,}")

    if len(all_emails) % 500 < new_count + 1:
        save_progress()

    time.sleep(1)

# -------------------------------------------------------
# MAIN LOGIC
# -------------------------------------------------------

try:
    print(f"🌐 Loading : {TARGET_URL}")
    print(f"🎯 Target  : {TARGET_COUNT:,} engineering emails\n")

    safe_get(driver, TARGET_URL)
    wait_for_page(driver)

    has_dropdown = bool(get_dropdown_options(driver, "kodPTJ"))

    # ===========================================================
    # MODE A — Dropdown-based (UM style)
    # ===========================================================
    if has_dropdown:
        print("📌 Mode: Dropdown-based directory\n")

        all_ptj     = get_dropdown_options(driver, "kodPTJ")
        eng_ptj     = [(v, n) for v, n in all_ptj if is_engineering(n)]
        non_eng_ptj = [(v, n) for v, n in all_ptj if not is_engineering(n)]

        print(f"✅ Engineering faculties ({len(eng_ptj)}):")
        for v, n in eng_ptj:
            print(f"   • {n}")

        print(f"\n⛔ Skipping non-engineering ({len(non_eng_ptj)}):")
        for v, n in non_eng_ptj:
            print(f"   • {n}")
        print()

        for ptj_value, ptj_name in eng_ptj:
            if len(all_emails) >= TARGET_COUNT:
                print(f"\n🎯 Reached target of {TARGET_COUNT:,} emails!")
                break

            print(f"\n🏫 Faculty: {ptj_name}")
            safe_get(driver, f"{BASE_URL}?kodPTJ={ptj_value}")
            wait_for_page(driver)
            dept_options = get_dropdown_options(driver, "kodJAB")

            if dept_options:
                for dept_code, dept_name in dept_options:
                    if len(all_emails) >= TARGET_COUNT:
                        break
                    print(f"  → Department: {dept_name}")
                    navigate_and_scrape_um(ptj_value, ptj_name, dept_code, dept_name)
            else:
                navigate_and_scrape_um(ptj_value, ptj_name)

    # ===========================================================
    # MODE B — Direct page scraping (NUS, NTU, other universities)
    # ===========================================================
    else:
        print("📌 Mode: Direct page scraping\n")

        visited       = set()
        to_visit      = [TARGET_URL]
        pages_scraped = 0

        while to_visit and pages_scraped < MAX_PAGES and len(all_emails) < TARGET_COUNT:
            url = to_visit.pop(0)
            if url in visited:
                continue
            visited.add(url)
            pages_scraped += 1

            print(f"  🔍 [{pages_scraped}/{MAX_PAGES}] Scraping: {url}")
            success = safe_get(driver, url)
            if not success:
                continue
            wait_for_page(driver)

            # Scroll to trigger lazy loading
            for _ in range(3):
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(1)

            # ---- KEY FIX: Extract proper names from page ----
            faculty, department = get_page_title_and_heading(driver.page_source, url)

            emails    = extract_emails_from_page(driver.page_source)
            new_count = add_emails(emails, faculty, department, url)
            print(f"     📧 {new_count} new | Total: {len(all_emails):,} | Pages left: {len(to_visit)}")
            print(f"     🏫 Faculty: {faculty} | 🏢 Dept: {department}")

            if len(all_emails) % 500 < new_count + 1:
                save_progress()

            new_links = find_internal_links(driver.page_source, TARGET_URL)
            for link in new_links:
                if link not in visited and link not in to_visit:
                    to_visit.append(link)

            time.sleep(1)

finally:
    driver.quit()

# -------------------------------------------------------
# FINAL SAVE
# -------------------------------------------------------
if all_records:
    save_progress()

# -------------------------------------------------------
# PRINT SUMMARY
# -------------------------------------------------------
print(f"\n{'='*55}")
print(f"   TOTAL UNIQUE EMAILS SCRAPED THIS RUN: {len(all_emails):,}")
print(f"{'='*55}\n")

if os.path.exists(OUTPUT_FILE):
    final_df = pd.read_csv(OUTPUT_FILE)
    print(f"   TOTAL EMAILS IN CSV (ALL RUNS): {len(final_df):,}\n")
    for i, row in final_df.iterrows():
        print(f"  {i+1:>6}. {str(row['Email']):<45} | "
              f"{str(row['Faculty'])[:30]:<30} | "
              f"{str(row['Department'])}")
    print(f"\n✅ Saved to {OUTPUT_FILE}")
else:
    print("  ⚠ No emails were scraped.")
    print("  💡 Possible reasons:")
    print("     • The page has no mailto links or visible emails")
    print("     • Engineering keywords did not match any faculty name")
    print("     • The page blocked the scraper")
    print(f"\n  💡 Try adding more keywords to ENGINEERING_KEYWORDS")
