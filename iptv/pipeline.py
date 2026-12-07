"""Build only reviewed public artifacts; private inputs stay in the work directory."""

import gzip
import hashlib
import html
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from .core import https_url, identify, parse_m3u, sort_key, validate_catalog
from .epg import eligible_channels, merge_guides, parse_xml, timestamp
from .rights import allowed, select_authorized

PUBLIC_FILES = {"playlist.m3u", "epg.xml.gz", "index.html", "status.json", ".nojekyll"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_config(directory):
    directory = Path(directory)
    settings = read_json(directory / "settings.json")
    channels = read_json(directory / "channels.json")
    rights = read_json(directory / "rights.json")
    https_url(settings["source_url"])
    https_url(settings["site_url"])
    if rights.get("version") != 1:
        raise ValueError("Registro diritti non valido")
    validate_catalog(channels)
    return settings, channels, rights


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirect inatteso: verificare il nuovo URL prima di usarlo")


def download(url, limit=32 * 1024 * 1024):
    https_url(url)
    opener = urllib.request.build_opener(NoRedirect)
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "iptv-italia-ch/1.0", "Accept-Encoding": "identity"})
            with opener.open(request, timeout=15) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("Risposta troppo grande")
                return data
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(attempt + 1)
    raise RuntimeError("Download fallito")


def prepare(settings, catalog, policy, work, now=None):
    now = now or datetime.now(timezone.utc)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    if allowed(policy, "source", settings["source_url"], today=now.date()):
        data = download(settings["source_url"], limit=4 * 1024 * 1024)
        if not parse_m3u(data.decode("utf-8-sig"), ignore_orphans=True):
            raise ValueError("Sorgente autorizzata vuota")
    else:
        data = b"#EXTM3U\n"
    (work / "source.m3u").write_bytes(data)
    write_json(work / "source.json", {"url": settings["source_url"], "fetched_at": now.isoformat(),
                                     "sha256": hashlib.sha256(data).hexdigest()})
    selected, _ = selection(settings, catalog, policy, work, now)
    sites = sorted({c["epg"]["site"] for c in eligible_channels(selected, policy, now.date())})
    return sites


def selection(settings, catalog, policy, work, now=None):
    now = now or datetime.now(timezone.utc)
    if not allowed(policy, "source", settings["source_url"], today=now.date()):
        return [], [{"reason": "source_rights_missing"}]
    work = Path(work)
    info = read_json(work / "source.json")
    fetched = datetime.fromisoformat(info["fetched_at"])
    age = (now - fetched).total_seconds()
    data = (work / "source.m3u").read_bytes()
    if (info["url"] != settings["source_url"] or not 0 <= age <= 13 * 3600
            or hashlib.sha256(data).hexdigest() != info["sha256"]):
        raise ValueError("Sorgente in cache non valida o scaduta: eseguire prepare")
    parse_issues = []
    entries = parse_m3u(data.decode("utf-8-sig"), ignore_orphans=True, issues=parse_issues)
    if not entries:
        raise ValueError("Sorgente autorizzata vuota: eseguire prepare")
    pairs, issues = identify(entries, catalog)
    selected, denied = select_authorized(pairs, policy, now.date())
    found = {c["id"] for c, _ in pairs}
    issues += [{"channel": c["id"], "reason": "not_in_source"} for c in catalog if c["id"] not in found]
    return selected, parse_issues + issues + denied


def collect(settings, catalog, policy, work, upstream, now=None):
    now = now or datetime.now(timezone.utc)
    work, upstream = Path(work).resolve(), Path(upstream).resolve()
    selected, _ = selection(settings, catalog, policy, work, now)
    channels = eligible_channels(selected, policy, now.date())
    if not channels:
        return 0
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=upstream, text=True).strip()
    if sha != settings["epg_revision"]:
        raise ValueError("Versione iptv-org/epg diversa da quella revisionata")
    sites = sorted({c["epg"]["site"] for c in channels})
    for site in sites:
        upstream_xml = parse_xml((upstream / "sites" / site / (site + ".channels.xml")).read_bytes())
        available = {(c.get("site"), c.get("site_id"), c.get("xmltv_id"), c.get("lang"))
                     for c in upstream_xml.findall("channel")}
        root = ET.Element("channels")
        for c in channels:
            epg = c["epg"]
            if epg["site"] != site:
                continue
            if tuple(epg[k] for k in ("site", "site_id", "xmltv_id", "lang")) not in available:
                raise ValueError("Mappatura EPG non presente nella versione fissata: " + c["id"])
            node = ET.SubElement(root, "channel", epg)
            node.text = c["name"]
        channel_path = work / (site + ".channels.xml")
        channel_path.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
        target = work / (site + ".xml")
        # A failed grab must never leave a previous guide looking current.
        target.unlink(missing_ok=True)
        subprocess.run(["npm", "run", "grab", "--", "--channels", str(channel_path),
                        "--output", str(target), "--days", "3", "--maxConnections", "2"],
                       cwd=upstream, check=True, timeout=1200)
        if not target.is_file():
            raise ValueError("Il grabber non ha prodotto la guida " + site)
    return len(sites)


