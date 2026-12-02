"""FSS integrated pension portal public pension-savings disclosures.
Based on the supplied psProdList2 / psGuaranteedProdList developer guides.
The quarterly performance and current insurance disclosure are distinct feeds.
"""
import json
import re
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from extra_products import NoRedirect, txt, uid, month
from fss import number

PAGE = 'https://www.fss.or.kr/fss/main/contents.do?menuNo=201042'
BASE = 'https://www.fss.or.kr/openapi/api/'
ENDPOINTS = {'performance': 'psProdList2.json', 'insurance': 'psGuaranteedProdList.json'}
AREAS = {1:'은행', 3:'자산운용', 4:'생명보험', 5:'손해보험'}
SCOPES = [(f,a) for f,areas in [('performance',(1,3,4,5)),('insurance',(4,5))] for a in areas]
LABELS = {'performance':'상품별 수익률·수수료율', 'insurance':'원리금보장 연금저축보험'}
CODES = {'001':'조회 결과 없음','100':'인증키 오류','101':'일일 호출 제한','102':'호출 IP 불일치',
         '200':'서비스 없음','500':'서버 오류','501':'서버 응답 없음','600':'사용 승인 필요',
         '700':'요청 변수 오류','900':'정의되지 않은 오류'}
STOP = {'100','101','102','600'}

