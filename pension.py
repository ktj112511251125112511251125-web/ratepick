"""Read public DC fixed-rate disclosures; never infer DB or IRP rates as DC.
Live source layout and access can change. Reject ambiguous periods and columns.
"""
import calendar
import hashlib
import io
import re
import unicodedata
from datetime import date
from urllib.parse import urlparse
from bs4 import BeautifulSoup

WOORI = 'https://svc.wooribank.com/svc/Dream?withyou=RPRPS0109'
KIS = 'https://pension.koreainvestment.com/pension/nwEtcinfo/BizNotice.jsp?cmd=A_NW_32950'
KIS_URLS = (KIS, 'https://eng.koreainvestment.com/pension/nwEtcinfo/BizNotice.jsp?cmd=A_NW_32950', 'https://m.koreainvestment.com/pension/nwEtcinfo/BizNotice.jsp?cmd=A_NW_32950')
SAMSUNG = 'https://www.samsungpop.com/ux/kor/pension/products/individual/tab_guarantee1.pop'
SAMSUNG_URLS = (SAMSUNG, 'https://www.samsungpop.com/ux/kor/pension/products/corporate/tab_guarantee1.pop', 'https://www.samsungpop.com/pension/prpc/deposit_insurance.do?S_RPSType=&cmd=wrapper')
MIRAE = 'https://securities.miraeasset.com/bbs/board/message/list.do?categoryId=1494'
PROVIDERS = {'woori':'우리은행','kis':'한국투자증권','samsung':'삼성증권','mirae':'미래에셋증권'}

class PensionError(ValueError):
    pass

def text(v):
    return re.sub(r'\s+', ' ', str(v if v is not None else '')).strip()

def compact(v):
    return re.sub(r'\s+', '', text(v))

def uid(*v):
    return hashlib.sha256('|'.join(map(str,v)).encode()).hexdigest()[:24]

DATE = r'(20\d{2})\s*[./년-]\s*(\d{1,2})\s*[./월-]\s*(\d{1,2})\s*[.일]?'
RANGE = re.compile(DATE+r'\s*[~～〜–−-]\s*'+DATE)

def periods(value):
    out=set()
    for m in RANGE.finditer(text(value)):
        try:
            a=date(*map(int,m.groups()[:3])); b=date(*map(int,m.groups()[3:]))
        except ValueError: continue
        if a<=b and (b-a).days<=100: out.add((a.isoformat(),b.isoformat()))
    return out

def labeled_periods(value):
    raw=text(value)
    labeled=set()
    for m in re.finditer(r'금리\s*적용\s*(?:기간|일자|일)\s*[:：]?\s*'+RANGE.pattern,raw):
        labeled |= periods(m.group(0))
    return labeled

def one_period(value,strict=False):
    p=labeled_periods(value)
    if not p and not strict:p=periods(value)
    return next(iter(p)) if len(p)==1 else None

def term_months(v):
    s=compact(v)
    m=re.fullmatch(r'(?:(\d+)년)?(?:(\d+)개월)?',s)
    if m and any(m.groups()):
        n=int(m.group(1) or 0)*12+int(m.group(2) or 0)
        return n if 1<=n<=120 else None
    m=re.fullmatch(r'(\d+)[.]5년',s)
    return int(m.group(1))*12+6 if m and int(m.group(1))<10 else None

def rate(v):
    s=compact(v).rstrip('%')
    if not re.fullmatch(r'\d{1,2}(?:\.\d+)?',s):return None
    n=float(s)
    return n if 0<n<=30 else None

def ptype(category, name):
    s=compact(category+' '+name).upper()
    if any(x in s for x in ('ELB','DLB','파생결합사채')): return 'ELB/DLB'
    if '발행어음' in s:return '발행어음'
    if any(x in s for x in ('이율보증','GIC')):return '이율보증형 보험(GIC)'
    if '저축은행' in s:return '저축은행 예금'
    if '예금' in s or '예탁' in s:return '은행·기타 예금'
    if re.search(r'RP(?:II|Ⅱ)?(?:$|[^A-Z])',s) or '환매조건부' in s:return 'RP'
    return '기타 원리금보장형'

