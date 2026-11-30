"""RATEPICK GitHub collector. No account login; never publish credentials.
Source failures keep the previous successful data and are displayed on the site.
"""
import json, os, re, hashlib, calendar
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from fss import fetch_group
from cooperative import fetch_mg, get_cu_rows, SourceError, MG_REPO, CU_URLS

ROOT=Path(__file__).resolve().parent
OUTPUT=ROOT/'site/data/rates.json'
KST=timezone(timedelta(hours=9))
WOORI='https://svc.wooribank.com/svc/Dream?withyou=RPRPS0109'
MIRAE='https://securities.miraeasset.com/bbs/board/message/list.do?categoryId=1494'
FSS='https://finlife.fss.or.kr/'
SOURCES={
 'fss-bank-deposit':('은행 예금',FSS), 'fss-bank-saving':('은행 적금',FSS),
 'fss-savings-deposit':('저축은행 예금',FSS), 'fss-savings-saving':('저축은행 적금',FSS),
 'woori':('우리은행 DC',WOORI), 'mirae':('미래에셋증권 DC',MIRAE),
 'mg':('MG새마을금고','https://www.kfcc.co.kr/map/main.do'),
 'cu-deposit':('신협 예금',CU_URLS['deposit']),
 'cu-saving':('신협 적금',CU_URLS['saving']),
 'other':('농·축협 / 수협 / 산림조합 / 우체국','https://www.nonghyup.com/')}

def now():return datetime.now(KST).isoformat(timespec='seconds')
def clean(s):return re.sub(r'\s+',' ',str(s or '')).strip()
def compact(s):return re.sub(r'\s+','',clean(s))
def uid(*v):return hashlib.sha256('|'.join(map(str,v)).encode()).hexdigest()[:24]
def download(url):
    req=Request(url,headers={'User-Agent':'RATEPICK public-disclosure reader/2.0','Accept':'text/html,application/xhtml+xml,*/*'})
    with urlopen(req,timeout=30) as r:
        data=r.read(12_000_001)
        if len(data)>12_000_000:raise ValueError('Response size limit')
        return data

def grid(table):
    """Expand rowspan and colspan, preserving the original column positions."""
    occupied={}; result=[]
    trs=[tr for tr in table.find_all('tr') if tr.find_parent('table') is table]
    for i,tr in enumerate(trs):
        col=0
        for td in tr.find_all(['td','th'],recursive=False):
            while (i,col) in occupied:col+=1
            try:rs=max(1,min(1000,int(td.get('rowspan',1))));cs=max(1,min(100,int(td.get('colspan',1))))
            except ValueError:raise ValueError('Invalid table span')
            value=clean(td.get_text(' ',strip=True))
            for y in range(i,i+rs):
                for x in range(col,col+cs):
                    if (y,x) in occupied:raise ValueError('Overlapping table span')
                    occupied[y,x]=value
            col+=cs
        cols=[x for y,x in occupied if y==i]
        if cols:result.append([occupied.get((i,x),'') for x in range(max(cols)+1)])
    return result

def term_months(v):
    s=compact(v); m=re.fullmatch(r'(?:(\d+)년)?(?:(\d+)개월)?',s)
    if not m or not any(m.groups()):return None
    n=int(m.group(1) or 0)*12+int(m.group(2) or 0)
    return n if 0<n<=120 else None

def annual(v):
    s=compact(v).rstrip('%')
    if not re.fullmatch(r'\d{1,2}(?:\.\d+)?',s):return None
    n=float(s)
    return n if 0<=n<=30 else None

def woori_type(category,name):
    s=compact(category+' '+name)
    if any(x in s for x in ('ELB','DLB')):return 'ELB/DLB'
    if '발행어음' in s:return '발행어음'
    if '이율보증' in s or 'GIC' in s:return '이율보증형 보험(GIC)'
    if '저축은행' in s:return '저축은행 예금'
    if '예금' in s or '예탁' in s:return '은행·기타 예금'
    return '기타 원리금보장형'

def parse_woori(content):
    soup=BeautifulSoup(content,'html.parser')
    text=compact(soup.get_text(' ',strip=True))
    p=re.search(r'금리적용기간[:：]?(\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})[~～〜–−-](\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})',text)
    if not p:raise ValueError('금리 적용기간 확인 실패')
    def iso(s):return date(*map(int,re.split(r'[.\-/]',s))).isoformat()
    start,end=map(iso,p.groups())
    if start>end:raise ValueError('금리 적용기간 역전')
    result={}
    for table in soup.find_all('table'):
        # Ignore unrelated layout/announcement tables, including nested wrappers.
        headers={compact(c.get_text(' ',strip=True)) for c in table.find_all(['th','td']) if c.find_parent('table') is table}
        if not {'DB','DC','IRP','상품명','만기'}.issubset(headers):continue
        rows=grid(table)
        for i,r in enumerate(rows):
            c=[compact(x) for x in r]
            if not all(x in c for x in ('DC','DB','IRP','상품명','만기')):continue
            dc,db,irp,name,term=[c.index(x) for x in ('DC','DB','IRP','상품명','만기')]
            if not db<dc<irp:continue
            cat=c.index('상품종류') if '상품종류' in c else None
            for rr in rows[i+1:]:
                if len(rr)<=max(dc,name,term):continue
                n=term_months(rr[term]); rate=annual(rr[dc]); product=clean(rr[name]); category=rr[cat] if cat is not None and cat<len(rr) else ''
                if n is None or rate is None or not product or product in ('상품명','다운로드'):continue
                typ=woori_type(category,product)
                # A disclosure can contain identical names/terms with distinct rates.
                # Preserve distinct published options instead of aborting the entire source.
                k=uid('woori',product,category,n,start,end,rate)
                row={'id':k,'provider':'우리은행','issuer':product,'type':typ,'term':n,'rate':rate,'grade':'미확인','protect':'미확인','page':None,'source_url':WOORI,'valid_from':start,'valid_to':end,'month':start[:7],'source_id':'woori'}
                row['disclosed_term']=clean(rr[term])
                row['disclosed_product']=product
                row['disclosed_category']=category
                result[k]=row
            break
    if not result:raise ValueError('DC 헤더/상품 행을 찾지 못함')
    groups={}
    for row in result.values():
        key=(row['disclosed_product'],row['term'],row['valid_from'],row['valid_to'])
        groups.setdefault(key,[]).append(row)
    for group in groups.values():
        if len(group)>1:
            for i,row in enumerate(group,1):
                row['issuer']=f"{row['disclosed_product']} (공시 옵션 {i}, 조건 확인)"
    return list(result.values())

