"""Shared search engine facade over the project's existing public-source lookups."""
import asyncio
import ipaddress
from urllib.parse import urlparse
from backend.osint.lookups import lookup as existing_lookup
from backend.osint.providers import gdelt_mentions, gleif_entity, keyed_domain_sources, keyed_ip_sources, ripe_ip, urlscan_archives
from skarfnet.config import load_settings

SEARCH_TYPES = ("fio", "phone", "email", "username", "ip", "domain", "url", "visual", "organization")

def normalize_query(kind: str, query: str) -> tuple[str, str]:
    value = query.strip()
    if not value:
        raise ValueError("Enter a search term.")
    if kind == "url":
        candidate = value if "://" in value else "https://" + value
        parsed = urlparse(candidate)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Enter a valid http(s) URL or hostname.")
        # Never fetch the URL itself here. Resolve public host records only.
        try:
            ipaddress.ip_address(parsed.hostname)
            raise ValueError("URL intelligence currently accepts domain hosts only.")
        except ValueError as exc:
            if str(exc).startswith("URL intelligence"):
                raise
        if "." not in parsed.hostname or parsed.hostname.endswith(".local"):
            raise ValueError("Enter a public internet domain.")
        return kind, parsed.hostname.lower()
    if kind in ("visual",):
        candidate = value if "://" in value else "https://" + value
        parsed = urlparse(candidate)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or "." not in parsed.hostname:
            raise ValueError("Enter a URL with a public domain host.")
        return kind, parsed.hostname.lower()
    if kind not in ("fio", "phone", "organization", "username", "email", "ip", "domain"):
        raise ValueError(f"Unsupported search type: {kind}")
    if kind == "fio" and len(value) < 3:
        raise ValueError("Enter at least three characters for a public-web name search.")
    if kind == "phone":
        digits = "".join(c for c in value if c.isdigit())
        if len(digits) < 7 or len(digits) > 15 or any(c not in "+0123456789 ()-./" for c in value):
            raise ValueError("Enter a phone number using digits and common formatting characters.")
        value = "+" + digits if value.strip().startswith("+") else digits
    if kind == "ip":
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("Enter a valid IPv4 or IPv6 address.") from exc
        if not address.is_global:
            raise ValueError("Private, reserved and non-global IP addresses are not queried.")
        value = str(address)
    return kind, value

async def search(kind: str, query: str) -> list[dict]:
    resolved_kind, resolved_query = normalize_query(kind, query)
    if resolved_kind == "visual":
        if not load_settings().urlscan_api_key:
            raise ValueError("Configure URLSCAN_API_KEY to search archived public URLScan observations. SkarfNet does not submit or scan URLs.")
        return await urlscan_archives(resolved_query)
    if resolved_kind == "url":
        import asyncio
        base, archived, reputation = await asyncio.gather(existing_lookup("domain", resolved_query), urlscan_archives(resolved_query), keyed_domain_sources(resolved_query), return_exceptions=True)
        return [r for result_set in (base, archived, reputation) if isinstance(result_set, list) for r in result_set]
    if resolved_kind == "domain":
        import asyncio
        base, archives, reputation = await asyncio.gather(existing_lookup("domain", resolved_query), urlscan_archives(resolved_query), keyed_domain_sources(resolved_query), return_exceptions=True)
        return [r for result_set in (base, archives, reputation) if isinstance(result_set, list) for r in result_set]
    if resolved_kind == "ip":
        import asyncio
        base, ripe, reputation = await asyncio.gather(existing_lookup("ip", resolved_query), ripe_ip(resolved_query), keyed_ip_sources(resolved_query), return_exceptions=True)
        return [r for result_set in (base, ripe, reputation) if isinstance(result_set, list) for r in result_set]
    if resolved_kind == "organization":
        import asyncio
        lei, gdelt = await asyncio.gather(gleif_entity(resolved_query), gdelt_mentions(resolved_query), return_exceptions=True)
        return [r for result_set in (lei, gdelt) if isinstance(result_set, list) for r in result_set]
    if resolved_kind == "fio":
        from backend.osint.lookups import search_web_many
        web, news = await asyncio.gather(search_web_many([f'"{resolved_query}"', resolved_query]), gdelt_mentions(resolved_query), return_exceptions=True)
        return [r for result_set in (web, news) if isinstance(result_set, list) for r in result_set]
    if resolved_kind == "phone":
        from backend.osint.lookups import search_web_many
        digits = "".join(c for c in resolved_query if c.isdigit())
        variants = {f'"{digits}"'}
        if len(digits) == 11:
            groups = (digits[0], digits[1:4], digits[4:7], digits[7:9], digits[9:11])
            variants.add('"' + " ".join(groups) + '"')
            variants.add('"' + "-".join(groups) + '"')
        return await search_web_many(list(variants), limit=12)
    if resolved_kind == "username":
        from backend.osint.lookups import search_web_many
        handle = resolved_query.lstrip("@")
        queries = [
            f'"{handle}" (site:instagram.com OR site:tiktok.com OR site:threads.net)',
            f'"{handle}" (site:github.com OR site:reddit.com OR site:youtube.com)',
            f'"{handle}" (site:x.com OR site:facebook.com OR site:linkedin.com)',
            f'"{handle}" username profile',
        ]
        return await search_web_many(queries, limit=20)
    if resolved_kind == "email":
        from backend.osint.lookups import search_web_many
        base, web = await asyncio.gather(
            existing_lookup("email", resolved_query),
            search_web_many([f'"{resolved_query}"', f'"{resolved_query.rsplit("@", 1)[1]}" "contact"']),
            return_exceptions=True,
        )
        results = []
        for result_set in (base, web):
            if isinstance(result_set, list): results.extend(result_set)
        if results: return results
        errors = [x for x in (base, web) if isinstance(x, Exception)]
        if errors: raise RuntimeError(str(errors[0]))
        return []
    return await existing_lookup(resolved_kind, resolved_query)

def search_sync(kind: str, query: str) -> list[dict]:
    return asyncio.run(search(kind, query))
