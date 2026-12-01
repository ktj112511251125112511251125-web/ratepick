"""Collect public cooperative disclosures. No login, no private account data.
MG: independently normalize public factual data from the documented shiroko-kfcc
interest-rate branch (not a central-bank API). CU: use the public comparison UI.
Network failures, stale files, and incomplete pages never become fresh successes.
"""
import hashlib
import io
import json
import math
import re
import tarfile
import time
from datetime import date, datetime, timedelta, timezone
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

KST = timezone(timedelta(hours=9))
MG_OFFICIAL = 'https://www.kfcc.co.kr/map/main.do'
MG_REPO = 'https://github.com/if1live/shiroko-kfcc'
MG_ARCHIVE = 'https://codeload.github.com/if1live/shiroko-kfcc/tar.gz/refs/heads/interest-rate'
CU_URLS = {
    'deposit': 'https://www.cu.co.kr/cu/ad/inrstCmpr/findInrst15CmprList.do?mi=201001',
    'saving': 'https://www.cu.co.kr/cu/ad/inrstCmpr/findInrst17CmprList.do?mi=201002',
}

class SourceError(ValueError):
    """Safe, public diagnostic text only."""

def clean(v):
    return re.sub(r'\s+', ' ', str(v or '')).strip()

def compact(v):
    return re.sub(r'\s+', '', clean(v))

def rate(v):
    s = clean(v).rstrip('%').strip()
    if not re.fullmatch(r'\d{1,2}(?:\.\d+)?', s):
        return None
    f = float(s)
    return f if math.isfinite(f) and 0 <= f <= 30 else None

def parse_date(v):
    s = clean(v)
    m = re.fullmatch(r'(\d{4})\s*[./년-]\s*(\d{1,2})\s*[./월-]\s*(\d{1,2})\s*[.일]?', s)
    if not m:
        m = re.fullmatch(r'(\d{4})(\d{2})(\d{2})', s)
    if not m:
        m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?', s)
    try:
        return date(*map(int, m.groups())) if m else None
    except ValueError:
        return None

def uid(*parts):
    return hashlib.sha256('|'.join(map(str, parts)).encode()).hexdigest()[:24]

def mkrow(*, sector, bank, name, kind, term, base, maximum, source_url,
          source_id, disclosed='', region='', branch='', compound=None,
          saving_type='', join='', online=False, notes='', amount_basis=None):
    if not bank or not name or not isinstance(term, int) or not 1 <= term <= 120:
        raise SourceError('상품명/기간 검증 실패')
    if base is None or (maximum is not None and maximum < base):
        raise SourceError('기본/최고금리 검증 실패')
    return dict(id=sector+'|'+uid(branch or bank, name, kind, term, compound, saving_type, join, base if not branch else ''),
        sector=sector, bank=bank, name=name, kind=kind, term=term, base=base, max=maximum,
        compound=compound, savingType=saving_type, join=join, online=online,
        conditions='공시 원문에서 확인', members='공시 원문에서 확인', limit=None,
        notes=notes, month=disclosed, region=region, branch=branch,
        source_id=source_id, source_url=source_url, amount_basis=amount_basis)