def check_mirae(content):
    """Detect the latest official DC/IRP proposal. Extraction awaits a real workbook test."""
    soup=BeautifulSoup(content,'html.parser'); candidates=[]
    for tr in soup.find_all('tr'):
        text=clean(tr.get_text(' ',strip=True))
        m=re.search(r'\[(\d{4})년\s*(\d{1,2})월\].*상품제안서',text)
        if not m:continue
        y,mo=map(int,m.groups())
        if not 1<=mo<=12:continue
        href=None
        for a in tr.find_all('a'):
            t=compact(a.get_text(' ',strip=True)).upper()
            if 'DCIRP' not in t or '.XLSX' not in t:continue
            u=urljoin(MIRAE,a.get('href',''))
            if urlparse(u).hostname in ('securities.miraeasset.com','trading.securities.miraeasset.com') and 'attachmentId=' in u:href=u;break
        candidates.append((f'{y:04d}-{mo:02d}',href))
    if not candidates:raise ValueError('DC/IRP 상품제안서 목록 확인 실패')
    month=max(m for m,_ in candidates); href=next((u for m,u in candidates if m==month and u),None)
    return month,href

def read_state():
    if OUTPUT.exists():return json.loads(OUTPUT.read_text(encoding='utf-8'))
    return {'sources':{},'updated_at':None}

def collect():
    state=read_state(); sources=state['sources'];
    if 'cu' in sources and not sources['cu'].get('rows'): sources.pop('cu')
    key=os.environ.get('FSS_API_KEY','').strip(); stamp=now()
    for sid,(name,url) in SOURCES.items():
        s=sources.setdefault(sid,{'rows':[],'last_success':None});s.update(name=name,url=url,attempt_at=stamp)
        try:
            message=None
            if sid.startswith('fss-'):
                if not key:s.update(status='needs_key',message='FSS_API_KEY 등록 필요');continue
                _,sector,kind=sid.split('-');rows=fetch_group(kind,sector,key)
                rows=[dict(r,source_id=sid,source_url=FSS) for r in rows if r.get('base') is not None or r.get('max') is not None]
                if not rows:raise ValueError('공시 상품 없음')
            elif sid=='woori':
                rows=parse_woori(download(WOORI))
                # Preserve previous published periods so an upcoming rate is not mistaken for today's rate.
                periods={(r['valid_from'],r['valid_to']) for r in rows}
                cutoff=(datetime.now(KST).date()-timedelta(days=100)).isoformat()
                rows += [r for r in s.get('rows',[]) if r.get('valid_to','')>=cutoff and (r.get('valid_from'),r.get('valid_to')) not in periods]
            elif sid=='mg':
                rows,message=fetch_mg()
                s['data_url']=MG_REPO
            elif sid in ('cu-deposit','cu-saving'):
                rows,message=get_cu_rows(sid.split('-')[1],12)
            elif sid=='mirae':
                month,href=check_mirae(download(MIRAE));s.update(status='snapshot',latest_notice=month,latest_file=href,message=f'최신 게시월 {month} 확인 · 엑셀 금리 자동추출 미연동; 기존 스냅샷만 표시');continue
            else:
                s.update(status='pending',message='자동 수집 미연동 · 공식 공시 링크 이용');continue
            s.update(rows=rows,status='ok',message=message or f'{len(rows)}개 금리 옵션 수집',last_success=stamp)
        except Exception as ex:
            # Never print exception contents containing a secret-bearing API URL.
            detail=''
            if sid in ('mg','cu-deposit','cu-saving') and isinstance(ex,SourceError):
                detail=str(ex)
            elif sid in ('mg','cu-deposit','cu-saving'):
                detail='공개자료 접속/형식 확인 필요'
            if sid=='woori' and isinstance(ex,ValueError):
                # Only expose parser-authored diagnostics; never log a request URL or secret.
                safe={'Invalid table span':'표 병합 속성 오류','Overlapping table span':'표 병합 위치 중복','Response size limit':'응답 크기 제한','금리 적용기간 확인 실패':'금리 적용기간 확인 실패','금리 적용기간 역전':'금리 적용기간 역전','DC 헤더/상품 행을 찾지 못함':'DC 헤더/상품 행을 찾지 못함'}
                detail=safe.get(str(ex),'공시 표 구조 또는 날짜 형식 확인 필요')
            s.update(status='error',message=f'조회/해석 실패 ({type(ex).__name__})'+(f' · {detail}' if detail else '')+' · 마지막 정상 자료 유지')
            if detail:print(f'{sid}: {detail}')
        finally:print(f'{sid}: {s.get("status")} / {len(s.get("rows",[]))} rows')
    state['updated_at']=stamp
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUTPUT.with_suffix('.tmp');tmp.write_text(json.dumps(state,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8');tmp.replace(OUTPUT)
    return state

if __name__=='__main__':collect()
