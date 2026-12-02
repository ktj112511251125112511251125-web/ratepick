"""Quick public-source access comparison: normal HTTP vs Chromium.
Read-only; no auth, cookies, headers, raw pages, private records or rate writes.
Outputs compact, public table structure and safe network status for diagnosis.
"""
import argparse
import json
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup
from probe_sources import URLS, public_summary

# Fixed public URLs only, including the original comparison path and alternatives
# already documented in RATEPICK. No IP/proxy rotation or access-control bypass.
PORTAL='https://www.fss.or.kr/fss/lifeplan/rtrmGoods/list.do?menuNo=200970'
CHECKS={
    'mg': (URLS['mg'][0],URLS['mg'][1], 'https://www.kfcc.co.kr/map/goods_19.do?OPEN_TRMID=1948&gubuncode=13'),
    'nh': (URLS['nh'][0],URLS['nh'][1]),
    'post': (URLS['post'][0],URLS['post'][1],URLS['post'][2]),
    'samsung': (URLS['samsung'][0],PORTAL),
    'suhyup': URLS['suhyup'],
    'forest': URLS['forest'],
}
MAX_BYTES=2_000_000


def public_origin(url):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname and not p.username and not p.password and p.port in (None,443)


def same_public_domain(a,b):
    if not public_origin(a) or not public_origin(b):return False
    def domain(url):
        h=urlparse(url).hostname
        return h[4:] if h.startswith('www.') else h
    return domain(a)==domain(b)


def safe_error(exc):
    """Keep error categories, not exception text/URLs/secret headers."""
    if isinstance(exc,HTTPError):return 'HTTP '+str(exc.code)
    if isinstance(exc,URLError):
        reason=exc.reason
        if isinstance(reason,socket.gaierror):return 'DNS'
        if isinstance(reason,TimeoutError):return 'TIMEOUT'
        import ssl
        if isinstance(reason,ssl.SSLError):return 'TLS'
        return 'URL:'+type(reason).__name__
    if isinstance(exc,TimeoutError):return 'TIMEOUT'
    msg=str(exc)
    # Playwright uses stable browser network-error tokens; do not output rest of message.
    m=re.search(r'net::(ERR_[A-Z_]+)',msg)
    return m.group(1) if m else type(exc).__name__


def table_evidence(raw):
    # Public headings and named financial tables only. No link targets, form values,
    # scripts, comments, page source, or response headers are exported.
    soup=BeautifulSoup(raw,'html.parser')
    for tag in soup(['script','style','noscript','input','textarea','select','iframe']):tag.decompose()
    summary=public_summary(str(soup))
    tables=[]
    for t in soup.find_all('table')[:40]:
        text=' '.join(t.stripped_strings)
        if not re.search(r'금리|이율|약정|예탁금|예금|적금|gmgo',text,re.I):continue
        cap=t.find('caption');heading=t.find_previous(['h1','h2','h3','h4','h5','h6'])
        rows=[]
        for tr in t.find_all('tr')[:100]:
            cells=[]
            for c in tr.find_all(['th','td'],recursive=False)[:30]:
                cells.append({'text':' '.join(c.stripped_strings)[:160],'rowspan':str(c.get('rowspan','1'))[:8],'colspan':str(c.get('colspan','1'))[:8]})
            if cells:rows.append(cells)
        tables.append({'caption':cap.get_text(' ',strip=True)[:160] if cap else '', 'heading':heading.get_text(' ',strip=True)[:160] if heading else '', 'rows':rows})
        if len(tables)>=15:break
    # Do not export unexpected error page text or potential account information.
    # The public probe URLs are all anonymous and scoped; retain only rate tables.
    return {'title':summary['title'],'table_count':summary['table_count'],'rate_tables':tables,'date_evidence':summary['evidence'][:12],'controls':summary['public_controls'][:30]}


