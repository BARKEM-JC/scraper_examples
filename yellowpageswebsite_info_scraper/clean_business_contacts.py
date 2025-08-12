import csv
import re
from datetime import datetime
from urllib.parse import urlparse


# Set of invalid email patterns/domains
INVALID_EMAIL_PATTERNS = [
    r'sentry\.wixpress\.com', r'sentry\.io', r'sentry-next\.wixpress\.com',
    r'email\.com', r'example\.com', r'mailservice\.com', r'domain\.com',
    r'\.webp$', r'\.jpg$', r'\.jpeg$', r'\.png$', r'\.svg$', r'simple.com.au'
]

# Columns expected in CSV
EXPECTED_HEADERS = [
    "Business Name", "Emails", "Phone Numbers", "Addresses", "Website",
    "Found On Pages", "Categories", "Description", "Year Established",
    "Business Hours", "Social Media", "Extraction Method", "Confidence Score",
    "Verified", "Last Verification Date", "Discovery Date"
]

NEW_HEADERS = {
    "Business Name": "Business Name",
    "Emails": "Emails",
    "Phone Numbers": "Numbers",
    "Addresses": "Addresses",
    "Website": "Website",
    "Found On Pages": "Found On Pages",
    "Description": "Description",
    "Social Media": "Social Media",
    "Last Verification Date": "Last Update",
    "Discovery Date": "Discovery Date",
}


STATE_MAP = {
    "new south wales": "NSW", "nsw": "NSW",
    "victoria": "VIC", "vic": "VIC",
    "queensland": "QLD", "qld": "QLD", "q": "QLD",
    "south australia": "SA", "sa": "SA",
    "western australia": "WA", "wa": "WA",
    "tasmania": "TAS", "tas": "TAS",
    "australian capital territory": "ACT", "act": "ACT",
    "northern territory": "NT", "nt": "NT",
}


def extract_state_postcode(address):
    for state_name, abbr in STATE_MAP.items():
        pattern = re.compile(rf"\b({state_name})\b[^\d]*(\d{{4}})", re.IGNORECASE)
        match = pattern.search(address)
        if match:
            return abbr, match.group(2)
    # Try just postcode
    match = re.search(r"\b(\d{4})\b", address)
    if match:
        return None, match.group(1)
    return None, None

