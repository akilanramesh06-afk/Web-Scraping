import requests
from bs4 import BeautifulSoup
import re
import pandas as pd

# 1. Target URL
url = "http://www.cse.zju.edu.cn/cseenglish/39720/list.htm"

# 2. Fetch the webpage
response = requests.get(url, timeout=10)
response.raise_for_status()  # stop if page is not reachable

# 3. Parse HTML
soup = BeautifulSoup(response.text, "html.parser")

# 4. Extract email addresses (.edu.cn only)
emails = re.findall(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.edu\.cn\b',
    soup.get_text()
)

# 5. Remove duplicates and sort
emails = sorted(set(emails))

# 6. Create DataFrame
df = pd.DataFrame(emails, columns=["Email"])

# 7. Export to Excel
output_file = "faculty_emails.xlsx"
df.to_excel(output_file, index=False)

# 8. Confirmation
print(f"Successfully extracted {len(df)} emails.")
print(f"Saved to {output_file}")
