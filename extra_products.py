"""Additional Finlife products, isolated from deposit/retirement rankings.
Never publish credentials, invented rates, or responses with wrong schemas.
"""
import json, hashlib, re, time
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from fss import BASE, number

FINLIFE='https://finlife.fss.or.kr/'
LABELS={'annuity':'연금저축','mortgage':'주택담보대출','jeonse':'전세자금대출','credit':'개인신용대출'}
ENDPOINTS={'annuity':'annuitySavingProductsSearch','mortgage':'mortgageLoanProductsSearch','jeonse':'rentHouseLoanProductsSearch','credit':'creditLoanProductsSearch'}
GROUPS={'020000':'은행','030300':'저축은행','030200':'여신전문','050000':'보험','060000':'금융투자'}
SCOPES={'annuity':('050000','060000'),'mortgage':('020000','030300','050000'),'jeonse':('020000','030300','050000'),'credit':('020000','030300','030200','050000','060000')}
class ExtraError(Exception):pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def txt(v):
    return str(v).strip()[:2000] if isinstance(v,(str,int,float)) and not isinstance(v,bool) else ''

def uid(*parts):return hashlib.sha256(json.dumps(parts,ensure_ascii=False).encode()).hexdigest()[:24]

def month(v,today):
    s=txt(v);m=re.fullmatch(r'(20\d\d)[/.-]?(\d\d)',s)
    if not m:return None
    try:d=date(int(m[1]),int(m[2]),1)
    except ValueError:return None
    return d.isoformat()[:7] if d<=today.replace(day=1) else None

def rate(v,allow_negative=False):
    if isinstance(v,bool):return None
    n=number(v)
    if n is None or not (-100<=n<=100 if allow_negative else 0<n<=100):return None
    return n

def fetch_page(kind,group,key,page):
    url=BASE+ENDPOINTS[kind]+'.json?'+urlencode(dict(auth=key,topFinGrpNo=group,pageNo=page))
    req=Request(url,headers={'Accept':'application/json','User-Agent':'RATEPICK/2.9'})
    try:
        with build_opener(NoRedirect()).open(req,timeout=15) as resp:raw=resp.read(8_000_001)
        if len(raw)>8_000_000:raise ExtraError('응답 크기 제한')
        obj=json.loads(raw.decode('utf-8-sig'))
    except ExtraError:raise
    except Exception as e:raise ExtraError('API 접속/응답 오류 ('+type(e).__name__+')') from None
    if not isinstance(obj,dict) or not isinstance(obj.get('result'),dict):raise ExtraError('API 응답 구조 미확인')
    r=obj['result'];code=txt(r.get('err_cd'))
    if code not in ('000','0'):raise ExtraError('API 결과 코드 '+(code if re.fullmatch(r'[0-9A-Za-z]{1,8}',code) and code!=key else '미확인'))
    # Refuse responses echoing the credential anywhere, including product names.
    if key and key in json.dumps(r,ensure_ascii=False):raise ExtraError('응답에 인증정보 포함: 저장 제외')
    return r