def extract_suburb(address):
    # Look for single-word or multi-word suburb before state or postcode
    match = re.search(r'\b([A-Z][a-z]+(?: [A-Z][a-z]+)*)\b(?:,?\s*(?:' + "|".join(STATE_MAP.keys()) + r')|\s+\d{4})', address, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None

def normalize_address(address):
    address = re.sub(r'%20', ' ', address)
    address = re.sub(r'\s+', ' ', address).strip()

    state, postcode = extract_state_postcode(address)
    suburb = extract_suburb(address)

    street_match = re.search(r'((U(?:nit)?\s*\d+[\/]?)?\s*\d+[A-Za-z]?[\s,]+[^,]+)', address, re.IGNORECASE)
    street = street_match.group(1).strip() if street_match else None

    if street and suburb and postcode:
        return f"{street}, {suburb}, {postcode}, {state or ''}, Australia".replace(" ,", "").strip(", ")
    elif suburb and postcode:
        return f"{suburb}, {postcode}, {state or ''}, Australia".replace(" ,", "").strip(", ")
    elif suburb:
        return f"{suburb}, {state or ''}, Australia".replace(" ,", "").strip(", ")
    elif postcode:
        return f"{postcode}, {state or ''}, Australia".replace(" ,", "").strip(", ")
    return None

from collections import OrderedDict

import re


def split_addresses(text):
    # Normalize states first (include q/Q handling)
    STATE_MAP = {
        "new south wales": "NSW", "nsw": "NSW",
        "victoria": "VIC", "vic": "VIC",
        "queensland": "QLD", "qld": "QLD", "q": "QLD",
        "south australia": "SA", "sa": "SA",
        "western australia": "WA", "wa": "WA",
        "tasmania": "TAS", "tas": "TAS",
        "australian capital territory": "ACT", "act": "ACT",
        "northern territory": "NT", "nt": "NT",
    }

    def normalize_state(text):
        pattern = r'\b(' + '|'.join(re.escape(k) for k in STATE_MAP.keys()) + r')\b'
        return re.sub(pattern, lambda m: STATE_MAP[m.group(1).lower()], text, flags=re.IGNORECASE)

    # Normalize and remove trailing "Australia" if present
    text = normalize_state(text).replace("Australia", "").strip()

    # Match state+postcode pattern (e.g., QLD 4219) and use it to find likely breaks
    split_points = [m.start() for m in re.finditer(r'\b(?:NSW|QLD|VIC|SA|WA|TAS|ACT|NT)\s+\d{4}\b', text)]

    # Use split points to divide into chunks
    addresses = []
    last_index = 0
    for i, start in enumerate(split_points):
        if i > 0:
            addresses.append(text[last_index:split_points[i]].strip(', '))
        last_index = start
    addresses.append(text[last_index:].strip(', '))

    return '; '.join(a.strip() for a in addresses if len(a.strip()) > 5)

def clean_address(text):
    if not isinstance(text, str):
        return None

    # Normalize line endings
    text = text.replace('\n', ' ').replace('\r', ' ').strip()

    final_text = ""
    for char_chunk in text.split(" "):
        if len(char_chunk) == 1 and not char_chunk.isdigit():
            continue
        final_text += char_chunk + " "
    text = final_text

    # Remove footers / copyright / web design by etc
    footer_patterns = [
        r'\bCopyright\b.*?$',
        r'\bAll Rights Reserved\b.*?$',
        r'\bWeb Design(ed)? By\b.*?$',
        r'\b(Website|Powered by|Developed by)\b.*?$',
        r'\bAdler Realty\b.*?$',
    ]
    for pat in footer_patterns:
        text = re.sub(pat, '', text, flags=re.IGNORECASE)

    # Remove duplicate state/postcode
    text = re.sub(r'\b(Queensland|QLD)\b[, ]*(\d{4})[, ]+\1[, ]*\2\b', r'\1 \2', text, flags=re.IGNORECASE)

    # Remove trailing country if already present in city
    text = re.sub(r'\b(Pimpama),?\s+(Australia)\b', r'\1', text, flags=re.IGNORECASE)

    # Remove excessive location repetition
    parts = text.split(',')
    seen = set()
    deduped = []
    for part in parts:
        stripped = part.strip()
        if stripped.lower() not in seen:
            deduped.append(stripped)
            seen.add(stripped.lower())

    # Final cleanup: collapse multiple spaces
    result = ', '.join(deduped)
    result = re.sub(r'\s{2,}', ' ', result)

    return split_addresses(result.strip())


def clean_number(text):
    # Remove formatting characters and normalize spaces
    clean_text = re.sub(r'[\s\-\(\)]+', '', text)

    pattern = re.compile(r'''
        (?P<mobile>(?:\+?61|0)4\d{8}) |          # Mobile: +614xxxxxxxx or 04xxxxxxxx
        (?P<landline>(?:\+?61|0)[2378]\d{8}) |   # Landline: +61x or 0x
        (?P<tollfree>1800\d{6}) |               # Toll free: 1800xxxxxx
        (?P<localrate>1300\d{6}) |              # Local rate: 1300xxxxxx
        (?P<short>13\d{4})                      # Short numbers: 13xxxx
    ''', re.VERBOSE)

    def format_number(match):
        groups = match.groupdict()
        if groups['mobile']:
            digits = re.sub(r'\D', '', groups['mobile'])
            digits = '0' + digits[-9:]
            return f'{digits[:4]} {digits[4:7]} {digits[7:]}'
        elif groups['landline']:
            digits = re.sub(r'\D', '', groups['landline'])
            digits = '0' + digits[-9:]
            return f'({digits[:2]}) {digits[2:6]} {digits[6:]}'
        elif groups['tollfree']:
            return f'{groups["tollfree"][:4]} {groups["tollfree"][4:7]} {groups["tollfree"][7:]}'
        elif groups['localrate']:
            return f'{groups["localrate"][:4]} {groups["localrate"][4:7]} {groups["localrate"][7:]}'
        elif groups['short']:
            return f'{groups["short"][:2]} {groups["short"][2:4]} {groups["short"][4:]}'
        return None

    return ";".join(list({format_number(m) for m in pattern.finditer(clean_text)}))

import re
import unicodedata
from urllib.parse import urlparse

CLEAN_PHRASES = [
    r'\bsince \d{2,4}\b',
    r'\best(ablished)?\.?\s*\d{2,4}\b',
    r'\bfounded\s*\d{2,4}\b',
    r'\bsince [a-zA-Z ]+\b',
    r'\bWelcome \b',
    r'Gold Coast',
    r'Businesses',
    r'For Sale',
    r'Sell Your Business',
]

GENERIC_PREFIXES = {
    'professionals', 'experts', 'team', 'consultants',
    'advisors', 'doctors', 'builders', 'dentists',
    'lawyers', 'mechanics', 'traders'
}

def clean_business_name(name):
    if not isinstance(name, str):
        return None

    def get_domain_name(url):
        if not url.startswith(('http://', 'https://')):
            url = 'http://' + url
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        parts = domain.split('.')
        return parts[-2] if len(parts) >= 2 else domain

    # Handle URLs
    if any(ext in name for ext in [".com", ".net", ".org", ".gov", ".biz"]):
        return get_domain_name(name)

    # Normalize non-ASCII
    name = unicodedata.normalize('NFKD', name).encode('ASCII', 'ignore').decode()

    # Strip things like WOW!, emojis, etc.
    name = re.sub(r'[^\w\s\|\-]+', '', name)

    # Split into parts by separator
    parts = re.split(r'\s*[\|\-]\s*', name)

    # Select part with most useful content (not too generic)
    best_part = None
    for part in parts:
        stripped = part.strip().lower()
        if not stripped:
            continue
        if any(stripped.startswith(gp) for gp in GENERIC_PREFIXES) and len(parts) > 1:
            continue
        best_part = part.strip()
        break
    if not best_part:
        best_part = parts[0].strip()

    cleaned_name = best_part

    # Remove web-like words
    cleaned_name = re.sub(r'\b(?:www\.)?\S+\.\S+\b', '', cleaned_name)

    # Remove common suffixes
    cleaned_name = re.sub(r'\b(Accountants?|Firm|Consultants?)\b', '', cleaned_name, flags=re.IGNORECASE)

    # Remove "since xxxx", "est. 2000", etc.
    for phrase in CLEAN_PHRASES:
        cleaned_name = re.sub(phrase, '', cleaned_name, flags=re.IGNORECASE)

    # Capitalize properly (keep 3-letter caps)
    def fix_word(word):
        return word if len(word) == 3 and word.isupper() else word.capitalize()

    cleaned_name = ' '.join(fix_word(w.lower()) for w in cleaned_name.split())

    return cleaned_name.strip()


# Validate and clean each field
def clean_field(field):
    field = field.replace("%20", " ").strip()
    return field


# Validate date format
def parse_iso_date(date_str):
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S.%f")
        return dt.strftime("%d/%m/%Y")
    except ValueError:
        return None


# Remove invalid emails
def clean_emails(email_str):
    emails = [e.strip() for e in email_str.split(";") if e.strip()]
    valid_emails = []
    for email in emails:
        if not any(re.search(pattern, email, re.IGNORECASE) for pattern in INVALID_EMAIL_PATTERNS):
            valid_emails.append(email)
    return ";".join(valid_emails)


import re
import unicodedata


# Main cleaning function
def clean_csv(input_file, output_file):
    with open(input_file, newline='', encoding='utf-8') as infile, \
            open(output_file, 'w', newline='', encoding='utf-8') as outfile:

        reader = csv.DictReader(infile)
        writer = csv.DictWriter(outfile, fieldnames=NEW_HEADERS.values())
        writer.writeheader()

        ignore = [
            "gofundme"
        ]

        for row in reader:
            clean_row = {}
            #try:
            for header in EXPECTED_HEADERS:
                value = clean_field(row.get(header, ""))

                if header not in NEW_HEADERS:
                    continue

                print(f"Previous {header}: " + value)

                if value in ignore:
                    break

                if header == "Business Name":
                    value = clean_business_name(value)
                    if not value:
                        value = clean_business_name(row.get("Website"))
                        #raise ValueError("Invalid business name")
                elif header == "Emails":
                    value = clean_emails(value)
                    if not value:
                        value = ''
                elif header == "Discovery Date":
                    value = parse_iso_date(value)
                    if not value:
                        raise ValueError("Invalid date format")
                    clean_row['Last Update'] = value
                elif header == "Phone Numbers":
                    value = clean_number(value)
                    if not value:
                        value = ''
                elif header == "Addresses":
                    value = clean_address(value)
                    if not value:
                        value = ''
                elif header == "Social Media":
                    if value:
                        split_val = value.split(";")
                        value = ""
                        for i in split_val:
                            value += i.split(":", 1)[1] + ";"
                elif header == "Description":
                    value.replace("  ", " ").replace("\n", " ").strip()
                    test_value_1 = value.split(".")[0].strip()
                    test_value_2 = value.split(",")[0].strip()
                    if len(test_value_1) > 25:
                        value = test_value_1
                    elif len(test_value_2) > 25:
                        value = test_value_2
                    if len(value) > 200:
                        value = value[:200]

                if header in NEW_HEADERS:
                    print(f"Cleaned {header}: " + value)
                    clean_row[NEW_HEADERS[header]] = value

            writer.writerow(clean_row)
           # except Exception as e:
                # Skip rows that can't be cleaned
             #   print(f"Row skipped: {e}")
             #   continue


# Example usage
clean_csv(r'C:\Working\Scraper\Scraper\business_contacts.csv', 'cleaned_output.csv')