def playlist(channels, site_url):
    epg_url = https_url(site_url.rstrip("/") + "/epg.xml.gz")
    lines = [f'#EXTM3U x-tvg-url="{epg_url}" url-tvg="{epg_url}"']
    for c in channels:
        attrs = [f'tvg-id="{c["id"]}"', f'tvg-name="{c["name"]}"', f'group-title="{c["category"]}"']
        if c["lcn"] is not None:
            attrs.append(f'tvg-chno="{c["lcn"]}"')
        if c["logo"]:
            attrs.append(f'tvg-logo="{c["logo"]}"')
        lines.extend(['#EXTINF:-1 ' + " ".join(attrs) + ',' + c["name"], c["url"]])
    return ("\n".join(lines) + "\n").encode("utf-8")


def build(settings, catalog, policy, work, output, now=None):
    now = now or datetime.now(timezone.utc)
    channels, issues = selection(settings, catalog, policy, work, now)
    sites = {c["epg"]["site"] for c in eligible_channels(channels, policy, now.date())}
    guides = {site: (Path(work) / (site + ".xml")).read_bytes() for site in sites}
    xml, count = merge_guides(guides, channels, policy, now)
    state = "withheld" if not channels else "ready" if count else "playlist_only"
    for c in channels:
        if not allowed(policy, "epg", c["epg"]["site"], c["id"], now.date()):
            issues.append({"channel": c["id"], "reason": "epg_rights_missing"})
        if not c["logo"]:
            issues.append({"channel": c["id"], "reason": "logo_rights_missing"})
    status = {"version": 1, "state": state, "generated_at": now.isoformat(),
              "commit": os.environ.get("GITHUB_SHA", "local"), "channels": len(channels),
              "programmes": count, "issues": issues,
              "epg_channels": len(eligible_channels(channels, policy, now.date())),
              "epg_revision": settings["epg_revision"]}
    explanation = ("Nessun canale pubblicabile: mancano autorizzazioni documentate per la redistribuzione. "
                   "La playlist e la guida sono intenzionalmente vuote.") if not channels else (
                   "Sono inclusi soltanto i contenuti con autorizzazioni documentate. "
                   "La disponibilità dei flussi dipende dall’operatore e dal territorio.")
    page = f'''<!doctype html>
<html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>IPTV Italia · Svizzera</title>
<style>body{{font:18px/1.6 system-ui;max-width:760px;margin:64px auto;padding:0 24px;color:#172d40;background:#f6f8fa}}a{{color:#005c9e}}h1{{line-height:1.2}}small{{color:#526170}}</style>
<main><h1>IPTV Italia · Svizzera</h1><p>{html.escape(explanation)}</p>
<p>Canali: {len(channels)} · Programmi: {count} · Canali con EPG autorizzata: {status['epg_channels']}</p>
<ul><li><a href="playlist.m3u">Playlist M3U</a></li><li><a href="epg.xml.gz">Guida XMLTV compressa</a></li>
<li><a href="status.json">Stato e motivi di esclusione</a></li></ul>
<p>Ordine: principali canali italiani (LCN 1–9), RSI LA 1 e LA 2, altri canali per LCN italiana.
RSI non riceve una numerazione LCN italiana inventata.</p>
<p><a href="https://github.com/gpx75/iptv-italia-ch">Codice, istruzioni e verifica dei diritti</a></p>
<small>Aggiornato: {now.strftime('%Y-%m-%d %H:%M UTC')}. Aggiornamento pianificato ogni 12 ore.</small></main></html>
'''
    files = {"playlist.m3u": playlist(channels, settings["site_url"]),
             "epg.xml.gz": gzip.compress(xml, mtime=0), "index.html": page.encode("utf-8"), ".nojekyll": b""}
    status["sha256"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    files["status.json"] = (json.dumps(status, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output = Path(output)
    if output.is_symlink():
        raise ValueError("La destinazione non può essere un link simbolico")
    output.mkdir(parents=True, exist_ok=True)
    if any(p.name not in PUBLIC_FILES or not p.is_file() or p.is_symlink() for p in output.iterdir()):
        raise ValueError("Directory pubblica contaminata: usare una directory dedicata vuota")
    for name, data in files.items():
        temporary = output / (name + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(output / name)
    validate_public(output, settings, catalog, policy, now)
    return status


def validate_public(directory, settings, catalog, policy, now=None):
    now = now or datetime.now(timezone.utc)
    directory = Path(directory)
    if {p.name for p in directory.iterdir()} != PUBLIC_FILES or any(p.is_symlink() for p in directory.iterdir()):
        raise ValueError("File pubblici inattesi o mancanti")
    status = read_json(directory / "status.json")
    generated = datetime.fromisoformat(status["generated_at"])
    if generated.tzinfo is None or not -300 <= (now - generated).total_seconds() <= 26 * 3600:
        raise ValueError("Pubblicazione scaduta o data non valida")
    if set(status["sha256"]) != PUBLIC_FILES - {"status.json"}:
        raise ValueError("Manifest incompleto")
    for name, digest in status["sha256"].items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Hash non corrispondente: " + name)
    data = (directory / "playlist.m3u").read_text(encoding="utf-8")
    entries = parse_m3u(data)
    if settings["site_url"].rstrip("/") + "/epg.xml.gz" not in data.splitlines()[0]:
        raise ValueError("URL EPG non corretto")
    by_id = {c["id"]: c for c in catalog}
    ids = [e.tvg_id for e in entries]
    if len(ids) != len(set(ids)) or any(cid not in by_id for cid in ids):
        raise ValueError("ID playlist duplicati o sconosciuti")
    if entries and not allowed(policy, "source", settings["source_url"], today=now.date()):
        raise ValueError("Playlist senza diritti sorgente")
    for entry in entries:
        if not allowed(policy, "streams", entry.url, entry.tvg_id, now.date()):
            raise ValueError("Flusso non autorizzato")
        if entry.logo and not allowed(policy, "logos", entry.logo, entry.tvg_id, now.date()):
            raise ValueError("Logo non autorizzato")
    if ids != sorted(ids, key=lambda cid: sort_key(by_id[cid])):
        raise ValueError("Ordine LCN/RSI errato")
    root = parse_xml((directory / "epg.xml.gz").read_bytes())
    if root.tag != "tv" or [c.get("id") for c in root.findall("channel")] != ids:
        raise ValueError("ID EPG e playlist non corrispondenti")
    for channel in root.findall("channel"):
        for icon in channel.findall("icon"):
            if not allowed(policy, "logos", icon.get("src"), channel.get("id"), now.date()):
                raise ValueError("Logo XMLTV non autorizzato")
    for programme in root.findall("programme"):
        cid = programme.get("channel")
        if cid not in ids or not allowed(policy, "epg", by_id[cid]["epg"]["site"], cid, now.date()):
            raise ValueError("Palinsesto non autorizzato")
        if timestamp(programme.get("stop")) <= timestamp(programme.get("start")):
            raise ValueError("Intervallo XMLTV non valido")
        if programme.find("icon") is not None:
            raise ValueError("Immagine programma non autorizzata")
    eligible_ids = {cid for cid in ids if allowed(policy, "epg", by_id[cid]["epg"]["site"], cid, now.date())}
    fresh_ids = {p.get("channel") for p in root.findall("programme") if timestamp(p.get("stop")) > now}
    if eligible_ids - fresh_ids:
        raise ValueError("EPG pubblicata scaduta o incompleta")
    if len(entries) != status["channels"] or len(root.findall("programme")) != status["programmes"]:
        raise ValueError("Conteggi di stato incoerenti")
    state = "withheld" if not ids else "ready" if status["programmes"] else "playlist_only"
    if status["state"] != state or status["epg_channels"] != len(eligible_ids):
        raise ValueError("Stato della pubblicazione incoerente")
    return status

