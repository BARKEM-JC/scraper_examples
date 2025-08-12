import requests
import xml.etree.ElementTree as ET

def _get_sitemap(url, proxy):
    sitemap_urls = [
        f"{url}/sitemap.xml",
        f"{url}/sitemap_index.xml",
    ]

    for sitemap_url in sitemap_urls:
        try:
            # Fetch sitemap.xml
            response = requests.get(sitemap_url, proxies=proxy)
            response.raise_for_status()  # Will raise an HTTPError if the response is not 200

            # Parse the XML
            sitemap = ET.fromstring(response.text)
            urls = []

            # Check for <url> elements in the sitemap
            for url_elem in sitemap.findall(".//url/loc"):
                urls.append(url_elem.text)

            if urls:
                return urls  # Return the list of URLs in the sitemap
        except requests.exceptions.RequestException:
            continue  # If any error occurs (like 404), try the next URL

    return None  # Return None if no sitemap is found

def _get_sitemap_from_robots_txt(url, proxy):
    try:
        # Try fetching the robots.txt file
        robots_url = f"{url}/robots.txt"
        response = requests.get(robots_url, proxies=proxy)
        response.raise_for_status()

        # Check for Sitemap line
        for line in response.text.splitlines():
            if line.lower().startswith("sitemap:"):
                return line.split(":", 1)[1].strip()

    except requests.exceptions.RequestException:
        return None  # Return None if robots.txt can't be fetched

    return None  # Return None if no Sitemap line is found

def get_sitemap(url, proxy):
    sitemap_urls = _get_sitemap(url, proxy)
    if sitemap_urls:
        print("Found Sitemap URLs:", sitemap_urls)
        return sitemap_urls
    print("Sitemap not found, checking robots.txt...")
    sitemap_urls = _get_sitemap_from_robots_txt(url, proxy)
    if sitemap_urls:
        print(f"Found sitemap in robots.txt: {sitemap_urls}")
        return sitemap_urls
    print("No sitemap found.")
    return None