def error_evidence(raw):
    """Extract only recognized public error phrases; no headers, IDs or raw body."""
    soup=BeautifulSoup(raw,'html.parser')
    for tag in soup(['script','style','noscript','input','textarea','select','iframe']):tag.decompose()
    text=' '.join(soup.stripped_strings)
    patterns=(r'Bad Request',r'Invalid (?:Request|URL|Host|Header)',r'Request (?:Rejected|Blocked|Denied)',r'Access Denied',r'Forbidden',r'Gone',r'Not Found',r'Gateway Timeout',r'Connection Timed Out',r'잘못된 요청',r'접근[이을]? (?:제한|차단|거부)',r'서비스 (?:오류|점검)',r'요청하신 페이지를 찾을 수 없',r'페이지를 찾을 수 없')
    return list(dict.fromkeys(m.group(0) for pattern in patterns for m in re.finditer(pattern,text,re.I)))[:12]


def inspect_http(url):
    r={'method':'http','url':url};start=time.monotonic()
    try:
        req=Request(url,headers={'User-Agent':'RATEPICK public-disclosure diagnostic/2.5','Accept':'text/html,application/xhtml+xml','Accept-Language':'ko-KR,ko;q=0.9'})
        with urlopen(req,timeout=10) as resp:
            r['status']=resp.status;r['final_host']=urlparse(resp.url).hostname;r['final_path']=urlparse(resp.url).path
            if not same_public_domain(url,resp.url):r['error']='UNEXPECTED_REDIRECT';return r
            raw=resp.read(MAX_BYTES+1);r['bytes']=len(raw)
            if len(raw)<=MAX_BYTES:r['evidence']=table_evidence(raw)
            else:r['error']='SIZE_LIMIT'
    except HTTPError as exc:
        r['status']=exc.code;r['error']=safe_error(exc)
        try:r['error_evidence']=error_evidence(exc.read(64_000))
        except Exception:pass
        finally:exc.close()
    except Exception as exc:r['error']=safe_error(exc)
    finally:r['seconds']=round(time.monotonic()-start,2)
    return r


def inspect_browser(url,page):
    r={'method':'browser','url':url};start=time.monotonic()
    try:
        response=page.goto(url,wait_until='domcontentloaded',timeout=15000)
        r['status']=response.status if response else None
        r['final_host']=urlparse(page.url).hostname;r['final_path']=urlparse(page.url).path
        if not same_public_domain(url,page.url):r['error']='UNEXPECTED_REDIRECT';return r
        if response and response.status>=400:
            r['error']='HTTP '+str(response.status)
            r['error_evidence']=error_evidence(page.content()[:64_000]);return r
        # Wait briefly for ordinary public client-side rendering. No interactions or login.
        try:page.wait_for_load_state('networkidle',timeout=2500)
        except Exception:pass
        raw=page.content()
        if len(raw.encode('utf-8'))<=MAX_BYTES:r['evidence']=table_evidence(raw)
        else:r['error']='SIZE_LIMIT'
    except Exception as exc:r['error']=safe_error(exc)
    finally:r['seconds']=round(time.monotonic()-start,2)
    return r


def check(source,out,with_browser=True):
    urls=CHECKS[source]
    records=[]
    # Sequential within one institution, parallel across independent GitHub jobs.
    for u in urls:records.append(inspect_http(u))
    if with_browser:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                try:
                    for u in urls:
                        context=browser.new_context(locale='ko-KR',timezone_id='Asia/Seoul')
                        try:records.append(inspect_browser(u,context.new_page()))
                        finally:context.close()
                finally:browser.close()
        except Exception as exc:records.append({'method':'browser','error':safe_error(exc)})
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/(source+'-access.json')).write_text(json.dumps({'source':source,'records':records},ensure_ascii=False,indent=2),encoding='utf-8')
    for rec in records:
        ev=rec.get('evidence',{})
        print(source,rec.get('method'),rec.get('url',''),rec.get('status','-'),rec.get('error',''), 'tables='+str(ev.get('table_count','-')), 'rate_tables='+str(len(ev.get('rate_tables',[]))),flush=True)
    return records


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('source',choices=['rescue',*CHECKS]);ap.add_argument('--output',default='diagnostics');ap.add_argument('--http-only',action='store_true');args=ap.parse_args()
    if args.source=='rescue':
        # Playwright sync API in its own thread per independent institution.
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda s:check(s,args.output,not args.http_only),CHECKS))
    else:check(args.source,args.output,not args.http_only)
