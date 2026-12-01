"""Read-only public URL diagnostic. Never collect login pages, cookies or secrets.
Run locally or in GitHub Actions to distinguish DNS/TLS/HTTP/HTML errors.
No rates.json changes. Only table captions, headers, selected public text and status.
"""
import argparse,json,re,socket,ssl
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from regional_rates import NH_PAGES,POST,SUHYUP,SUHYUP_BRANCH,FOREST
from pension import SAMSUNG_URLS
from mg_session import MAP,DIRECTORY,error_label

PORTAL='https://www.fss.or.kr/fss/lifeplan/rtrmGoods/list.do?menuNo=200970'
POST_MALL='https://mall.epostbank.go.kr/SPPSIN0000.do'
FOREST_BANK='https://banking.nfcf.or.kr/'
URLS={'mg':(MAP,DIRECTORY+'?r1=%EC%84%9C%EC%9A%B8&r2=%EC%A4%91%EA%B5%AC'),
      'samsung':(*SAMSUNG_URLS,PORTAL),'nh':tuple(u for _,_,u in NH_PAGES),
      'post':(POST,POST.replace('https://','https://www.'),POST_MALL),
      'suhyup':(SUHYUP,SUHYUP_BRANCH),'forest':(FOREST,FOREST_BANK)}

def public_summary(raw):
    soup=BeautifulSoup(raw,'html.parser')
    for tag in soup(['script','style','noscript','input','textarea']):tag.decompose()
    tables=[]
    for table in soup.find_all('table')[:30]:
        cap=table.find('caption');heading=table.find_previous(['h2','h3','h4','h5'])
        table_rows=[]
        for tr in table.find_all('tr')[:4]:
            cells=[{'text':re.sub(r'\s+',' ',c.get_text(' ',strip=True))[:150],'rowspan':c.get('rowspan','1'),'colspan':c.get('colspan','1')} for c in tr.find_all(['th','td'],recursive=False)]
            if cells:table_rows.append(cells)
        tables.append({'caption':cap.get_text(' ',strip=True)[:160] if cap else '', 'heading':heading.get_text(' ',strip=True)[:160] if heading else '', 'first_rows':table_rows})
    text=soup.get_text(' ',strip=True)
    evidence=[m.group(0)[:220] for m in re.finditer(r'(?:기준일|시행일|적용기간|조회시간|금리\s*조회|금리안내|원리금보장|접근\s*제한|서비스\s*오류|로그인\s*후)[^。]{0,100}',text)][:25]
    controls=[]
    for tag in soup.find_all(['a','button','label','option','select']):
        label=tag.get_text(' ',strip=True)
        if 0<len(label)<=70 and re.search(r'금리|조회|예탁금|DC|IRP|목돈|상품분류|적립식|원리금보장',label,re.I):
            controls.append(label)
    return {'title':soup.title.get_text(' ',strip=True)[:120] if soup.title else '', 'table_count':len(soup.find_all('table')), 'tables':tables, 'evidence':evidence, 'public_controls':list(dict.fromkeys(controls))[:60]}

def probe(source,dest):
    dest.mkdir(parents=True,exist_ok=True)
    records=[]
    for i,url in enumerate(URLS[source],1):
        p=urlparse(url);record={'source':source,'url':url,'host':p.hostname}
        try:
            socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM);record['dns']='ok'
        except OSError as e:record['dns']=type(e).__name__
        try:
            with urlopen(Request(url,headers={'User-Agent':'RATEPICK public-disclosure diagnostic/2.3','Accept':'text/html,application/xhtml+xml','Accept-Language':'ko-KR,ko;q=0.9'}),timeout=15) as response:
                record['http']=response.status;record['content_type']=response.headers.get('Content-Type','');record['final_host']=urlparse(response.url).hostname;record['final_path']=urlparse(response.url).path
                raw=response.read(2_000_001);record['bytes']=len(raw)
                if len(raw)<=2_000_000 and record['final_host']==p.hostname:
                    record['summary']=public_summary(raw)
        except HTTPError as e:record['http']=e.code;record['error']='HTTP '+str(e.code)
        except URLError as e:record['error']=error_label(e)
        except Exception as e:record['error']=type(e).__name__
        records.append(record)
        print(source,i,record.get('dns'),record.get('http'),record.get('error',''),record.get('summary',{}).get('table_count'),flush=True)
    (dest/(source+'-public-probe.json')).write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',choices=['rescue',*URLS]);p.add_argument('--output',default='diagnostics');a=p.parse_args()
    for source in (URLS if a.source=='rescue' else (a.source,)):probe(source,Path(a.output))
