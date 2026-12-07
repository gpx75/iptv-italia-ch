"""Generate a private M3U playlist from an authorized source."""
import argparse
import re
from pathlib import Path
from urllib.request import urlopen

LCN = {"rai1.it":1,"rai2.it":2,"rai3.it":3,"rete4.it":4,
       "canale5.it":5,"italia1.it":6,"la7.it":7,"tv8.it":8,"nove.it":9}
RSI = {"rsila1.ch":1,"rsila2.ch":2}

def attr(line, name):
    match = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', line)
    return match.group(1) if match else ""

def parse(source):
    pending = []
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF:"):
            pending = [line]
        elif pending and line.startswith("#") and not line.startswith("#EXTREM"):
            pending.append(line)
        elif pending and line.startswith(("https://", "http://")):
            yield pending + [line]
            pending = []

def order(block):
    cid = attr(block[0], "tvg-id").lower()
    if cid in LCN:
        return (0, LCN[cid], cid)
    if cid in RSI:
        return (1, RSI[cid], cid)
    if cid.endswith(".it"):
        return (2, 0, cid)
    if cid.endswith(".ch"):
        return (3, 0, cid)
    return (4, 0, cid)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="https://iptv-ch.github.io/netplus.mpd")
    parser.add_argument("--output", default="output/playlist.m3u")
    parser.add_argument("--epg-url", default="")
    args = parser.parse_args()
    with urlopen(args.source, timeout=30) as response:
        source = response.read().decode("utf-8-sig")
    if not source.startswith("#EXTM3U"):
        raise ValueError("Invalid source playlist")
    blocks = sorted(parse(source), key=order)
    if not blocks:
        raise ValueError("No channels found")
    header = '#EXTM3U' + (f' x-tvg-url="{args.epg_url}"' if args.epg_url else '')
    lines = [header]
    groups = ["Italia", "Svizzera italiana", "Italia", "Svizzera", "Internazionali"]
    for block in blocks:
        rank, number, cid = order(block)
        meta, sep, name = block[0].partition(",")
        if not attr(meta, "group-title"):
            meta += f' group-title="{groups[rank]}"'
        if rank == 0 and not attr(meta, "tvg-chno"):
            meta += f' tvg-chno="{number}"'
        lines.extend([meta + sep + name, *block[1:]])
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp.replace(target)
    print(f"{len(blocks)} channels -> {target}")

if __name__ == "__main__":
    main()
