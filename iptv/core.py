"""Parsing and channel identification. No requests to media endpoints."""

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit


def https_url(value):
    if not isinstance(value, str) or any(ord(c) < 33 for c in value):
        raise ValueError("URL non valido")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.fragment or '"' in value or '<' in value):
        raise ValueError("È richiesto un URL HTTPS senza credenziali o frammenti")
    return value


def text_value(value):
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
        raise ValueError("Testo non valido")
    if '"' in value or '<' in value or '>' in value:
        raise ValueError("Metadati non validi")
    return value


def normalize(name):
    name = unicodedata.normalize("NFKD", name).casefold()
    name = re.sub(r"\b(?:sd|hd|fhd|uhd|4k|720p|1080p)\b", "", name)
    return "".join(c for c in name if c.isalnum())


@dataclass(frozen=True)
class Entry:
    name: str
    tvg_id: str
    logo: str
    url: str


def parse_m3u(data, ignore_orphans=False, issues=None):
    lines = data.lstrip("\ufeff").splitlines()
    if not lines or not re.match(r"^#EXTM3U(?:\s|$)", lines[0].strip()):
        raise ValueError("La sorgente deve essere M3U estesa, anche se termina in .mpd")
    entries, pending = [], None
    for number, line in enumerate(lines[1:], start=2):
        line = line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            if pending is not None:
                raise ValueError("EXTINF senza URL")
            # Find the first comma outside quoted attributes.
            quoted, split = False, None
            for pos, char in enumerate(line):
                if char == '"':
                    quoted = not quoted
                elif char == ',' and not quoted:
                    split = pos
                    break
            if split is None:
                raise ValueError("EXTINF senza nome")
            attrs = dict(re.findall(r'([\w-]+)="([^"\r\n]*)"', line[:split]))
            pending = (text_value(line[split + 1:].strip()), attrs)
        elif line.startswith("#"):
            # EXTREM (including commented-out EXTINF/URLs) never becomes content.
            continue
        else:
            if pending is None:
                if ignore_orphans:
                    if issues is not None:
                        issues.append({"reason": "orphan_url_ignored", "line": number})
                    continue
                raise ValueError("URL senza EXTINF")
            name, attrs = pending
            # Unsupported protocols are ignored, never converted into a public URL.
            try:
                https_url(line)
            except ValueError:
                pending = None
                continue
            entries.append(Entry(name, attrs.get("tvg-id", ""), attrs.get("tvg-logo", ""), line))
            pending = None
    if pending is not None:
        raise ValueError("EXTINF finale senza URL")
    return entries


def validate_catalog(catalog):
    ids, names, lcns = set(), set(), set()
    for channel in catalog:
        cid = text_value(channel["id"])
        if cid in ids:
            raise ValueError("tvg-id duplicato")
        ids.add(cid)
        text_value(channel["name"])
        text_value(channel["category"])
        if channel["country"] not in ("IT", "CH"):
            raise ValueError("Paese non supportato")
        lcn = channel["lcn"]
        if channel["country"] == "IT":
            if type(lcn) is not int or lcn <= 0 or lcn in lcns:
                raise ValueError("LCN italiano non valido o duplicato")
            lcns.add(lcn)
        elif lcn is not None or cid not in ("RSILa1.ch", "RSILa2.ch"):
            raise ValueError("RSI non ha una LCN italiana")
        for name in [channel["name"]] + channel.get("aliases", []):
            normalized = normalize(text_value(name))
            if normalized in names:
                raise ValueError("Alias ambiguo nel catalogo")
            names.add(normalized)
        for sid in channel.get("source_ids", []):
            text_value(sid)
        epg = channel["epg"]
        if epg["site"] not in ("guidatv.sky.it", "tv.blue.ch"):
            raise ValueError("Sito EPG non supportato")
        for key in ("xmltv_id", "site_id", "lang"):
            text_value(epg[key])


def sort_key(channel):
    if channel["country"] == "CH":
        return (1, 1 if channel["id"] == "RSILa1.ch" else 2)
    return (0 if channel["lcn"] <= 9 else 2, channel["lcn"])


def identify(entries, catalog):
    """Require agreeing name and id when both are present; no fuzzy guesses."""
    by_name, by_id = {}, {}
    for channel in catalog:
        for name in [channel["name"]] + channel.get("aliases", []):
            by_name[normalize(name)] = channel
        for cid in [channel["id"]] + channel.get("source_ids", []):
            key = cid.casefold()
            if key in by_id and by_id[key]["id"] != channel["id"]:
                raise ValueError("ID sorgente ambiguo")
            by_id[key] = channel
    selected, issues = {}, []
    for entry in entries:
        by_title = by_name.get(normalize(entry.name))
        by_tag = by_id.get(entry.tvg_id.casefold()) if entry.tvg_id else None
        channel = by_title
        if by_tag and (not by_title or by_title["id"] != by_tag["id"]):
            issues.append({"channel": by_tag["id"], "reason": "identity_conflict"})
            continue
        if not channel or (entry.tvg_id and not by_tag):
            continue
        selected.setdefault(channel["id"], []).append((channel, entry))
    result = []
    for candidates in selected.values():
        # Highest quality, with stable URL tie breaking independent of input order.
        def quality(item):
            name = item[1].name.upper()
            rank = 3 if re.search(r"\b(UHD|4K)\b", name) else 2 if "FHD" in name else 1 if "HD" in name else 0
            return (-rank, item[1].url)
        result.extend(sorted(candidates, key=quality))
    return sorted(result, key=lambda pair: sort_key(pair[0])), issues

