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
from extra_products import LABELS as EXTRA_LABELS, collect_extra
from pension_savings import PAGE as ANNUITY_PAGE, collect_annuity
from pension import fetch_html_rates, parse_dc_html, parse_mirae_xlsx, PensionError, KIS, SAMSUNG
from cooperative import fetch_mg, get_cu_rows, SourceError, MG_REPO, CU_URLS
from regional_rates import fetch_nh, fetch_post, fetch_suhyup, NH, SUHYUP, FOREST, POST
from mg_direct import inspect_public_map
from verified_seed import seed_rows
from fss_pension import PAGE as FSS_PENSION_PAGE, fetch_export as fetch_pension_export, seed as pension_seed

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
 'kis':('한국투자증권 DC',KIS), 'samsung':('삼성증권 DC',FSS_PENSION_PAGE),
 'pension-fss':('금감원 DC (추가 증권사 10개)',FSS_PENSION_PAGE),
 'mg':('MG새마을금고','https://www.kfcc.co.kr/map/main.do'),
 'cu-deposit':('신협 예금',CU_URLS['deposit']),
 'cu-saving':('신협 적금',CU_URLS['saving']),
 'nh':('농·축협 (등록 조합)',NH), 'suhyup':('수협 회원조합',SUHYUP),
 'forest':('산림조합',FOREST), 'post':('우체국 예·적금',POST),
 'irp':('금감원 IRP',FSS_PENSION_PAGE), 'db':('금감원 DB',FSS_PENSION_PAGE),
 **{k:(v,ANNUITY_PAGE if k=='annuity' else FSS) for k,v in EXTRA_LABELS.items()}}

def now():return datetime.now(KST).isoformat(timespec='seconds')
def clean(s):return re.sub(r'\s+',' ',str(s or '')).strip()
def compact(s):return re.sub(r'\s+','',clean(s))
def uid(*v):return hashlib.sha256('|'.join(map(str,v)).encode()).hexdigest()[:24]
def download(url):
    req=Request(url,headers={'User-Agent':'RATEPICK public-disclosure reader/2.0','Accept':'*/*'})
    with urlopen(req,timeout=30) as r:
        data=r.read(24_000_001)
        if len(data)>24_000_000:raise ValueError('Response size limit')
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
    return parse_dc_html(content,'woori',WOORI)

def check_mirae(content):
    """Detect the latest official DC/IRP proposal."""
    # The live diagnostic returned a mojibake title (e.g. ÅðÁ÷¿¬±Ý).
    # Korean legacy pages may lack a reliable charset declaration. Select the
    # decoder only when the actual expected Korean disclosure text is present.
    if isinstance(content,bytes):
        for encoding in ('utf-8-sig','cp949','euc-kr'):
            try: decoded=content.decode(encoding)
            except UnicodeDecodeError: continue
            if '퇴직연금' in decoded and re.search(r'상품\s*제안서',decoded):
                content=decoded
                print('MIRAE notice encoding:',encoding,flush=True)
                break
        else:
            raise PensionError('미래에셋 공시 목록 문자 인코딩 또는 제목 확인 실패')
    soup=BeautifulSoup(content,'html.parser'); candidates=[]
    for tr in soup.find_all('tr'):
        text=clean(tr.get_text(' ',strip=True))
        m=re.search(r'\[(\d{4})\s*년\s*(\d{1,2})\s*월\].*상품\s*제안서',text)
        if not m:continue
        y,mo=map(int,m.groups())
        if not 1<=mo<=12:continue
        href=None
        for a in tr.find_all('a'):
            t=compact(a.get_text(' ',strip=True)+' '+str(a.get('title',''))).upper()
            if 'DCIRP' not in t.replace('/','').replace('·','') or '.XLSX' not in t:continue
            u=urljoin(MIRAE,a.get('href',''))
            if urlparse(u).hostname in ('securities.miraeasset.com','trading.securities.miraeasset.com') and 'attachmentId=' in u:href=u;break
        candidates.append((f'{y:04d}-{mo:02d}',href))
    if not candidates:raise PensionError('미래에셋 DC/IRP 상품제안서 목록 확인 실패')
    month=max(m for m,_ in candidates); href=next((u for m,u in candidates if m==month and u),None)
    return month,href

def mirae_notice():
    # Both host names belong to the same official public bulletin.
    candidates=[]; errors=[]
    for url in (MIRAE,MIRAE.replace('https://securities.','https://trading.securities.')):
        try:candidates.append(check_mirae(download(url)))
        except Exception as e:errors.append(type(e).__name__)
    if not candidates:raise PensionError('미래에셋 공식 목록 확인 실패 · '+', '.join(dict.fromkeys(errors)))
    month=max(m for m,_ in candidates)
    href=next((u for m,u in candidates if m==month and u),None)
    return month,href

