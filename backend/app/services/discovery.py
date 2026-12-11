import logging

import httpx
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.schemas import DiscoverResult

logger = logging.getLogger(__name__)
YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"


def _cache() -> Redis | None:
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=0.4, socket_timeout=0.4)
        client.ping()
        return client
    except RedisError:
        return None


def discover_youtube(query: str, max_results: int = 12) -> list[DiscoverResult]:
    cache_key = f"discover:youtube:{query.casefold()}:{max_results}"
    client = _cache()
    if client:
        try:
            cached = client.get(cache_key)
            if cached:
                return [DiscoverResult(**item) for item in __import__("json").loads(cached)]
        except RedisError:
            logger.warning("Discovery cache read failed")
    if settings.youtube_api_key:
        response = httpx.get(
            YOUTUBE_SEARCH_URL,
            params={"part": "snippet", "q": query, "type": "video", "maxResults": max_results, "key": settings.youtube_api_key},
            timeout=12,
        )
        response.raise_for_status()
        items = [
            DiscoverResult(
                id=item["id"]["videoId"], title=item["snippet"]["title"],
                description=item["snippet"].get("description", ""),
                url=f"https://www.youtube.com/watch?v={item['id']['videoId']}",
                thumbnail_url=item["snippet"].get("thumbnails", {}).get("high", {}).get("url"),
                channel=item["snippet"].get("channelTitle", ""),
                published_at=item["snippet"].get("publishedAt"), source="youtube",
            ) for item in response.json().get("items", [])
        ]
    elif settings.mock_integrations:
        items = [
            DiscoverResult(
                id=f"mock-{index}-{query.lower().replace(' ', '-')}",
                title=title,
                description=f"A public YouTube result related to {query}. Save it for inspiration; only publish media you own or have licensed.",
                url=f"https://www.youtube.com/watch?v=mock{index:07d}",
                thumbnail_url=f"https://images.unsplash.com/photo-{photo}?auto=format&fit=crop&w=640&q=80",
                channel=channel,
            )
            for index, (title, channel, photo) in enumerate([
                (f"3 visual storytelling ideas for {query}", "Studio North", "1492684223066-81342ee5ff30"),
                (f"How creators make {query} feel cinematic", "Frame by Frame", "1516035069371-29a1b244cc32"),
                (f"A creator's guide to {query}", "The Edit Room", "1516321318423-f06f85e504b3"),
                (f"Behind the scenes: {query}", "Daylight Creative", "1524504388940-b1c1722653e1"),
            ], start=1)
        ][:max_results]
    else:
        raise RuntimeError("YouTube discovery is not configured")
    if client:
        try:
            import json
            client.setex(cache_key, 300, json.dumps([item.model_dump(mode="json") for item in items]))
        except RedisError:
            logger.warning("Discovery cache write failed")
    return items
