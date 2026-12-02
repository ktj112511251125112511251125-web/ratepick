"""Read-only coverage probe for RATEPICK v3.4 pension savings API."""
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pension_savings as ps

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
OUTPUT = ROOT / 'annuity-field-diagnostic' / 'report.json'
METRICS = ('declared_rate', 'historical_return', 'annual_fee', 'return_1y',
           'return_3y', 'return_5y', 'return_7y', 'guaranteed_rate_text',
           'sales_status', 'guarantee_status', 'category')
DOC_FIELDS = ('area','company','product','productType','sells','guarantees',
              'earnRate1','earnRate3','earnRate5','earnRate7','feeRate10',
              'avgTotalEarRate','avgFeeRate','reportDate','publishedInterestRate',
              'guaranteedInterestRate','fpFeeDesc','agentFeeDesc','onlineFeeDesc')
SAFE_TEXT = {'area','productType','sells','guarantees','reportDate','rcvMethod','feeType'}


def safe_name(name):
    return (isinstance(name,str) and len(name)<=100
            and not re.search(r'key|auth|token|secret|password|credential|session|cookie|인증|비밀번호',name,re.I))


def present(v):
    return v is not None and (not isinstance(v,str) or v.strip() not in ('','-','—','미확인'))


def coverage(rows):
    return {k:sum(present(r.get(k)) for r in rows) for k in METRICS}


def field_profile(rows, key):
    profile={}
    for r in rows:
        for field,v in r.items():
            if not safe_name(field) or (key and key in field):continue
            p=profile.setdefault(field,{'present':0,'nonempty':0,'numeric':0,'types':Counter(),'examples':[]})
            p['present']+=1;p['types'][type(v).__name__]+=1
            if not present(v):continue
            p['nonempty']+=1
            numeric=ps.numeric(v)
            if numeric is not None:p['numeric']+=1
            if len(p['examples'])>=3:continue
            # Only short numeric/boolean values or documented public classification labels.
            if isinstance(v,bool):example=v
            elif numeric is not None:example=numeric
            elif isinstance(v,str) and (field in SAFE_TEXT or re.fullmatch(r'[+-]?\d[\d,.]*\s*%?',v.strip())):
                example=v[:100]
            else:continue
            if key and key in str(example):continue
            if example not in p['examples']:p['examples'].append(example)
    return {k:profile.get(k,{'present':0,'nonempty':0,'numeric':0,'types':{},'examples':[]}) for k in sorted(set(profile)|set(DOC_FIELDS))}


def stored_summary(data):
    source=data.get('sources',{}).get('annuity',{})
    rows=source.get('rows',[])
    groups={}
    for r in rows:
        g=str(r.get('group','legacy'))
        groups.setdefault(g,[]).append(r)
    return {'total':len(rows),'groups':{g:{'count':len(rs),'months':dict(Counter(str(r.get('month','')) for r in rs)),
                     'coverage':coverage(rs)} for g,rs in groups.items()}}


def quarter_for(summary,group,today):
    months=summary.get('groups',{}).get(group,{}).get('months',{})
    valid=[m for m in months if re.fullmatch(r'20\d\d-(03|06|09|12)',m)]
    latest=ps.quarters(today)[0]
    if valid:
        y,m=map(int,max(valid).split('-'))
        if (2025,4)<=(y,m//3)<=latest:return y,m//3
    return latest


def run(key,today,stored,fetcher=None):
    fetcher=fetcher or ps.api_call
    report={'date':today.isoformat(),'stored':stored,'scopes':[]}
    if not key:
        report['status']='missing FSS_PENSION_API_KEY';return report
    halt=None
    for feed,area in ps.SCOPES:
        group=f'pension-{feed}-{area}'
        s={'feed':feed,'area_code':area,'group':group}
        report['scopes'].append(s)
        if halt:s['status']='not requested: API stop '+halt;continue
        params={}
        if feed=='performance':
            year,quarter=quarter_for(stored,group,today)
            params={'year':year,'quarter':quarter};s.update(params)
        try:
            payload=fetcher(feed,area,key,**params)
            rows=ps.checked_rows(payload,key)
            s['status']='ok' if rows else 'no data'
            s['count']=len(rows);s['fields']=field_profile(rows,key)
            # No raw response body or product names are written.
            s['raw_area_labels']=dict(Counter(str(r.get('area',''))[:100] for r in rows))
            s['normalized_coverage']=coverage(ps.normalize(feed,area,rows,today,**params)) if rows else coverage([])
            s['distinct_company_product_count']=len({(str(r.get('company')),str(r.get('product'))) for r in rows})
        except ps.PensionSavingsError as exc:
            s['status']='API or normalization error';s['code']=exc.code or 'none'
            if exc.code in ps.STOP:halt=exc.code
        except Exception as exc:
            s['status']='request error';s['error_type']=type(exc).__name__
    # Defense in depth: do not write reports that contain a literal secret.
    if key in json.dumps(report,ensure_ascii=False):
        return {'status':'report withheld: possible credential echo'}
    return report


def main():
    key=os.environ.get('FSS_PENSION_API_KEY','').strip()
    today=datetime.now(KST).date()
    try:stored=stored_summary(json.loads((ROOT/'site/data/rates.json').read_text(encoding='utf-8')))
    except Exception:stored={'status':'saved data unavailable','groups':{}}
    report=run(key,today,stored)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['## Pension savings field coverage', '',f"Saved options: {report.get('stored',{}).get('total','unknown')}", '', '| Feed / area | Result | Raw records | Cumulative return | 1-year return | Annual fee |', '|---|---|---:|---:|---:|---:|']
    for s in report.get('scopes',[]):
        c=s.get('normalized_coverage',{})
        lines.append(f"| {s['feed']} / {s['area_code']} | {s.get('status','')} {s.get('code','')} | {s.get('count','-')} | {c.get('historical_return','-')} | {c.get('return_1y','-')} | {c.get('annual_fee','-')} |")
    if report.get('status'):lines.append(report['status'])
    lines+=['','Read-only: no data updates, credentials, or raw responses are published.']
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print('Field coverage report saved.')

if __name__=='__main__':main()
