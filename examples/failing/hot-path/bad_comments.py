import requests


def fetch_score(url: str) -> int:
    # Workaround: ignoring errors until we figure out schema
    data = requests.get(url, timeout=5)  # type: ignore
    return data.status_code