def read_state():
    if OUTPUT.exists():return json.loads(OUTPUT.read_text(encoding='utf-8'))
    return {'sources':{},'updated_at':None}

def merge_dc_periods(incoming, previous, today):
    """Retain recent history and the last observed effective period, regardless of age.

    An upcoming proposal must never make the last available comparison vanish.
    Replacing a period with its newly validated table is intentional.
    """
    if not incoming:raise PensionError('공시 금리표 없음 · 기존 자료 유지')
    seen={(r['valid_from'],r['valid_to']) for r in incoming}
    old=[r for r in previous if r.get('valid_from') and r.get('valid_to')]
    cutoff=(today-timedelta(days=100)).isoformat()
    day=today.isoformat()
    effective=[r for r in incoming+old if r['valid_from']<=day]
    last=max(((r['valid_to'],r['valid_from']) for r in effective),default=None)
    kept=[dict(r,retained_previous=True) for r in old
          if (r['valid_from'],r['valid_to']) not in seen
          and (r['valid_to']>=cutoff or (r['valid_to'],r['valid_from'])==last)]
    return incoming+kept


def disclosure_key(row):
    """Comparable month/day without pretending a month-only source states a day."""
    raw=str(row.get('month') or '')
    m=re.fullmatch(r'(20\d{2})[-./]?(\d{2})(?:[-./]?(\d{2}))?',raw)
    if not m:return ''
    y,mo,d=m.groups()
    try:date(int(y),int(mo),int(d or 1))
    except ValueError:return ''
    return y+'-'+mo+'-'+(d or '00')


def merge_regional_snapshots(incoming, previous):
    """Partial collectors must not delete other branches or replace newer disclosures with older ones."""
    def scope(r):
        key=(compact(r.get('branch') or r.get('bank')),r.get('kind'))
        # A partial post-office query may only contain one product group.
        if r.get('source_id')=='post':key+=(compact(r.get('name')), )
        return key
    new={};old={}
    for r in incoming:new.setdefault(scope(r),[]).append(r)
    for r in previous:old.setdefault(scope(r),[]).append(r)
    rows=[];retained=0
    for group,rs in new.items():
        prior=old.pop(group,[])
        old_date=max((disclosure_key(r) for r in prior),default='')
        new_date=max((disclosure_key(r) for r in rs),default='')
        if prior and old_date and (not new_date or new_date<old_date):
            rows.extend(dict(r,retained_previous=True) for r in prior);retained+=len(prior)
        else:rows.extend(rs)
    for rs in old.values():
        rows.extend(dict(r,retained_previous=True) for r in rs);retained+=len(rs)
    return rows,retained


