"""Build the allowlisted archive for the hosted SlopeFlow LK drill."""

import argparse
import hashlib
from pathlib import Path
import tarfile


ROOT = Path(__file__).resolve().parent.parent
RENDERER = ROOT / "apps/windows/src/renderer"
APP_FILES = (
    "requirements-pilot.txt",
    "requirements-adk-runtime.txt",
    "backend/agents/pilot_advisory.py",
    "backend/app/pilot.py",
    "backend/app/officer_google.py",
    "backend/app/pilot_nodes.json",
    "backend/app/pilot_push.py",
    "backend/app/pilot_reports.py",
    "backend/app/pilot_schemas.py",
    "backend/app/pilot_store.py",
    "backend/migrations/001_dual_hazard.sql",
    "backend/rules/pilot.py",
    "backend/sim/gauge_frame.py",
    "backend/sim/pilot.py",
    "deploy/alwaysdata/install.sh",
    "deploy/alwaysdata/start.sh",
    *(f"apps/windows/src/renderer/{name}" for name in (
        "atlas.js", "console.css", "console.js", "google-map.html", "google-map.js", "index.html",
        "reports.css", "reports.js", "report-chart.html", "report-chart.js", "technology.js",
        "terrain-map.html", "terrain-map.css", "terrain-map.mjs", "assets/sri-lanka.geojson", "assets/slopeflow-logo.png", "assets/slopeflow.ico",
        "assets/maplibre/LICENSE.txt", "assets/maplibre/maplibre-gl.css",
        "assets/maplibre/maplibre-gl.mjs", "assets/maplibre/maplibre-gl-shared.mjs",
        "assets/maplibre/maplibre-gl-worker.mjs",
    )),
)


def build_archive(destination: Path) -> str:
    terrain_tiles = sorted((RENDERER / "assets/elevation").glob("[0-9]*/[0-9]*/[0-9]*.png"))
    if not terrain_tiles:
        raise ValueError("Terrain tiles are missing. Run scripts/fetch-sri-lanka-terrain.py.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(destination, "w:gz") as archive:
        for name in (*APP_FILES, *(path.relative_to(ROOT).as_posix() for path in terrain_tiles)):
            source = ROOT / name
            if not source.is_file() or source.is_symlink():
                raise ValueError(f"Hosting source must be a regular file: {name}")
            archive.add(source, name, recursive=False)
    with destination.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/hosting/floodsentinel.tar.gz")
    options = parser.parse_args()
    checksum = build_archive(options.output)
    print(f"{checksum}  {options.output}")
