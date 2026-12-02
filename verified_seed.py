"""Hand-checked public disclosure extracts, NOT live collection.
Only bootstrap an empty source; preserve published date and source link.
These are a small partial snapshot, not a claim of nationwide or current coverage.
"""
from datetime import date
from cooperative import mkrow

# Official public search result on 2026-12-02, titled 예금금리, 시행일 2026-12-01.
NH_URL='https://bhwizard.nonghyup.com/kumi/80227/subview.do'
# Official public rate table and official branch directory (2026-09-28).
MG_URL='https://www.kfcc.co.kr/map/goods_19.do?OPEN_TRMID=1948&gubuncode=13'
MG_DIRECTORY='https://www.kfcc.co.kr/map/list.do?key=%EA%B2%80%EB%8B%A8&sel=1'
# Official public product rate page, displayed query time 2026-11-23 04:56:27 KST.
POST_URL='https://epostbank.go.kr/CCUIII0000.do'
# Explicit fixed-maturity, individual basic rates only. No special/online bonus assumed.
POST_TABLES=(
 ('deposit','시니어 싱글벙글 정기예금','',((12,3.15,'1년'),(24,3.20,'2년'),(36,3.20,'3년'))),
 ('deposit','우체국 파트너든든 정기예금','',((12,3.15,'개인 금리확정형 1년'),)),
 ('deposit','우체국 편리한e 정기예금','',((12,3.15,'1년 만기'),)),
 ('deposit','초록별사랑정기예금','',((12,3.15,'1년'),)),
 ('deposit','정기예금','',((3,2.55,'3개월~6개월 미만 만기'),(6,2.90,'6개월~9개월 미만 만기'),(9,2.90,'9개월~1년 미만 만기'),(12,3.15,'1년~1년3개월 미만 만기'),(15,3.15,'1년3개월~1년6개월 미만 만기'),(18,3.15,'1년6개월~2년 미만 만기'))),
 ('saving','정기적금','정액적립식',((6,3.20,'6개월~1년 미만 만기'),(12,3.30,'1년~2년 미만 만기'),(24,3.40,'2년~3년 미만 만기'),(36,3.50,'3년~5년 미만 만기'),(60,3.50,'5년 만기'))),
)
# Each tuple is an explicitly disclosed lower-bound maturity in months, annual base rate, original range.
NH_DEPOSIT=((1,2.60,'1개월 이상~3개월 미만'),(3,2.70,'3개월 이상~6개월 미만'),(6,3.25,'6개월 이상~1년 미만'),(12,3.55,'1년 이상~2년 미만'),(24,3.20,'2년 이상~3년 미만'),(36,2.70,'3년'))
NH_SAVING=((6,3.35,'6개월 이상~1년 미만'),(12,3.65,'1년 이상~2년 미만'),(24,3.230,'2년 이상~3년 미만'))
MG_DEPOSIT=((1,2.5,'1개월 이상'),(3,2.5,'3개월 이상'),(6,3.2,'6개월 이상'),(12,3.5,'12개월 이상'),(18,3.5,'18개월 이상'),(24,3.8,'24개월 이상'))


def seed_rows(sid,today):
    if sid=='nh':
        disclosed='2026-12-01';bank='구미농협';region='경북 구미';branch=bank;sector='other';url=NH_URL
        tables=(('deposit','정기예탁금','',NH_DEPOSIT),('saving','정기적금','정액적립식',NH_SAVING))
    elif sid=='mg':
        disclosed='2026-09-28';bank='검단새마을금고';region='대구 북구';branch='1948';sector='mg';url=MG_URL
        tables=(('deposit','정기예탁금','',MG_DEPOSIT),)
    elif sid=='post':
        disclosed='2026-11-23';bank='우체국';region='';branch=bank;sector='other';url=POST_URL
        tables=POST_TABLES
    else:return []
    if date.fromisoformat(disclosed)>today:return []
    out=[]
    for kind,name,st,entries in tables:
        for term,b,period in entries:
            row=mkrow(sector=sector,bank=bank,name=name,kind=kind,term=term,base=b,maximum=None,source_url=url,source_id=sid,disclosed=disclosed,region=region,branch=branch,compound=None,saving_type=st,notes='공식 공시 수동 발췌(자동 수집 미성공) · '+period+' · 기본금리만 · 현재 가입 가능 여부와 실제 금리 확인 필수',join='공시 원문 확인')
            row.update(retained_previous=True,manual_snapshot=True)
            if sid=='mg':row['directory_url']=MG_DIRECTORY
            if sid=='post':row['notes']+=' · 원문 조회일 2026-11-23 · 일부 상품만 발췌 · 만기이자지급식 또는 개인 고정금리'
            out.append(row)
    return out