def collect():
    state=read_state(); sources=state['sources'];
    if 'cu' in sources and not sources['cu'].get('rows'): sources.pop('cu')
    if 'other' in sources and not sources['other'].get('rows'): sources.pop('other')
    requested={x.strip() for x in os.environ.get('RATEPICK_SOURCES','').split(',') if x.strip()}
    if requested-{'all'}-SOURCES.keys():raise ValueError('RATEPICK_SOURCES에 등록되지 않은 기관 ID가 있습니다')
    key=os.environ.get('FSS_API_KEY','').strip(); pension_key=os.environ.get('FSS_PENSION_API_KEY','').strip(); stamp=now()
    # Both FSS pension sources share ONE download per execution.
    pension_result=None; pension_error=None; pension_fallback=None
    include_extra=not requested or 'all' in requested or bool(requested & {'irp','db'})
    for sid,(name,url) in SOURCES.items():
        if requested and 'all' not in requested and sid not in requested:continue
        s=sources.setdefault(sid,{'rows':[],'last_success':None});s.update(name=name,url=url,attempt_at=stamp)
        try:
            message=None; status='ok'; month=None
            if sid.startswith('fss-'):
                if not key:s.update(status='needs_key',message='FSS_API_KEY 등록 필요');continue
                _,sector,kind=sid.split('-');rows=fetch_group(kind,sector,key)
                rows=[dict(r,source_id=sid,source_url=FSS) for r in rows if r.get('base') is not None or r.get('max') is not None]
                if not rows:raise ValueError('공시 상품 없음')
            elif sid=='annuity':
                if len(pension_key)!=32:s.update(status='needs_key',message='FSS_PENSION_API_KEY 32자리 연금용 인증키 확인 필요 · 최근 공시 유지');continue
                rows,status,message,success=collect_annuity(pension_key,s.get('rows',[]),datetime.now(KST).date())
                s.update(rows=rows,status=status,message=message)
                if success:s['last_success']=stamp
                continue
            elif sid in EXTRA_LABELS:
                if len(key)!=32:s.update(status='needs_key',message='FSS_API_KEY 32자리 인증키 확인 필요 · 최근 공시 유지');continue
                rows,status,message,success=collect_extra(sid,key,s.get('rows',[]),datetime.now(KST).date())
                s.update(rows=rows,status=status,message=message)
                if success:s['last_success']=stamp
                continue
            elif sid in ('samsung','pension-fss','irp','db'):
                today=datetime.now(KST).date()
                if pension_result is None and pension_error is None:
                    try:pension_result=fetch_pension_export(today,include_extra=True) if include_extra else fetch_pension_export(today)
                    except Exception as e:
                        pension_error=str(e)[:200] if isinstance(e,PensionError) else type(e).__name__
                if pension_result is not None and pension_result[0].get(sid):
                    groups,meta=pension_result;rows=groups[sid]
                    previous=s.get('rows',[])
                    old_month=max((str(r.get('month') or r.get('valid_from') or '')[:7] for r in previous),default='')
                    if old_month and meta['month']<old_month:
                        raise PensionError('이전 공시월만 반환되어 최신 저장 자료 유지')
                    # The month is the disclosure's reporting month, not an invented validity period.
                    s.update(rows=rows,status='ok',url=rows[0]['source_url'],last_success=stamp,
                             message=f'금감원 공식 엑셀 자동 다운로드 · {meta["month"]} 공시 · {len(rows)}개 비교 옵션 · 실제 적용기간/가입조건 확인 필요')
                else:
                    previous=s.get('rows',[])
                    if not previous:
                        if pension_fallback is None:pension_fallback=pension_seed(today,include_extra=True) if include_extra else pension_seed(today)
                        groups,meta=pension_fallback;rows=groups[sid]
                        s.update(rows=rows,status='snapshot',url=rows[0]['source_url'],
                                 message=f'금감원 공식 엑셀 1회 가져오기 · {meta["month"]} 공시 · {len(rows)}개 비교 옵션 · 자동 다운로드 미확인 ({pension_error or "해당 제도 공시 미확인"})')
                    else:
                        manual=all(r.get('manual_snapshot') for r in previous)
                        s.update(status='snapshot' if manual else 'error',url=previous[0].get('source_url') or FSS_PENSION_PAGE,
                                 message=f'금감원 자동 다운로드 실패 ({pension_error}) · 최근 저장 공시 유지 · 실제 가입금리 확인')
                continue
            elif sid in ('woori','kis'):
                rows=fetch_html_rates(sid,download)
                rows=merge_dc_periods(rows,s.get('rows',[]),datetime.now(KST).date())
            elif sid=='mg':
                try:
                    rows,message=fetch_mg()
                    s['data_url']=MG_REPO
                except Exception as archive_error:
                    reason=str(archive_error) if isinstance(archive_error,SourceError) else type(archive_error).__name__
                    try:
                        rows,message=inspect_public_map()
                        status='partial';s.pop('data_url',None)
                    except Exception as direct_error:
                        detail=str(direct_error) if isinstance(direct_error,SourceError) else type(direct_error).__name__
                        raise SourceError('외부 원본: '+reason+' / 공식 지도: '+detail) from direct_error
            elif sid=='nh':
                rows,message=fetch_nh(download);status='partial'
            elif sid=='suhyup':
                rows,message=fetch_suhyup(download);status='partial'
            elif sid=='post':
                rows,message=fetch_post(download)
                status='partial' # registered public product groups, not all sale channels
            elif sid in ('cu-deposit','cu-saving'):
                rows,message=get_cu_rows(sid.split('-')[1],12)
            elif sid=='mirae':
                month,href=mirae_notice();s.update(latest_notice=month,latest_file=href)
                if not href:raise PensionError('DC/IRP 엑셀 첨부파일 링크 확인 실패')
                rows=parse_mirae_xlsx(download(href),month,href)
                previous_same=[r for r in s.get('rows',[]) if str(r.get('valid_from',''))[:7]==month]
                if previous_same and len(rows)<len(previous_same):
                    raise PensionError('같은 공시월의 수집 건수가 감소하여 기존 자료 유지 · 원문 검증 필요')
                rows=merge_dc_periods(rows,s.get('rows',[]),datetime.now(KST).date())
                message=f'{len(rows)}개 금리 옵션 · 최근 확인 공시월 {month} · 명시된 고정 만기만 수집' 
            else:
                s.update(status='pending',message='공식 조합 안내 확인 · 개별 금리/기준일 자동 수집 경로 미확인');continue
            if not rows:raise SourceError('수집 금리 없음 · 기존 자료 유지')
            if sid in ('mg','nh','suhyup','post'):
                rows,retained=merge_regional_snapshots(rows,s.get('rows',[]))
                if retained:
                    status='partial'
                    message=(message or '공시 수집')+f' · 미갱신/이전 공시 {retained}개 유지'
            if sid.startswith('fss-'):
                old_date=max((disclosure_key(r) for r in s.get('rows',[])),default='')
                new_date=max((disclosure_key(r) for r in rows),default='')
                if old_date and new_date and new_date<old_date:raise SourceError('이전 공시만 반환되어 최신 저장 자료 유지')
            if sid in ('woori','kis','mirae'):
                today=datetime.now(KST).date().isoformat()
                active=sum(1 for r in rows if r['valid_from']<=today<=r['valid_to'])
                if not active:status='snapshot'
                message=(message or f'{len(rows)}개 금리 옵션 수집')+f' · 현재 적용기간 내 {active}개'
                if not active:message+=' · 최근 확인 공시 표시(실제 가입금리 확인)'
            s.update(rows=rows,status=status,message=message or f'{len(rows)}개 금리 옵션 수집',last_success=stamp)
        except Exception as ex:
            # Never print exception contents containing a secret-bearing API URL.
            detail=''
            if sid in ('mg','cu-deposit','cu-saving','nh','post','suhyup','forest') and isinstance(ex,SourceError):
                detail=str(ex)
            elif sid in ('mg','cu-deposit','cu-saving','nh','post','suhyup','forest'):
                detail='공개자료 접속/형식 확인 필요'
            if sid in ('woori','kis','samsung','mirae','pension-fss') and isinstance(ex,PensionError):
                detail=str(ex)[:250]
            elif sid=='woori' and isinstance(ex,ValueError):
                # Only expose parser-authored diagnostics; never log a request URL or secret.
                safe={'Invalid table span':'표 병합 속성 오류','Overlapping table span':'표 병합 위치 중복','Response size limit':'응답 크기 제한','금리 적용기간 확인 실패':'금리 적용기간 확인 실패','금리 적용기간 역전':'금리 적용기간 역전','DC 헤더/상품 행을 찾지 못함':'DC 헤더/상품 행을 찾지 못함'}
                detail=safe.get(str(ex),'공시 표 구조 또는 날짜 형식 확인 필요')
            status='error'
            prefix='조회/해석 실패'
            if sid=='mirae':
                today=datetime.now(KST).date().isoformat()
                # The website may publish a new monthly proposal several days
                # into the month. Only label an old notice if it was confirmed
                # by THIS run, not merely cached metadata from an earlier run.
                if isinstance(month,str) and month<today[:7] and s.get('latest_notice')==month and s.get('rows') and all(r.get('valid_to','')<today for r in s['rows']):
                    status='snapshot'
                    prefix=f'{today[:7]} 공시 미확인 · {month} 자료 조회/해석 실패'
            s.update(status=status,message=f'{prefix} ({type(ex).__name__})'+(f' · {detail}' if detail else '')+' · 저장된 최근 공시 유지')
            # A verified dated extract can bootstrap a never-collected source.
            # Do not report a successful live collection or replace any existing rows.
            if not s.get('rows') and not s.get('last_success') and sid in ('mg','nh','post'):
                seed=seed_rows(sid,datetime.now(KST).date())
                if seed:
                    s.update(rows=seed,status='snapshot',message=s['message']+f' · 공식 공시 수동 발췌 {len(seed)}개(기준일 {seed[0]["month"]}, 자동수집 미성공, 일부 상품만)')
            elif s.get('rows') and all(r.get('manual_snapshot') for r in s['rows']):
                s.update(status='snapshot',message=s['message']+' · 공식 공시 수동 발췌 유지(자동수집 미성공)')
            if detail:print(f'{sid}: {detail}')
        finally:print(f'{sid}: {s.get("status")} / {len(s.get("rows",[]))} rows')
    state['updated_at']=stamp
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUTPUT.with_suffix('.tmp');tmp.write_text(json.dumps(state,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8');tmp.replace(OUTPUT)
    return state

if __name__=='__main__':collect()