def make_row(sid,name,category,term,r,p,source,grade='미확인',protect='미확인',disclosed_term=None):
    start,end=p
    return dict(id=uid(sid,name,category,term,start,end,r),provider=PROVIDERS[sid],issuer=name,type=ptype(category,name),term=term,rate=r,grade=grade or '미확인',protect=protect or '미확인',page=None,source_url=source,valid_from=start,valid_to=end,month=start[:7],source_id=sid,disclosed_product=name,disclosed_category=category,disclosed_term=disclosed_term or f'{term}개월')

def grid(table):
    occupied={}; result=[]
    trs=[tr for tr in table.find_all('tr') if tr.find_parent('table') is table]
    for i,tr in enumerate(trs):
        col=0
        for td in tr.find_all(['td','th'],recursive=False):
            while (i,col) in occupied:col+=1
            try:
                rs=int(td.get('rowspan',1));cs=int(td.get('colspan',1))
                if rs==0:rs=len(trs)-i
                if not 1<=rs<=2000 or not 1<=cs<=100:raise ValueError()
            except (ValueError,TypeError):raise PensionError('표 병합 속성 오류')
            if col+cs>100:raise PensionError('표 열 수 초과')
            value=text(td.get_text(' ',strip=True))
            for y in range(i,min(i+rs,len(trs))):
                for x in range(col,col+cs):
                    if (y,x) in occupied:raise PensionError('표 병합 위치 중복')
                    occupied[y,x]=value
            col+=cs
        cols=[x for y,x in occupied if y==i]
        if cols:result.append([occupied.get((i,x),'') for x in range(max(cols)+1)])
    return result

def header_index(headers, aliases):
    return next((i for i,h in enumerate(headers) if h in aliases),None)

NAMES={'상품명','상품','상품명칭','제공기관','상품제공기관','금융기관','금융기관명','은행명','은행','운용상품','운용상품명'}
TERMS={'만기','만기기간','기간','가입기간','계약기간','예치기간','운용기간'}
CATS={'상품종류','상품유형','상품구분','종류'}
DCS={'DC','DC형','DC(확정기여형)','확정기여형(DC)','DC/IRP','DC·IRP','DC,IRP','DC및IRP','확정기여형'}
DBS={'DB','DB형','확정급여형','DB(확정급여형)'}
IRPS={'IRP','IRP형','개인형IRP','개인형퇴직연금'}

def table_period(table,global_period):
    # Prefer a range on a table caption or the nearest preceding section heading.
    cap=table.find('caption')
    if cap:
        p=one_period(cap.get_text(' ',strip=True))
        if p:return p
    for tag in table.find_all_previous(['h2','h3','h4','h5','p','caption','strong','dt'],limit=20):
        v=tag.get_text(' ',strip=True)
        if len(v)>350:continue
        p=one_period(v)
        if p and ('금리적용' in compact(v) or '적용기간' in compact(v)):return p
        if tag.name=='caption' and tag.find_parent('table') is not table:break
    return global_period

def unique_rows(rows):
    out={r['id']:r for r in rows}
    groups={}
    for r in out.values():groups.setdefault((r['provider'],r['issuer'],r['type'],r['term'],r['valid_from'],r['valid_to']),[]).append(r)
    for group in groups.values():
        if len(group)>1:
            for i,r in enumerate(group,1):r['issuer']=f"{r['disclosed_product']} (공시 옵션 {i}, 조건 확인)"
    return list(out.values())

def samsung_matrix(table,rows,p,url):
    """Accept a maturity matrix only when its caption/heading explicitly identifies DC/IRP.
    Never interpret the general product-description table as a rate table."""
    if not p:return []
    cap=table.find('caption')
    caption=text(cap.get_text(' ',strip=True)) if cap else ''
    heading=table.find_previous(['h2','h3','h4','h5'])
    head=text(heading.get_text(' ',strip=True)) if heading else ''
    evidence=compact(caption+' '+head).upper()
    if not re.search(r'DC[/·,]IRP|DC형|확정기여형',evidence) or 'DB' in evidence:return []
    if '금리' not in evidence and '이율' not in evidence:return []
    out=[]
    for i,row in enumerate(rows[:15]):
        h=[compact(x).upper() for x in row]
        name=header_index(h,NAMES);termcols={j:term_months(v) for j,v in enumerate(h) if term_months(v)}
        if name is None or not termcols:continue
        cat=header_index(h,CATS)
        for rr in rows[i+1:]:
            if len(rr)<=name:continue
            nm=text(rr[name]);ct=text(rr[cat]) if cat is not None and cat<len(rr) else '정기예금' if '예금' in evidence else ''
            if not nm or len(nm)>100 or nm in NAMES or not ct:continue
            for j,n in termcols.items():
                r=rate(rr[j]) if j<len(rr) else None
                if n and r:out.append(make_row('samsung',nm,ct,n,r,p,url))
        break
    return out