def parse_mg_detail(doc, today=None, diagnostics=None):
    """Based on the published details/rate_0101.json structure. Unknown sections
    are not interpreted unless product type is explicit in the product title."""
    today = today or datetime.now(KST).date()
    diagnostics = diagnostics if diagnostics is not None else {}
    bank = doc.get('bank') or {}
    code = clean(bank.get('gmgoCd') or doc.get('id'))
    name = clean(bank.get('gmgoNm'))
    region = ' '.join(filter(None, [clean(bank.get('r1')),clean(bank.get('r2'))]))
    if not code or not name:
        raise SourceError('MG 금고 코드/이름 누락')
    out = []
    for section, group in doc.items():
        if not isinstance(group, dict) or not isinstance(group.get('products'),list):
            continue
        diagnostics['groups'] = diagnostics.get('groups',0)+1
        disclosed = parse_date(group.get('baseDate'))
        if not disclosed:
            diagnostics['invalid_dates'] = diagnostics.get('invalid_dates',0)+1
            continue
        diagnostics.setdefault('dates',set()).add(disclosed.isoformat())
        if disclosed>today:
            diagnostics['future_dates'] = diagnostics.get('future_dates',0)+1
            continue
        if (today-disclosed).days>31:
            diagnostics['outdated'] = diagnostics.get('outdated',0)+1
        diagnostics['valid_groups'] = diagnostics.get('valid_groups',0)+1
        for product in group['products']:
            if not isinstance(product,dict): continue
            title = clean(product.get('title'))
            if not title: continue
            n = compact(title)
            # Exact known deferredDeposit section is a public term deposit table.
            if section == 'deferredDeposit':
                kind = 'deposit'
            elif any(x in n for x in ('적금','적립','상호부금')):
                kind = 'saving'
            else:
                continue
            # No extrapolation from the summary: use actual term entries only.
            for ent in product.get('entries') or []:
                if not isinstance(ent,dict): continue
                term = ent.get('duration')
                if isinstance(term,str):
                    tm=re.fullmatch(r'(\d{1,3})\s*(?:개월)?',clean(term))
                    if tm:term=int(tm.group(1))
                    else:
                        tm=re.fullmatch(r'(\d{1,2})년(?:\s*(\d{1,2})개월)?',clean(term))
                        if tm:term=int(tm.group(1))*12+int(tm.group(2) or 0)
                elif isinstance(term,float) and term.is_integer():term=int(term)
                base = rate(ent.get('rate'))
                # Zero/empty entries commonly mean not offered; omit, do not advertise.
                if type(term) is not int or not 1 <= term <= 120 or base is None or base <= 0: continue
                st = ''
                if kind == 'saving':
                    st = '자유적립식' if '자유' in n else '정액적립식' if '정기적금' in n else ''
                # The upstream disclosure explicitly says base-only / window-sales basis.
                row = mkrow(sector='mg',bank=name if name.endswith('새마을금고') else name+'새마을금고',
                    name=title,kind=kind,term=term,base=base,maximum=None,source_url=MG_OFFICIAL,
                    source_id='mg',disclosed=disclosed.isoformat(),region=region,branch=code,
                    compound=True if '월복리' in n else None,saving_type=st,online=False,
                    join='공시 기준 창구판매 · 비대면 가능 여부 확인',
                    notes='공개 GitHub 금고별 공시 자료(shiroko-kfcc) 기반. 기본이율만 제공. 우대금리·가입방법·이자방식·직장금고 자격은 금고에 확인. 원본 자료: '+MG_REPO)
                row['data_url']=MG_REPO+'/blob/interest-rate/details/rate_'+code+'.json'
                out.append(row)
    return out

def read_mg_archive(raw, today=None):
    rows={}; files=0; fresh=0; rejected=0; total_bytes=0; diag={}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
        for member in archive:
            if not member.isfile() or not re.search(r'/details/rate_[^/]+\.json$',member.name): continue
            files+=1; total_bytes+=member.size
            if files>3000 or total_bytes>100_000_000 or member.size>1_000_000:
                raise SourceError('MG 원본 크기 제한 초과')
            try:
                with archive.extractfile(member) as fp: doc=json.load(fp)
                parsed=parse_mg_detail(doc,today,diag)
            except (ValueError,TypeError,AttributeError,KeyError):
                rejected+=1;continue
            if parsed: fresh+=1
            for p in parsed:
                if p['id'] in rows and rows[p['id']]['base']!=p['base']:
                    # Distinct ambiguous rate options are retained rather than overwritten.
                    p['id'] += '|'+uid(p['base'])[:8]
                rows[p['id']]=p
    dates=sorted(diag.get('dates',set()))
    dates_text=(dates[0]+'~'+dates[-1]) if dates else '없음'
    detail=(f'파일 {files}개 · 구조 오류 {rejected}개 · 기준일 {dates_text} · '
            f'날짜미확인 {diag.get("invalid_dates",0)}표 · 31일 경과 {diag.get("outdated",0)}표(보존) · 미래 기준일 {diag.get("future_dates",0)}표 · '
            f'기준일 확인 {diag.get("valid_groups",0)}표')
    print('MG diagnostics:',detail)
    if files<1:
        raise SourceError('MG 제공 원본에 개별 금고 금리 파일 없음 · 외부 데이터 원본 확인 필요 · '+detail)
    if not rows:
        raise SourceError('MG 유효 금리 없음 · '+detail)
    return list(rows.values()),f'MG 원본 {files}개 금고 파일 중 유효 자료 {fresh}개 · 미수록/오류 {files-fresh}개 · 기본금리만 · 실제 공시 기준일 표시(31일 경과 자료도 보존) · 공개 GitHub 자료'

def fetch_mg():
    req=Request(MG_ARCHIVE,headers={'User-Agent':'RATEPICK/1.7 public-disclosure reader','Accept':'application/octet-stream'})
    with urlopen(req,timeout=60) as r:
        raw=r.read(25_000_001)
    if len(raw)>25_000_000: raise SourceError('MG 압축파일 크기 제한 초과')
    return read_mg_archive(raw)

