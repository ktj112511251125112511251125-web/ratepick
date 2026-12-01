"""Bounded pilot for MG's public regional map. No hidden endpoints or bulk crawling.
The public map is a fallback when the third-party archive fails. Only a correctly labelled public
rate table, named institution, and recent disclosure date can yield rows.
"""
from datetime import datetime
from urllib.parse import urlparse, parse_qs, urlencode, urljoin
from urllib.request import Request, urlopen
from pathlib import Path
import time
import re
from bs4 import BeautifulSoup
from cooperative import KST, MG_OFFICIAL, SourceError, mkrow, clean, compact
from pension import grid
from regional_rates import disclosure_dates, explicit_term, positive, dedup


def official(url):
    p=urlparse(url);return p.scheme=='https' and p.hostname in {'www.kfcc.co.kr','kfcc.co.kr'}


def parse_mg_public(content,bank,region,url,today=None,verified_code=None):
    today=today or datetime.now(KST).date()
    if not official(url) or not bank:raise SourceError('MG 공식 출처/금고명 확인 실패')
    soup=BeautifulSoup(content,'html.parser')
    for tag in soup(['script','style','noscript']):tag.decompose()
    raw=soup.get_text(' ',strip=True)
    # Do not accidentally associate a different branch's table with this institution.
    short=compact(bank).removesuffix('새마을금고')
    if not short:raise SourceError('MG 금고명 원문 일치 확인 실패')
    # The public rate popup often omits the name. A code verified against the
    # official branch directory, and the same code in the final rate URL, binds it.
    code_bound=verified_code and parse_qs(urlparse(url).query).get('OPEN_TRMID')==[verified_code] and urlparse(url).path.startswith('/map/goods_')
    if verified_code and not code_bound:raise SourceError('MG 최종 금고코드 일치 확인 실패')
    if short not in compact(raw) and not code_bound:raise SourceError('MG 금고명 원문 일치 확인 실패')
    dates=disclosure_dates(raw)
    if len(dates)!=1:raise SourceError('MG 금리 기준일 단일 확인 실패')
    d=next(iter(dates))
    if d>today:raise SourceError('MG 기준일이 미래 날짜임')
    out=[]
    for table in soup.find_all('table'):
        try:rows=grid(table)
        except ValueError:continue
        for i,head in enumerate(rows[:4]):
            h=[compact(x) for x in head]
            prod=next((j for j,x in enumerate(h) if x in ('상품명','상품','상품종류','상품종류명','예금종류')),None)
            term=next((j for j,x in enumerate(h) if x in ('기간','계약기간','가입기간','예탁기간','만기','기간별')),None)
            base=next((j for j,x in enumerate(h) if x in ('기본이율','기본이율(%)','기본금리','기본금리(%)','연이율','연이율(%)','만기지급식기본이율','만기지급식기본이율(%)','만기지급식기본금리','만기지급식기본금리(%)')),None)
            if prod is None or term is None or base is None or len({prod,term,base})!=3:continue
            for rr in rows[i+1:]:
                if len(rr)<=max(prod,term,base):continue
                name=clean(rr[prod]);n=explicit_term(rr[term]);b=positive(re.sub(r'^연\s*','',clean(rr[base])));ns=compact(name)
                if not n or not b or not name:continue
                if any(x in ns for x in ('중도해지','만기후','회전','수시입출','금리연동','대출')):continue
                if '적금' in ns or '적립' in ns or '상호부금' in ns:kind='saving';st='자유적립식' if '자유' in ns else '정액적립식' if '정기적금' in ns else ''
                elif any(x in ns for x in ('정기예금','정기예탁금','거치식예탁금','MG더뱅킹정기예금')):kind='deposit';st=''
                else:continue
                out.append(mkrow(sector='mg',bank=bank if bank.endswith('새마을금고') else bank+'새마을금고',name=name,kind=kind,term=n,base=b,maximum=None,source_url=url,source_id='mg',disclosed=d.isoformat(),region=region,branch=verified_code or bank,compound=None,saving_type=st,notes='중앙회 공식 공개 금리표 · '+clean(rr[term])+' · 기본금리만 · 판매 조건 확인',join='금고별 가입조건 확인'))
            break
    out=dedup(out)
    if not out:raise SourceError('MG 공개 기본금리/상품/만기 열 확인 실패')
    return out


