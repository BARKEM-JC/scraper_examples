import json
import concurrent.futures
import os

import googlemaps
from googlemaps.exceptions import _RetriableRequest, ApiError
import time
import math

from utils import Requester

gmaps = googlemaps.Client(key=os.getenv("GOOGLE_API_KEY"))

PLACES_COST_PER_1000 = 32.0
DETAILS_COST_PER_1000 = 17.0


def _generate_grid(center_lat, center_lng, radius_km, step_km, max_points):
    km_per_degree = 111
    delta = step_km / km_per_degree
    num_steps = int(radius_km / step_km)
    points = []
    point_count = 0

    for dx in range(-num_steps, num_steps + 1):
        for dy in range(-num_steps, num_steps + 1):
            if point_count >= max_points:
                return points
            lat = center_lat + dx * delta
            lng = center_lng + dy * delta / math.cos(math.radians(center_lat))
            if _haversine(center_lat, center_lng, lat, lng) <= radius_km:
                points.append((lat, lng))
                point_count += 1
    return points


def _haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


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
    response = Requester.get(overpass_url, params={'data': query})
    if response.status_code != 200:
        print("Failed request for suburbs: ABORTING")
        exit()
    data = response.json()
    if not data['elements']:
        print("Failed to get suburbs, generating grid instead")
        return True, _generate_grid(lat, lon, radius_m / 1000, 2)
    suburbs = set()
    for el in data['elements']:
        name = el['tags'].get('name')
        if name:
            suburbs.add(name)
    return False, sorted(list(suburbs))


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


def _get_businesses_from_point(lat, lng, radius=500, max_retries=5):
    delay = 1
    places = []
    seen_place_ids = set()
    try:
        response = gmaps.places_nearby(location=(lat, lng), radius=radius, type='establishment')
        places.extend(response.get('results', []))
        seen_place_ids.update(p['place_id'] for p in response.get('results', []))
        while 'next_page_token' in response:
            time.sleep(2)
            response = gmaps.places_nearby(page_token=response['next_page_token'])
            new_places = [p for p in response.get('results', []) if p['place_id'] not in seen_place_ids]
            seen_place_ids.update(p['place_id'] for p in new_places)
            places.extend(new_places)
    except Exception as e:
        print(f"Error fetching businesses at ({lat}, {lng}): {e}")
    return places


def _get_place_details(place_id, max_retries=5):
    delay = 1
    for attempt in range(max_retries):
        try:
            details = gmaps.place(place_id=place_id, fields=['website', 'types', 'business_status'])
            if details and details.get('result'):
                result = details['result']
                if 'website' in result and (result.get('business_status') in ["OPERATIONAL", None]):
                    return result
            return None
        except ApiError as e:
            if e.status in ["OVER_QUERY_LIMIT", "RESOURCE_EXHAUSTED"]:
                time.sleep(delay)
                delay *= 2
            else:
                break
        except _RetriableRequest as e:
            time.sleep(delay)
            delay *= 2
        except Exception:
            break
    return None


def collect_all_businesses(suburb, country, total_radius_km=15, budget_usd=1):
    center_lat, center_lng = _get_lat_lon_from_suburb(suburb, country)
    if not center_lat or not center_lng:
        return None

    suburbs_are_coords, suburbs = _get_suburbs_within_radius(center_lat, center_lng, radius_m=total_radius_km * 1000)
    print(f"Found {len(suburbs)} suburbs within {total_radius_km} km radius.")

    seen_ids = set()
    all_businesses = []

    # Estimate cost per suburb grid point (1 places_nearby + N place_details)
    est_places_per_point = 30  # Conservative avg
    est_cost_per_point = (PLACES_COST_PER_1000 / 1000) + (DETAILS_COST_PER_1000 / 1000 * est_places_per_point)
    max_points = int(budget_usd / est_cost_per_point)
    print(f"Budget ${budget_usd} allows approx. {max_points} grid points total.")

    grid_points_pool = []
    total_points = 0

    for sub in suburbs:
        lat, lng = _get_lat_lon_from_suburb(sub, country) if not suburbs_are_coords else sub
        if lat is None or lng is None:
            continue
        grid_points = _generate_grid(lat, lng, radius_km=1.5, step_km=0.75, max_points=max_points - total_points)
        total_points += len(grid_points)
        for point in grid_points:
            grid_points_pool.append((sub, point))
        if total_points >= max_points:
            break

    def collect_from_point(sub, point):
        lat, lng = point
        local_businesses = []
        places = _get_businesses_from_point(lat, lng)
        for place in places:
            pid = place['place_id']
            if pid not in seen_ids:
                seen_ids.add(pid)
                details = _get_place_details(pid)
                if not details:
                    continue
                local_businesses.append({
                    'name': place.get('name'),
                    'address': place.get('vicinity'),
                    'suburb': sub if not suburbs_are_coords else "COORDINATE",
                    'country': country,
                    'lat': place['geometry']['location']['lat'],
                    'lng': place['geometry']['location']['lng'],
                    'place_id': pid,
                    'website': details.get('website'),
                    'types': details.get('types'),
                    'status': details.get('business_status')
                })
        time.sleep(1.0)
        return local_businesses

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(collect_from_point, sub, pt) for sub, pt in grid_points_pool]
        for future in concurrent.futures.as_completed(futures):
            all_businesses.extend(future.result())

    with open(f"{suburb}-{country}_budget-${budget_usd}-businesses.json", "w", encoding="utf-8") as f:
        json.dump(all_businesses, f, indent=2, ensure_ascii=False)

    return all_businesses