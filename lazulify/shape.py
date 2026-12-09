"""Turn SpotAPI's GraphQL-shaped results into small, stable records for the interface.

Everything here works on plain JSON (``spotapi.to_dict`` output or raw web-player
payloads) and reads fields defensively: Spotify changes these shapes without notice,
and a missing cover must never take a whole page down.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Mapping
from typing import Any

Json = dict[str, Any]

_TAG = re.compile(r"<[^>]+>")
_SNAKE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def snake(value: Any) -> Any:
    """Convert raw camelCase web-player payloads to the snake_case the shapers read."""
    if isinstance(value, Mapping):
        return {
            (_SNAKE.sub("_", key).lower().lstrip("_") if isinstance(key, str) else key): snake(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [snake(item) for item in value]
    return value


def rows(value: Any) -> list[Any]:
    """A list as it is; anything else found where a list belongs counts as no rows."""
    return value if isinstance(value, list) else []


def dig(value: Any, *path: str | int) -> Any:
    """Walk nested mappings and lists; any missing step yields None."""
    for step in path:
        if isinstance(step, int):
            if not isinstance(value, list) or not -len(value) <= step < len(value):
                return None
            value = value[step]
        else:
            if not isinstance(value, Mapping):
                return None
            value = value.get(step)
    return value


def plain(text: Any) -> str:
    """Strip the anchor markup Spotify embeds in descriptions and biographies."""
    if not isinstance(text, str):
        return ""
    return html.unescape(_TAG.sub("", text)).strip()


def uri_id(uri: str) -> str:
    return uri.rsplit(":", 1)[-1]


def uri_kind(uri: str) -> str:
    parts = uri.split(":")
    if len(parts) >= 4 and parts[1] == "user" and parts[-1] == "collection":
        return "collection"
    return parts[1] if len(parts) > 2 else ""


def _sources(obj: Any) -> list[Json]:
    """Find the image source list wherever this kind of resource keeps it."""
    for path in (
        ("cover_art", "sources"),
        ("visuals", "avatar_image", "sources"),
        ("images", "items", 0, "sources"),
        ("avatar", "sources"),
        ("image", "sources"),
        ("album_of_track", "cover_art", "sources"),
        ("cover", "sources"),
        ("sources",),
    ):
        found = dig(obj, *path)
        if isinstance(found, list) and found:
            return [item for item in found if isinstance(item, Mapping) and item.get("url")]
    return []


def images(obj: Any) -> tuple[str | None, str | None]:
    """Return a list-sized cover (about 300px) and the largest one available."""
    sources = _sources(obj)
    if not sources:
        return None, None

    def width(item: Json) -> int:
        value = item.get("width") or item.get("height")
        return value if isinstance(value, int) else 300

    medium = min(sources, key=lambda item: abs(width(item) - 300))
    large = max(sources, key=width)
    return medium["url"], large["url"]


def color(obj: Any) -> str | None:
    for path in (
        ("cover_art", "extracted_colors", "color_dark", "hex"),
        ("images", "items", 0, "extracted_colors", "color_dark", "hex"),
        ("visuals", "avatar_image", "extracted_colors", "color_dark", "hex"),
        ("album_of_track", "cover_art", "extracted_colors", "color_dark", "hex"),
    ):
        found = dig(obj, *path)
        if isinstance(found, str) and found.startswith("#"):
            return found
    return None


def artists(obj: Any) -> list[Json]:
    rows: list[Any] = []
    for key in ("artists", "first_artist", "other_artists"):
        items = dig(obj, key, "items")
        if isinstance(items, list):
            rows.extend(items)
    seen: set[str] = set()
    out: list[Json] = []
    for row in rows:
        uri = dig(row, "uri")
        name = dig(row, "profile", "name") or dig(row, "name")
        if isinstance(uri, str) and isinstance(name, str) and uri not in seen:
            seen.add(uri)
            out.append({"name": name, "uri": uri})
    return out


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def track(obj: Any, *, album: Any = None, uid: str | None = None) -> Json | None:
    """Shape any track-like record. ``album`` supplies cover and title for album rows."""
    uri = dig(obj, "uri")
    if not isinstance(uri, str) or uri_kind(uri) not in {"track", "episode"}:
        return None
    own_album = dig(obj, "album_of_track")
    source = own_album if isinstance(own_album, Mapping) else album
    image, image_lg = images(source)
    duration = (
        dig(obj, "duration", "total_milliseconds")
        or dig(obj, "track_duration", "total_milliseconds")
        or 0
    )
    record: Json = {
        "type": "track",
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(obj, "name") or "",
        "artists": artists(obj),
        "album": (
            {"name": dig(source, "name") or "", "uri": dig(source, "uri")}
            if isinstance(dig(source, "uri"), str)
            else None
        ),
        "image": image,
        "image_lg": image_lg,
        "color": color(source),
        "duration_ms": duration if isinstance(duration, int) else 0,
        "explicit": dig(obj, "content_rating", "label") == "EXPLICIT",
        "playable": dig(obj, "playability", "playable") is not False,
    }
    playcount = _int(dig(obj, "playcount"))
    if playcount is not None:
        record["playcount"] = playcount
    number = _int(dig(obj, "track_number"))
    if number is not None:
        record["number"] = number
    disc = _int(dig(obj, "disc_number"))
    if disc is not None:
        record["disc"] = disc
    if isinstance(dig(obj, "saved"), bool):
        record["saved"] = obj["saved"]
    if uid:
        record["uid"] = uid
    return record


def playlist_row(entry: Any) -> Json | None:
    """Shape one playlist occurrence, keeping its tempo and key when Spotify supplies them."""
    record = track(dig(entry, "item"), uid=dig(entry, "uid"))
    if record is None:
        return None
    added = dig(entry, "added_at")
    if isinstance(added, str) and not added.startswith("1970"):
        record["added_at"] = added
    audio = dig(entry, "item", "playlist_audio_attributes")
    bpm = dig(audio, "bpm")
    if isinstance(bpm, (int, float)) and bpm > 0:
        record["bpm"] = round(bpm)
    key = dig(audio, "key", "key")
    if isinstance(key, str) and key:
        minor = dig(audio, "key", "mode") == "MODE_MINOR"
        record["key"] = key + ("m" if minor else "")
        camelot = dig(audio, "key", "camelot_key", "value")
        if isinstance(camelot, str):
            record["camelot"] = camelot
    return record


def album_card(obj: Any) -> Json | None:
    uri = dig(obj, "uri")
    if not isinstance(uri, str) or uri_kind(uri) != "album":
        return None
    image, image_lg = images(obj)
    return {
        "type": "album",
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(obj, "name") or "",
        "artists": artists(obj),
        "image": image,
        "image_lg": image_lg,
        "color": color(obj),
        "year": dig(obj, "date", "year") or _year(dig(obj, "date", "iso_string")),
        "kind": (dig(obj, "type") or "ALBUM").lower(),
    }


def _year(iso: Any) -> int | None:
    return int(iso[:4]) if isinstance(iso, str) and iso[:4].isdigit() else None


def artist_card(obj: Any) -> Json | None:
    uri = dig(obj, "uri")
    if not isinstance(uri, str) or uri_kind(uri) != "artist":
        return None
    image, image_lg = images(obj)
    return {
        "type": "artist",
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(obj, "profile", "name") or dig(obj, "name") or "",
        "image": image,
        "image_lg": image_lg,
        "color": color(obj),
        "verified": dig(obj, "on_platform_reputation_trait", "verification", "is_verified") is True,
    }


def playlist_card(obj: Any) -> Json | None:
    uri = dig(obj, "uri")
    if not isinstance(uri, str) or uri_kind(uri) != "playlist":
        return None
    image, image_lg = images(obj)
    owner = dig(obj, "owner_v2", "data") or {}
    return {
        "type": "playlist",
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(obj, "name") or "",
        "description": plain(dig(obj, "description")),
        "image": image,
        "image_lg": image_lg,
        "color": color(obj),
        "owner": {"name": dig(owner, "name") or "", "uri": dig(owner, "uri")},
    }


def compact(items: Iterable[Json | None]) -> list[Json]:
    return [item for item in items if item is not None]


def search(results: Any) -> Json:
    return {
        "query": dig(results, "query") or "",
        "tracks": compact(track(item) for item in dig(results, "tracks") or []),
        "artists": compact(artist_card(item) for item in dig(results, "artists") or []),
        "albums": compact(album_card(item) for item in dig(results, "albums") or []),
        "playlists": compact(playlist_card(item) for item in dig(results, "playlists") or []),
    }


def album(obj: Any) -> Json:
    card = album_card(obj) or {}
    rows = compact(
        track(dig(row, "track"), album=obj, uid=dig(row, "uid"))
        for row in dig(obj, "tracks_v2", "items") or []
    )
    for row in rows:
        row["album"] = {"name": card.get("name", ""), "uri": card.get("uri")}
    more = dig(obj, "more_albums_by_artist", "items", 0, "discography", "popular_releases_albums")
    return {
        **card,
        "date": dig(obj, "date", "iso_string"),
        "label": dig(obj, "label") or "",
        "copyright": [
            text for text in (dig(item, "text") for item in dig(obj, "copyright", "items") or []) if text
        ],
        "total": dig(obj, "tracks_v2", "total_count") or len(rows),
        "duration_ms": sum(row["duration_ms"] for row in rows),
        "saved": dig(obj, "saved") is True,
        "tracks": rows,
        "more": [
            item
            for item in compact(album_card(row) for row in dig(more, "items") or [])
            if item["uri"] != card.get("uri")
        ],
    }


def _releases(group: Any) -> list[Json]:
    return compact(album_card(dig(item, "releases", "items", 0)) for item in rows(dig(group, "items")))


HEADER_WIDTH = 1400


def _header(artist: Any) -> str | None:
    """The smallest of the artist's wide photos that still fills the page."""
    sources = [
        item
        for item in rows(dig(artist, "headerImage", "data", "sources"))
        if isinstance(item, Mapping) and isinstance(item.get("url"), str) and item["url"].startswith("https://")
    ]
    if not sources:
        return None

    def width(item: Mapping[str, Any]) -> int:
        value = item.get("maxWidth") or item.get("width")
        return value if isinstance(value, int) else 0

    enough = [item for item in sources if width(item) >= HEADER_WIDTH]
    best = min(enough, key=width) if enough else max(sources, key=width)
    return str(best["url"])


