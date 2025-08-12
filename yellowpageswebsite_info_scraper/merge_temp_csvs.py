import csv
import os
from collections import OrderedDict

INPUT_DIR = r"C:\Working\Scraper\Scraper\outputs"
OUTPUT_FILE = "business_contacts_2.csv"
KEY_FIELD = "Website"

def merge_csvs():
    seen = {}
    merged_rows = []

    for filename in os.listdir(INPUT_DIR):
        if filename.startswith("business_contacts_") and filename.endswith(".csv"):
            with open(os.path.join(INPUT_DIR, filename), newline='', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    key = row.get(KEY_FIELD, '').lower()
                    if key and key not in seen:
                        seen[key] = True
                        merged_rows.append(row)

    # Write final deduplicated CSV
    if merged_rows:
        fieldnames = merged_rows[0].keys()
        with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as out:
            writer = csv.DictWriter(out, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(merged_rows)

    print(f"Merged {len(merged_rows)} unique entries to {OUTPUT_FILE}")
    for file in os.listdir(INPUT_DIR):
        os.remove(file)

if __name__ == "__main__":
    merge_csvs()
