"""Fetch the open elevation tiles and land outline used by the 3D sensor map."""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from time import sleep

import httpx
from PIL import Image


ASSETS = Path(__file__).resolve().parents[1] / "apps/windows/src/renderer/assets"
BOUNDS = (79.05, 5.70, 82.05, 10.05)
MIN_ZOOM, MAX_ZOOM = 5, 11
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
NATURAL_EARTH = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/"
    "geojson/ne_10m_admin_0_countries.geojson"
)
PNG = b"\x89PNG\r\n\x1a\n"
BELOW_SEA_LEVEL = [255] * 128 + [0] * 128


def tile(longitude, latitude, zoom):
    scale = 2**zoom
    return (
        int((longitude + 180) / 360 * scale),
        int((1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * scale),
    )


def tile_addresses():
    west, south, east, north = BOUNDS
    for zoom in range(MIN_ZOOM, MAX_ZOOM + 1):
        left, top = tile(west, north, zoom)
        right, bottom = tile(east, south, zoom)
        for column in range(left, right + 1):
            for row in range(top, bottom + 1):
                yield zoom, column, row


def get_data(client, url):
    for attempt in range(3):
        try:
            response = client.get(url)
            response.raise_for_status()
            return response.content
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500:
                if error.response.status_code != 429:
                    raise
            if attempt == 2:
                raise
            sleep(attempt + 1)


def download_tile(client, address):
    zoom, column, row = address
    path = ASSETS / f"elevation/{zoom}/{column}/{row}.png"
    existing = path.read_bytes() if path.is_file() else b""
    payload = existing if existing.startswith(PNG) else get_data(client, TERRARIUM.format(z=zoom, x=column, y=row))
    if not payload.startswith(PNG):
        raise ValueError(f"Unexpected content from terrain tile {address}")
    with Image.open(BytesIO(payload)) as tile_image:
        image = tile_image.convert("RGB")
    # Terrarium encodes elevations below zero with red < 128. Keep the ocean surface flat.
    depth = image.getchannel("R").point(BELOW_SEA_LEVEL)
    if depth.getbbox() is None and existing == payload:
        return
    image.paste((128, 0, 0), mask=depth)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".part")
    image.save(temp, format="PNG", compress_level=7)
    temp.replace(path)


def write_outline(client):
    path = ASSETS / "sri-lanka.geojson"
    if path.exists():
        return
    world = json.loads(get_data(client, NATURAL_EARTH))
    island = next(feature for feature in world["features"] if feature["properties"].get("ADMIN") == "Sri Lanka")
    path.write_text(json.dumps({
        "type": "Feature", "properties": {"name": "Sri Lanka"}, "geometry": island["geometry"],
    }, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    addresses = list(tile_addresses())
    with httpx.Client(trust_env=False, timeout=30) as client, ThreadPoolExecutor(max_workers=12) as workers:
        list(workers.map(lambda address: download_tile(client, address), addresses))
        write_outline(client)
    print(f"Ready for hosted maps: {len(addresses)} elevation tiles and the Sri Lanka outline.")
