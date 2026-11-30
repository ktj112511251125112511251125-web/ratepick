"""RATEPICK public Finlife API client. Never log secret-bearing request URLs."""
import json, math
from urllib.parse import urlencode
from urllib.request import urlopen, Request
BASE = 'https://finlife.fss.or.kr/finlifeapi/'
GROUPS = {'bank':'020000', 'savings':'030300'}
ENDPOINTS = {'deposit':'depositProductsSearch', 'saving':'savingProductsSearch'}

def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def normalize(bases, options, kind, sector):
    lookup = {(str(b.get('fin_co_no')), str(b.get('fin_prdt_cd'))): b for b in bases}
    output = {}
    for o in options:
        key = (str(o.get('fin_co_no')), str(o.get('fin_prdt_cd')))
        b = lookup.get(key)
        if not b: continue
        term = number(o.get('save_trm'))
        if not term or term < 1 or not term.is_integer(): continue
        irtype = str(o.get('intr_rate_type_nm') or '')
        stype = str(o.get('rsrv_type_nm') or '')
        join = str(b.get('join_way') or '')
        rowid = '|'.join([sector,kind,*key,str(int(term)),str(o.get('intr_rate_type') or irtype),str(o.get('rsrv_type') or stype)])
        output[rowid] = {'id':rowid, 'bank':str(b.get('kor_co_nm') or ''), 'name':str(b.get('fin_prdt_nm') or ''),
            'sector':sector,'kind':kind,'term':int(term),'base':number(o.get('intr_rate')),'max':number(o.get('intr_rate2')),
            'compound':irtype in ('복리','월복리') or o.get('intr_rate_type')=='M',
            'online':any(s in join for s in ('인터넷','스마트폰','모바일')),'savingType':stype,
            'conditions':b.get('spcl_cnd') or '', 'join':join,'limit':number(b.get('max_limit')),
            'members':b.get('join_member') or '', 'notes':b.get('etc_note') or '',
            'month':str(o.get('dcls_month') or b.get('dcls_month') or '')}
    return list(output.values())

def fetch_group(kind, sector, api_key):
    bases, options = [], []
    page = 1
    while True:
        url = BASE+ENDPOINTS[kind]+'.json?'+urlencode({'auth':api_key,'topFinGrpNo':GROUPS[sector],'pageNo':page})
        req = Request(url, headers={'User-Agent':'RATEPICK/1.0','Accept':'application/json'})
        with urlopen(req, timeout=20) as resp:
            result = json.load(resp)['result']
        if str(result.get('err_cd')) not in ('000','0'):
            raise RuntimeError('FSS returned an error')
        bases.extend(result.get('baseList') or [])
        options.extend(result.get('optionList') or [])
        maxpage = int(result.get('max_page_no') or 1)
        if page >= maxpage: break
        page += 1
        if page > 100: raise RuntimeError('Unexpected API page count')
    return normalize(bases,options,kind,sector)
