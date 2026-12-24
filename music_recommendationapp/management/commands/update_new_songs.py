"""Refresh new_songs.json: this year's Indian songs by category, from Apple's public song search.

Only names, links, cover pictures and Apple's official short previews are listed. No song is copied.
"""
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

PUNJABI = {914892130, 1484701109, 1585737475, 1257856923, 1426451834}  # Karan Aujla, AP Dhillon, Shubh, Sidhu Moose Wala, Arjan Dhillon
ARTISTS = [
    484568188, 213157068, 19715559, 916202352, 1159736220, 376648045, 1086921576, 189711536,  # Hindi
    1388609753, 214832525, 423087540,                                                        # Indian pop
    1841842116, 273046345, 401698843, 898564990, 287535901, 317630943,                       # Telugu
    480976476, 3249567, 366286202, 561507776, 117755361, 908568830,                          # Tamil
    827484156, 334329518, 306009582, 1174881357, 518569607, 1093796902, 1484987319,          # Malayalam, Kannada
    278819365, 1106652351, 311899653, 390449096, 499887404,                                  # Marathi, Bengali
    1499912289, 18485023, *sorted(PUNJABI),
]
CATEGORIES = {  # shown on the site: Apple's names for it
    "Telugu": {"Telugu"}, "Hindi": {"Bollywood"}, "Tamil": {"Tamil"}, "Punjabi": {"Punjabi", "Punjabi Pop"},
    "Malayalam": {"Malayalam"}, "Kannada": {"Kannada"}, "Marathi": {"Marathi"}, "Bengali": {"Bengali"},
    "Indian Pop": {"Indian Pop"}, "Devotional": {"Devotional & Spiritual"},
}
PUNJABI_POP = {"Worldwide", "Pop", "Hip-Hop/Rap", "Indian Pop"}
NOT_NEW = re.compile(r"lo-?fi|remix|\bmix\b|slowed|reverb|version|karaoke|instrumental|theme|jukebox|mashup|rendition|reprise|"
                     r"unplugged|\blive\b|\bbgm\b|cover|flip|medley|trailer|teaser|dialogue|\bhits\b|best of|collection|"
                     r"essentials|love songs|songs of|\b8d\b|recreat|vocals|\bedit\b|brazil|glimpse|orchestral|2\.0|revisited|remaster|anniversary", re.I)
PER_CATEGORY, PER_ALBUM = 15, 2


def plain(text):
    return re.sub(r"\W+", " ", re.sub(r"[(\[].*", "", text)).strip().lower()


def film(song):
    name = re.search(r'from "([^"]+)"', song["trackName"], re.I)
    return plain(name.group(1) if name else song.get("collectionName", ""))


def fetch(ids, **options):
    query = urllib.parse.urlencode({"id": ",".join(map(str, ids)), "country": "IN", "entity": "song", "limit": 200, **options})
    with urllib.request.urlopen("https://itunes.apple.com/lookup?" + query, timeout=40) as reply:
        return [row for row in json.load(reply)["results"] if row["wrapperType"] == "track"]


def category_of(song):
    genre = song.get("primaryGenreName")
    if song["artistId"] in PUNJABI and genre in PUNJABI_POP:
        return "Punjabi"
    return next((name for name, genres in CATEGORIES.items() if genre in genres), None)


def choose(popular, recent, year, today):
    """Pick new songs. Old hits put out again this year are left out."""
    songs = {song["trackId"]: song for song in popular + recent}.values()
    old = [song for song in songs if song["releaseDate"][:4] < year]
    old_titles, old_films = {plain(s["trackName"]) for s in old}, {film(s) for s in old}
    chosen, titles, albums = {name: [] for name in CATEGORIES}, set(), {}
    well_known = {song["trackId"] for song in popular}
    newest = sorted(songs, key=lambda s: s["releaseDate"], reverse=True)
    for song in sorted(newest, key=lambda s: s["trackId"] not in well_known):
        name, title, album = category_of(song), plain(song["trackName"]), film(song)
        if (not name or not title or not song.get("previewUrl") or not year <= song["releaseDate"][:10] <= today
                or song.get("trackExplicitness") == "explicit" or title in old_titles or album in old_films
                or title in titles or albums.get(album, 0) >= PER_ALBUM or len(chosen[name]) >= PER_CATEGORY
                or NOT_NEW.search(song["trackName"] + " " + song.get("collectionName", ""))):
            continue
        titles.add(title)
        albums[album] = albums.get(album, 0) + 1
        chosen[name].append({
            "id": song["trackId"], "title": song["trackName"], "singer": song["artistName"],
            "released": song["releaseDate"][:10], "preview": song["previewUrl"], "link": song["trackViewUrl"],
            "cover": song["artworkUrl100"].replace("100x100", "300x300"),
        })
    return {name: songs for name, songs in chosen.items() if songs}


class Command(BaseCommand):
    help = "Refresh the list of this year's Indian songs."

    def handle(self, *args, **options):
        today = timezone.localdate().isoformat()
        groups = [ARTISTS[i:i + 5] for i in range(0, len(ARTISTS), 5)]
        try:
            with ThreadPoolExecutor(3) as pool:
                popular = [song for part in pool.map(fetch, groups) for song in part]
                recent = [song for part in pool.map(lambda ids: fetch(ids, sort="recent"), groups) for song in part]
        except (OSError, ValueError, KeyError) as problem:
            raise CommandError(f"Apple's song search did not answer, so the old list is kept: {problem}")
        categories = choose(popular, recent, today[:4], today)
        if not categories:
            raise CommandError("No new songs were found, so the old list is kept.")
        path = Path(settings.BASE_DIR, "new_songs.json")
        path.write_text(json.dumps({"year": today[:4], "updated": today, "categories": categories},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        for name, songs in categories.items():
            self.stdout.write(f"{name}: {len(songs)}")