# CU HTML table parser. Only use the table with explicit named columns.
def cu_cells(row):
    return [clean(td.get_text(' ',strip=True)) for td in row.find_all(['td','th'],recursive=False)]

def cu_table(content):
    soup=BeautifulSoup(content,'html.parser')
    for t in soup.find_all('table'):
        for tr in t.select('thead tr') or t.find_all('tr')[:3]:
            headers=[compact(x) for x in cu_cells(tr)]
            cols={}
            for i,h in enumerate(headers):
                if h.startswith('조합명'): cols['bank']=i
                elif h.startswith('상품명'): cols['name']=i
                elif h.startswith('기본금리'): cols['base']=i
                elif h.startswith('최고우대금리') or h.startswith('우대금리'): cols['max']=i
                elif h.startswith('이자계산방식'): cols['method']=i
                elif h.startswith('적립방식'): cols['saving_type']=i
                elif h.startswith('가입방식') or h.startswith('가입방법'): cols['join']=i
            if {'bank','name','base','max','method'} <= cols.keys():
                return t,cols
    raise SourceError('신협 결과 표 헤더 확인 실패')

def parse_cu_page(content, kind, term, amount_basis=10_000_000):
    t,cols=cu_table(content); output=[]; count=0; bad=0
    for tr in t.select('tbody tr'):
        cells=cu_cells(tr)
        if len(cells)<=max(cols.values()): continue
        count+=1
        def col(k): return cells[cols[k]] if k in cols else ''
        bank,name=col('bank'),col('name'); b,m=rate(col('base')),rate(col('max'))
        if b is None or b<=0 or not bank or not name or (m is not None and m<b): bad+=1;continue
        if kind=='saving' and compact(col('saving_type')) not in ('정액적립식','자유적립식'):
            st=''
        else: st=compact(col('saving_type'))
        method=compact(col('method')); compound=True if method in ('복리','월복리') else False if method=='단리' else None
        join=col('join')
        # '(비대면)' is explicit in the official product name; do not infer otherwise.
        online=any(x in compact(name+' '+join) for x in ('비대면','인터넷','스마트폰','모바일'))
        if not join: join='비대면 (상품명 기준)' if online else '공시 원문 확인'
        row=mkrow(sector='cu',bank=bank,name=name,kind=kind,term=term,base=b,maximum=m,
            source_id='cu-'+kind,source_url=CU_URLS[kind],compound=compound,saving_type=st,
            join=join,online=online,amount_basis=amount_basis,
            notes=f'신협중앙회 비교공시 조회금액 {amount_basis:,}원 기준. 금액 구간별 이율 및 가입한도는 해당 조합에 확인. 복리는 월복리 가정으로 추정.')
        row['id']='cu|'+uid(bank,name,kind,term,compound,st,join,b,m)
        output.append(row)
    return output,count,bad

def visible_one(locator, what):
    items=[locator.nth(i) for i in range(min(locator.count(),100)) if locator.nth(i).is_visible()]
    if len(items)!=1: raise SourceError('신협 '+what+' 요소 확인 실패')
    return items[0]

def result_signature(page):
    # Same table used by the parser; browser UI may update asynchronously.
    try:
        t,_=cu_table(page.content())
        entries=[clean(r.get_text(' ',strip=True)) for r in t.select('tbody tr') if len(cu_cells(r))>=5]
        return uid(*entries) if entries else ''
    except SourceError: return ''

def wait_change(page, old, timeout=20):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        page.wait_for_timeout(500)
        sig=result_signature(page)
        if sig and sig!=old: return sig
    raise SourceError('신협 검색/페이지 이동 후 결과 변화 없음')

def parse_cu_total_labels(labels):
    """Read the number from the official count label, including input values.
    Only accept an unambiguous result; never infer the total from visible rows."""
    totals=set()
    for label in labels:
        if len(label)>300:continue
        m=re.search(r'검색된\s*금융\s*상품은\s*총\s*([\d,]+)\s*건',label)
        if m:
            n=m.group(1).replace(',','')
            if n.isdigit():totals.add(int(n))
    if len(totals)==1:return totals.pop()
    raise SourceError('신협 전체 검색건수 확인 실패 · '+('건수 충돌' if totals else '결과 총계 표시 확인 필요'))


