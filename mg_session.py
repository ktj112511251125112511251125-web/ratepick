"""MG public branch directory -> detail -> rate form. Bounded, serial pilot.
Protocol cross-checked with publicly documented directory and form navigation:
https://github.com/gwlee/finance/blob/main/mg_rate.py (2026-03-07).
No login, CAPTCHA handling, proxies or invented saving-tab parameters.
"""
from http.cookiejar import CookieJar
from urllib.request import Request, build_opener, HTTPCookieProcessor
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse, parse_qs, urljoin
import re
import time
from bs4 import BeautifulSoup
from cooperative import SourceError, clean, compact

BASE = 'https://www.kfcc.co.kr'
MAP = BASE+'/map/main.do'
DIRECTORY = BASE+'/map/list.do'
DETAIL = BASE+'/map/view.do'
RATE = BASE+'/map/goods_19.do'
# A small, explicit pilot, no nationwide bulk crawl.
REGIONS = (('부산','부산진구'),('서울','중구'),('서울','은평구'),('대구','북구'))
FIELDS = ('gmgoCd','name','gmgoNm','divCd','divNm','gmgoType','telephone','fax','addr','r1','r2','code1','code2')

class AccessLimited(SourceError):
    pass

class PublicSession:
    def __init__(self):
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
    def get(self,url,params=None,form=None,referer=None):
        from mg_direct import official
        if not official(url):raise SourceError('MG 비공식 주소 요청 거부')
        if params:url += '?'+urlencode(params)
        headers={'User-Agent':'RATEPICK public-disclosure reader/2.3','Accept':'text/html,application/xhtml+xml','Accept-Language':'ko-KR,ko;q=0.9'}
        if referer:headers['Referer']=referer
        data=None
        if form is not None:
            headers.update({'Content-Type':'application/x-www-form-urlencoded','Origin':BASE})
            data=urlencode(form).encode('ascii')
        with self.opener.open(Request(url,data=data,headers=headers),timeout=15) as response:
            if not official(response.url):raise SourceError('MG 공식 사이트 이탈')
            raw=response.read(4_000_001)
            if len(raw)>4_000_000:raise SourceError('MG 응답 크기 제한')
            return raw,response.url


def directory_rows(raw,r1,r2):
    soup=BeautifulSoup(raw,'html.parser');out={}
    for tr in soup.select('table.rowTbl2 tbody tr') or soup.find_all('tr'):
        values={key:clean(tag.get_text(' ',strip=True)) if (tag:=tr.find('span',attrs={'title':key})) else '' for key in FIELDS}
        code=values['gmgoCd'];bank=values['gmgoNm'] or values['name']
        if not re.fullmatch(r'\d{4}',code) or not bank:continue
        # Only public regional main offices; exclude workplace cooperatives.
        if values['divCd']!='001' and '본점' not in values['divNm']:continue
        if '직장' in values['gmgoType'] or '직장' in clean(tr.get_text(' ',strip=True)):continue
        if '지역' not in clean(tr.get_text(' ',strip=True)) and values['gmgoType']!='1':continue
        values['r1']=values['r1'] or r1;values['r2']=values['r2'] or r2
        values['gmgoNm']=bank
        out[code]=values
    return list(out.values())


def read_form_code(raw,branch):
    soup=BeautifulSoup(raw,'html.parser');codes={clean(t.get('value')) for t in soup.find_all('input',attrs={'name':'gumgoCode'})}
    if codes!={branch['gmgoCd']}:raise SourceError('MG 상세페이지 금고코드 불일치/미확인')
    return next(iter(codes))


def saving_form(raw,code):
    """Read an explicit public form/link for savings, never guess gubuncode."""
    soup=BeautifulSoup(raw,'html.parser')
    for a in soup.find_all('a',href=True):
        if compact(a.get_text(' ',strip=True))!='적립식예탁금':continue
        url=urljoin(RATE,a['href']);p=urlparse(url);q=parse_qs(p.query)
        if p.scheme=='https' and p.hostname=='www.kfcc.co.kr' and p.path=='/map/goods_19.do' and q.get('OPEN_TRMID')==[code] and len(q.get('gubuncode',[]))==1 and re.fullmatch(r'\d{1,3}',q['gubuncode'][0]) and q['gubuncode']!=['13']:
            return {'OPEN_TRMID':code,'gubuncode':q['gubuncode'][0]}
    # Some sites expose a normal form navigation through a named submit button.
    for form in soup.find_all('form',action=True):
        target=urlparse(urljoin(RATE,form['action']))
        if target.hostname!='www.kfcc.co.kr' or target.path!='/map/goods_19.do':continue
        for button in form.find_all(['button','input']):
            label=compact(button.get_text(' ',strip=True) or button.get('value') or '')
            if label!='적립식예탁금' or button.get('name')!='gubuncode':continue
            value=clean(button.get('value'))
            if re.fullmatch(r'\d{1,3}',value) and value!='13':return {'OPEN_TRMID':code,'gubuncode':value}
    return None


