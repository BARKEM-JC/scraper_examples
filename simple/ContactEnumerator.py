import json
from utils import Requester
from utils.ExtractEmail import extract_emails

with open("contact_paths.json", "r") as f:
    contact_paths = json.load(f)

def enumerate_contact_pages(url: str, proxy: dict):
    print("START: Contact enumeration for URL: " + url)

    extensions = [
        "", ".html", ".htm", ".php", ".asp", ".aspx", ".jsp",
        ".cfm", ".xhtml", ".shtml", ".md", ".twig", ".liquid"
    ]

    all_emails = []

    print("Trying to get emails off top level")
    response = Requester.get(url, proxy, attempts=3)
    if response.status_code == 200:
        content = response.text
        emails = extract_emails(content)
        if not emails:
            print("None found, continuing")
        all_emails.extend(emails)
    else:
        print("URL not valid or uses captcha")
        return None

    print(f"Enumerating {len(contact_paths) * len(extensions)} contact paths")
    for path in contact_paths:
        for ext in extensions:
            if url.endswith("/"):
                url = url[:-1]
            response = Requester.get(url + path + ext, proxy)
            if response.status_code == 200:
                content = response.text
                extract_emails(content)
                if not emails:
                    continue
                all_emails.extend(emails)
                break
    print("Found emails: " + "\n".join(all_emails) if all_emails else "Found no emails")
    return all_emails