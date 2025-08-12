import csv
from urllib.parse import urlparse


def process_url(url):
    # Remove http/https and www prefixes
    url = url.lower().replace('https://', '').replace('http://', '').replace('www.', '')

    # Check if it's a Google URL (discard)
    if 'google.' in url:
        return None

    # Parse the URL to extract components
    parsed = urlparse('https://' + url)  # Add scheme for proper parsing
    netloc = parsed.netloc
    path = parsed.path

    # Initialize default values
    processed_url = netloc
    is_local = False
    is_small = False

    # Check for social media (Facebook in this case)
    if 'facebook.com/' in url or 'twitter.com/' in url or 'instagram.com/' in url:
        # For social media, keep the full path and mark as small/local
        processed_url = url.split('?')[0]  # Remove query parameters if any
        is_local = True
        is_small = True
    else:
        # For other URLs, check for location paths
        location_paths = ['/qld/', '/locations/', '/location/']
        has_location = any(loc_path in path for loc_path in location_paths)

        if has_location:
            is_local = False
        else:
            is_local = True

        is_small = False

    return {
        'url': processed_url,
        'is_local': is_local,
        'is_small': is_small
    }


def process_file(input_filename, output_filename):
    with open(input_filename, 'r') as f:
        urls = [line.strip() for line in f if line.strip()]

    processed_data = []
    for url in urls:
        result = process_url(url)
        if result:  # Only include if not None (Google URLs are filtered out)
            processed_data.append(result)

    # Write to CSV
    with open(output_filename, 'w', newline='') as csvfile:
        fieldnames = ['url', 'is_local', 'is_small']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

        writer.writeheader()
        for row in processed_data:
            writer.writerow(row)


if __name__ == '__main__':
    input_file = input("Enter input filename: ")
    output_file = input("Enter output filename (CSV): ")
    process_file(input_file, output_file)
    print(f"Processing complete. Results saved to {output_file}")