def artist_overview(raw: Any, uri: str) -> Json | None:
    """
    The artist page from the overview as Spotify sends it, or None when the answer is not
    about this artist. It is read loosely on purpose: a field in a form nobody expected
    (a biography with no text, say) costs that field and never the whole page.
    """
    union = dig(raw, "artistUnion") or dig(raw, "data", "artistUnion")
    if not isinstance(union, Mapping) or union.get("uri") != uri:
        return None
    result = artist(snake(union))
    if result.get("uri") != uri or not result.get("name"):
        return None
    extras = artist_extras(raw)
    result["header"] = extras["header"]
    if extras["related"]:
        result["related"] = extras["related"]
    return result


def artist_extras(raw: Any) -> Json:
    """The wide photo at the top of the artist page, and the related artists with their pictures."""
    artist = dig(raw, "artistUnion") or dig(raw, "data", "artistUnion")
    related: list[Json] = []
    for row in rows(dig(artist, "relatedContent", "relatedArtists", "items")):
        uri = dig(row, "uri")
        if not isinstance(uri, str) or uri_kind(uri) != "artist":
            continue
        image, image_lg = images({"sources": dig(row, "visuals", "avatarImage", "sources")})
        related.append(
            {
                "type": "artist",
                "uri": uri,
                "id": uri_id(uri),
                "name": dig(row, "profile", "name") or "",
                "image": image,
                "image_lg": image_lg,
            }
        )
    return {"header": _header(artist), "related": related}


