"""SkarfNet local API. Bind to loopback by default; no cloud service required."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import csv, io, json, os, re, shutil, subprocess, webbrowser
from urllib.parse import urlparse
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
import sys
PROJECT_ROOT=Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
try:
    from .database import SessionLocal, init_db
    from .models.models import Investigation, Search, Entity, Link, PrivacyLog
except ImportError:
    from database import SessionLocal, init_db
    from models.models import Investigation, Search, Entity, Link, PrivacyLog
from backend.osint.lookups import UA
from skarfnet.search import search as lookup
import httpx, socket
@asynccontextmanager
async def lifespan(app): init_db(); yield
app=FastAPI(title='SkarfNet Local API',version='1.0.0',lifespan=lifespan)
FRONTEND=Path(__file__).resolve().parent.parent/'frontend'
app.mount('/css',StaticFiles(directory=FRONTEND/'css'),name='css')
app.mount('/js',StaticFiles(directory=FRONTEND/'js'),name='js')
app.mount('/assets',StaticFiles(directory=FRONTEND/'assets'),name='assets')
@app.get('/')
def index(): return FileResponse(FRONTEND/'index.html')
@app.get('/manifest.json')
def manifest(): return FileResponse(FRONTEND/'manifest.json',media_type='application/manifest+json')
@app.get('/service-worker.js')
def service_worker(): return FileResponse(FRONTEND/'service-worker.js',media_type='application/javascript')
app.add_middleware(CORSMiddleware,allow_origins=['http://127.0.0.1:8000','http://localhost:8000','http://127.0.0.1:5173','http://localhost:5173','null'],allow_methods=['*'],allow_headers=['*'])
def dbdep():
    db=SessionLocal()
    try: yield db
    finally: db.close()
def iso(d): return d.isoformat() if d else None
class SearchIn(BaseModel): kind:str; query:str=Field(min_length=1,max_length=500); investigation_id:int|None=None
class CaseIn(BaseModel): name:str=Field(min_length=1,max_length=120); description:str=Field(default='',max_length=4000)
class LinkIn(BaseModel): url:str=Field(max_length=2000); label:str=Field(default='',max_length=300); kind:str=Field(default='browser',max_length=30)
def valid_url(s):
    p=urlparse(s)
    if p.scheme not in ('http','https') or not p.hostname:raise HTTPException(422,'Only valid HTTP or HTTPS links can be saved.')
    return s
@app.get('/api/health')
def health(): return {'status':'ok','version':app.version,'storage':'local SQLite'}
@app.get('/api/dashboard')
def dashboard(db:Session=Depends(dbdep)):
    searches=db.query(Search).count();cases=db.query(Investigation).filter(Investigation.status=='active').count();entities=db.query(Entity).count()
    activity=[{'kind':'search','title':f'{x.kind.title()} lookup: {x.query}','detail':f'{len(x.results)} attributed results','created_at':iso(x.created_at)} for x in db.query(Search).order_by(desc(Search.created_at)).limit(4)]
    activity += [{'kind':'case','title':f'Investigation: {x.name}','detail':x.status,'created_at':iso(x.created_at)} for x in db.query(Investigation).order_by(desc(Investigation.created_at)).limit(3)]
    activity.sort(key=lambda x:x['created_at'] or '',reverse=True)
    recent=db.query(Entity).order_by(desc(Entity.created_at)).limit(8).all()
    return {'searches':searches,'investigations':cases,'entities':entities,'activity':activity,'entities_recent':[{'kind':x.kind,'value':x.value,'source_name':x.source_name,'confidence':x.confidence} for x in recent]}
@app.post('/api/search')
async def create_search(data:SearchIn,db:Session=Depends(dbdep)):
    if data.kind not in ('fio','phone','username','email','organization','domain','url','visual','ip'):raise HTTPException(422,'Unsupported lookup type.')
    if data.investigation_id and not db.get(Investigation,data.investigation_id):raise HTTPException(404,'Investigation not found.')
    try: results=await lookup(data.kind,data.query)
    except ValueError as e:raise HTTPException(422,str(e))
    except httpx.HTTPError as e:raise HTTPException(502,f'Public source unavailable: {type(e).__name__}')
    except Exception as e:raise HTTPException(502,f'Public lookup failed: {type(e).__name__}')
    s=Search(kind=data.kind,query=data.query.strip(),investigation_id=data.investigation_id)
    for r in results:s.results.append(Entity(kind=data.kind,value=r['title'],title=r['title'],summary=r['summary'],source_name=r['source_name'],url=r['url'],confidence=r['confidence']))
    db.add(s);db.commit();db.refresh(s)
    return {'id':s.id,'kind':s.kind,'query':s.query,'created_at':iso(s.created_at),'results':[{'title':x.title,'summary':x.summary,'source_name':x.source_name,'url':x.url,'confidence':x.confidence} for x in s.results]}
@app.get('/api/investigations')
def list_cases(db:Session=Depends(dbdep)):
    return [{'id':x.id,'name':x.name,'description':x.description,'status':x.status,'created_at':iso(x.created_at),'updated_at':iso(x.updated_at)} for x in db.query(Investigation).order_by(desc(Investigation.updated_at)).all()]
@app.post('/api/investigations')
def add_case(data:CaseIn,db:Session=Depends(dbdep)):
    x=Investigation(name=data.name.strip(),description=data.description.strip());db.add(x);db.commit();db.refresh(x);return {'id':x.id,'name':x.name,'description':x.description,'status':x.status,'created_at':iso(x.created_at),'updated_at':iso(x.updated_at)}
@app.delete('/api/investigations/{id}')
def remove_case(id:int,db:Session=Depends(dbdep)):
    x=db.get(Investigation,id)
    if not x:raise HTTPException(404,'Investigation not found.')
    db.delete(x);db.commit();return {'deleted':id}
@app.get('/api/links')
def list_links(db:Session=Depends(dbdep)):
    return [{'id':x.id,'url':x.url,'label':x.label,'kind':x.kind,'created_at':iso(x.created_at)} for x in db.query(Link).order_by(desc(Link.created_at)).all()]
@app.post('/api/links')
def add_link(data:LinkIn,db:Session=Depends(dbdep)):
    valid_url(data.url);x=Link(url=data.url,label=data.label.strip(),kind=data.kind);db.add(x);db.commit();db.refresh(x);return {'id':x.id,'url':x.url,'label':x.label,'kind':x.kind,'created_at':iso(x.created_at)}
@app.delete('/api/links/{id}')
def remove_link(id:int,db:Session=Depends(dbdep)):
    x=db.get(Link,id)
    if not x:raise HTTPException(404,'Link not found.')
    db.delete(x);db.commit();return {'deleted':id}
@app.get('/api/graph')
def graph(db:Session=Depends(dbdep)):
    searches=db.query(Search).order_by(desc(Search.created_at)).limit(80).all();keys={};nodes=[];edges=[]
    def add(k,kind,value):
        if k not in keys:keys[k]=len(nodes);nodes.append({'kind':kind,'value':value})
        return keys[k]
    for s in searches:
        a=add(f'query:{s.kind}:{s.query}',s.kind,s.query)
        for e in s.results:
            b=add(f'result:{e.id}',e.kind,e.title)
            edges.append({'source':a,'target':b})
    return {'nodes':nodes,'edges':edges}
@app.get('/api/reports')
def report(format:str=Query('json',pattern='^(json|csv)$'),investigation_id:int|None=None,db:Session=Depends(dbdep)):
    q=db.query(Search)
    if investigation_id is not None:q=q.filter(Search.investigation_id==investigation_id)
    rows=[]
    for s in q.order_by(Search.created_at).all():
        for e in s.results:rows.append({'search_type':s.kind,'query':s.query,'title':e.title,'summary':e.summary,'source':e.source_name,'url':e.url,'confidence':e.confidence,'retrieved_at':iso(e.created_at),'investigation_id':s.investigation_id})
    if format=='csv':
        f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['search_type','query','title','summary','source','url','confidence','retrieved_at','investigation_id']);w.writeheader();w.writerows(rows);return StreamingResponse(iter([f.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="skarfnet-report.csv"'})
    return StreamingResponse(iter([json.dumps({'generated_at':datetime.now(timezone.utc).isoformat(),'results':rows},ensure_ascii=False)]),media_type='application/json',headers={'Content-Disposition':'attachment; filename="skarfnet-report.json"'})
@app.get('/api/backup')
def backup(db:Session=Depends(dbdep)):
    cases=[{'id':x.id,'name':x.name,'description':x.description,'status':x.status,'created_at':iso(x.created_at)} for x in db.query(Investigation).all()]
    searches=[]
    for s in db.query(Search).all():
        searches.append({'id':s.id,'kind':s.kind,'query':s.query,'investigation_id':s.investigation_id,'retrieved_at':iso(s.created_at),'results':[{'title':e.title,'summary':e.summary,'source':e.source_name,'url':e.url,'confidence':e.confidence,'retrieved_at':iso(e.created_at)} for e in s.results]})
    links=[{'url':x.url,'label':x.label,'kind':x.kind,'created_at':iso(x.created_at)} for x in db.query(Link).all()]
    payload={'exported_at':datetime.now(timezone.utc).isoformat(),'investigations':cases,'searches':searches,'links':links}
    return StreamingResponse(iter([json.dumps(payload,ensure_ascii=False)]),media_type='application/json',headers={'Content-Disposition':'attachment; filename="skarfnet-backup.json"'})
@app.post('/api/privacy/check')
async def privacy_check(db:Session=Depends(dbdep)):
    items=[]
    try:
        async with httpx.AsyncClient(timeout=8,headers={'User-Agent':UA}) as c:
            r=await c.get('https://api.ipify.org?format=json');r.raise_for_status();ip=r.json().get('ip','unknown');items.append({'label':'Public IP address','value':ip,'status':'Observed by public IP service','ok':True})
    except Exception:items.append({'label':'Public IP address','value':'Check unavailable','status':'Could not reach public IP service','ok':False})
    try:
        async with httpx.AsyncClient(timeout=8,headers={'User-Agent':UA}) as c:
            r=await c.get('https://dns.google/resolve',params={'name':'example.com','type':'A'});r.raise_for_status();ans=', '.join(x['data'] for x in r.json().get('Answer',[])[:3]) or 'No answer';items.append({'label':'DNS resolver check','value':ans,'status':'Google Public DNS response','ok':True})
    except Exception:items.append({'label':'DNS resolver check','value':'Check unavailable','status':'DNS request failed','ok':False})
    items += [{'label':'WebRTC','value':'Browser JavaScript cannot reliably inspect WebRTC network exposure from this page.','status':'Not checked','ok':False},{'label':'VPN','value':'VPN state cannot be verified reliably by this check.','status':'Not verified','ok':False},{'label':'Local network sockets','value':'Not inspected by this web interface.','status':'Not checked','ok':False}]
    db.add(PrivacyLog(summary=f"Connection check: IP {'available' if items[0]['ok'] else 'unavailable'}; DNS {'available' if items[1]['ok'] else 'unavailable'}"));db.commit()
    return {'items':items,'checked_at':datetime.now(timezone.utc).isoformat()}
@app.get('/api/privacy/log')
def privacy_log(db:Session=Depends(dbdep)):return [{'summary':x.summary,'created_at':iso(x.created_at)} for x in db.query(PrivacyLog).order_by(desc(PrivacyLog.created_at)).limit(30)]
@app.post('/api/browser/firefox')
def firefox():
    candidates=[shutil.which('firefox'),r'C:\Program Files\Mozilla Firefox\firefox.exe',r'C:\Program Files (x86)\Mozilla Firefox\firefox.exe']
    exe=next((x for x in candidates if x and Path(x).exists()),None)
    if not exe:raise HTTPException(404,'Firefox was not found on this computer.')
    try:subprocess.Popen([exe],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));return {'message':'Firefox launched.'}
    except OSError as e:raise HTTPException(500,f'Could not launch Firefox: {e.strerror}')
@app.delete('/api/data')
def clear_data(db:Session=Depends(dbdep)):
    db.query(Entity).delete();db.query(Search).delete();db.query(Link).delete();db.query(PrivacyLog).delete();db.query(Investigation).delete();db.commit();return {'cleared':True}
