"""Tiny HTTP helper shared by the lyrics providers."""
import json
import urllib.error
import urllib.request

from . import HOMEPAGE, __version__

# lrclib asks clients to say who they are; NetEase accepts it too
UA = {"User-Agent": f"sylla/{__version__} (+{HOMEPAGE})"}
TIMEOUT = 8


class Offline(Exception):
    """The server could not be reached (no network, DNS, timeout...)."""


def get_json(url):
    """GET `url` and parse it as JSON. A server that answers with an error or
    with something that is not JSON gives None; no answer at all raises Offline."""
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except urllib.error.HTTPError:  # it answered, just not with lyrics
        return None
    except (urllib.error.URLError, OSError) as e:  # OSError covers timeouts
        raise Offline(str(e)) from e
    except ValueError:  # not JSON
        return None