def artist(obj: Any) -> Json:
    card = artist_card(obj) or {}
    top = []
    for row in rows(dig(obj, "discography", "top_tracks", "items")):
        record = track(dig(row, "track"), uid=dig(row, "uid"))
        if record is not None:
            if not record["artists"]:
                record["artists"] = [{"name": card.get("name", ""), "uri": card.get("uri")}]
            top.append(record)
    return {
        **card,
        "header": None,
        "followers": dig(obj, "stats", "followers"),
        "monthly_listeners": dig(obj, "stats", "monthly_listeners"),
        "world_rank": dig(obj, "stats", "world_rank") or None,
        "bio": plain(dig(obj, "profile", "biography", "text")),
        "saved": dig(obj, "saved") is True,
        "top_tracks": top,
        "popular": compact(
            album_card(item) for item in rows(dig(obj, "discography", "popular_releases_albums", "items"))
        ),
        "albums": _releases(dig(obj, "discography", "albums")),
        "singles": _releases(dig(obj, "discography", "singles")),
        "compilations": _releases(dig(obj, "discography", "compilations")),
        "related": [
            {"type": "artist", "uri": row["uri"], "id": uri_id(row["uri"]), "name": dig(row, "profile", "name") or ""}
            for row in rows(dig(obj, "related_content", "related_artists", "items"))
            if isinstance(dig(row, "uri"), str)
        ],
        "cities": [
            {"city": dig(row, "city"), "country": dig(row, "country"), "listeners": dig(row, "number_of_listeners")}
            for row in rows(dig(obj, "stats", "top_cities", "items"))
        ],
    }


