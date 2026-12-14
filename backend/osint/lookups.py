"""Public-source lookups with explicit provenance."""
import asyncio, ipaddress, re, socket
from datetime import datetime, timezone
from urllib.parse import quote, urlparse
import xml.etree.ElementTree as ET
import httpx
from html.parser import HTMLParser
UA='Mozilla/5.0 (compatible; SkarfNet/1.1; +https://github.com/ZxcBerda/skarf-corporation)'
def result(title,summary,source,url,confidence=70): return {'title':title,'summary':summary,'source_name':source,'url':url,'confidence':confidence}
class DDGParser(HTMLParser):
    def __init__(self): super().__init__(); self.items=[]; self.capture=False; self.buf=''; self.href=''
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='a' and 'result__a' in a.get('class',''): self.capture=True; self.href=a.get('href',''); self.buf=''
    def handle_data(self,data):
        if self.capture:self.buf+=data
    def handle_endtag(self,tag):
        if tag=='a' and self.capture:
            if self.href.startswith('//'):self.href='https:'+self.href
            if self.href.startswith('http'):self.items.append((self.buf.strip(),self.href))
            self.capture=False
async def search_web(q,limit=6):
    """Search indexed public web pages; use Bing RSS when DDG blocks automation."""
    headers={'User-Agent':UA,'Accept':'application/rss+xml, application/xml, text/html;q=0.9'}
    errors=[]
    async with httpx.AsyncClient(timeout=15,headers=headers,follow_redirects=True) as c:
        # Bing's lightweight RSS endpoint is parseable and avoids brittle HTML selectors.
        try:
            u='https://www.bing.com/search?format=rss&q='+quote(q)
            r=await c.get(u);r.raise_for_status()
            root=ET.fromstring(r.content)
            items=[]
            for item in root.findall('.//item'):
                title=(item.findtext('title') or '').strip()
                link=(item.findtext('link') or '').strip()
                desc=re.sub(r'<[^>]+>',' ',item.findtext('description') or '')
                desc=' '.join(desc.split())
                if title and link.startswith(('https://','http://')):
                    items.append(result(title,desc or f'Public web index result for “{q}”. Verify the page at the source.','Bing public web index',link,45))
            if items:
                return _unique_results(items,limit)
        except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
            errors.append(f'Bing: {type(exc).__name__}')
        # DuckDuckGo remains a secondary source; its HTML endpoint may return a challenge page.
        try:
            u='https://html.duckduckgo.com/html/?q='+quote(q)
            r=await c.get(u);r.raise_for_status()
            p=DDGParser();p.feed(r.text)
            items=[result(t,f'Public search result for “{q}”. Confirm the content directly at the source.',urlparse(link).hostname or 'DuckDuckGo',link,45) for t,link in p.items if t]
            return _unique_results(items,limit)
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f'DuckDuckGo: {type(exc).__name__}')
    if errors:
        raise RuntimeError('Public web search unavailable ('+'; '.join(errors)+'). Check the network and retry.')
    return []

def _unique_results(items,limit):
    seen=set(); unique=[]
    for item in items:
        key=item['url'].split('#',1)[0].rstrip('/')
        if key not in seen:
            seen.add(key); unique.append(item)
        if len(unique)>=limit: break
    return unique

async def search_web_many(queries,limit=10):
    batches=await asyncio.gather(*(search_web(q,limit=6) for q in queries),return_exceptions=True)
    errors=[x for x in batches if isinstance(x,Exception)]
    items=[item for batch in batches if isinstance(batch,list) for item in batch]
    if items: return _unique_results(items,limit)
    if errors: raise RuntimeError(str(errors[0]))
    return []
async def dns_query(name,typ):
    async with httpx.AsyncClient(timeout=8,headers={'User-Agent':UA}) as c:
        r=await c.get('https://dns.google/resolve',params={'name':name,'type':typ},headers={'accept':'application/dns-json'});r.raise_for_status();return r.json()
async def lookup_domain(value):
    domain=value.lower().strip().rstrip('.'); out=[]
    if len(domain)>253 or not re.fullmatch(r'(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',domain):raise ValueError('Enter a valid public domain name.')
    async with httpx.AsyncClient(timeout=12,headers={'User-Agent':UA},follow_redirects=True) as c:
        async def rdap():
            u=f'https://rdap.org/domain/{domain}';r=await c.get(u)
            if r.status_code==200:
                j=r.json(); events=[e.get('eventDate','')[:10] for e in j.get('events',[]) if e.get('eventAction')=='registration']
                ns=', '.join(x.get('ldhName','') for x in j.get('nameservers',[])[:6]) or 'Not listed'
                out.append(result('Registration data',f"Registrar data from RDAP. Registered: {events[0] if events else 'Not listed'}. Nameservers: {ns}",'IANA RDAP bootstrap (rdap.org)',u,85))
        async def ct():
            u=f'https://crt.sh/?q={quote(domain)}&output=json';r=await c.get(u)
            if r.status_code==200:
                try:j=r.json()
                except ValueError:return
                names=sorted({n.strip().lower() for x in j for n in x.get('name_value','').splitlines() if n.strip() and not n.strip().startswith('*')})
                if j:out.append(result('Certificate Transparency',f'{len(j)} certificate records; sample names: {", ".join(names[:8]) or "No names parsed"}.', 'crt.sh',u,80))
        async def dns(t):
            u=f'https://dns.google/resolve?name={quote(domain)}&type={t}'
            try:
                j=await dns_query(domain,t); ans=[a['data'] for a in j.get('Answer',[]) if 'data' in a]
                if ans:out.append(result(f'DNS {t}',', '.join(ans[:10]),'Google Public DNS',u,95))
            except (httpx.HTTPError,ValueError):pass
        await asyncio.gather(rdap(),ct(),dns('A'),dns('AAAA'),dns('MX'),dns('NS'),dns('TXT'),return_exceptions=True)
    return out
async def lookup_ip(value):
    try: ip=ipaddress.ip_address(value.strip())
    except ValueError: raise ValueError('Enter a valid IPv4 or IPv6 address.')
    if not ip.is_global: raise ValueError('Private, reserved and non-global IP addresses are not queried.')
    u=f'https://rdap.org/ip/{ip}'
    async with httpx.AsyncClient(timeout=12,headers={'User-Agent':UA},follow_redirects=True) as c:
        r=await c.get(u);r.raise_for_status();j=r.json()
    org=j.get('name') or j.get('handle') or 'Not listed';country=j.get('country') or 'Not listed'
    return [result('IP registration',f'RDAP network: {org}; country: {country}; range: {j.get("startAddress","?")} – {j.get("endAddress","?")}.', 'IANA RDAP bootstrap (rdap.org)',u,85)]
async def lookup(kind,q):
    q=q.strip()
    if kind=='domain':return await lookup_domain(q)
    if kind=='ip':return await lookup_ip(q)
    if kind=='email':
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",q):raise ValueError('Enter a valid email address.')
        domain=q.rsplit('@',1)[1]
        res=await lookup_domain(domain)
        return res
    if kind=='username':
        if len(q)>100:raise ValueError('Username must be at most 100 characters.')
        return await search_web(f'"{q}" public profile')
    if kind=='fio':
        if len(q)>160:raise ValueError('Name query must be at most 160 characters.')
        return await search_web(f'"{q}"')
    raise ValueError('Unsupported lookup type.')