def total_count(page):
    # The official result count is rendered in an input between 총 and 건.
    # Read current DOM values, not the HTML value attribute (which may be stale).
    labels=page.evaluate(r"""() => {
      const out=[];
      const candidates=[...document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,div,span,fieldset,label,strong,li,section')];
      for(const e of candidates){
        if(!/검색된\s*금융\s*상품은\s*총/.test(e.textContent||''))continue;
        if((e.textContent||'').length>300)continue;
        if(!e.getClientRects().length)continue;
        const clone=e.cloneNode(true);
        const actual=[...e.querySelectorAll('input')];
        [...clone.querySelectorAll('input')].forEach((inp,i)=>{
          inp.replaceWith(document.createTextNode(' '+(actual[i]?.value||'')+' '));
        });
        out.push(clone.textContent||'');
      }
      return out;
    }""")
    try:return parse_cu_total_labels(labels)
    except SourceError:
        print('CU diagnostics: total-count labels found:',len(labels), 'numeric-label candidates:',sum(bool(re.search(r'\d',x)) for x in labels))
        raise

def page_size(page):
    # Use only the explicitly labelled page-size select, not rate/region filters.
    candidates=page.locator('select')
    for i in range(candidates.count()):
        sel=candidates.nth(i)
        if not sel.is_visible(): continue
        meta=sel.evaluate('''e=>[e.title,e.getAttribute('aria-label'),e.id,e.name,
        ...[...e.labels||[]].map(x=>x.innerText),e.parentElement.innerText.slice(0,100)].join(' ')''')
        options=sel.evaluate('e=>[...e.options].map(o=>({value:o.value,text:o.textContent.trim()}))')
        numeric=[(int(re.match(r'\d+',x['text']).group()),x['value']) for x in options if re.fullmatch(r'\d+\s*(개|건)?\s*(씩)?',x['text'])]
        if numeric and len(numeric)>=2 and min(n for n,_ in numeric)>=5 and ('페이지' in meta or re.search(r'recordCount|pageSize|pageUnit|listSize|perPage',meta,re.I) or (10 in [n for n,_ in numeric] and max(n for n,_ in numeric)>=20 and len(numeric)==len(options))):
            best=max((x for x in numeric if x[0]<=500),default=min(numeric))
            before=sel.input_value()
            if before!=best[1]:
                old=result_signature(page);sel.select_option(best[1]);
                try:wait_change(page,old,timeout=8)
                except SourceError:
                    # Some comparison pages apply page size through a separate search action.
                    btn=page.locator('a,button').filter(has_text=re.compile(r'^\s*(검색|적용)\s*$'))
                    visible_one(btn,'페이지 크기 적용').click();wait_change(page,old)
            return best[0]
    return 10

def verify_cu_summary(tables, kind, term=12, amount=10_000_000):
    """Validate the exact rendered search-summary cells, not the concatenated HTML.

    2026-11-30 public-source log: the amount is displayed as 10,000,000
    without a won suffix; the period is a rendered summary cell, not a select.
    The saving summary also starts with an extra accumulation-method column.
    """
    matches=[]
    for t in tables:
        caption=compact(t.get('caption',''))
        if not all(k in caption for k in ('저축금액','저축예정기간','지역선택')):
            continue
        for h in t.get('head',[]):
            headers=[compact(x) for x in h.split('\t')]
            needed=['저축금액','저축예정기간','지역선택','하위지역선택','가입방식','페이지별리스트']
            if not all(headers.count(x)==1 for x in needed):continue
            for row in t.get('firstRows',[]):
                cells=[compact(x) for x in row.split('\t')]
                if len(cells)!=len(headers):continue
                fields=dict(zip(headers,cells))
                a=fields['저축금액'].replace(',','').removesuffix('원')
                if not a.isdigit() or int(a)!=amount:continue
                if fields['저축예정기간']!=f'{term}개월':continue
                if any(fields[k]!='전체' for k in ('지역선택','하위지역선택','가입방식')):continue
                if fields.get('검색조합명',fields.get('조합명','')):continue
                if kind=='saving' and fields.get('적립방식')!='전체':continue
                size=fields['페이지별리스트']
                if not size.isdigit() or not 5<=int(size)<=500:continue
                matches.append(int(size))
    if len(set(matches))!=1:
        raise SourceError('신협 실제 검색 정보 표에서 금액/기간/전국/가입방식/페이지 크기 확인 실패')
    return matches[0]


def rendered_cu_summary(page, kind, term):
    # The same DOM innerText fields that appeared in the user's successful diagnostic.
    tables=page.evaluate(r"""() => [...document.querySelectorAll('table')]
      .filter(t=>t.getClientRects().length).map(t=>({
       caption:t.caption?.innerText||'',
       head:[...t.querySelectorAll('thead tr')].map(r=>r.innerText),
       firstRows:[...t.querySelectorAll('tbody tr')].slice(0,2).map(r=>r.innerText)
      }))""")
    size=verify_cu_summary(tables,kind,term)
    actual=page.locator('#listMaxCnt')
    if actual.count()==1 and actual.is_visible():
        value=actual.input_value()
        if not value.isdigit() or int(value)!=size:
            raise SourceError('신협 검색 결과 페이지 크기와 선택값 불일치')
    return size


