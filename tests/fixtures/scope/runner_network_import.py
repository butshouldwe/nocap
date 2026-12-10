"""Fixture: a runner imports a network module. D1 says S2_NETWORK_IMPORT."""

MODULE_KIND = "runner"

import urllib.request


def fetch(url: str) -> bytes:
    return urllib.request.urlopen(url).read()
