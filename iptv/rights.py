"""An allow-list of reviewed grants, scoped to exact resources and channels."""

from datetime import date

from .core import https_url, text_value

SCOPES = {"source": "playlist-derivative", "streams": "stream-link-publication",
          "logos": "logo-link-publication", "epg": "xmltv-redistribution"}


def grant_allows(grant, scope, resource, channel=None, today=None):
    today = today or date.today()
    if not isinstance(grant, dict) or grant.get("status") != "approved":
        return False
    if grant.get("scope") != scope or grant.get("territory") != "worldwide":
        return False
    resources = grant.get("resources")
    channels = grant.get("channels")
    if not isinstance(resources, list) or resource not in resources:
        return False
    if channel is not None and (not isinstance(channels, list) or channel not in channels):
        return False
    try:
        for key in ("rights_holder", "reviewer", "basis"):
            text_value(grant[key])
        https_url(grant["evidence_url"])
        reviewed = date.fromisoformat(grant["reviewed_on"])
        expires = date.fromisoformat(grant["valid_until"])
    except (KeyError, TypeError, ValueError):
        return False
    return reviewed <= today <= expires


def allowed(policy, kind, resource, channel=None, today=None):
    if policy.get("version") != 1:
        raise ValueError("Versione del registro diritti non supportata")
    grants = [policy.get("source", {})] if kind == "source" else policy.get(kind, [])
    return any(grant_allows(g, SCOPES[kind], resource, channel, today) for g in grants)


def select_authorized(pairs, policy, today=None):
    selected, seen, excluded = [], set(), []
    for channel, entry in pairs:
        cid = channel["id"]
        if cid in seen:
            continue
        if not allowed(policy, "streams", entry.url, cid, today):
            excluded.append({"channel": cid, "reason": "stream_rights_missing"})
            continue
        logo = ""
        if entry.logo and allowed(policy, "logos", entry.logo, cid, today):
            logo = https_url(entry.logo)
        selected.append({**channel, "url": entry.url, "logo": logo})
        seen.add(cid)
    return selected, excluded

