#!/usr/bin/env python3
"""Builds movies.json from TMDB for the One a Night site.

Usage (in this folder):
  Mac/Linux:  TMDB_KEY=your_key python3 fetch_movies.py
  Windows:    set TMDB_KEY=your_key   then   python fetch_movies.py

Optional settings (environment variables):
  PAGES=100        pages of 20 films each (100 = about 2,000 films, max 500)
  MIN_VOTES=1500   only films with at least this many TMDB votes
  REGION=LK        country for "where to stream" (two-letter code)
"""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

KEY = os.environ.get("TMDB_KEY", "").strip()
PAGES = min(int(os.environ.get("PAGES", "100")), 500)
MIN_VOTES = os.environ.get("MIN_VOTES", "1500")
REGION = os.environ.get("REGION", "LK").upper()
if not KEY:
    sys.exit("Set TMDB_KEY first (your TMDB API key or Read Access Token). See the comments at the top of this file.")


def get(path, **q):
    headers = {}
    if len(KEY) > 40:  # long value = v4 Read Access Token
        headers["Authorization"] = "Bearer " + KEY
    else:
        q["api_key"] = KEY
    url = "https://api.themoviedb.org/3" + path + "?" + urllib.parse.urlencode(q)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
                return json.load(r)
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


genres = {g["id"]: g["name"] for g in (get("/genre/movie/list", language="en-US") or {}).get("genres", [])}
if not genres:
    sys.exit("Could not reach TMDB. Check your key and internet connection.")


def discover(page):
    return (get("/discover/movie", language="en-US", include_adult="false", sort_by="vote_count.desc",
                **{"vote_count.gte": MIN_VOTES, "vote_average.gte": "6.0"}, page=page) or {}).get("results", [])


print(f"Listing films ({PAGES} pages)...")
with ThreadPoolExecutor(6) as ex:
    pages = list(ex.map(discover, range(1, PAGES + 1)))
base = {}
for res in pages:
    for m in res:
        base[m["id"]] = m
print(f"{len(base)} films found. Fetching runtime, trailers and streaming info...")


def detail(m):
    d = get(f"/movie/{m['id']}", language="en-US", append_to_response="videos,watch/providers,credits") or {}
    vids = [v for v in d.get("videos", {}).get("results", []) if v.get("site") == "YouTube"]
    vids.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official", False)))
    prov = d.get("watch/providers", {}).get("results", {}).get(REGION, {})
    cr = d.get("credits", {})
    director = [x["name"] for x in cr.get("crew", []) if x.get("job") == "Director"][:2]
    cast = [x["name"] for x in cr.get("cast", [])[:8]]
    return {
        "id": m["id"],
        "t": m.get("title", ""),
        "y": int((m.get("release_date") or "0")[:4] or 0),
        "r": round(m.get("vote_average", 0), 1),
        "o": m.get("overview", ""),
        "p": m.get("poster_path") or "",
        "g": [genres[i] for i in m.get("genre_ids", []) if i in genres],
        "m": d.get("runtime") or 0,
        "yt": vids[0]["key"] if vids else "",
        "s": [p["provider_name"] for p in prov.get("flatrate", [])],
        "l": m.get("original_language", ""),
        "tg": d.get("tagline", ""),
        "rd": d.get("release_date", ""),
        "v": m.get("vote_count", 0),
        "bd": d.get("backdrop_path") or "",
        "d": ", ".join(director),
        "c": cast,
    }


movies = []
with ThreadPoolExecutor(8) as ex:
    for i, rec in enumerate(ex.map(detail, base.values()), 1):
        if rec["t"] and rec["o"]:
            movies.append(rec)
        if i % 200 == 0:
            print(f"  {i}/{len(base)}")

with open("movies.json", "w", encoding="utf-8") as f:
    json.dump({"region": REGION, "movies": movies}, f, ensure_ascii=False, separators=(",", ":"))
print(f"Done. Saved {len(movies)} films to movies.json")
