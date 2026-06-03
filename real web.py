from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup
import pandas as pd
import time

# ============================================================
#   PASTE ANY UM STAFF DIRECTORY URL HERE
# ============================================================
TARGET_URL = "https://www.um.edu.my/list-staff.php?kodPTJ=S&kodJAB=S04"
# ============================================================

BASE_URL = "https://www.um.edu.my/list-staff.php"
all_emails = []
all_records = []

# --- Setup Chrome ---
options = Options()
options.add_argument("--headless")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")
driver = webdriver.Chrome(options=options)

# -------------------------------------------------------
# HELPERS
# -------------------------------------------------------

def extract_emails_from_page(html):
    """Extract clean emails from mailto links on the page."""
    soup = BeautifulSoup(html, "html.parser")
    emails = []
    for a in soup.find_all("a", href=True):
        if a["href"].startswith("mailto:"):
            email = a["href"].replace("mailto:", "").strip().lower()
            if "@um.edu.my" in email and "%" not in email and email not in emails:
                emails.append(email)
    return emails

def parse_url_params(url):
    """Parse query params from URL into a dict."""
    params = {}
    if "?" in url:
        for part in url.split("?")[1].split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                params[k] = v
    return params

def wait_for_page(driver, timeout=15):
    """Wait for page body and add small buffer."""
    WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((By.TAG_NAME, "body"))
    )
    time.sleep(1.5)

def get_dropdown_options(driver, dropdown_name):
    """Return all non-empty options from a named dropdown."""
    try:
        WebDriverWait(driver, 10).until(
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

def navigate_and_scrape(ptj_value, ptj_name, jab_value=None, jab_name=None):
    """
    Use Selenium dropdowns to navigate to a faculty/department
    page and scrape all emails from it.
    """
    global all_emails, all_records

    # Step 1 — Load base page
    driver.get(BASE_URL)
    wait_for_page(driver)

    # Step 2 — Select faculty from dropdown
    try:
        ptj_select = Select(driver.find_element(By.NAME, "kodPTJ"))
        ptj_select.select_by_value(ptj_value)
        print(f"  ✔ Selected faculty: {ptj_name}")
        time.sleep(2)  # wait for dept dropdown to reload
    except Exception as e:
        print(f"  ⚠ Could not select faculty {ptj_name}: {e}")
        return

    # Step 3 — Select department from dropdown (if given)
    if jab_value:
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "kodJAB"))
            )
            jab_select = Select(driver.find_element(By.NAME, "kodJAB"))
            jab_select.select_by_value(jab_value)
            print(f"     ✔ Selected department: {jab_name}")
            time.sleep(1)
        except Exception as e:
            print(f"  ⚠ Could not select department {jab_name}: {e}")
            return

    # Step 4 — Click submit button
    try:
        submit_btn = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "input[type='submit'], button[type='submit']")
            )
        )
        submit_btn.click()
        wait_for_page(driver)
    except:
        pass  # some pages auto-navigate without a button

    # Step 5 — Extract emails
    emails = extract_emails_from_page(driver.page_source)
    new_emails = [e for e in emails if e not in all_emails]
    all_emails.extend(new_emails)

    for email in new_emails:
        all_records.append({
            "Email": email,
            "Faculty": ptj_name,
            "Department": jab_name if jab_name else "N/A"
        })

    label = jab_name if jab_name else "No Department"
    print(f"     📧 {len(new_emails)} new email(s) scraped from [{label}]")
    time.sleep(1)

# -------------------------------------------------------
# MAIN LOGIC — figures out what the URL is pointing to
# and navigates page by page from there
# -------------------------------------------------------

