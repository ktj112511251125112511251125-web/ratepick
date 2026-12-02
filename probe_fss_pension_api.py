"""Read-only, secret-safe probe of the documented FSS pension API.
No changes to site/data, no deployment, no private account API.
"""
import json
import math
import os
import re
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

ENDPOINT = 'https://www.fss.or.kr/openapi/api/rpGuaranteedProdList.json'
KST = timezone(timedelta(hours=9))
AREAS = {1: 'bank (documented)', 3: 'asset management (documented)',
         4: 'life insurance (documented)', 5: 'non-life insurance (documented)',
         2: 'undocumented code: diagnostic only'}
CODES = {'000': 'success', '001': 'no data', '100': 'invalid key',
         '101': 'daily limit exceeded', '102': 'calling IP mismatch',
         '200': 'service not found', '500': 'server error', '501': 'no response',
         '600': 'approval required', '700': 'invalid/missing parameters',
         '900': 'undefined error'}
STOP_CODES = {'100', '101', '102', '200', '600'}
FIELDS = {'area','company','product','productType','applyTerm','checkDate',
          'contractTerm','contractRate'}
MAX_BODY = 8_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def months(today):
    previous = today.replace(day=1) - timedelta(days=1)
    return [today.strftime('%Y/%m'), previous.strftime('%Y/%m')]


def request_url(key, area, month, product_type=None):
    params = dict(key=key, areaCode=area, sysType=2, reportDate=month)
    if product_type is not None:
        params['productType'] = product_type
    return ENDPOINT + '?' + urlencode(params)


def fetch(key, area, month, product_type=None):
    # TLS verification is retained. Never follow redirects with the API key.
    req = Request(request_url(key, area, month, product_type),
                  headers={'Accept':'application/json', 'User-Agent':'RATEPICK-public-api-check/1.0'})
    opener = build_opener(NoRedirect())
    with opener.open(req, timeout=15) as r:
        data = r.read(MAX_BODY+1)
    if len(data) > MAX_BODY:
        raise ValueError('response too large')
    return json.loads(data.decode('utf-8-sig'))


def safe_field(name):
    return not re.search(r'key|auth|token|secret|password|credential|session|cookie|인증|비밀번호', name, re.I)


def redact(value, key):
    if isinstance(value, str):
        return value.replace(key, '[REDACTED]') if key else value
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [redact(x, key) for x in value]
    if isinstance(value, dict):
        return {redact(str(k), key): redact(v, key) for k,v in value.items() if safe_field(str(k))}
    return value


def analyze(payload):
    if not isinstance(payload, dict):
        return {'status':'unexpected response structure'}
    code = str(payload.get('code', ''))
    if re.fullmatch(r'\d{1,3}', code):
        code = code.zfill(3)
    else:
        code = 'unknown'
    out = {'code':code, 'status':CODES.get(code,'unrecognized response code'),
           'response_fields': sorted(str(k) for k in payload if safe_field(str(k)))[:100]}
    # Do not copy the raw message, which could echo the request URL or credential.
    if code != '000':
        return out
    rows = payload.get('list')
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        out['status'] = 'success code but invalid list'; return out
    fields = sorted({str(k) for r in rows for k in r if safe_field(str(k))})[:100]
    companies = sorted({str(r['company'])[:300] for r in rows if isinstance(r.get('company'),str)})
    count = payload.get('count')
    if not isinstance(count,(int,str)) or isinstance(count,bool) or not str(count).isdigit():
        count = None
    else:
        count = int(count)
    # Only documented public product fields and possible explicit sales/provider fields.
    extras = [f for f in fields if f not in FIELDS and re.search(r'broker|seller|sales|sale|provider|operator|distribut|pension|business|사업자|취급|판매',f,re.I)]
    keep = FIELDS | set(extras)
    def record(row):
        return {k:(v[:1500] if isinstance(v,str) else v) for k,v in row.items()
                if k in keep and (v is None or isinstance(v,(str,int,float,bool)))}
    records = [record(r) for r in rows[:20000]]
    out.update(reported_count=count, received_count=len(rows), count_matches=count==len(rows),
               row_fields=fields, candidate_sales_fields=extras, companies=companies[:1000],
               records_truncated=len(rows)>len(records), records=records,
               status='data received' if rows else 'success code but empty list')
    return out


def probe(key, source, today, fetcher=fetch):
    report = {'endpoint':ENDPOINT, 'configuration_source':source,
              'checked_at_kst':today.isoformat(), 'system_type':2,
              'months':months(today), 'attempts':[],
              'note':'Company is documented as product provider; do not infer selling pension operator. Area 2 is not documented.'}
    if not key:
        report['outcome']='missing credential'; return report
    if len(key)!=32:
        report['outcome']='credential length does not match documented 32 characters'; return report
    failures = 0
    def attempt(area, month, product_type=None):
        nonlocal failures
        entry = {'areaCode':area, 'area_note':AREAS[area], 'reportDate':month,
                 'productType':product_type}
        try:
            entry.update(analyze(fetcher(key,area,month,product_type)))
            failures=0
        except HTTPError as e:
            entry.update(status='HTTP error', http_status=e.code)
            failures+=1
        except (URLError, TimeoutError, ssl.SSLError, OSError) as e:
            entry.update(status='network error', error_type=type(e).__name__)
            failures+=1
        except (ValueError, UnicodeError, TypeError) as e:
            entry.update(status='invalid response', error_type=type(e).__name__)
            failures+=1
        report['attempts'].append(entry)
        return entry
    # Current and preceding disclosure months; previous month can be compared to v2.7 export.
    for month in months(today):
        for area in AREAS:
            entry=attempt(area,month)
            # The guide marks productType optional. If omitted is rejected, try one documented
            # product type for the documented bank sector. No undocumented parameters.
            if entry.get('code')=='700' and area==1:
                entry=attempt(area,month,1)
            if entry.get('code') in STOP_CODES:
                report['outcome']=entry['status']; return redact(report,key)
            if failures>=2:
                report['outcome']='stopped after two consecutive transport/response errors'
                return redact(report,key)
    report['outcome']='probe complete'
    return redact(report,key)


def main():
    dedicated=os.environ.get('FSS_PENSION_API_KEY','').strip()
    key=dedicated or os.environ.get('FSS_API_KEY','').strip()
    source='FSS_PENSION_API_KEY' if dedicated else 'FSS_API_KEY'
    report=probe(key,source,datetime.now(KST).date())
    # Preserve the name of the selected secret (never the value). Redact once more at serialization.
    serialized=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    if key: serialized=serialized.replace(key,'[REDACTED]')
    path=Path('pension-api-diagnostic/report.json'); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(serialized+'\n',encoding='utf-8')
    lines=['# FSS pension API check','',f"Credential name: {source}",f"Outcome: {report['outcome']}",'',
           '| Month | Area | Product type | Code | Rows | Status |','|---|---|---|---|---|---|']
    for a in report['attempts']:
        lines.append(f"| {a['reportDate']} | {a['areaCode']} | {a['productType'] or 'all (omitted)'} | {a.get('code','-')} | {a.get('received_count','-')} | {a['status']} |")
    lines+=['','No rates or site files changed. Download the diagnostic artifact to inspect public response fields.']
    summary='\n'.join(lines)+'\n'
    print(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f: f.write(summary)


if __name__=='__main__':
    main()