class PensionSavingsError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def quarters(today):
    """Most recent completed quarter through 2025 Q4, at most four attempts."""
    q = today.year*4 + (today.month-1)//3 - 1
    return [(i//4,i%4+1) for i in range(q,max(q-4,2025*4+2),-1)]


def numeric(v, *, nonnegative=False):
    if isinstance(v,bool):return None
    n = number(v)
    if n is None or (nonnegative and n<0):return None
    return n


def api_call(feed, area, key, *, year=None, quarter=None):
    params = {'key':key,'areaCode':area}
    if feed=='performance':params.update(year=year,quarter=quarter)
    # channelCode is optional: request the available channels together.
    req = Request(BASE+ENDPOINTS[feed]+'?'+urlencode(params),
                  headers={'Accept':'application/json','User-Agent':'RATEPICK-public-disclosure/3.4'})
    try:
        with build_opener(NoRedirect()).open(req,timeout=20) as response:
            raw=response.read(16_000_001)
        if len(raw)>16_000_000:raise PensionSavingsError('응답 크기 제한')
        payload=json.loads(raw.decode('utf-8-sig'))
    except PensionSavingsError:raise
    except Exception as exc:
        raise PensionSavingsError('API 접속/응답 오류 ('+type(exc).__name__+')') from None
    return payload


def checked_rows(payload,key):
    if not isinstance(payload,dict):raise PensionSavingsError('API 응답 구조 오류')
    # Never save/log raw responses or any secret echoed by the server.
    if key and key in json.dumps(payload,ensure_ascii=False):
        raise PensionSavingsError('응답에 인증정보 포함 · 저장 제외')
    code=txt(payload.get('code'))
    code=code.zfill(3) if re.fullmatch(r'\d{1,3}',code) else 'unknown'
    if code=='001':
        if payload.get('list') or payload.get('count') not in (None,0,'0'):
            raise PensionSavingsError('조회 결과 없음 코드와 데이터 불일치')
        return []
    if code!='000':
        raise PensionSavingsError('API '+code+' · '+CODES.get(code,'응답 코드 미확인'),code)
    rows=payload.get('list');count=payload.get('count')
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        raise PensionSavingsError('공시 목록 형식 오류')
    if isinstance(count,bool) or not str(count).isdigit() or int(count)!=len(rows):
        raise PensionSavingsError('API 공시 건수 불일치')
    return rows


def normalize(feed, area, raw, today, *, year=None, quarter=None):
    result={}
    for r in raw:
        company, product=txt(r.get('company')),txt(r.get('product'))
        if not company or not product:raise PensionSavingsError('상품명/금융회사 누락')
        row=dict(extra_type='annuity',annuity_feed=feed,group=f'pension-{feed}-{area}',
                 feed_label=LABELS[feed],sector_label=AREAS[area],institution=company,product=product,
                 source_url=PAGE,declared_rate=None,historical_return=None,annual_fee=None)
        if feed=='performance':
            # The request is for a particular completed quarter; the response guide has no reportDate field.
            period=f'{year:04d}-{quarter*3:02d}'
            sells=txt(r.get('sells')).upper()
            guarantees=txt(r.get('guarantees')).upper()
            row.update(month=period,report_period=f'{year}년 {quarter}분기',category=txt(r.get('productType')) or '연금저축',
                       historical_return=numeric(r.get('avgTotalEarRate')),annual_fee=numeric(r.get('avgFeeRate'),nonnegative=True),
                       return_1y=numeric(r.get('earnRate1')),return_3y=numeric(r.get('earnRate3')),
                       return_5y=numeric(r.get('earnRate5')),return_7y=numeric(r.get('earnRate7')),
                       sales_status={'Y':'판매 중','N':'판매 중단'}.get(sells,'미확인'),
                       guarantee_status={'Y':'원금보장','N':'원금비보장'}.get(guarantees,'미확인'),
                       launch_date=txt(r.get('launchDate')),receive_method=txt(r.get('rcvMethod')),
                       fee_structure=txt(r.get('feeType')))
            # Actual API responses include earnRate10 even when earnRate1 is absent.
            # Only add an observed numeric value; never derive one from another period.
            ten_year=numeric(r.get('earnRate10'))
            if ten_year is not None:
                row['return_10y']=ten_year
        else:
            period=month(r.get('reportDate'),today)
            declared=numeric(r.get('publishedInterestRate'),nonnegative=True)
            if not period or declared is None:raise PensionSavingsError('보험 공시월/공시이율 미확인')
            # The guide declares this as number, but the example is a tiered string. Preserve it verbatim.
            row.update(month=period,report_period=period,category='원리금보장 연금저축보험',declared_rate=declared,
                       guaranteed_rate_text=txt(r.get('guaranteedInterestRate')),sales_status='공시상 판매 중',
                       fp_fee_desc=txt(r.get('fpFeeDesc')),agent_fee_desc=txt(r.get('agentFeeDesc')),
                       online_fee_desc=txt(r.get('onlineFeeDesc')),tel=txt(r.get('tel')))
        # Preserve distinct product variants, collapse only identical disclosure records.
        row['id']=uid('annuity',row)
        result[row['id']]=row
    if feed=='insurance':
        latest={}
        for r in result.values():
            k=(r['institution'],r['product']);latest[k]=max(latest.get(k,''),r['month'])
        return [r for r in result.values() if r['month']==latest[(r['institution'],r['product'])]]
    return list(result.values())


def fetch_scope(feed,area,key,today,fetcher=None):
    fetcher=fetcher or api_call
    if feed=='insurance':
        raw=checked_rows(fetcher(feed,area,key),key)
        return normalize(feed,area,raw,today) if raw else []
    for year,quarter in quarters(today):
        raw=checked_rows(fetcher(feed,area,key,year=year,quarter=quarter),key)
        if raw:return normalize(feed,area,raw,today,year=year,quarter=quarter)
    return []


def collect_annuity(key,previous,today,fetcher=None):
    """Update independent feeds/areas; do not replace a newer or failed scope."""
    rows=[];success=0;empty=0;notes=[];halt=None
    valid_groups={f'pension-{f}-{a}' for f,a in SCOPES}
    legacy=[r for r in previous if r.get('group') not in valid_groups]
    for feed,area in SCOPES:
        group=f'pension-{feed}-{area}'
        old=[r for r in previous if r.get('group')==group]
        label=LABELS[feed]+' / '+AREAS[area]
        try:
            if halt:raise PensionSavingsError('API '+halt+' · 추가 호출 중단',halt)
            incoming=fetch_scope(feed,area,key,today,fetcher)
            if not incoming:
                empty+=1
                notes.append(label+': 조회 결과 없음'+(' · 최근 공시 유지' if old else ''))
                rows.extend(dict(r,retained_previous=True) for r in old)
                continue
            if old and max(r['month'] for r in incoming)<max(str(r.get('month') or '') for r in old):
                raise PensionSavingsError('이전 공시 반환 · 최근 공시 유지')
            rows.extend(incoming);success+=1
        except Exception as exc:
            detail=str(exc) if isinstance(exc,PensionSavingsError) else type(exc).__name__
            notes.append(label+': '+detail.replace(key,'[REDACTED]')[:120])
            rows.extend(dict(r,retained_previous=True) for r in old)
            if isinstance(exc,PensionSavingsError) and exc.code in STOP:halt=exc.code
    # Legacy data used a different metric schema. Preserve it on incomplete collection.
    if success<len(SCOPES):rows.extend(dict(r,retained_previous=True,feed_label='기존 저장 공시') for r in legacy)
    status='ok' if success==len(SCOPES) else 'partial' if success else 'error'
    message=f'통합연금포털 공식 API · {success}/{len(SCOPES)}개 자료/권역 수집 · {len(rows)}개 공시 옵션'
    if empty:message+=f' · 조회 결과 없음 {empty}개 권역'
    if notes:message+=' · '+' / '.join(notes)
    return rows,status,message,success