def get_cu_rows(kind, term=12):
    from playwright.sync_api import sync_playwright
    rows={}; count=bad=0; deadline=time.monotonic()+750
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page();page.set_default_timeout(15000)
            page.on('dialog',lambda d:d.dismiss())
            resp=page.goto(CU_URLS[kind],wait_until='domcontentloaded',timeout=45000)
            if resp and resp.status>=400: raise SourceError('신협 공개 페이지 HTTP 오류')
            # The official initial search form displays all regions, all channels,
            # 10,000,000 won and 12 months. Confirm the selected search summary.
            page.wait_for_timeout(1000)
            if term!=12:
                visible_one(page.get_by_text(str(term)+'개월',exact=True),'기간').click()
            old=result_signature(page)
            search=page.locator('a,button,input[type=submit]').filter(has_text=re.compile(r'^\s*검색\s*$'))
            candidates=[search.nth(i) for i in range(search.count()) if search.nth(i).is_visible()]
            matching=[x for x in candidates if x.evaluate("e=>{for(let p=e.parentElement;p&&p!==document.body;p=p.parentElement){const t=p.innerText||'';if(t.length<4000&&t.includes('저축')&&t.includes('조합명')&&t.includes('지역선택'))return true;}return false;}")]
            if len(matching)==1:matching[0].click()
            elif len(candidates)==1:candidates[0].click()
            else:visible_one(page.get_by_text('검색',exact=True),'검색 버튼').click()
            wait_change(page,old)
            page_size(page); total=total_count(page)
            if total<=0 or total>50000:raise SourceError('신협 검색건수 비정상')
            size=rendered_cu_summary(page,kind,term)
            print(f'CU verified search: {kind}, {term} months, 10,000,000 KRW, {total} results, {size} rows/page',flush=True)
            pages=math.ceil(total/size)
            if pages>250: raise SourceError('신협 페이지 수 과다 · 페이지별 리스트 확대 필요')
            seen=set()
            for n in range(1,pages+1):
                if time.monotonic()>deadline:raise SourceError('신협 수집 시간 제한 · 페이지 크기/조회 범위 확인')
                content=page.content(); sig=result_signature(page)
                if sig in seen:raise SourceError('신협 결과 페이지 반복')
                seen.add(sig)
                parsed,raw,invalid=parse_cu_page(content,kind,term)
                if raw==0:raise SourceError('신협 결과 상품 행 없음')
                count+=raw;bad+=invalid
                if n==1 or n%10==0: print(f'CU {kind} page {n}/{pages}: {count}/{total} rows',flush=True)
                for row in parsed:rows[row['id']]=row
                if count>=total:break
                if n==pages:break
                # Prefer the visible exact next page number. If pagination uses
                # blocks, click the displayed next-page/group control once.
                loc=page.get_by_text(str(n+1),exact=True)
                links=[loc.nth(i) for i in range(min(loc.count(),100)) if loc.nth(i).is_visible() and loc.nth(i).evaluate("e=>!!e.closest('a,button')")]
                if len(links)==1: links[0].click()
                else:
                    candidates=page.locator('a,button').filter(has_text=re.compile(r'^\s*다음(\s*(페이지|목록|10페이지))?\s*$'))
                    if candidates.count()==0:candidates=page.locator('a[title*="다음"],button[title*="다음"],a[aria-label*="다음"]')
                    visible_one(candidates,'다음 페이지').click()
                wait_change(page,sig);time.sleep(.8)
            if count<total: raise SourceError(f'신협 페이지 누락 ({count}/{total})')
            if not rows: raise SourceError('신협 유효 금리 없음')
            return list(rows.values()),f'{term}개월 · 1천만원 조회 기준 · 공시 {total}행 중 유효 {len(rows)}개 · 제외 {bad}행 · 중복 제거'
        except Exception:
            # Public UI diagnostics only; no raw HTML, cookies or request headers.
            try:
                print('CU diagnostics:',kind,'search result signature:',bool(result_signature(page)),
                      'visible select count:',sum(x.is_visible() for x in page.locator('select').all()),
                      'parsed rows:',count,'valid rows:',len(rows))
            except Exception:pass
            raise
        finally:browser.close()