try:
    params = parse_url_params(TARGET_URL)
    ptj_code = params.get("kodPTJ")
    jab_code = params.get("kodJAB")

    # Load the target URL first to read its dropdowns
    print(f"\n🌐 Loading target URL: {TARGET_URL}\n")
    driver.get(TARGET_URL)
    wait_for_page(driver)

    # -------------------------------------------------------
    # CASE 1: URL has both faculty + department
    # → scrape that page, then continue to all other depts
    #   in the same faculty, then all other faculties
    # -------------------------------------------------------
    if ptj_code and jab_code:
        print(f"📌 Starting from Faculty={ptj_code}, Dept={jab_code}")
        print("   Will scrape this dept first, then all others page by page.\n")

        # Get all faculties
        driver.get(BASE_URL)
        wait_for_page(driver)
        all_ptj = get_dropdown_options(driver, "kodPTJ")

        # Find starting faculty index so we begin from the given one
        ptj_values = [p[0] for p in all_ptj]
        start_ptj_idx = ptj_values.index(ptj_code) if ptj_code in ptj_values else 0

        for ptj_value, ptj_name in all_ptj[start_ptj_idx:]:
            print(f"\n🏫 Faculty: {ptj_name}")

            # Get departments for this faculty
            driver.get(f"{BASE_URL}?kodPTJ={ptj_value}")
            wait_for_page(driver)
            dept_options = get_dropdown_options(driver, "kodJAB")

            if dept_options:
                # If this is the starting faculty, begin from the given dept
                if ptj_value == ptj_code:
                    jab_values = [d[0] for d in dept_options]
                    start_jab_idx = jab_values.index(jab_code) if jab_code in jab_values else 0
                    dept_options = dept_options[start_jab_idx:]

                for dept_code, dept_name in dept_options:
                    navigate_and_scrape(ptj_value, ptj_name, dept_code, dept_name)
            else:
                navigate_and_scrape(ptj_value, ptj_name)

    # -------------------------------------------------------
    # CASE 2: URL has only faculty
    # → scrape all departments in that faculty, then continue
    #   to all remaining faculties page by page
    # -------------------------------------------------------
    elif ptj_code and not jab_code:
        print(f"📌 Starting from Faculty={ptj_code}, navigating all depts then onwards.\n")

        driver.get(BASE_URL)
        wait_for_page(driver)
        all_ptj = get_dropdown_options(driver, "kodPTJ")

        ptj_values = [p[0] for p in all_ptj]
        start_ptj_idx = ptj_values.index(ptj_code) if ptj_code in ptj_values else 0

        for ptj_value, ptj_name in all_ptj[start_ptj_idx:]:
            print(f"\n🏫 Faculty: {ptj_name}")

            driver.get(f"{BASE_URL}?kodPTJ={ptj_value}")
            wait_for_page(driver)
            dept_options = get_dropdown_options(driver, "kodJAB")

            if dept_options:
                for dept_code, dept_name in dept_options:
                    navigate_and_scrape(ptj_value, ptj_name, dept_code, dept_name)
            else:
                navigate_and_scrape(ptj_value, ptj_name)

    # -------------------------------------------------------
    # CASE 3: Base URL with no params
    # → scrape ALL faculties and ALL departments from scratch
    # -------------------------------------------------------
    else:
        print("📌 Base URL detected — scraping ALL faculties and departments.\n")

        driver.get(BASE_URL)
        wait_for_page(driver)
        all_ptj = get_dropdown_options(driver, "kodPTJ")
        print(f"Found {len(all_ptj)} faculties. Starting page-by-page navigation...\n")

        for ptj_value, ptj_name in all_ptj:
            print(f"\n🏫 Faculty: {ptj_name}")

            driver.get(f"{BASE_URL}?kodPTJ={ptj_value}")
            wait_for_page(driver)
            dept_options = get_dropdown_options(driver, "kodJAB")

            if dept_options:
                for dept_code, dept_name in dept_options:
                    navigate_and_scrape(ptj_value, ptj_name, dept_code, dept_name)
            else:
                navigate_and_scrape(ptj_value, ptj_name)

finally:
    driver.quit()

# -------------------------------------------------------
# PRINT ALL EMAILS
# -------------------------------------------------------
print(f"\n{'='*55}")
print(f"   TOTAL UNIQUE EMAILS FOUND: {len(all_emails)}")
print(f"{'='*55}")
for i, record in enumerate(all_records, 1):
    print(f"  {i:>4}. {record['Email']:<40} | {record['Faculty'][:30]:<30} | {record['Department']}")

# -------------------------------------------------------
# SAVE TO CSV
# -------------------------------------------------------
df = pd.DataFrame(all_records)
df.to_csv("scraped_emails.csv", index=False)
print(f"\n✅ Saved to scraped_emails.csv")
