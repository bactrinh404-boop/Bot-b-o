"""Ảnh/GIF NGOÀI: nhúng link (assets.json) hoặc tra Klipy/Giphy theo từ khoá. Luôn có dự phòng (ảnh tự vẽ trong artgen).

Quy tắc bản quyền: chỉ NHÚNG link gốc (không tải về, không re-upload).
Link hỗ trợ trong assets.json:
  - link trực tiếp https://.../xxx.gif
  - trang Klipy:  https://klipy.com/gifs/hakari-hakari-kinji  hoặc  klipy:hakari-hakari-kinji
    (bot tự đổi sang link GIF thật qua Klipy API, cần biến môi trường KLIPY_API_KEY - miễn phí tại partner.klipy.com)
LƯU Ý: Tenor API đã ngừng hoạt động từ 30/06/2026 nên mặc định dùng Klipy.
"""
import json
import os
import random
import re
import time

from . import config as C

_cache = {}  # key -> (time, value)
_warned = set()
KLIPY_PAGE = re.compile(r"^https?://(?:www\.)?klipy\.com/(?:gifs|clips|stickers)/([A-Za-z0-9_\-]+)/?(?:[?#].*)?$")


def _ok(url):
    return isinstance(url, str) and url.startswith("https://") and not KLIPY_PAGE.match(url)


def _klipy_slug(v):
    if not isinstance(v, str):
        return None
    if v.startswith("klipy:"):
        return v[6:].strip() or None
    m = KLIPY_PAGE.match(v.strip())
    return m.group(1) if m else None


def _base(cid):
    return cid[5:] if cid.startswith("boss_") else cid


def _klipy_key():
    """Key Klipy: biến môi trường KLIPY_API_KEY (ưu tiên) -> file jjk/klipy_key.txt."""
    k = os.getenv("KLIPY_API_KEY")
    if k:
        return k.strip()
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "klipy_key.txt"), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def credit(url):
    """Chuỗi ghi nguồn (Klipy yêu cầu hiển thị 'Powered by KLIPY')."""
    return "GIF: Powered by KLIPY" if url and "klipy.com" in url else None


def char_image(cid):
    for k in (cid, _base(cid)):
        a = C.ASSETS.get("characters", {}).get(k, {})
        if _ok(a.get("image")):
            return a["image"]
    return None


def char_thumb(cid):
    for k in (cid, _base(cid)):
        a = C.ASSETS.get("characters", {}).get(k, {})
        for f in ("thumb", "image"):
            if _ok(a.get(f)):
                return a[f]
    return None


# ------------------------------------------------------------------ Klipy
def _media_url(spec):
    """Lấy link GIF từ 1 mục kích cỡ của Klipy (chịu được vài kiểu cấu trúc)."""
    if isinstance(spec, str):
        return spec if spec.startswith("https://") else None
    if isinstance(spec, dict):
        g = spec.get("gif")
        if isinstance(g, dict) and isinstance(g.get("url"), str):
            return g["url"]
        if isinstance(g, str):
            return g
        if isinstance(spec.get("url"), str) and spec["url"].startswith("https://"):
            return spec["url"]
    return None


def klipy_item_url(item):
    """item = 1 phần tử kết quả Klipy ('file' hoặc 'files' -> kích cỡ -> gif -> url). Ưu tiên cỡ vừa để nhẹ."""
    if not isinstance(item, dict):
        return None
    f = item.get("file") or item.get("files") or {}
    if isinstance(f, dict):
        for size in ("md", "hd", "sm", "xs"):
            u = _media_url(f.get(size))
            if u:
                return u
        u = _media_url(f)
        if u:
            return u
    return None


def _klipy_items(js):
    data = js.get("data", js) if isinstance(js, dict) else js
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            return data["data"]
        return [data]
    return data if isinstance(data, list) else []


async def _get_json(url, params=None):
    import aiohttp
    gs = C.ASSETS.get("gif_search", {})
    timeout = aiohttp.ClientTimeout(total=gs.get("timeout", 4))
    async with aiohttp.ClientSession(timeout=timeout) as s:
        async with s.get(url, params=params) as r:
            if r.status != 200:
                return None
            return await r.json()


def _cached(key, hours):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < hours * 3600:
        return True, hit[1]
    return False, None


async def klipy_resolve(slug):
    """slug -> link GIF trực tiếp (hoặc None nếu thiếu key/lỗi mạng)."""
    key = _klipy_key()
    if not key:
        if "nokey" not in _warned:
            _warned.add("nokey")
            print("ℹ️ JJK: có link Klipy trong assets.json nhưng chưa đặt KLIPY_API_KEY -> dùng ảnh tự vẽ.")
        return None
    hours = C.ASSETS.get("gif_search", {}).get("cache_hours", 6)
    hit, val = _cached(("slug", slug), hours * 4)
    if hit:
        return val
    try:
        js = await _get_json(f"https://api.klipy.com/api/v1/{key}/gifs/{slug}")
        urls = [u for u in (klipy_item_url(i) for i in _klipy_items(js or {})) if u]
    except Exception as e:
        print(f"⚠️ JJK Klipy lỗi ({type(e).__name__}): {e}")
        return None
    url = urls[0] if urls else None
    _cache[("slug", slug)] = (time.time(), url)
    return url


