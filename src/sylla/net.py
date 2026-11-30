"""Tiny HTTP helper shared by the lyrics providers."""
import json
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}


def get_json(url):
    """GET `url` and parse it as JSON; any failure gives None."""
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.load(r)
    except Exception:
        return None
