import asyncio
import json
import os

import googlemaps
import nodriver
from nodriver import Config
from nodriver import Element
from utils import Requester
from bs4 import BeautifulSoup
from dotenv import load_dotenv
load_dotenv()

from utils.ProxyGenerator import direct_proxy

gmaps = googlemaps.Client(key=os.getenv("GOOGLE_API_KEY"))

def _get_lat_lon_from_suburb(suburb, country):
    try:
        full_query = f"{suburb}, {country}"
        geocode_result = gmaps.geocode(full_query)
        if geocode_result:
            location = geocode_result[0]['geometry']['location']
            return location['lat'], location['lng']
        return None, None
    except Exception as e:
        print(f"Error getting lat/lng - suburb({suburb}), country({country}) - Exception: " + str(e))
        return None, None

def _get_suburbs_within_radius(lat, lon, radius_m=15000):
    print("Getting all suburbs in radius")
    overpass_url = "https://overpass-api.de/api/interpreter"
    query = f"""
    [out:json];
    (
      node[\"place\"=\"suburb\"](around:{radius_m},{lat},{lon});
      way[\"place\"=\"suburb\"](around:{radius_m},{lat},{lon});
      relation[\"place\"=\"suburb\"](around:{radius_m},{lat},{lon});
    );
    out center;
    """
    response = Requester.get(overpass_url, params={'data': query}, attempts=10)
    if not response or response.status_code != 200:
        print("Failed request for suburbs: ABORTING")
        exit()
    data = response.json()
    if not data['elements']:
        return []
    suburbs = set()
    for el in data['elements']:
        name = el['tags'].get('name')
        if name:
            suburbs.add(name)
    return sorted(list(suburbs))

def build_yellowpages_search_url(clue: str, suburb: str, state: str, postcode: int|str, page_number: int|str):
    """
    Constructs a Yellow Pages search URL with the given parameters.

    :param clue: The search term (e.g., "Plumbers").
    :param suburb: The suburb name (e.g., "Ashmore").
    :param state: The state abbreviation (e.g., "QLD").
    :param postcode: The postal code (e.g., "4214").
    :param page_number: The page number for pagination.
    :return: A string representing the constructed URL.
    """
    base_url = "https://www.yellowpages.com.au/search/listings"
    if postcode:
        query = f"clue={clue.replace(" ", "+")}&locationClue={suburb}%2C+{state}+{str(postcode)}&pageNumber={str(page_number)}"
    else:
        query = f"clue={clue.replace(" ", "+")}&locationClue={suburb}%2C+{state}&pageNumber={str(page_number)}"

    full_url = f"{base_url}?{query}"
    return full_url

def extract_links_from_page(html_content):
    """
    Extracts all the links from <a> elements with a specific class from the given HTML content.

    :param html_content: The HTML content of the page (string).
    :return: A list of URLs (strings) found in the <a> elements.
    """
    # Parse the HTML content with BeautifulSoup
    soup = BeautifulSoup(html_content, 'html.parser')
    # Find all <a> elements with the desired class
    links = soup.find_all('a', class_='MuiButtonBase-root')
    # Extract the href attribute from each <a> element
    urls = [link.get('href') for link in links if link.get('href') and link.get('href').startswith("http")]
    print(urls)
    return urls


async def main():
    config = Config()
    config.headless = False
    proxy = direct_proxy('au')
    config.add_argument(f'--proxy-server="http={proxy};https={proxy};socks5={proxy}"')
    browser = await nodriver.start(config=config)
    with open("yellowpages_wordlist.txt", "r") as f:
        wordlist = f.readlines()
        final = []
        for word in wordlist:
            final.append(word.replace("\n", ""))
        wordlist = final
    wordlist = wordlist
    suburbs = ["Gold Coast"]
    for suburb in suburbs:
        for word in wordlist:
            attempts = 0
            page_number = 0
            links = []
            url = build_yellowpages_search_url(word, suburb, "QLD", None, page_number)
            page = await browser.get(url)
            while attempts < 3:
                await page.wait()
                try:
                    await page.find("Oh no! Sorry, we can't seem to find any exact matches for your search", best_match=True, timeout=1)
                    break
                except:
                    pass
                try:
                    await page.wait_for("div[class*='FreeListing']", timeout=10)  # Adjust timeout as needed
                    await asyncio.sleep(2)
                    content = await page.get_content()
                    new_links = extract_links_from_page(content)
                    for link in new_links:
                        if link in links:
                            attempts = 9999
                            break
                    links.extend(new_links)
                    next_button = await page.find("Next", best_match=True)
                    await next_button.parent.click()
                except Exception as e:
                    print(f"Error waiting for FreeListing element: {str(e)}")
                    attempts += 1
            with open("data.json", "r") as f:
                data = json.load(f)
            data.append({"suburb": suburb, "type": word, "urls": links})
            with open("data.json", "w") as f:
                json.dump(data, f, ensure_ascii=False)

asyncio.run(main())