def parse_dc_html(content,sid,url):
    soup=BeautifulSoup(content,'html.parser')
    for t in soup(['script','style','noscript']):t.decompose()
    all_text=soup.get_text(' ',strip=True)
    global_p=one_period(all_text,strict=True)
    out=[]; issue='DC 금리 열을 찾지 못함'
    for table in soup.find_all('table'):
        p=table_period(table,global_p)
        try:rows=grid(table)
        except PensionError:continue
        if sid=='samsung':
            out.extend(samsung_matrix(table,rows,p,url))
        for i,row in enumerate(rows[:15]):
            h=[compact(x).upper() for x in row]
            dc=header_index(h,DCS); name=header_index(h,NAMES); term=header_index(h,TERMS)
            if dc is None or name is None or term is None:continue
            db=header_index(h,DBS);irp=header_index(h,IRPS)
            if db is not None and db==dc or irp is not None and irp==dc:continue
            if not p:issue='DC 금리표는 있으나 적용기간 확인 실패';continue
            cat=header_index(h,CATS)
            for rr in rows[i+1:]:
                if len(rr)<=max(dc,name,term):continue
                r=rate(rr[dc]);n=term_months(rr[term]);nm=text(rr[name]);ct=rr[cat] if cat is not None and cat<len(rr) else ''
                if not r or not n or not nm or nm in NAMES or nm in {'다운로드','합계','-'}:continue
                # Woori own product names omit the bank in the published table.
                out.append(make_row(sid,nm,ct,n,r,p,url,disclosed_term=rr[term]))
            break
    if not out:raise PensionError(issue if global_p else 'DC 금리/적용기간 확인 실패')
    return unique_rows(out)

