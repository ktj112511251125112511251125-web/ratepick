"""Bounded pilot for MG's public regional map. No hidden endpoints or bulk crawling.
The public map is a fallback when the third-party archive fails. Only a correctly labelled public
rate table, named institution, and recent disclosure date can yield rows.
"""
from datetime import datetime
from urllib.parse import urlparse
import re
from bs4 import BeautifulSoup
from cooperative import KST, MG_OFFICIAL, SourceError, mkrow, clean, compact
from pension import grid
from regional_rates import disclosure_dates, explicit_term, positive, dedup


def official(url):
    p=urlparse(url);return p.scheme=='https' and p.hostname in {'www.kfcc.co.kr','kfcc.co.kr'}


def parse_mg_public(content,bank,region,url,today=None):
    today=today or datetime.now(KST).date()
    if not official(url) or not bank:raise SourceError('MG 공식 출처/금고명 확인 실패')
    soup=BeautifulSoup(content,'html.parser')
    for tag in soup(['script','style','noscript']):tag.decompose()
    raw=soup.get_text(' ',strip=True)
    # Do not accidentally associate a different branch's table with this institution.
    short=compact(bank).removesuffix('새마을금고')
    if not short or short not in compact(raw):raise SourceError('MG 금고명 원문 일치 확인 실패')
    dates=disclosure_dates(raw)
    if len(dates)!=1:raise SourceError('MG 금리 기준일 단일 확인 실패')
    d=next(iter(dates))
    if not 0<=(today-d).days<=31:raise SourceError('MG 기준일 31일 범위 밖')
    out=[]
    for table in soup.find_all('table'):
        try:rows=grid(table)
        except ValueError:continue
        for i,head in enumerate(rows[:4]):
            h=[compact(x) for x in head]
            prod=next((j for j,x in enumerate(h) if x in ('상품명','상품','상품종류','상품종류명','예금종류')),None)
            term=next((j for j,x in enumerate(h) if x in ('기간','계약기간','가입기간','예탁기간','만기','기간별')),None)
            base=next((j for j,x in enumerate(h) if x in ('기본이율','기본이율(%)','기본금리','기본금리(%)','연이율','연이율(%)')),None)
            if prod is None or term is None or base is None or len({prod,term,base})!=3:continue
            for rr in rows[i+1:]:
                if len(rr)<=max(prod,term,base):continue
                name=clean(rr[prod]);n=explicit_term(rr[term]);b=positive(rr[base]);ns=compact(name)
                if not n or not b or not name:continue
                if any(x in ns for x in ('중도해지','만기후','회전','수시입출','금리연동','대출')):continue
                if '적금' in ns or '적립' in ns:kind='saving';st='자유적립식' if '자유' in ns else '정액적립식' if '정기적금' in ns else ''
                elif any(x in ns for x in ('정기예금','정기예탁금','거치식예탁금')):kind='deposit';st=''
                else:continue
                out.append(mkrow(sector='mg',bank=bank if bank.endswith('새마을금고') else bank+'새마을금고',name=name,kind=kind,term=n,base=b,maximum=None,source_url=url,source_id='mg',disclosed=d.isoformat(),region=region,branch=bank,compound=None,saving_type=st,notes='중앙회 공식 공개 금리표 · '+clean(rr[term])+' · 기본금리만 · 판매 조건 확인',join='금고별 가입조건 확인'))
            break
    out=dedup(out)
    if not out:raise SourceError('MG 공개 기본금리/상품/만기 열 확인 실패')
    return out


def inspect_public_map(artifact_dir=None):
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
