import requests
from bs4 import BeautifulSoup
import re
import pandas as pd

# Target URL
url = "https://en.cs.ustc.edu.cn/Professor/list.htm"

headers = {
    "User-Agent": "Mozilla/5.0"
}

# Fetch page
response = requests.get(url, headers=headers, timeout=10)
response.raise_for_status()

# Parse HTML
soup = BeautifulSoup(response.text, "html.parser")

# Get full visible text
text = soup.get_text(separator=" ")

# -----------------------------
# 1. Normal email pattern
# -----------------------------
normal_emails = re.findall(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    text
)

# -----------------------------
# 2. Obfuscated email patterns
# -----------------------------
obfuscated_patterns = [
    r'([A-Za-z0-9._%+-]+)\s*\(at\)\s*([A-Za-z0-9.-]+)\s*\(dot\)\s*([A-Za-z]{2,})',
    r'([A-Za-z0-9._%+-]+)\s+AT\s+([A-Za-z0-9.-]+)\s+DOT\s+([A-Za-z]{2,})',
    r'([A-Za-z0-9._%+-]+)\s*@\s*([A-Za-z0-9.-]+)\s*\.\s*([A-Za-z]{2,})'
]

decoded_emails = []

for pattern in obfuscated_patterns:
    matches = re.findall(pattern, text, flags=re.IGNORECASE)
    for m in matches:
        decoded_emails.append(f"{m[0]}@{m[1]}.{m[2]}")

# -----------------------------
# Combine and clean
# -----------------------------
all_emails = set(normal_emails + decoded_emails)

df = pd.DataFrame(sorted(all_emails), columns=["Email"])

# Export
output_file = "real_faculty_emails.xlsx"
df.to_excel(output_file, index=False)

print(f"Extracted {len(df)} real email IDs")
print(f"Saved to {output_file}")
