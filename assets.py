"""Ảnh/GIF: chỉ nhúng link gốc (assets.json) hoặc tra Tenor/Giphy theo từ khoá. Luôn có phương án dự phòng."""
import os
import random
import time

from . import config as C

_cache = {}  # query -> (time, [urls])


def _ok(url):
    return isinstance(url, str) and url.startswith("https://")


def char_image(cid):
    a = C.ASSETS.get("characters", {}).get(cid, {})
    return a.get("image") if _ok(a.get("image")) else None


def char_thumb(cid):
    a = C.ASSETS.get("characters", {}).get(cid, {})
    for k in ("thumb", "image"):
        if _ok(a.get(k)):
            return a[k]
    return None


def _pick(v):
    if isinstance(v, str):
        v = [v]
    v = [u for u in (v or []) if _ok(u)]
    return random.choice(v) if v else None


async def _search(query):
    gs = C.ASSETS.get("gif_search", {})
    if not gs.get("enabled"):
        return None
    hours = gs.get("cache_hours", 6)
    hit = _cache.get(query)
    if hit and time.time() - hit[0] < hours * 3600:
        return _pick(hit[1])
    prov = gs.get("provider", "tenor")
    try:
        import aiohttp
        timeout = aiohttp.ClientTimeout(total=gs.get("timeout", 4))
        async with aiohttp.ClientSession(timeout=timeout) as s:
            if prov == "giphy":
                key = os.getenv("GIPHY_API_KEY")
                if not key:
                    return None
                url = "https://api.giphy.com/v1/gifs/search"
                params = {"api_key": key, "q": query, "limit": 8, "rating": "pg-13"}
                async with s.get(url, params=params) as r:
                    if r.status != 200:
                        return None
                    js = await r.json()
                urls = [d["images"]["original"]["url"] for d in js.get("data", [])]
            else:
                key = os.getenv("TENOR_API_KEY")
                if not key:
                    return None
                url = "https://tenor.googleapis.com/v2/search"
                params = {"q": query, "key": key, "client_key": "jjk_bot", "limit": 8, "media_filter": "gif",
                          "contentfilter": "medium"}
                async with s.get(url, params=params) as r:
                    if r.status != 200:
                        return None
                    js = await r.json()
                urls = [x["media_formats"]["gif"]["url"] for x in js.get("results", [])]
    except Exception as e:
        print(f"⚠️ JJK tìm GIF lỗi ({type(e).__name__}): {e}")
        return None
    _cache[query] = (time.time(), urls)
    return _pick(urls)


async def domain_gif(char):
    url = _pick(C.ASSETS.get("domains", {}).get(char["id"], {}).get("gif"))
    if url:
        return url
    q = C.ASSETS.get("gif_search", {}).get("domain_query", "{name} domain expansion").format(name=char["name"])
    return await _search(q)


async def move_gif(move):
    return _pick(C.ASSETS.get("moves", {}).get(move["id"], {}).get("gif"))
