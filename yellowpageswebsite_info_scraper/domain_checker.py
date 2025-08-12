import csv
import socket
from urllib.parse import urlparse

def extract_domain(url):
    parsed = urlparse(url if url.startswith(('http://', 'https://')) else f"http://{url}")
    return parsed.netloc or parsed.path

def load_domains_from_csv(csv_file, key="url"):
    with open(csv_file, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        return [row[key] for row in reader if key in row]

def check_dns_and_log_dead(domains, output_file="dead_domains"):
    with open(output_file, "w") as f:
        for entry in domains:
            domain = extract_domain(entry)
            try:
                socket.gethostbyname(domain)
            except socket.gaierror:
                f.write(f"{entry}\n")

if __name__ == "__main__":
    domain_list = load_domains_from_csv("input.csv")  # Replace with your actual CSV filename
    check_dns_and_log_dead(domain_list)
