"""Public, explicitly scoped rate tables. No invented rates or nationwide claim.

Post office: official rate page with an actual query date. Regional cooperatives:
only listed public disclosure pages, with their own effective dates. No login,
no borrowing of NH Bank or Sh Bank rates for their independent cooperatives.
"""
from datetime import datetime
import re
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from cooperative import KST, SourceError, clean, compact, rate, parse_date, mkrow
from pension import grid, term_months

POST = 'https://epostbank.go.kr/CCUIII0000.do'
NH = 'https://wmall.nonghyup.com/servlet/SFDPW0160R.view'
SUHYUP = 'https://admin.suhyup-bank.com/ib20/mnu/PBM01291'
SUHYUP_BRANCH = 'https://www.dhsuhyup.co.kr/default/menu03/menu03_cont01_01.php?sub=311'
FOREST = 'https://member.nfcf.or.kr/forest/user.tdf?a=common.HtmlApp&c=6001&page=%2Fkor%2Fintro%2FFinance02.html'
# Small explicit registry; each URL is a real public branch rate page, not a search result or inferred endpoint.
NH_PAGES = (
    ('구미농협', '경북 구미', 'https://bhwizard.nonghyup.com/kumi/80227/subview.do'),
    ('부평농협', '인천 부평', 'https://bpnh.nonghyup.com/bpnh/81251/subview.do'),
    ('언양농협', '울산 울주', 'https://eonyang.nonghyup.com/eonyang/86618/subview.do'),
    ('예천축산농협', '경북 예천', 'https://ycchukhyup.nonghyup.com/ycchukhyup/89522/subview.do'),
)
DATE = r'20\d{2}\s*[.\-/년]\s*\d{1,2}\s*[.\-/월]\s*\d{1,2}\s*[.일]?'
LABEL = r'(?:금리\s*)?(?:적용\s*기준일|적용일자|시행일자|시행일|기준일자|기준일|조회시간|조회기준일|조회일)'


def disclosure_dates(value, post=False):
    raw=clean(value)
    label=r'(?:조회\s*시간|조회\s*기준일|조회\s*일)' if post else LABEL
    dates=set()
    for m in re.finditer(label+r'\s*[:：]?\s*[(（]?\s*('+DATE+r')',raw):
        d=parse_date(m.group(1))
        if d:dates.add(d)
    if not post:
        for m in re.finditer(r'('+DATE+r')\s*(?:기준|현재)',raw):
            d=parse_date(m.group(1))
            if d:dates.add(d)
    return dates


def explicit_term(value):
    """The lower stated maturity is a valid point; never extrapolate other months."""
    s=compact(value).replace('∼','~').replace('～','~').replace('〜','~')
    if any(x in s for x in ('금액','만원','억원','매월','회전','경과','중도','이내','일이상','일미만','금리연동')):return None
    # Only exact maturities or a range whose lower bound is expressed explicitly.
    m=re.fullmatch(r'((?:\d+년)?(?:\d+개월)?)(?:이상)?(?:~?((?:\d+년)?(?:\d+개월)?)미만)?(?:만기|제)?',s)
    if not m or not m.group(1) or ('미만' in s and not m.group(2)):return None
    n=term_months(m.group(1))
    if not n:return None
    if m.group(2):
        upper=term_months(m.group(2))
        if not upper or upper<=n:return None
    return n


def positive(value):
    x=rate(value)
    return x if x is not None and x>0 else None


def get_category(value):
    h=compact(value)
    if h in ('정기예탁금','정기예금','정기예탁금(만기지급식)','정기예탁금(월지급,만기지급)'):
        return 'deposit',''
    if h=='정기적금':return 'saving','정액적립식'
    if h in ('자유적립적금','자유적립','자유적금'):return 'saving','자유적립식'
    return None


def section_date(table, whole_dates):
    # Real Gu-mi disclosure has its effective date INSIDE the first table row,
    # and an unrelated 2022 tax notice elsewhere. Never let the tax date win.
    own=disclosure_dates(table.get_text(' ',strip=True))
    if own:return next(iter(own)) if len(own)==1 else None
    # The public table may have a bare text date immediately before the table.
    # Search only the preceding document section, excluding other tables.
    for node in table.previous_elements:
        if getattr(node,'name',None)=='table':break
        if getattr(node,'name',None) in ('script','style'):continue
        if not isinstance(node,str) or not node.strip():continue
        parent=getattr(node,'parent',None)
        if parent and parent.find_parent('table'):break
        if parent and parent.name in ('script','style'):continue
        raw=clean(node)
        if len(raw)<=160:
            ds=disclosure_dates(raw)
            if len(ds)==1:return next(iter(ds))
    # Prefer a preceding explicit date label in an actual section heading.
    for tag in table.find_all_previous(['h1','h2','h3','h4','h5','h6','p','strong','caption','div'],limit=100):
        raw=clean(tag.get_text(' ',strip=True))
        if len(raw)>160:continue
        dates=disclosure_dates(raw)
        if len(dates)==1:return next(iter(dates))
    return next(iter(whole_dates)) if len(whole_dates)==1 else None