def error_label(e):
    if isinstance(e,HTTPError):return f'HTTP {e.code}'
    if isinstance(e,URLError):
        name=type(e.reason).__name__
        return f'네트워크({name})'
    return str(e)[:160] if isinstance(e,SourceError) else type(e).__name__


def fetch_session_mg(artifact_dir=None,session=None,limit=6,regions=REGIONS):
    from pathlib import Path
    from mg_direct import official,parse_mg_public
    from regional_rates import dedup
    session=session or PublicSession();out=[];errors=[];attempts=0;branches=set();saving_count=0
    root=Path(artifact_dir) if artifact_dir else None
    if root:root.mkdir(parents=True,exist_ok=True)
    def save(name,raw):
        if root:
            soup=BeautifulSoup(raw,'html.parser')
            for tag in soup(['script','style','input','form','noscript']):tag.decompose()
            (root/(name+'.txt')).write_text(soup.get_text(' ',strip=True)[:80000],encoding='utf-8')
    def report(stage,e):
        msg=stage+': '+error_label(e);errors.append(msg);print('MG',msg,flush=True)
        # Respect explicit server restrictions rather than continue trying variants.
        if isinstance(e,AccessLimited):raise e
        if isinstance(e,HTTPError) and e.code in (401,403,429):raise AccessLimited('MG 서버 접근/요청 제한 · '+msg) from e
    try:
        session.get(MAP)
    except Exception as e:report('공식 지도 진입',e)
    # Round-robin one or two main offices per region. Stop after limited attempts.
    for r1,r2 in regions:
        if attempts>=limit:break
        try:
            raw,final=session.get(DIRECTORY,params={'r1':r1,'r2':r2},referer=MAP);save('mg-directory-'+r1+'-'+r2,raw)
            found=directory_rows(raw,r1,r2)
            if not found:raise SourceError('공개 지역 목록에서 본점 식별 실패')
        except Exception as e:report(r1+' '+r2+' 목록',e);continue
        for branch in found[:2]:
            code=branch['gmgoCd'];bank=branch['gmgoNm'];region=r1+' '+r2
            if attempts>=limit:break
            if code in branches:continue
            attempts+=1
            try:
                detail_url=DETAIL+'?'+urlencode(dict(branch,sel='',pageNo='1',tab='sub_tab_rate'))
                detail,du=session.get(detail_url,referer=final);save('mg-detail-'+code,detail)
                if urlparse(du).path!='/map/view.do':raise SourceError('MG 금고 상세 URL 확인 실패')
                trmid=read_form_code(detail,branch)
                form={'OPEN_TRMID':trmid,'gubuncode':'13'}
                raw,ru=session.get(RATE,form=form,referer=du);save('mg-deposit-'+code,raw)
                if not official(ru) or urlparse(ru).path!='/map/goods_19.do':raise SourceError('MG 금리폼 응답 URL 확인 실패')
                # Reject a contradictory response identifier if one is supplied.
                returned=parse_qs(urlparse(ru).query).get('OPEN_TRMID')
                if returned and returned!=[code]:raise SourceError('MG 응답 금고코드 불일치')
                # POST response may omit query; bind to explicitly checked form code.
                ref=RATE+'?'+urlencode(form)
                deposit=parse_mg_public(raw,bank,region,ref,verified_code=code)
                local=[r for r in deposit if r['kind']=='deposit']
                if not local:raise SourceError('MG 거치식 기본금리표 확인 실패')
                sf=saving_form(raw,code) or saving_form(detail,code)
                if sf:
                    try:
                        sr,su=session.get(RATE,form=sf,referer=du);save('mg-saving-'+code,sr)
                        if not official(su) or urlparse(su).path!='/map/goods_19.do':raise SourceError('MG 적립식 응답 URL 확인 실패')
                        ss=[r for r in parse_mg_public(sr,bank,region,RATE+'?'+urlencode(sf),verified_code=code) if r['kind']=='saving']
                        local.extend(ss);saving_count+=bool(ss)
                    except Exception as e:report(bank+' 적립식',e)
                else:errors.append(bank+' 적립식 공개 탭 폼 미확인')
                out.extend(local);branches.add(code)
            except Exception as e:report(bank+' 상세/금리',e)
            time.sleep(1)
        time.sleep(1)
    rows=dedup(out)
    if not rows:raise SourceError('MG 지역목록/상세/POST 실패 · '+' / '.join(errors)[:300])
    return rows,f'MG 공식 폼 · {len(branches)}개 금고 / {attempts}개 시도 · 적금 {saving_count}개 금고 · 전국 전체 아님'+(' · '+ ' / '.join(errors)[:160] if errors else '')
