"""Official FSS pension disclosure import. Month is not an offer validity period.
Use the public Excel export, not private pension-account or guessed API endpoints.
"""
import io, math, re, os
from pathlib import Path
from datetime import date
from urllib.parse import urlparse
from pension import PensionError, text, compact, uid

PAGE = 'https://www.fss.or.kr/fss/lifeplan/rtrmGoods/list.do?menuNo=200970'
PORTAL = 'https://www.fss.or.kr/fss/lifeplan/lifeplanIndex/index.do?menuNo=201101'
SEED = Path(__file__).resolve().parent / 'snapshots/fss_pension_2026-11.xlsx'
HEADERS = ('번호','상품구분','상품명','상품제공기관','만기','약정금리','가입자구분','퇴직연금사업자')
ADDITIONAL = frozenset(('하나증권','현대차증권','NH투자증권','신한투자증권','한화투자증권','대신증권','아이엠증권','유안타증권','KB증권','신영증권'))
CATEGORIES = {'원리금파생상품결합사채':'ELB/DLB','은행 예적금':'은행·기타 예금','저축은행 예적금':'저축은행 예금','우체국 예적금':'은행·기타 예금','이율보증형 보험':'이율보증형 보험(GIC)','증권금융회사 예탁금':'기타 원리금보장형','발행어음 및 표지어음':'발행어음','환매조건부 매수계약':'RP'}
MAX_FILE = 12_000_000


def allowed(url):
    u=urlparse(url); return u.scheme=='https' and (u.hostname=='fss.or.kr' or (u.hostname or '').endswith('.fss.or.kr')) and not u.username and not u.password


def workbook_values(content):
    if len(content)>MAX_FILE: raise PensionError('금감원 첨부파일 크기 제한 초과')
    if content[:2]==b'PK':
        import openpyxl
        from zipfile import ZipFile
        with ZipFile(io.BytesIO(content)) as z:
            if sum(x.file_size for x in z.infolist())>80_000_000: raise PensionError('엑셀 압축 해제 크기 제한 초과')
        book=openpyxl.load_workbook(io.BytesIO(content),read_only=True,data_only=True)
        try:
            if len(book.worksheets)!=1: raise PensionError('금감원 엑셀 시트 구조 확인 필요')
            s=book.active;s.reset_dimensions()
            out=[]
            for i,row in enumerate(s.values):
                if i>25000:raise PensionError('엑셀 행 수 제한 초과')
                out.append([text(x) for x in row])
            return out
        finally:book.close()
    if content[:8]==b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        # The supplied export is OOXML; support legacy Excel when available.
        try:import xlrd
        except ImportError as e:raise PensionError('구형 XLS 형식: xlrd 필요') from e
        book=xlrd.open_workbook(file_contents=content,on_demand=True)
        try:
            if book.nsheets!=1:raise PensionError('금감원 XLS 시트 구조 확인 필요')
            s=book.sheet_by_index(0)
            if s.nrows>25000:raise PensionError('엑셀 행 수 제한 초과')
            return [[text(x) for x in s.row_values(i)] for i in range(s.nrows)]
        finally:book.release_resources()
    raise PensionError('금감원 응답이 엑셀 파일이 아님')


