import re

import re


def extract_contact_info(content):
    # Email pattern (same as before)
    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    emails = re.findall(email_pattern, content)

    # Australian phone number patterns
    phone_pattern = r'''
        (?:\+?61|0)                    # Country code +61 or leading 0
        [\s-]?                         # Optional separator
        (?:\(?(\d{1,4})\)?[\s-]?)?     # Optional area code (1-4 digits)
        (\d{2,3})                      # First part of local number
        [\s-]?                         # Optional separator
        (\d{2,3})                      # Second part of local number
        [\s-]?                         # Optional separator
        (\d{2,3})                      # Third part of local number
    '''
    phones = re.findall(phone_pattern, content, re.VERBOSE)

    # Format Australian phone numbers
    formatted_phones = []
    for phone in phones:
        area_code, part1, part2, part3 = phone
        if area_code:
            formatted = f"+61 {area_code} {part1} {part2} {part3}"
        else:
            formatted = f"0{part1} {part2} {part3}"
        formatted_phones.append(formatted)

    # Australian address pattern
    address_pattern = r'''
        \d+                          # Street number
        \s+                          # Space
        (?:[A-Za-z]+\.?\s+)+        # Street name
        (?:Street|St|Road|Rd|       # Street type (Australian)
           Avenue|Ave|Drive|Dr|
           Lane|Ln|Court|Ct|
           Highway|Hwy|Parade|Pde|
           Place|Pl|Boulevard|Blvd)
        (?:,\s*|\s+)                # Separator
        (?:[A-Za-z]+\s*)+           # Suburb
        (?:,\s*|\s+)                # Separator
        (?:[A-Za-z]+\s*)+           # State (full name)
        (?:,\s*|\s+)                # Separator
        \d{4}                       # Postcode
    '''
    addresses = re.findall(address_pattern, content, re.VERBOSE | re.IGNORECASE)

    # Format addresses with proper capitalization
    formatted_addresses = []
    for addr in addresses:
        # Basic capitalization cleanup
        addr = addr.title()
        # Fix state abbreviations (e.g., "Nsw" -> "NSW")
        addr = re.sub(r'\b(Act|Nsw|Qld|Sa|Tas|Vic|Wa|Nt)\b', lambda m: m.group(1).upper(), addr)
        formatted_addresses.append(addr)

    # Remove duplicates
    emails = list(set(emails))
    formatted_phones = list(set(formatted_phones))
    formatted_addresses = list(set(formatted_addresses))

    return {
        'emails': emails,  # Note: Fixed typo from previous version
        'phone_numbers': formatted_phones,
        'addresses': formatted_addresses
    }