def dedup(rows):
    # Conflicting rates for the same identity cannot be silently selected.
    unique={}; conflicts=set()
    for r in rows:
        key=(r['bank'],r['name'],r['kind'],r['term'],r.get('compound'))
        old=unique.get(key)
        if old and str(r.get('month',''))<str(old.get('month','')):continue
        if old and str(r.get('month',''))>str(old.get('month','')):
            conflicts.discard(key);unique[key]=r;continue
        if old and (old['base'],old['max'])!=(r['base'],r['max']):conflicts.add(key)
        else:unique[key]=r
    return [r for key,r in unique.items() if key not in conflicts]


def parse_nh(content,bank,region,url,today=None):
    today=today or datetime.now(KST).date()
    soup=BeautifulSoup(content,'html.parser')
    for tag in soup(['script','style','noscript']):tag.decompose()
    all_dates=disclosure_dates(soup.get_text(' ',strip=True));out=[]
    for table in soup.find_all('table'):
        d=section_date(table,all_dates)
        if not d or d>today:continue
        try:rows=grid(table)
        except ValueError:continue
        # Named annual-rate column(s) must be present. Never use loan, early withdrawal, or maturity-after columns.
        for i,head in enumerate(rows[:4]):
            h=[compact(x) for x in head]
            if not any(x in h for x in ('금리','금리(%)','기본금리','기본금리(%)','이율(만기)','년이율','연이율','세전이율','금리(세전이율)')):continue
            for rr in rows[i+1:]:
                for j,name in enumerate(rr):
                    cat=get_category(name)
                    if not cat or j+2>=len(rr):continue
                    n=explicit_term(rr[j+1]);base=positive(rr[j+2])
                    if not n or not base:continue
                    # For a normal explicit header, identify the maximum only by its named column.
                    max_idx=next((k for k,x in enumerate(h) if x in ('적용최고금리','최고금리','최고금리(%)')),None)
                    maximum=positive(rr[max_idx]) if max_idx is not None and max_idx<len(rr) else None
                    if maximum is not None and maximum<base:continue
                    # The next column must be explicitly a rate column, except for merged generic '구분' headers.
                    if j+2>=len(h) or h[j+2] not in ('금리','금리(%)','기본금리','기본금리(%)','이율(만기)','년이율','연이율','세전이율','금리(세전이율)'):continue
                    kind,st=cat
                    out.append(mkrow(sector='other',bank=bank,name=clean(name),kind=kind,term=n,base=base,maximum=maximum,
                        source_url=url,source_id='nh',disclosed=d.isoformat(),region=region,branch=bank,compound=None,saving_type=st,
                        notes='조합별 공식 수신금리표 · 공시 기간: '+clean(rr[j+1])+' · 판매/우대/이자방식은 조합에 확인',join='조합별 가입조건 확인'))
            break
    out=dedup(out)
    if not out:raise SourceError('조합 수신금리표/기준일 확인 실패')
    return out


def post_product(table):
    cap=table.find('caption')
    candidate=clean(cap.get_text(' ',strip=True)) if cap else ''
    candidate=re.split(r'\s*표로\s*|\s*표\s*[-–:]|\s*금리안내\s*표',candidate)[0]
    if not candidate or len(candidate)>80 or not any(x in candidate for x in ('예금','적금')):
        heading=table.find_previous(['h2','h3','h4','h5','h6'])
        candidate=clean(heading.get_text(' ',strip=True)) if heading else ''
    h=compact(candidate)
    if not h or len(h)>80 or any(x in h for x in ('입출금','통장','상품별금리안내','우대이율','금리연동','회전','퇴직연금','판매중단','신규가입중단')):return None
    if '적금' in h:return candidate,'saving','자유적립식' if '자유' in h else '정액적립식' if '정기적금' in h else ''
    if '정기예금' in h:return candidate,'deposit',''
    return None


def post_grid(table):
    try:return grid(table)
    except ValueError:pass
    # Stop before a clearly labelled non-contract-rate section. Never repair
    # cell alignment or move a number to a different column by guessing.
    copy=BeautifulSoup(str(table),'html.parser').find('table')
    trs=[tr for tr in copy.find_all('tr') if tr.find_parent('table') is copy]
    for i,tr in enumerate(trs):
        cells=tr.find_all(['td','th'],recursive=False)
        if cells and any(x in compact(cells[0].get_text(' ',strip=True)) for x in ('중도해지','만기후','참고사항')):
            for tail in trs[i:]:tail.decompose()
            try:return grid(copy)
            except ValueError:return []
    return []


