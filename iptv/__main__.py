import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from .core import identify, parse_m3u
from .pipeline import (PUBLIC_FILES, build, collect, download, load_config,
                       prepare, validate_public)


def main():
    parser = argparse.ArgumentParser(description="Genera e verifica solo contenuti autorizzati")
    parser.add_argument("command", choices=["prepare", "collect", "build", "validate", "audit", "verify"])
    parser.add_argument("--config", type=Path, default=Path("config"))
    parser.add_argument("--work", type=Path, default=Path(".cache"))
    parser.add_argument("--output", type=Path, default=Path("public"))
    parser.add_argument("--upstream", type=Path, default=Path(".epg"))
    parser.add_argument("--url", help="URL pubblico del sito per verify")
    parser.add_argument("--expected-commit", help="SHA atteso nel manifest remoto")
    args = parser.parse_args()
    settings, catalog, policy = load_config(args.config)
    if args.command == "prepare":
        sites = prepare(settings, catalog, policy, args.work)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                stream.write("epg_required=" + str(bool(sites)).lower() + "\n")
        result = {"epg_sites": sites}
    elif args.command == "collect":
        result = {"collected_sites": collect(settings, catalog, policy, args.work, args.upstream)}
    elif args.command == "build":
        result = build(settings, catalog, policy, args.work, args.output)
    elif args.command == "validate":
        result = validate_public(args.output, settings, catalog, policy)
    elif args.command == "audit":
        # Read-only analysis: never save or print the original playlist or stream URLs.
        data = download(settings["source_url"], limit=4 * 1024 * 1024)
        parse_issues = []
        entries = parse_m3u(data.decode("utf-8-sig"), ignore_orphans=True, issues=parse_issues)
        matches, issues = identify(entries, catalog)
        result = {"source_url": settings["source_url"], "sha256": hashlib.sha256(data).hexdigest(),
                  "entries": len(entries), "matched_ids": list(dict.fromkeys(c["id"] for c, _ in matches)),
                  "issues": parse_issues + issues}
    else:
        base = (args.url or settings["site_url"]).rstrip("/")
        settings = {**settings, "site_url": base}
        with tempfile.TemporaryDirectory() as tmp:
            for name in sorted(PUBLIC_FILES):
                # .nojekyll is a build marker, not a required public HTTP endpoint.
                data = b"" if name == ".nojekyll" else download(base + "/" + name)
                (Path(tmp) / name).write_bytes(data)
            result = validate_public(tmp, settings, catalog, policy)
            if args.expected_commit and result["commit"] != args.expected_commit:
                raise ValueError("Il sito pubblicato non corrisponde al commit richiesto")
        result = {"verified_url": base, "state": result["state"], "channels": result["channels"],
                  "programmes": result["programmes"], "commit": result["commit"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Avoid printing source URLs, credentials or third-party content on failure.
        detail = str(exc) if isinstance(exc, ValueError) else "Verificare configurazione, rete, diritti e input."
        print("Operazione fallita (" + type(exc).__name__ + "): " + detail, file=sys.stderr)
        sys.exit(1)
