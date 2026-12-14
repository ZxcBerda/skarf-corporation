"""Small, opt-in adapters for documented public source APIs. No scan submissions."""
from __future__ import annotations
import httpx
from urllib.parse import quote
from skarfnet.config import load_settings

UA = "SkarfNet-Corporation/0.2 (public-source research)"
def _result(title: str, summary: str, source: str, url: str, confidence: float = 75):
    return {"title": title, "summary": summary, "source_name": source, "url": url, "confidence": confidence}

async def ripe_ip(ip: str) -> list[dict]:
    if not load_settings().ripestat_use_authorized:
        return []
    endpoint = "https://stat.ripe.net/data/network-info/data.json"
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": UA}) as client:
        response = await client.get(endpoint, params={"resource": ip})
        response.raise_for_status()
    payload = response.json().get("data", {})
    prefix = payload.get("prefix")
    if not prefix:
        return []
    asns = ", ".join(str(x) for x in payload.get("asns", [])) or "not listed"
    return [_result("RIPEstat network", f"Announced prefix: {prefix}; origin ASN(s): {asns}.", "RIPEstat Data API", endpoint + "?resource=" + quote(ip), 88)]

async def gleif_entity(name: str) -> list[dict]:
    endpoint = "https://api.gleif.org/api/v1/lei-records"
    params = {"filter[entity.legalName]": name, "page[size]": 5}
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA}) as client:
        response = await client.get(endpoint, params=params)
        response.raise_for_status()
    out = []
    for record in response.json().get("data", []):
        attr = record.get("attributes", {})
        entity = attr.get("entity", {})
        legal_name = entity.get("legalName", {}).get("name", "Unknown legal entity")
        address = entity.get("legalAddress", {})
        location = ", ".join(x for x in (address.get("city"), address.get("country")) if x) or "address not listed"
        lei = record.get("id", "")
        status = attr.get("registration", {}).get("status", "status not listed")
        url = f"https://api.gleif.org/api/v1/lei-records/{quote(lei)}"
        out.append(_result(f"GLEIF legal entity · {legal_name}", f"LEI: {lei}; record status: {status}; registered location: {location}.", "GLEIF LEI API (CC0 data)", url, 93))
    return out

async def gdelt_mentions(query: str, limit: int = 5) -> list[dict]:
    endpoint = "https://api.gdeltproject.org/api/v2/doc/doc"
    params = {"query": f'"{query}"', "mode": "ArtList", "format": "json", "maxrecords": min(max(limit, 1), 10), "sort": "DateDesc"}
    async with httpx.AsyncClient(timeout=15, headers={"User-Agent": UA}) as client:
        response = await client.get(endpoint, params=params)
        response.raise_for_status()
    out = []
    for article in response.json().get("articles", []):
        url = article.get("url")
        title = article.get("title")
        if not url or not title:
            continue
        seen = article.get("seendate", "")
        source = article.get("domain") or "GDELT"
        out.append(_result(title, f"Public news index · published/seen {seen or 'date not supplied'}. Verify the article directly.", source, url, 60))
    return out

async def urlscan_archives(host: str) -> list[dict]:
    key = load_settings().urlscan_api_key
    if not key:
        return []
    endpoint = "https://urlscan.io/api/v1/search/"
    params = {"q": f"page.domain:{host}", "size": 5}
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA, "API-Key": key}) as client:
        response = await client.get(endpoint, params=params)
        response.raise_for_status()
    out = []
    for item in response.json().get("results", []):
        task = item.get("task", {})
        page = item.get("page", {})
        scan_id = item.get("_id")
        if not scan_id:
            continue
        url = f"https://urlscan.io/result/{quote(scan_id)}/"
        out.append(_result("Archived URLScan observation", f"Archived URL: {page.get('url') or task.get('url') or 'not supplied'}; observed {task.get('time') or 'time not supplied'}; visibility {task.get('visibility') or 'not supplied'}.", "urlscan.io public archive", url, 68))
    return out