def _legacy_map(artifact_dir=None):
    """Use the publicly visible 서울/중구 map pilot. Collect at most 3 branch rate pages.
    If the site differs, return public visible text diagnostics without guessing private APIs.
    """
    from playwright.sync_api import sync_playwright
    from pathlib import Path
    root=Path(artifact_dir) if artifact_dir else None
    if root:root.mkdir(parents=True,exist_ok=True)
    out=[];diagnostics=[];attempts=0
    def save(page,name):
        if root and official(page.url):
            # Visible public text only: never persist hidden form fields or tokens.
            (root/(name+'.txt')).write_text(page.locator('body').inner_text()[:40000],encoding='utf-8')
    def choose(page,label):
        candidates=[page.get_by_text(label,exact=True),page.get_by_role('link',name=label,exact=True),page.get_by_role('button',name=label,exact=True),page.locator(f'[title="{label}"], [alt="{label}"]')]
        for group in candidates:
            for i in range(min(group.count(),8)):
                loc=group.nth(i)
                try:
                    if loc.is_visible():
                        loc.click(timeout=3000)
                        try:page.wait_for_load_state('networkidle',timeout=4000)
                        except Exception:pass
                        return True
                except Exception:continue
        return False
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            context=browser.new_context(locale='ko-KR',timezone_id='Asia/Seoul')
            page=context.new_page();page.goto(MG_OFFICIAL,wait_until='domcontentloaded',timeout=30000)
            save(page,'mg-map')
            if not official(page.url):raise SourceError('MG 공식 페이지 주소 확인 실패')
            # Default region can already be Seoul. Never navigate a guessed endpoint.
            if '서울 검색결과' not in page.locator('body').inner_text():choose(page,'서울')
            if not choose(page,'중구'):raise SourceError('MG 공식 지도 중구 선택 확인 실패')
            save(page,'mg-region')
            for tr in page.locator('tr').all():
                if attempts>=3:break
                try:
                    links=tr.get_by_text('금리',exact=True)
                    if links.count()!=1 or not links.is_visible():continue
                    table=tr.locator('xpath=ancestor::table[1]')
                    headers=[compact(x) for x in table.locator('thead th').all_inner_texts()]
                    if not headers:headers=[compact(x) for x in table.locator('tr').first.locator('th').all_inner_texts()]
                    j=next((k for k,h in enumerate(headers) if h in ('금고명','새마을금고명','금고','금고명칭')),None)
                    cells=tr.locator('td').all_inner_texts()
                    if j is None or j>=len(cells):continue
                    bank=clean(cells[j]);
                    if not bank:continue
                    attempts+=1;old_url=page.url;before=list(context.pages)
                    links.click(timeout=5000)
                    try:page.wait_for_load_state('networkidle',timeout=4000)
                    except Exception:pass
                    targets=[p for p in context.pages if p not in before] or [page]
                    for target in targets:
                        try:target.wait_for_load_state('domcontentloaded',timeout=5000)
                        except Exception:pass
                        if not official(target.url):continue
                        save(target,f'mg-rate-{attempts}')
                        docs=[(target.content(),target.url)]
                        for tab in ('거치식예탁금','적립식예탁금'):
                            if choose(target,tab):docs.append((target.content(),target.url));save(target,f'mg-rate-{attempts}-{len(docs)}')
                        for frame in target.frames[1:]:
                            if official(frame.url):docs.append((frame.content(),frame.url))
                        for html,url in docs:
                            try:out.extend(parse_mg_public(html,bank,'서울 중구',url))
                            except SourceError as e:diagnostics.append(str(e))
                        if target is not page:target.close()
                    if page.url!=old_url:break
                except Exception as e:diagnostics.append(type(e).__name__)
        finally:browser.close()
    out=dedup(out)
    if not out:raise SourceError(f'MG 공식 지도 시범 수집 실패 · 금고 조회 {attempts}회 · '+', '.join(dict.fromkeys(diagnostics))[:150])
    return out,f'서울 중구 공개 지도 시범 수집 · {attempts}개 금고 조회 · 전국 자료 아님 · 기본금리만'


# Code/name/region pairs verified in the official /map/list.do public listings.
# This deliberately bounded pilot does not claim nationwide coverage.
MG_REGISTRY=(
    ('0208','신당1.2.3동','서울 중구'),
    ('1538','부산중앙','부산 부산진구'),
    ('0604','서울미래','서울 성북구'),
    ('0655','서울누리','서울 성북구'),
    ('0417','서서울','서울 서대문구'),
    ('0334','e-푸른','서울 은평구'),
)