def parse_post(content,url=POST,today=None):
    today=today or datetime.now(KST).date()
    soup=BeautifulSoup(content,'html.parser')
    for tag in soup(['script','style','noscript']):tag.decompose()
    raw=soup.get_text(' ',strip=True)
    # Prefer the rendered official query timestamp, not the search form's date
    # picker or unrelated historical instructions. Never substitute today's date.
    dates={parse_date(m.group(1)) for m in re.finditer(r'조회\s*시간\s*[:：]?\s*('+DATE+r')',raw)}-{None}
    if not dates:dates=disclosure_dates(raw,post=True)
    if len(dates)!=1 or next(iter(dates))>today:
        raise SourceError('우체국 조회일/조회시간 확인 실패')
    disclosed=next(iter(dates))
    out=[]
    for table in soup.find_all('table'):
        info=post_product(table)
        if not info:continue
        name,kind,st=info
        # A legacy post-office table can contain a malformed merged cell in
        # its early-withdrawal footer. Keep only an unambiguous valid prefix.
        rows=post_grid(table)
        if not rows:continue
        for i,head in enumerate(rows[:4]):
            h=[compact(x) for x in head]
            base=next((j for j,x in enumerate(h) if x in ('기본이율(%)','기본이율','기본금리(%)','기본금리')),None)
            term=next((j for j,x in enumerate(h) if x in ('기간/금액','기간','가입기간','계약기간')),None)
            if base is None or term is None or term>=base:continue
            for rr in rows[i+1:]:
                if len(rr)<=base:continue
                prefix=compact(' '.join(rr[:term]));context=compact(' '.join(rr))
                if '개인' not in prefix or any(x in prefix for x in ('법인','금융기관','중도해지','만기후','월이자지급','금리연동','회전')):continue
                if any(x in context for x in ('중도해지','만기후이율','판매중단','신규가입중단')):continue
                n=explicit_term(rr[term]);b=positive(rr[base]);
                if not n or not b:continue
                out.append(mkrow(sector='other',bank='우체국',name=name,kind=kind,term=n,base=b,maximum=None,
                    source_url=url,source_id='post',disclosed=disclosed.isoformat(),branch='우체국',compound=None,saving_type=st,
                    notes='공식 기본이율 · 원문 조회일 '+disclosed.isoformat()+'(금리 시행일과 다를 수 있음) · 공시 기간: '+clean(rr[term])+' · 별도 우대/인터넷 금리 합산하지 않음 · 판매/가입조건/적립방식 확인',join='공시 원문 확인'))
            break
    out=dedup(out)
    if not out:raise SourceError('우체국 공개 예·적금 기본금리표 확인 실패')
    return out


def fetch_nh(download):
    rows=[];ok=[];failed=[]
    for bank,region,url in NH_PAGES:
        try:
            rows.extend(parse_nh(download(url),bank,region,url));ok.append(bank)
        except Exception as e:failed.append(bank+': '+(str(e) if isinstance(e,SourceError) else type(e).__name__))
    if not rows:raise SourceError('등록 조합 금리표 모두 조회 실패 · '+' / '.join(failed))
    return rows,f'등록 {len(NH_PAGES)}개 조합 중 {len(ok)}개 조회 · 전국 전체 아님 · '+', '.join(ok)+(f' · 실패: {" / ".join(failed)}' if failed else '')


def _post_browser_rows(page, url, navigate=True):
    """Use the SAME public Chromium access mode that returned HTTP 200 in diagnostics."""
    if navigate:
        response=page.goto(url,wait_until='domcontentloaded',timeout=15000)
        if response and response.status>=400:raise SourceError('우체국 HTTP '+str(response.status))
    if urlparse(page.url).scheme!='https' or urlparse(page.url).hostname not in ('epostbank.go.kr','www.epostbank.go.kr'):
        raise SourceError('우체국 공식 페이지 확인 실패')
    # On this site domcontentloaded can precede the rendered query timestamp
    # and all 36 product tables. Allow the normal JS rendering to finish.
    try:page.wait_for_load_state('networkidle',timeout=2500)
    except Exception:pass
    try:
        page.wait_for_function(r"""() => /조회\s*시간\s*[:：]?\s*20\d{2}/.test(document.body.innerText) && Array.from(document.querySelectorAll('table')).some(t => /기본이율/.test(t.innerText))""",timeout=10000)
    except Exception:pass
    return parse_post(page.content(),page.url)