def browser_html(url,kind):
    """Read only public pages and same-domain frames. No login or bypass."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True)
        try:
            page=b.new_page(locale='ko-KR')
            page.goto(url,wait_until='domcontentloaded',timeout=35000)
            try:page.wait_for_load_state('networkidle',timeout=8000)
            except Exception:pass
            docs=[page.content()]
            if kind=='samsung':
                # Click only an explicitly public DC/IRP tab, if present.
                for loc in [page.get_by_role('tab',name=re.compile(r'개인고객\s*\(DC\s*/\s*IRP\)',re.I)),page.get_by_role('link',name=re.compile(r'^개인고객\s*\(DC\s*/\s*IRP\)$',re.I))]:
                    try:
                        if loc.count() and loc.first.is_visible():
                            loc.first.click(timeout=4000);page.wait_for_timeout(1200);docs.append(page.content());break
                    except Exception:pass
            if kind=='samsung':
                # Some public disclosures load a rate tab after the DC/IRP page.
                # Do not follow links to login or guess internal endpoints.
                rate_tabs = re.compile(r'^(?:예금\s*상품\s*금리(?:\s*조회)?|보험\s*상품\s*금리(?:\s*조회)?|ELB\s*상품\s*금리(?:\s*조회)?|금리\s*조회)$')
                for tab in [page.get_by_role('tab',name=rate_tabs), page.get_by_role('button',name=rate_tabs), page.get_by_role('link',name=rate_tabs)]:
                    try:
                        for j in range(min(tab.count(),3)):
                            el=tab.nth(j)
                            if not el.is_visible():continue
                            el.click(timeout=3500);page.wait_for_timeout(800)
                            for pg in list(b.contexts[0].pages):
                                host_now=urlparse(pg.url).hostname or ''
                                if host_now=='samsungpop.com' or host_now.endswith('.samsungpop.com'):
                                    docs.append(pg.content())
                    except Exception:pass
            host=urlparse(url).hostname or ''
            for frame in page.frames[1:]:
                fh=urlparse(frame.url).hostname or ''
                if fh==host or (kind=='samsung' and (fh=='samsungpop.com' or fh.endswith('.samsungpop.com'))):
                    try:docs.append(frame.content())
                    except Exception:pass
            return docs
        finally:b.close()

def fetch_html_rates(sid,download):
    urls={'woori':(WOORI,), 'kis':KIS_URLS, 'samsung':SAMSUNG_URLS}[sid]
    candidates=[];errors=[]
    for url in urls:
        try:
            incoming=parse_dc_html(download(url),sid,url)
            existing={(r['valid_from'],r['valid_to']) for r in candidates}
            candidates.extend(r for r in incoming if (r['valid_from'],r['valid_to']) not in existing)
        except Exception as e:errors.append(str(e) if isinstance(e,PensionError) else (f'{type(e).__name__} {e.code}' if getattr(e,'code',None) else type(e).__name__))
    if not candidates:
        for url in urls:
            try:
                for html in browser_html(url,sid):
                    try:candidates.extend(parse_dc_html(html,sid,url))
                    except PensionError as e:errors.append(str(e))
            except Exception as e:errors.append(type(e).__name__)
            if candidates:break
    if not candidates:raise PensionError('공개 DC 금리표 미확인 · '+', '.join(dict.fromkeys(errors))[:220])
    return unique_rows(candidates)

def excel_rate(cell):
    value=cell.value
    if isinstance(value,bool) or value is None:return None
    if isinstance(value,(float,int)):
        if '%' in str(cell.number_format):value*=100
        return rate(round(value,8))
    return rate(unicodedata.normalize('NFKC',str(value)))

def category_from(v):
    s=compact(v).upper()
    if '저축은행' in s and ('예금' in s or len(s)<18):return '저축은행 예금'
    if any(x in s for x in ('ELB','DLB','파생결합사채')):return 'ELB/DLB'
    if any(x in s for x in ('이율보증형','GIC')):return '이율보증형 보험(GIC)'
    if '발행어음' in s:return '발행어음'
    if '환매조건부' in s or re.fullmatch(r'RP(?:II|Ⅱ)?(?:상품|형)?',s):return 'RP'
    if '예금' in s and any(x in s for x in ('은행','우체국','증권금융','정기예금')):return '은행·기타 예금'
    return ''

def mirae_periods(line):
    """Accept explicit application-period labels in the DC/IRP workbook only."""
    if not re.search(r'(?:금리\s*)?적용\s*(?:기간|일자|일)',text(line)):return set()
    result=periods(line)
    # A common disclosure format abbreviates the second year/month.
    for m in re.finditer(DATE+r'\s*[~～〜–−-]\s*(?:(\d{1,2})\s*[./월-]\s*)?(\d{1,2})\s*[.일]?(?![\d./-])',text(line)):
        try:
            y,mo,d=map(int,m.groups()[:3]); a=date(y,mo,d); b=date(y,int(m.group(4) or mo),int(m.group(5)))
            if a<=b and (b-a).days<=100:result.add((a.isoformat(),b.isoformat()))
        except ValueError:pass
    return result


def mirae_header(v):
    # Remove footnotes before NFKC (superscripts would otherwise turn into digits).
    raw=text(v)
    raw=re.sub(r'(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]+[)）]?|[（(]\s*\d{1,2}\s*[)）]|\d{1,2}[)）]|[※*＊]+)$','',raw)
    return compact(unicodedata.normalize('NFKC',raw)).upper()


MIRAE_NAME={'상품제공회사','제공회사','제공금융기관','금융회사','금융회사명','은행명','제공기관(상품명)','제공기관','상품제공기관','상품제공기관명','제공기관명','금융기관','금융기관명','상품명','상품명칭','기관명','발행기관','발행사','운용기관','운용사'}
MIRAE_TYPE={'상품종류','상품유형','상품구분','상품종류별','원리금보장상품종류','종류'}
MIRAE_GRADE={'제공기관신용등급','상품제공기관신용등급','신용등급','발행기관신용등급','신용평가등급'}
MIRAE_PROTECT={'예금자보호여부','예금자보호','보호여부','예금자보호대상여부'}


def excel_term(cell):
    value=cell.value
    if value is None or isinstance(value,bool):return None
    h=mirae_header(value)
    h=re.sub(r'^(?:만기|기간|가입기간)[:：]','',h)
    h=re.sub(r'(?:만기|물)$','',h)
    h=re.sub(r'[（(](?:금리|세전|연|%)?[)）]$','',h)
    n=term_months(h)
    if n:return n
    # Numeric Excel headers may display their unit via a custom number format.
    if isinstance(value,(int,float)):
        fmt=unicodedata.normalize('NFKC',str(cell.number_format)).replace('"','').replace('\\','')
        m=re.fullmatch(r'[0#.,]+(개월|년)',fmt)
        if m:
            n=value*(12 if m.group(1)=='년' else 1)
            if 1<=n<=120 and float(n).is_integer():return int(n)
    return None


def mirae_rate_header(h):
    # Allow semantically equivalent line breaks/punctuation and reordered units,
    # but never accept a return/yield column or a DB-only rate column.
    return (h in {'금리','약정금리','연금리','적용금리','금리(%)','연금리(%)','약정금리(%)','적용금리(%)'}
            or bool(re.fullmatch(r'(?:금리|약정금리|연금리|적용금리|연이율|이율)(?:[()%.,/·세전연율]+)',h)))


def xlsx_grid(ws):
    # Merged headers in actual proposals are often vertical. Expand only
    # for inspecting header names; rate cells are always read from originals.
    maxr=min(ws.max_row or 1,5000); maxc=min(ws.max_column or 1,160)
    cells=list(ws.iter_rows(max_row=maxr,max_col=maxc))
    header=[[mirae_header(c.value) for c in row] for row in cells]
    for span in ws.merged_cells.ranges:
        if span.min_row>maxr or span.min_col>maxc:continue
        v=header[span.min_row-1][span.min_col-1]
        for y in range(span.min_row-1,min(span.max_row,maxr)):
            for x in range(span.min_col-1,min(span.max_col,maxc)):
                header[y][x]=v
    return cells,header


def mirae_layout(cells,header,i):
    # Look at the current row and up to two adjacent preceding header rows.
    # Never look for numbers in data rows as a proxy for maturity labels.
    current=header[i]
    termcols={j:n for j,c in enumerate(cells[i]) if (n:=excel_term(c))}
    # Some sheets put maturities on the first header line and provider/rate
    # labels on the following line. Reuse only explicit maturity labels and
    # only when this row is itself an identifiable header, never a data row.
    actual=[mirae_header(c.value) for c in cells[i] if c.value is not None]
    if len(termcols)<2 and any(h in MIRAE_NAME or mirae_rate_header(h) for h in actual):
        for k in range(i-1,max(-1,i-4),-1):
            previous={j:n for j,c in enumerate(cells[k]) if (n:=excel_term(c))}
            if len(previous)>=2:
                termcols=previous;break
    def find(aliases):
        for k in range(i,max(-1,i-4),-1):
            h=header_index(header[k],aliases)
            if h is not None:return h
        # Some unmerged headers split a label over rows in the same column.
        for j in range(len(current)):
            parts=[]
            for k in range(max(0,i-3),i+1):
                v=header[k][j]
                if v and (not parts or v!=parts[-1]):parts.append(v)
            if any(''.join(parts[k:]) in aliases for k in range(len(parts))):return j
        return None
    # Require a named provider in the row or nearby header block, and at least
    # one explicit maturity column or a rate/term pair in the current row.
    name=find(MIRAE_NAME)
    typ=find(MIRAE_TYPE);grade=find(MIRAE_GRADE);protect=find(MIRAE_PROTECT)
    term=header_index(current,TERMS)
    ri=next((j for j,h in enumerate(current) if mirae_rate_header(h)),None)
    if term is not None and ri is None:
        for k in range(i-1,max(-1,i-3),-1):
            ri=next((j for j,h in enumerate(header[k]) if mirae_rate_header(h)),None)
            if ri is not None:break
    if name is None:return None
    if termcols:
        # Maturity must not overlap identity or metadata columns. A single
        # text maturity in a product row is not a maturity matrix header.
        if len(termcols)<2 or any(j in {name,typ,grade,protect} for j in termcols):return None
        return name,typ,grade,protect,termcols,None,None
    if term is not None and ri is not None and len({name,term,ri})==3:
        return name,typ,grade,protect,{},term,ri
    return None


def parse_mirae_xlsx(content,month,url):
    from openpyxl import load_workbook
    if not content.startswith(b'PK'):raise PensionError('미래에셋 엑셀 파일 형식 확인 실패')
    # Reject oversized ZIP expansions before normal-mode load (merged cells).
    import zipfile
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        if sum(i.file_size for i in z.infolist())>150_000_000:
            raise PensionError('미래에셋 엑셀 압축 해제 크기 제한')
    wb=load_workbook(io.BytesIO(content),read_only=False,data_only=True,keep_links=False)
    try:
        sheets=[];p_all=set();diagnostics=[]
        for ws in wb.worksheets:
            if ws.max_row>12000 or ws.max_column>200:continue
            cells,headers=xlsx_grid(ws)
            strings=[' '.join(text(c.value) for c in row if c.value is not None) for row in cells]
            pp=set()
            for line in strings:pp|=mirae_periods(line)
            p_all|=pp;sheets.append((ws.title,cells,headers,strings,pp))
        common=next(iter(p_all)) if len(p_all)==1 else None
        rows=[];period_sheets=0;header_tables=0;product_rows=0
        for title,cells,headers,strings,pp in sheets:
            p=next(iter(pp)) if len(pp)==1 else common if not pp else None
            if not p or p[0][:7]!=month:continue
            if any(x in compact(title) for x in ('원리금비보장','실적배당','펀드')):continue
            period_sheets+=1
            cat=category_from(title);active=None
            for i,row in enumerate(cells):
                line=strings[i];line_c=compact(line)
                if not line:continue
                # Exclude clearly marked non-fixed-rate sections. Do not use
                # performance data as deposit rates even if column names match.
                if len(line_c)<100 and not any(excel_rate(c) for c in row):
                    if any(x in line_c for x in ('원리금비보장','실적배당형','펀드상품','수익률추이')):
                        active=None;cat='';continue
                    new_cat=category_from(line)
                    if new_cat:
                        cat=new_cat;active=None
                layout=mirae_layout(cells,headers,i)
                if layout:
                    active=layout;header_tables+=1;continue
                if not active:
                    if any(x in line_c for x in ('제공기관','금리','만기')) and len(diagnostics)<12:
                        diagnostics.append(f'{title}:{i+1} {line[:150]}')
                    continue
                name,typ,grade,protect,termcols,term,ri=active
                nm=text(row[name].value);raw_type=text(row[typ].value) if typ is not None else ''
                ct=category_from(raw_type) if typ is not None else cat
                if not ct and raw_type in ('예금','정기예금'):ct=category_from(nm+' 예금')
                if not ct and not raw_type:ct=cat
                if not nm or not ct or len(nm)>120 or mirae_header(nm) in MIRAE_NAME|NAMES:continue
                if any(x in nm for x in ('상품없음','상품 없음','가입자용','합계','유의사항')):continue
                # Every accepted row has a named recognized fixed-rate category.
                product_rows+=1
                g=text(row[grade].value) if grade is not None else '미확인'
                raw=mirae_header(row[protect].value) if protect is not None else ''
                pr='보호' if raw in ('O','○','Y','보호','대상','해당','예금자보호') else '비보호' if raw in ('X','×','N','비보호','미보호','비대상','미해당') else '미확인'
                pairs=[(n,excel_rate(row[j])) for j,n in termcols.items()] if termcols else [(excel_term(row[term]),excel_rate(row[ri]))]
                for n,r in pairs:
                    if n and r:rows.append(make_row('mirae',nm,ct,n,r,p,url,g,pr))
        if not rows:
            for item in diagnostics:print('MIRAE header candidate:',item,flush=True)
            pd=','.join(a+'~'+b for a,b in sorted(p_all))[:100] or '없음'
            raise PensionError(f'미래에셋 엑셀 해석 실패 · 시트 {len(sheets)}개 · 확인기간 {pd} · 일치시트 {period_sheets} · 금리표 {header_tables} · 상품행 {product_rows}')
        print(f'MIRAE parsed tables: {header_tables}; product rows: {product_rows}; options: {len(rows)}',flush=True)
        return unique_rows(rows)
    finally:wb.close()
