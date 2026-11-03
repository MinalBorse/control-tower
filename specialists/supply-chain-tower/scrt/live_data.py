"""
live_data.py
============
OPTIONAL REAL DATA: news from GDELT (a free global news database) and weather from Open-Meteo.

HOW it is used: with USE_LIVE_DATA=true the app shows real headlines and the weather at each
supplier NEXT TO the planted data. Live items go through the SAME verification as planted news.
WHY a fallback? Websites go down, rate-limit, or are blocked by a company proxy. Every function
returns None on any error, and the app then simply shows the offline data. Tests never go online.
"""

import requests

from scrt import config


def fetch_news(query: str, max_records: int = 10, url: str = config.GDELT_URL) -> list[dict] | None:
    """Recent headlines about a supplier or place. None if the site cannot be reached."""
    try:
        response = requests.get(url, params={"query": query, "mode": "ArtList", "format": "json", "maxrecords": max_records},
                                timeout=5)
        response.raise_for_status()
        return [{"title": a.get("title", ""), "outlet": a.get("domain", ""), "date": a.get("seendate", "")[:8],
                 "url": a.get("url", "")} for a in response.json().get("articles", [])]
    except Exception:          # any network or format problem: fall back to offline data
        return None


def fetch_weather(lat: float, lon: float, url: str = config.OPEN_METEO_URL) -> dict | None:
    """Today's maximum wind and rain at a supplier location. None if the site cannot be reached."""
    try:
        response = requests.get(url, params={"latitude": lat, "longitude": lon, "daily": "wind_speed_10m_max,precipitation_sum",
                                             "forecast_days": 3, "timezone": "UTC"}, timeout=5)
        response.raise_for_status()
        daily = response.json()["daily"]
        return {"max_wind_kmh": max(daily["wind_speed_10m_max"]), "rain_mm": sum(daily["precipitation_sum"])}
    except Exception:
        return None
