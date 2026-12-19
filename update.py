#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx"]
# ///
"""Build apps.json from apps.toml and the latest GitHub releases.

The output is fully regenerated on each run; the workflow commits it only if
it changed. Any error exits non-zero so a broken run fails loudly.
"""

import json
import os
import re
import tomllib
from pathlib import Path

import httpx

ROOT = Path(__file__).parent
SCRIPT_KEYS = {"repo", "releases", "builds"}

client = httpx.Client(
    base_url="https://api.github.com",
    headers={"Accept": "application/vnd.github+json"}
    | ({"Authorization": f"Bearer {t}"} if (t := os.environ.get("GITHUB_TOKEN")) else {}),
    timeout=30,
)


def fetch_versions(app: dict) -> list[dict]:
    resp = client.get(f"/repos/{app['repo']}/releases", params={"per_page": 30})
    resp.raise_for_status()
    releases = [r for r in resp.json() if not r["draft"] and not r["prerelease"]]

    versions = []
    for release in releases[: app.get("releases", 5)]:
        for build in app["builds"]:
            asset = next(
                (a for a in release["assets"] if re.fullmatch(build["asset"], a["name"])),
                None,
            )
            if not asset:
                continue
            version = release["tag_name"].removeprefix("v")
            if label := build.get("label"):
                version += f" ({label})"
            versions.append(
                {
                    "version": version,
                    "date": release["published_at"],
                    "localizedDescription": release["body"] or "",
                    "downloadURL": asset["browser_download_url"],
                    "size": asset["size"],
                }
            )

    if not versions:
        raise SystemExit(f"{app['name']}: no release assets matched in {app['repo']}")
    return versions


def build_app(app: dict) -> dict:
    versions = fetch_versions(app)
    latest = versions[0]
    print(f"{app['name']}: {latest['version']} ({len(versions)} versions)")
    return {k: v for k, v in app.items() if k not in SCRIPT_KEYS} | {
        "versions": versions,
        # Legacy top-level fields, for clients that don't read `versions`.
        "version": latest["version"],
        "versionDate": latest["date"],
        "versionDescription": latest["localizedDescription"],
        "downloadURL": latest["downloadURL"],
        "size": latest["size"],
    }


def main():
    config = tomllib.loads((ROOT / "apps.toml").read_text())
    source = config["source"] | {"apps": [build_app(a) for a in config["apps"]]}
    (ROOT / "apps.json").write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
