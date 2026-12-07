"""XMLTV import: explicit site provenance, canonical ids and no third-party art."""

import gzip
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .rights import allowed

MAX_XML = 32 * 1024 * 1024


def parse_xml(data):
    if len(data) > MAX_XML:
        raise ValueError("XML troppo grande")
    if data.startswith(b"\x1f\x8b"):
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(MAX_XML + 1)
    # XMLTV producers may emit this standard external DTD declaration. Remove
    # only this exact declaration; do not load the DTD or allow internal subsets.
    data = re.sub(br'<!DOCTYPE\s+tv\s+SYSTEM\s+[\'"]xmltv\.dtd[\'"]\s*>', b'', data)
    # Reject UTF-16/32 and DTD/entities before handing bytes to ElementTree.
    if len(data) > MAX_XML or b"\0" in data or re.search(br"<!\s*(DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("XML non sicuro o troppo grande")
    return ET.fromstring(data)


def timestamp(value):
    if not re.fullmatch(r"\d{14} [+-]\d{4}", value or ""):
        raise ValueError("Data XMLTV senza fuso orario o non valida")
    return datetime.strptime(value, "%Y%m%d%H%M%S %z")


def eligible_channels(channels, policy, today=None):
    return [c for c in channels if allowed(policy, "epg", c["epg"]["site"], c["id"], today)]


def merge_guides(guides, channels, policy, now=None):
    now = now or datetime.now(timezone.utc)
    root = ET.Element("tv", {"generator-info-name": "iptv-italia-ch"})
    for c in channels:
        node = ET.SubElement(root, "channel", {"id": c["id"]})
        ET.SubElement(node, "display-name", {"lang": "it"}).text = c["name"]
        if c["logo"]:
            ET.SubElement(node, "icon", {"src": c["logo"]})
    eligible = eligible_channels(channels, policy, now.date())
    by_site = {}
    for c in eligible:
        by_site.setdefault(c["epg"]["site"], {})[c["epg"]["xmltv_id"]] = c["id"]
    seen, programmes = set(), []
    for site, id_map in by_site.items():
        if site not in guides:
            raise ValueError("EPG autorizzata mancante per " + site)
        source = parse_xml(guides[site])
        if source.tag != "tv":
            raise ValueError("Documento non XMLTV")
        for node in source.findall("programme"):
            cid = id_map.get(node.get("channel"))
            if not cid:
                continue
            start, stop = timestamp(node.get("start")), timestamp(node.get("stop"))
            if stop <= start:
                raise ValueError("Programma con intervallo non valido")
            if stop <= now - timedelta(hours=6) or start > now + timedelta(days=8):
                continue
            title = node.find("title")
            if title is None or not (title.text or "").strip():
                raise ValueError("Programma senza titolo")
            key = (cid, start)
            if key in seen:
                continue
            seen.add(key)
            out = ET.Element("programme", {"channel": cid, "start": start.strftime("%Y%m%d%H%M%S %z"),
                                           "stop": stop.strftime("%Y%m%d%H%M%S %z")})
            # Textual fields only: programme images have independent rights.
            for tag in ("title", "sub-title", "desc", "category"):
                for child in node.findall(tag):
                    attrs = {"lang": child.attrib["lang"]} if child.get("lang") else {}
                    ET.SubElement(out, tag, attrs).text = child.text
            programmes.append((start, cid, out, stop))
    fresh_ids = {cid for _, cid, _, stop in programmes if stop > now}
    missing = {c["id"] for c in eligible} - fresh_ids
    if missing:
        raise ValueError("EPG vuota/scaduta per: " + ", ".join(sorted(missing)))
    for _, _, node, _ in sorted(programmes, key=lambda p: (p[0], p[1])):
        root.append(node)
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), len(programmes)

