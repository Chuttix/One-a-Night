#!/usr/bin/env python3
"""Builds gems.json: highly rated films that few people have voted on (hidden gems).
Run it AFTER fetch_movies.py, in the same folder (it skips films already in movies.json).

Usage:
  Windows:    set TMDB_KEY=your_key      then   python fetch_gems.py
  Mac/Linux:  TMDB_KEY=your_key python3 fetch_gems.py

Optional settings (environment variables):
  YEARS=1930-2026   release years to cover
  PER_YEAR=3        pages of 20 films per year (3 = up to 60 per year; 5 = more)
  MIN_VOTES=150     a gem needs at least this many votes (keeps out fake high scores)
  MAX_VOTES=2000    ...and at most this many (so it stays "hidden")
  MIN_RATING=7.0    minimum TMDB rating out of 10
  LANGS=            extra passes for languages, e.g. hi,ta,si,ko,ja,fr,es,de,it
  PER_LANG=15       pages of 20 films for each language in LANGS
  REGION=LK         country for "where to stream"
"""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

KEY = os.environ.get("TMDB_KEY", "").strip()
REGION = os.environ.get("REGION", "LK").upper()
y0, y1 = [int(x) for x in os.environ.get("YEARS", "1930-2026").split("-")]
PER_YEAR = int(os.environ.get("PER_YEAR", "3"))
MIN_VOTES = os.environ.get("MIN_VOTES", "150")
MAX_VOTES = os.environ.get("MAX_VOTES", "2000")
MIN_RATING = os.environ.get("MIN_RATING", "7.0")
LANGS = [x.strip() for x in os.environ.get("LANGS", "").split(",") if x.strip()]
PER_LANG = int(os.environ.get("PER_LANG", "15"))
if not KEY:
    sys.exit("Set TMDB_KEY first. See the comments at the top of this file.")


def get(path, **q):
    headers = {}
    if len(KEY) > 40:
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

have = set()
if os.path.exists("movies.json"):
    with open("movies.json", encoding="utf-8") as f:
        have = {m["id"] for m in json.load(f).get("movies", [])}
    print(f"Skipping the {len(have)} films already in movies.json")
else:
    print("movies.json not found here, so nothing will be skipped.")

base_q = {"language": "en-US", "include_adult": "false", "sort_by": "vote_average.desc",
          "vote_count.gte": MIN_VOTES, "vote_count.lte": MAX_VOTES, "vote_average.gte": MIN_RATING}


def discover(task):
    kind, val, page = task
    q = dict(base_q, page=page)
    if kind == "year":
        q["primary_release_date.gte"] = f"{val}-01-01"
        q["primary_release_date.lte"] = f"{val}-12-31"
    else:
        q["with_original_language"] = val
    return (get("/discover/movie", **q) or {}).get("results", [])


tasks = [("year", y, p) for y in range(y0, y1 + 1) for p in range(1, PER_YEAR + 1)]
tasks += [("lang", l, p) for l in LANGS for p in range(1, PER_LANG + 1)]
print(f"Searching for hidden gems ({len(tasks)} requests)...")
with ThreadPoolExecutor(6) as ex:
    found = list(ex.map(discover, tasks))
base = {}
for res in found:
    for m in res:
        if m["id"] not in have:
            base[m["id"]] = m
print(f"{len(base)} candidate gems. Fetching runtime, trailers, cast and streaming info...")


def detail(m):
    d = get(f"/movie/{m['id']}", language="en-US", append_to_response="videos,watch/providers,credits") or {}
    vids = [v for v in d.get("videos", {}).get("results", []) if v.get("site") == "YouTube"]
    vids.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official", False)))
    prov = d.get("watch/providers", {}).get("results", {}).get(REGION, {})
    cr = d.get("credits", {})
    director = [x["name"] for x in cr.get("crew", []) if x.get("job") == "Director"][:2]
    cast = [x["name"] for x in cr.get("cast", [])[:8]]
    return {
        "id": m["id"], "t": m.get("title", ""), "y": int((m.get("release_date") or "0")[:4] or 0),
        "r": round(m.get("vote_average", 0), 1), "o": m.get("overview", ""), "p": m.get("poster_path") or "",
        "g": [genres[i] for i in m.get("genre_ids", []) if i in genres], "m": d.get("runtime") or 0,
        "yt": vids[0]["key"] if vids else "", "s": [p["provider_name"] for p in prov.get("flatrate", [])],
        "l": m.get("original_language", ""), "tg": d.get("tagline", ""), "rd": d.get("release_date", ""),
        "v": m.get("vote_count", 0), "bd": d.get("backdrop_path") or "", "d": ", ".join(director), "c": cast,
    }


gems = []
with ThreadPoolExecutor(8) as ex:
    for i, rec in enumerate(ex.map(detail, base.values()), 1):
        if rec["t"] and rec["o"] and rec["p"]:
            gems.append(rec)
        if i % 200 == 0:
            print(f"  {i}/{len(base)}")

with open("gems.json", "w", encoding="utf-8") as f:
    json.dump({"region": REGION, "movies": gems}, f, ensure_ascii=False, separators=(",", ":"))
print(f"Done. Saved {len(gems)} hidden gems to gems.json")