def export_rows(content, today, source_url=PAGE):
    if not allowed(source_url):raise PensionError('금감원 공식 주소 확인 실패')
    values=workbook_values(content)
    header=next((i for i,row in enumerate(values[:20]) if tuple(compact(x) for x in row[:8])==HEADERS),None)
    if header is None:raise PensionError('원리금보장 퇴직연금상품 엑셀 헤더 미확인')
    pre=' '.join(' '.join(r) for r in values[:header])
    if '원리금보장퇴직연금상품조회' not in compact(pre):raise PensionError('금감원 공시 제목 확인 실패')
    m=re.search(r'작성\s*기준\s*일\s*[:：]?\s*(20\d\d)\s*년\s*(\d{1,2})\s*월',pre)
    if not m:raise PensionError('공시 작성기준월 확인 실패')
    try:month=date(int(m[1]),int(m[2]),1).isoformat()[:7]
    except ValueError as e:raise PensionError('공시 작성기준월 형식 오류') from e
    if month>today.isoformat()[:7]:raise PensionError('미래 작성기준월: 원문 확인 필요')
    # All provider/product/maturity filters must be unfiltered. DC-only is fine.
    for label in ('권역','상품제공기관','퇴직연금사업자','상품유형','만기'):
        if not re.search(label+r'\s*[:：]\s*전체(?:\s|$)',pre):raise PensionError('전체 공시가 아님: '+label)
    plan_filter=re.search(r'가입자\s*구분\s*[:：]\s*(전체|DC)(?:\s|$)',pre)
    if not plan_filter:raise PensionError('전체 또는 DC 공시 필요')
    count=re.search(r'총\s*([\d,]+)\s*건',pre)
    if not count:raise PensionError('전체 공시 건수 확인 실패')
    raw=[]
    for r in values[header+1:]:
        if not r or not re.fullmatch(r'\d+(?:\.0+)?',r[0]):continue
        if len(r)<8:raise PensionError('금감원 공시 행 열 수 오류')
        raw.append(r[:8])
    numbers=[int(float(r[0])) for r in raw]
    if len(raw)!=int(count[1].replace(',','')) or len(set(numbers))!=len(raw):raise PensionError('전체 공시 건수/행 번호 불일치: 일부 자료 사용 금지')
    return raw,month,plan_filter[1]


def parse_export(content, today, source_url=PAGE, include_extra=False):
    raw,month,plan_filter=export_rows(content,today,source_url)
    result={'samsung':{},'pension-fss':{}}
    matched=0;zero=0;invalid=0;dc_count=0
    for num,category,product,issuer,term,rate,plan,providers in raw:
        if compact(plan).upper()!='DC':continue
        dc_count+=1
        companies={text(x) for x in providers.split(',') if text(x)}
        supported=companies & (ADDITIONAL|{'삼성증권'})
        if not supported:continue
        samsung='삼성증권' in supported
        matched+=int(samsung)
        try:n=float(term);r=float(rate.rstrip('%'))
        except (ValueError,TypeError):invalid+=int(samsung);continue
        if r==0:zero+=int(samsung);continue
        if not (math.isfinite(n) and n.is_integer() and 1<=n<=120 and math.isfinite(r) and 0<r<=30 and issuer and product):invalid+=int(samsung);continue
        n=int(n)
        for provider in supported:
            sid='samsung' if provider=='삼성증권' else 'pension-fss'
            key=(provider,category,product,issuer,n,r)
            if key in result[sid]:
                result[sid][key]['disclosure_row_count']+=1;continue
            result[sid][key]=dict(id=uid(sid,*key,month),provider=provider,issuer=issuer,type=CATEGORIES.get(category,'기타 원리금보장형'),term=n,rate=r,grade='미확인',protect='미확인',page=None,source_url=source_url,source_id=sid,month=month,valid_from=None,valid_to=None,publication_only=True,disclosed_product=product,disclosed_category=category,disclosed_term=f'{n}개월',disclosure_row=int(float(num)),disclosure_row_count=1)
    if not result['samsung'] or not dc_count:raise PensionError('삼성증권 취급 DC 금리 없음: 기존 자료 유지')
    # A complete download should not silently delete all rows for a registered provider.
    if {r['provider'] for r in result['pension-fss'].values()}!=ADDITIONAL:raise PensionError('추가 증권사 공시 누락: 전체 자료 확인 필요')
    groups={k:sorted(v.values(),key=lambda r:(r['provider'],r['issuer'],r['term'],-r['rate'],r['disclosed_product'])) for k,v in result.items()}
    if include_extra and plan_filter=='전체':groups.update(extra_plan_rows(raw,month,source_url))
    return groups,dict(month=month,total=len(raw),dc=dc_count,samsung_raw=matched,samsung_zero=zero,samsung_invalid=invalid)