async def resolve(ref):
    """link/slug trong assets.json -> link GIF trực tiếp dùng được cho embed."""
    slug = _klipy_slug(ref)
    if slug:
        return await klipy_resolve(slug)
    return ref if _ok(ref) else None


async def _pick(v):
    if isinstance(v, str):
        v = [v]
    v = [u for u in (v or []) if isinstance(u, str)]
    random.shuffle(v)
    for u in v:
        r = await resolve(u)
        if r:
            return r
    return None


async def _search(query):
    gs = C.ASSETS.get("gif_search", {})
    if not gs.get("enabled"):
        return None
    prov = gs.get("provider", "klipy")
    hours = gs.get("cache_hours", 6)
    hit, urls = _cached((prov, query), hours)
    if not hit:
        urls = []
        try:
            if prov == "giphy":
                key = os.getenv("GIPHY_API_KEY")
                if key:
                    js = await _get_json("https://api.giphy.com/v1/gifs/search", {"api_key": key, "q": query, "limit": 8, "rating": "pg-13"})
                    urls = [d["images"]["original"]["url"] for d in (js or {}).get("data", [])]
            elif prov == "tenor":
                if "tenor" not in _warned:
                    _warned.add("tenor")
                    print("⚠️ JJK: Tenor API đã ngừng từ 30/06/2026 - hãy đổi gif_search.provider sang \"klipy\".")
                key = os.getenv("TENOR_API_KEY")
                if key:
                    js = await _get_json("https://tenor.googleapis.com/v2/search", {"q": query, "key": key, "client_key": "jjk_bot", "limit": 8, "media_filter": "gif"})
                    urls = [x["media_formats"]["gif"]["url"] for x in (js or {}).get("results", [])]
            else:  # klipy
                key = _klipy_key()
                if key:
                    js = await _get_json(f"https://api.klipy.com/api/v1/{key}/gifs/search", {"q": query, "page": 1, "per_page": 12})
                    urls = [u for u in (klipy_item_url(i) for i in _klipy_items(js or {})) if u]
        except Exception as e:
            print(f"⚠️ JJK tìm GIF lỗi ({type(e).__name__}): {e}")
            return None
        _cache[(prov, query)] = (time.time(), urls)
    return random.choice(urls) if urls else None


async def domain_gif(char):
    """GIF thật của lãnh địa: link trong assets.json -> tìm kiếm tự động -> None (khi đó bot dùng GIF tự vẽ)."""
    ids = [char["id"], _base(char["id"])]
    for k in ids:
        u = await _pick(C.ASSETS.get("domains", {}).get(k, {}).get("gif"))
        if u:
            return u
    q = C.ASSETS.get("gif_search", {}).get("domain_query", "{name} domain expansion jujutsu kaisen").format(name=char["name"])
    return await _search(q)


async def clash_gif(chars):
    """GIF xung đột riêng cho một cặp nhân vật: assets.json -> clash.<id1>+<id2>.gif (id xếp theo abc, vd gojo+sukuna)."""
    ids = sorted({_base(c["id"]) for c in chars})
    table = C.ASSETS.get("clash", {})
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            u = await _pick(table.get(f"{a}+{b}", {}).get("gif"))
            if u:
                return u
    return None


async def move_gif(move):
    return await _pick(C.ASSETS.get("moves", {}).get(move["id"], {}).get("gif"))


# ------------------------------------------------------------------ quản trị (lệnh !jjk setgif / xoagif)
KINDS = {"lanhdia": ("domains", "gif"), "domain": ("domains", "gif"), "chieu": ("moves", "gif"), "move": ("moves", "gif"),
         "anh": ("characters", "image"), "image": ("characters", "image"), "thumb": ("characters", "thumb")}


def _path():
    return os.path.join(C.BASE, "assets.json")


def _write(data):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _path())


def set_asset(kind, key, ref):
    """Thêm link vào assets.json rồi nạp lại. Trả về (ok, thông báo)."""
    if kind not in KINDS:
        return False, "Loại không hợp lệ: dùng lanhdia | chieu | anh | thumb."
    ref = ref.strip().strip("<>")
    if not (_klipy_slug(ref) or _ok(ref)):
        return False, "Link phải bắt đầu bằng https:// (link GIF trực tiếp, hoặc trang klipy.com/gifs/...)."
    sect, field = KINDS[kind]
    if sect != "moves" and key not in C.CHARS and key not in C.BOSSES:
        return False, f"Không có nhân vật `{key}`."
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    ent = data.setdefault(sect, {}).setdefault(key, {})
    if field == "gif":
        lst = ent.setdefault("gif", [])
        if isinstance(lst, str):
            lst = ent["gif"] = [lst]
        if ref not in lst:
            lst.append(ref)
    else:
        ent[field] = ref
    _write(data)
    ok, msg = C.load()
    return ok, ("Đã lưu link." if ok else f"Lưu rồi nhưng nạp lỗi: {msg}")


def del_asset(kind, key):
    if kind not in KINDS:
        return False, "Loại không hợp lệ."
    sect, field = KINDS[kind]
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return False, "Chưa có assets.json."
    ent = data.get(sect, {}).get(key)
    if not ent or field not in ent:
        return False, "Không có link nào để xoá."
    del ent[field]
    if not ent:
        del data[sect][key]
    _write(data)
    C.load()
    return True, "Đã xoá link."