def playlist(obj: Any, entries: Any, *, offset: int = 0) -> Json:
    card = playlist_card(obj) or {}
    rows = compact(playlist_row(entry) for entry in entries or [])
    total = dig(obj, "content", "total_count")
    return {
        **card,
        "followers": dig(obj, "followers"),
        "total": total if isinstance(total, int) else len(rows),
        "offset": offset,
        "tracks": rows,
    }


def recent(obj: Any) -> Json | None:
    uri = dig(obj, "uri")
    if not isinstance(uri, str):
        return None
    return {
        "type": uri_kind(uri),
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(obj, "name") or "",
        "subtitle": ", ".join(dig(obj, "contributors") or []),
        "image": dig(obj, "image_url"),
        "image_lg": dig(obj, "image_url"),
    }


def library_item(row: Any) -> Json | None:
    """Shape one raw (already snake-cased) library row, covers included."""
    data = dig(row, "item", "data") or {}
    uri = dig(row, "item", "uri") or dig(data, "uri") or dig(data, "folder_uri")
    if not isinstance(uri, str) or not uri.startswith("spotify:"):
        return None
    kind = uri_kind(uri)
    image, image_lg = images(data)
    owner = dig(data, "owner_v2", "data", "name")
    names = ", ".join(item["name"] for item in artists(data))
    labels = {"album": "Álbum", "playlist": "Playlist", "artist": "Artista", "show": "Podcast"}
    if kind == "collection":
        subtitle = "Playlist"
    elif kind == "artist":
        subtitle = "Artista"
    else:
        subtitle = " · ".join(part for part in (labels.get(kind, ""), names or owner) if part)
    return {
        "type": kind,
        "uri": uri,
        "id": uri_id(uri),
        "name": dig(data, "name") or dig(data, "profile", "name") or "",
        "subtitle": subtitle,
        "image": image,
        "image_lg": image_lg,
        "pinned": dig(row, "pinned") is True,
    }