def extra_plan_rows(raw,month,source_url=PAGE):
    # Keep a single product option with its exact explicitly listed operators.
    # Do not make a DB/IRP row eligible for the original DC ranking.
    result={'irp':{},'db':{}}
    for num,category,product,issuer,term,rate,plan,providers in raw:
        sid=compact(plan).lower()
        if sid not in result:continue
        operators={text(x) for x in providers.split(',') if text(x)}
        try:n=float(term);r=float(rate.rstrip('%'))
        except (ValueError,TypeError):continue
        if not (math.isfinite(n) and n.is_integer() and 1<=n<=120 and math.isfinite(r) and 0<r<=30 and product and issuer and operators):continue
        n=int(n);key=(category,product,issuer,n,r)
        if key in result[sid]:
            old=result[sid][key];old['operators']=sorted(set(old['operators'])|operators);old['disclosure_row_count']+=1;continue
        result[sid][key]=dict(id=uid(sid,*key,month),extra_type=sid,product=product,institution=issuer,category=category,term=n,rate=r,operators=sorted(operators),month=month,source_url=source_url,publication_only=True,disclosure_row_count=1)
    return {k:sorted(v.values(),key=lambda r:(r['institution'],r['term'],-r['rate'],r['product'])) for k,v in result.items() if v}


def seed(today,include_extra=False):
    rows,meta=parse_export(SEED.read_bytes(),today,include_extra=include_extra)
    return {k:[dict(r,manual_snapshot=True,retained_previous=True) for r in v] for k,v in rows.items()},meta


def _navigate(page,url):
    if not allowed(url):raise PensionError('금감원 공식 주소만 허용')
    response=page.goto(url,wait_until='domcontentloaded',timeout=25000)
    if response is not None and response.status>=400:raise PensionError(f'금감원 HTTP {response.status}')
    if not allowed(page.url):raise PensionError('금감원 외부 주소 이동')


def _find_control(page,pattern,roles):
    for frame in page.frames:
        if not allowed(frame.url):continue
        for role in roles:
            loc=frame.get_by_role(role,name=pattern)
            for i in range(min(loc.count(),10)):
                control=loc.nth(i)
                if control.is_visible() and control.is_enabled():return control
    return None


def _download_page(page,url):
    _navigate(page,url)
    if url==PORTAL:
        link=_find_control(page,re.compile(r'원리금\s*보장\s*퇴직연금\s*상품'),('link','button'))
        if link is None:raise PensionError('통합연금포털 공시 메뉴 미확인')
        link.click(timeout=6000);page.wait_for_timeout(1000)
        if not allowed(page.url):raise PensionError('금감원 외부 주소 이동')
    pattern=re.compile(r'엑셀\s*(?:다운로드|저장|내려받기|출력)?|Excel\s*(?:Download)?',re.I)
    # Match a visible public Excel export control, not a guessed endpoint.
    control=None
    for _ in range(5):
        control=_find_control(page,pattern,('button','link'))
        if control is not None:break
        page.wait_for_timeout(600)
    if control is None:raise PensionError('공개 엑셀 다운로드 버튼 미확인')
    with page.expect_download(timeout=45000) as event:control.click(timeout=6000)
    download=event.value
    if not allowed(download.url):raise PensionError('공식 금감원 다운로드 주소 확인 실패')
    path=download.path()
    if path.stat().st_size>MAX_FILE:raise PensionError('금감원 파일 크기 제한 초과')
    return path.read_bytes(),page.url


def fetch_export(today,include_extra=False):
    """Use a single public browser download per run; no account, no security bypass."""
    from playwright.sync_api import sync_playwright
    configured=os.environ.get('RATEPICK_PENSION_DISCLOSURE_URL','').strip()
    urls=list(dict.fromkeys([u for u in (configured,PAGE,PORTAL) if u and allowed(u)]))
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for url in urls:
                page=browser.new_page(locale='ko-KR',accept_downloads=True)
                try:
                    content,actual=_download_page(page,url)
                    rows,meta=parse_export(content,today,actual,include_extra=include_extra)
                    print(f'FSS pension: {meta["month"]} / {meta["total"]} official rows / public Excel downloaded',flush=True)
                    return rows,meta
                except Exception as e:
                    msg=str(e)[:160] if isinstance(e,PensionError) else type(e).__name__
                    errors.append(msg);print('FSS pension public export: '+msg,flush=True)
                finally:page.close()
        finally:browser.close()
    raise PensionError('금감원 자동 엑셀 다운로드 실패 · '+', '.join(dict.fromkeys(errors))[:180])