def fetch_post(download):
    rows=[];errors=[]
    # Chromium succeeded on both official domains in the supplied diagnostic.
    # Try the verified rendering route first, not the TLS-failing HTTP path.
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                for url in (POST,POST.replace('https://','https://www.')):
                    context=browser.new_context(locale='ko-KR',timezone_id='Asia/Seoul')
                    try:
                        page=context.new_page()
                        rows.extend(_post_browser_rows(page,url))
                        if {r['kind'] for r in rows}=={'deposit','saving'}:break
                        # Normally the default page already exposes all products.
                        # If not, use the visible public savings category only.
                        for group in ('묵돈마련상품','목돈마련상품','목돈굴리기상품'):
                            try:
                                loc=page.locator('select').filter(has=page.locator('option',has_text=re.compile('^'+group+'$')))
                                if loc.count()==1 and loc.is_visible():loc.select_option(label=group,timeout=3000)
                                else:
                                    trigger=page.get_by_role('link',name=re.compile(r'^(인터넷가입상품|입출금이 자유로운상품|목돈굴리기상품|묵돈마련상품|목돈마련상품)$'))
                                    visible=[trigger.nth(j) for j in range(min(trigger.count(),15)) if trigger.nth(j).is_visible()]
                                    if len(visible)!=1:continue
                                    visible[0].click(timeout=3000)
                                    opts=page.get_by_text(group,exact=True)
                                    visible=[opts.nth(j) for j in range(min(opts.count(),15)) if opts.nth(j).is_visible()]
                                    if len(visible)!=1:continue
                                    visible[0].click(timeout=3000)
                                for role in ('button','link'):
                                    search=page.get_by_role(role,name='조회',exact=True)
                                    if search.count()==1 and search.is_visible():
                                        search.click(timeout=3000);break
                                rows.extend(_post_browser_rows(page,url,navigate=False))
                                if {r['kind'] for r in rows}=={'deposit','saving'}:break
                            except Exception as e:errors.append(str(e) if isinstance(e,SourceError) else type(e).__name__)
                        if rows:break
                    except Exception as e:errors.append(str(e) if isinstance(e,SourceError) else type(e).__name__)
                    finally:context.close()
            finally:browser.close()
    except Exception as e:errors.append(type(e).__name__)
    if not rows:
        for url in (POST,POST.replace('https://','https://www.')):
            try:rows.extend(parse_post(download(url),url));break
            except Exception as e:errors.append(str(e) if isinstance(e,SourceError) else type(e).__name__)
    rows=dedup(rows)
    if not rows:raise SourceError('우체국 공식 금리표 확인 실패 · '+', '.join(dict.fromkeys(errors)))
    kinds={r['kind'] for r in rows};desc='예금·적금' if len(kinds)==2 else '예금만' if 'deposit' in kinds else '적금만'
    return rows,f'{desc} · 공식 공개 기본금리/조회일 확인 · 일부 상품/판매채널 미포함'


def parse_suhyup(content,url=SUHYUP_BRANCH,today=None):
    """A named member cooperative's rate table, not Sh Bank rates."""
    today=today or datetime.now(KST).date()
    soup=BeautifulSoup(content,'html.parser')
    for tag in soup(['script','style','noscript']):tag.decompose()
    out=[]
    for table in soup.find_all('table'):
        try:rows=grid(table)
        except ValueError:continue
        for i,head in enumerate(rows[:4]):
            h=[compact(x) for x in head]
            def col(aliases):return next((j for j,x in enumerate(h) if x in aliases),None)
            prod=col({'상품명','상품종류','예금종류','종류'})
            term=col({'가입기간','기간','계약기간','예치기간'})
            base=col({'금리','금리(%)','기본금리','기본금리(%)','연이율','이율'})
            day=col({'기준일','기준일자','적용일','적용일자','시행일','시행일자'})
            if None in (prod,term,base,day) or len({prod,term,base,day})!=4:continue
            for rr in rows[i+1:]:
                if len(rr)<=max(prod,term,base,day):continue
                if any(x in compact(' '.join(rr)) for x in ('변동금리','금리연동','중도해지','만기후','대출')):continue
                cat=get_category(rr[prod]);n=explicit_term(rr[term]);b=positive(rr[base]);d=parse_date(rr[day])
                if not cat or not n or not b or not d or d>today:continue
                kind,st=cat
                out.append(mkrow(sector='other',bank='동해시수협',name=clean(rr[prod]),kind=kind,term=n,base=b,maximum=None,
                    source_url=url,source_id='suhyup',disclosed=d.isoformat(),region='강원 동해',branch='동해시수협',compound=None,saving_type=st,
                    notes='회원조합 공개 금리표 · '+clean(rr[term])+' · 우대/가입조건 원문 확인',join='조합별 가입조건 확인'))
            break
    out=dedup(out)
    if not out:raise SourceError('동해시수협 공시 만기/금리/기준일 확인 실패')
    return out


def fetch_suhyup(download):
    rows=parse_suhyup(download(SUHYUP_BRANCH))
    return rows,'동해시수협 공개 금리표 시범 수집 · 전국 회원조합 자료 아님'