def _public_get(url):
    with urlopen(Request(url,headers={'User-Agent':'RATEPICK public-disclosure reader/2.1','Accept':'text/html,application/xhtml+xml','Accept-Language':'ko-KR,ko;q=0.9'}),timeout=18) as response:
        final=response.url
        if not official(final):raise SourceError('MG 공식 주소 이탈')
        raw=response.read(4_000_001)
        if len(raw)>4_000_000:raise SourceError('MG 응답 크기 제한')
        return raw,final

def _verify_directory(raw,code,bank):
    soup=BeautifulSoup(raw,'html.parser')
    for tr in soup.find_all('tr'):
        txt=clean(tr.get_text(' ',strip=True))
        if compact(bank) not in compact(txt) or '본점' not in txt:continue
        # Public branch list exposes gmgoCd in the row text or associated inputs.
        evidence=[txt]
        for tag in tr.find_all(['input','a','button']):
            evidence.extend(str(tag.get(k,'')) for k in ('value','onclick','href','data-gmgo-cd'))
        if any(re.search(r'(?<!\d)'+re.escape(code)+r'(?!\d)',v) for v in evidence):return True
    return False

def fetch_registered_mg(artifact_dir=None,get=_public_get):
    out=[];errors=[];ok=0
    root=Path(artifact_dir) if artifact_dir else None
    if root:root.mkdir(parents=True,exist_ok=True)
    def save(name,raw):
        if root:
            soup=BeautifulSoup(raw,'html.parser')
            for tag in soup(['script','style','input','form','noscript']):tag.decompose()
            (root/(name+'.txt')).write_text(soup.get_text(' ',strip=True)[:80000],encoding='utf-8')
    for code,bank,region in MG_REGISTRY:
        try:
            directory='https://www.kfcc.co.kr/map/list.do?'+urlencode({'key':bank,'sel':'1'})
            raw,final=get(directory);save('mg-list-'+code,raw)
            if not _verify_directory(raw,code,bank):raise SourceError('공식 목록 금고코드/금고명 일치 실패')
            url='https://www.kfcc.co.kr/map/goods_19.do?'+urlencode({'OPEN_TRMID':code,'gubuncode':'13'})
            raw,final=get(url);save('mg-deposit-'+code,raw)
            if parse_qs(urlparse(final).query).get('OPEN_TRMID')!=[code]:raise SourceError('최종 금고코드 불일치')
            local=parse_mg_public(raw,bank,region,final,verified_code=code)
            # Follow only explicit public savings links, if exposed; do not invent query codes.
            soup=BeautifulSoup(raw,'html.parser')
            for a in soup.find_all('a',href=True):
                if compact(a.get_text(' ',strip=True))!='적립식예탁금':continue
                target=urljoin(final,a['href'])
                if not official(target) or target==final or parse_qs(urlparse(target).query).get('OPEN_TRMID')!=[code]:continue
                try:
                    sr,su=get(target);save('mg-saving-'+code,sr)
                    local.extend(parse_mg_public(sr,bank,region,su,verified_code=code))
                except Exception as e:errors.append(bank+' 적금: '+type(e).__name__)
                break
            out.extend(local);ok+=1
        except Exception as e:
            msg=str(e) if isinstance(e,SourceError) else f'{type(e).__name__} {getattr(e,"code","")}'
            errors.append(bank+': '+msg);print('MG registered:',code,msg,flush=True)
        time.sleep(.5)
    out=dedup(out)
    if not out:raise SourceError('공식 등록 금고 직접조회 실패 · '+' / '.join(errors)[:240])
    kinds={r['kind'] for r in out}
    return out,f'공식 등록 {len(MG_REGISTRY)}개 중 {ok}개 · '+('예금·적금' if kinds=={'deposit','saving'} else '예금만' if kinds=={'deposit'} else '적금만')+' · 전국 전체 아님 · 기본금리만'

def inspect_public_map(artifact_dir=None):
    try:return fetch_registered_mg(artifact_dir)
    except SourceError as direct:
        try:return _legacy_map(artifact_dir)
        except Exception as fallback:
            detail=str(fallback) if isinstance(fallback,SourceError) else type(fallback).__name__
            raise SourceError(str(direct)+' / 지도: '+detail) from fallback