def normalize(kind,group,bases,options,today):
    if any(not isinstance(x,dict) for x in bases+options):raise ExtraError('API 행 구조 미확인')
    def identity(row):return txt(row.get('fin_co_no')),txt(row.get('fin_prdt_cd')),month(row.get('dcls_month'),today)
    lookup={identity(b):b for b in bases if all(identity(b)) and txt(b.get('kor_co_nm')) and txt(b.get('fin_prdt_nm'))}
    if not lookup:raise ExtraError('상품 기본정보 또는 공시월 없음')
    byproduct={}
    for k,b in lookup.items():byproduct.setdefault(k[:2],[]).append(k)
    output={}
    def base_row(b,k):
        return dict(extra_type=kind,group=group,sector_label=GROUPS[group],institution=txt(b.get('kor_co_nm')),product=txt(b.get('fin_prdt_nm')),month=k[2],source_url=FINLIFE,join=txt(b.get('join_way')))
    def add(row,*parts):
        row['id']=uid(kind,group,*parts);output[row['id']]=row
    if kind=='annuity':
        # Finlife has returned other product schemas in the past. Require explicit pension markers.
        for k,b in lookup.items():
            if not any(txt(b.get(f)) for f in ('pnsn_kind','pnsn_kind_nm','pnsn_recp_trm','pnsn_entr_age','pnsn_strt_age','pnsn_recp_amt','pnsn_type_nm')):continue
            row=base_row(b,k)
            row.update(category=txt(b.get('pnsn_kind_nm') or b.get('prdt_type_nm') or b.get('pnsn_type_nm')),declared_rate=rate(b.get('dcls_rate'),True),historical_return=rate(b.get('avg_prft_rate'),True),details={f:txt(b.get(f)) for f in ('pnsn_kind_nm','pnsn_recp_trm','pnsn_entr_age','mon_paym_atm','pnsn_strt_age','pnsn_recp_amt','sale_co') if txt(b.get(f))})
            add(row,*k)
    else:
        for o in options:
            k=identity(o)
            if not k[2]:
                if txt(o.get('dcls_month')):continue
                candidates=byproduct.get(k[:2],[])
                if len(candidates)!=1:continue
                k=candidates[0]
            b=lookup.get(k)
            if b is None:continue
            row=base_row(b,k)
            row.update(limit=txt(b.get('loan_lmt')),fees=txt(b.get('loan_inci_expn')),early_fee=txt(b.get('erly_rpay_fee')),late_rate=txt(b.get('dly_rate')))
            if kind=='credit':
                avg=rate(o.get('crdt_grad_avg'))
                if avg is None:continue
                # Do not confuse base/add-on interest components with the total loan rate.
                label=txt(o.get('crdt_lend_rate_type_nm'));code=txt(o.get('crdt_lend_rate_type'))
                if '기준' in label or '가산' in label or '우대' in label:continue
                if label.replace(' ','')!='대출금리':continue
                row.update(average=avg,rate_type=label,category=txt(b.get('crdt_prdt_type_nm') or o.get('crdt_prdt_type_nm')),credit_score_system=txt(b.get('cb_name')))
                add(row,*k,code,label,row['category'])
            else:
                if not (txt(o.get('lend_rate_type_nm')) and txt(o.get('rpay_type_nm'))):continue
                if kind=='mortgage' and not txt(o.get('mrtg_type_nm')):continue
                lo,hi,avg=(rate(o.get(f)) for f in ('lend_rate_min','lend_rate_max','lend_rate_avg'))
                if lo is None and hi is None and avg is None:continue
                if lo is not None and hi is not None and lo>hi:continue
                row.update(minimum=lo,maximum=hi,average=avg,rate_type=txt(o.get('lend_rate_type_nm')),repayment=txt(o.get('rpay_type_nm')),category=txt(o.get('mrtg_type_nm')))
                add(row,*k,txt(o.get('mrtg_type')),txt(o.get('rpay_type')),txt(o.get('lend_rate_type')),row['category'],row['repayment'],row['rate_type'])
    if not output:raise ExtraError('해당 상품의 확인 가능한 공시 형식/금리 없음')
    # Preserve the latest disclosed month of each product (not just the newest month across all banks).
    latest={}
    for r in output.values():
        k=(r['institution'],r['product'])
        latest[k]=max(latest.get(k,''),r['month'])
    return [r for r in output.values() if r['month']==latest[(r['institution'],r['product'])]]

def fetch_scope(kind,group,key,today,fetcher=fetch_page):
    bases=[];options=[];maxpages=None;seen=set();deadline=time.monotonic()+60
    for p in range(1,101):
        if time.monotonic()>deadline:raise ExtraError('권역 조회 시간 제한 · 기존 공시 유지')
        r=fetcher(kind,group,key,p)
        b=r.get('baseList');o=r.get('optionList')
        if not isinstance(b,list) or not isinstance(o,list):raise ExtraError('상품/옵션 목록 구조 미확인')
        try:pages=int(r.get('max_page_no') or 1)
        except (ValueError,TypeError):raise ExtraError('페이지 수 오류') from None
        if not 1<=pages<=100 or (maxpages is not None and maxpages!=pages):raise ExtraError('페이지 수 불일치/제한')
        maxpages=pages
        fingerprint=uid(b,o)
        if fingerprint in seen:raise ExtraError('중복 페이지 반환')
        seen.add(fingerprint);bases.extend(b);options.extend(o)
        if p>=pages:break
    if not bases and not options:raise ExtraError('공시 조회 결과 없음')
    return normalize(kind,group,bases,options,today)

def collect_extra(kind,key,previous,today,fetcher=fetch_scope):
    old={g:[r for r in previous if r.get('group')==g] for g in SCOPES[kind]}
    rows=[];success=0;failed=[]
    for g in SCOPES[kind]:
        try:
            new=fetcher(kind,g,key,today)
            if not new:raise ExtraError('공시 없음')
            if old[g] and max(r['month'] for r in new)<max(r.get('month','') for r in old[g]):raise ExtraError('이전 공시월 반환')
            rows.extend(new);success+=1
        except Exception as e:
            detail=str(e) if isinstance(e,ExtraError) else type(e).__name__
            if key:detail=detail.replace(key,'[REDACTED]')
            failed.append(GROUPS[g]+': '+detail[:100]);rows.extend(dict(r,retained_previous=True) for r in old[g])
    status='ok' if success==len(SCOPES[kind]) else 'partial' if success else 'error'
    message=f'금융상품한눈에 API · {success}/{len(SCOPES[kind])}개 등록 권역 조회 · {len(rows)}개 비교 옵션'
    if failed:message+=' · '+ ' / '.join(failed)+' · 기존 공시 유지'
    return rows,status,message,success