async def keyed_ip_sources(ip: str) -> list[dict]:
    settings = load_settings()
    out: list[dict] = []
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA}) as client:
        jobs = []
        if settings.abuseipdb_api_key:
            async def abuse():
                url = "https://api.abuseipdb.com/api/v2/check"
                r = await client.get(url, params={"ipAddress": ip, "maxAgeInDays": 90}, headers={"Key": settings.abuseipdb_api_key, "Accept": "application/json"})
                r.raise_for_status(); d = r.json().get("data", {})
                return _result("AbuseIPDB reports", f"Abuse confidence: {d.get('abuseConfidenceScore', 'not supplied')}%; reports: {d.get('totalReports', 'not supplied')}; last reported: {d.get('lastReportedAt') or 'not reported'}.", "AbuseIPDB API", url, 78)
            jobs.append(abuse())
        if settings.shodan_api_key:
            async def shodan():
                url = f"https://api.shodan.io/shodan/host/{quote(ip)}"
                r = await client.get(url, params={"key": settings.shodan_api_key}); r.raise_for_status(); d = r.json()
                ports = ", ".join(str(p) for p in d.get("ports", [])[:12]) or "none listed"
                return _result("Shodan host record", f"Organization: {d.get('org') or 'not listed'}; ASN: {d.get('asn') or 'not listed'}; indexed ports: {ports}.", "Shodan Host API", f"https://www.shodan.io/host/{quote(ip)}", 80)
            jobs.append(shodan())
        if settings.censys_api_token:
            async def censys():
                url = f"https://api.platform.censys.io/v3/global/asset/host/{quote(ip)}"
                headers = {"Authorization": f"Bearer {settings.censys_api_token}", "Accept": "application/vnd.censys.api.v3.host.v1+json"}
                r = await client.get(url, headers=headers); r.raise_for_status(); d = r.json()
                host = d.get("host", d.get("result", d))
                services = host.get("services", []) if isinstance(host, dict) else []
                ports = ", ".join(str(x.get("port")) for x in services[:12] if x.get("port")) or "not supplied"
                return _result("Censys host record", f"Observed service ports: {ports}; retrieved from Censys host enrichment data.", "Censys Platform API v3", url, 82)
            jobs.append(censys())
        if settings.virustotal_api_key and settings.virustotal_use_authorized:
            async def vt():
                url = f"https://www.virustotal.com/api/v3/ip_addresses/{quote(ip)}"
                r = await client.get(url, headers={"x-apikey": settings.virustotal_api_key}); r.raise_for_status(); d = r.json().get("data", {}).get("attributes", {})
                stats = d.get("last_analysis_stats", {})
                return _result("VirusTotal IP record", f"Last analysis counts: malicious {stats.get('malicious', 0)}, suspicious {stats.get('suspicious', 0)}, harmless {stats.get('harmless', 0)}; reputation {d.get('reputation', 'not supplied')}.", "VirusTotal API v3", f"https://www.virustotal.com/gui/ip-address/{quote(ip)}", 75)
            jobs.append(vt())
        if jobs:
            import asyncio
            settled = await asyncio.gather(*jobs, return_exceptions=True)
            for item in settled:
                if isinstance(item, dict): out.append(item)
    return out

async def keyed_domain_sources(domain: str) -> list[dict]:
    settings = load_settings()
    out = []
    if settings.virustotal_api_key and settings.virustotal_use_authorized:
        endpoint = f"https://www.virustotal.com/api/v3/domains/{quote(domain)}"
        try:
            async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA, "x-apikey": settings.virustotal_api_key}) as client:
                r = await client.get(endpoint); r.raise_for_status(); d = r.json().get("data", {}).get("attributes", {})
            stats = d.get("last_analysis_stats", {})
            out.append(_result("VirusTotal domain record", f"Last analysis counts: malicious {stats.get('malicious', 0)}, suspicious {stats.get('suspicious', 0)}, harmless {stats.get('harmless', 0)}; reputation {d.get('reputation', 'not supplied')}.", "VirusTotal API v3", f"https://www.virustotal.com/gui/domain/{quote(domain)}", 75))
        except httpx.HTTPError:
            pass
    return out
