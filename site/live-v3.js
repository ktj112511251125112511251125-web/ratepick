/* RATEPICK 3.0: local-only estimated interest, liabilities and personal backup. */
'use strict';
const RP3 = (() => {
  const year=365*86400, day=86400, maxAmount=1e12;
  const num=(v,min,max)=> (v!==null && v!==undefined && String(v).trim()!=='' && Number.isFinite(+v) && +v>=min && +v<=max)?+v:null;
  const time=v=>typeof v==='string'&&v.length<=32?new Date(v).getTime():NaN;
  function loanMetric(h,now,midnight){
    const balance=num(h.amount,0,maxAmount), rate=num(h.rate,0,100), start=time(h.start);
    if(balance===null||rate===null||!Number.isFinite(start)||start>now)return null;
    const speed=balance*rate/100/year;
    return {balance,speed,accrued:speed*(now-start)/1000,today:speed*Math.max(0,now-Math.max(start,midnight))/1000};
  }
  function refinance(balance,oldRate,newRate){
    const a=num(balance,0,maxAmount),b=num(oldRate,0,100),c=num(newRate,0,100);
    if(a===null||b===null||c===null)return null;
    const annual=a*(b-c)/100;
    return {annual,month:annual/12,day:annual/365};
  }
  const keys={regular:'ratepick.savings.clock.v1',dc:'ratepick.pension.clock.v1',irp:'ratepick.irp.clock.v1',loans:'ratepick.loans.clock.v1',favorites:'ratepick-favorites',dark:'ratepick-dark',extraTheme:'ratepick-extra-theme'};
  const cap=(s,n=100)=>String(s??'').slice(0,n);
  function cleanHolding(h,kind){
    if(!h||typeof h!=='object'||Array.isArray(h))throw Error('상품 형식 오류');
    const type=kind==='regular'?(h.type==='saving'?'saving':'deposit'):kind==='loans'?'loan':kind;
    const o={type,name:cap(h.name),amount:cap(h.amount,32),rate:cap(h.rate,32),start:cap(h.start,32)};
    for(const [key,min,max] of [['amount',0,maxAmount],['rate',0,100]])if(o[key]!==''&&num(o[key],min,max)===null)throw Error('금액 또는 금리 범위 오류');
    if(o.start!==''&&!Number.isFinite(time(o.start)))throw Error('기준일 형식 오류');
    if(type!=='loan'){
      o.end=cap(h.end,32);if(o.end!==''&&!Number.isFinite(time(o.end)))throw Error('만기일 형식 오류');
      o.method=['deposit','saving'].includes(type)&&h.method==='compound'?'compound':'simple';o.demo=h.demo===true;
      for(const k of ['sourceId','sourceMonth','sourceStatus'])if(h[k]!==undefined)o[k]=cap(h[k],256);
    }
    return o;
  }
  function cleanBackup(payload){
    if(!payload||payload.format!=='RATEPICK-local-backup'||payload.version!==1||!payload.data||typeof payload.data!=='object')throw Error('RATEPICK 개인 백업 파일이 아닙니다.');
    const out={};
    for(const kind of ['regular','dc','irp','loans']){
      const a=payload.data[kind];if(!Array.isArray(a)||a.length>500)throw Error('상품 목록 형식 또는 수량 오류');out[kind]=a.map(h=>cleanHolding(h,kind));
    }
    const f=payload.data.favorites;if(!Array.isArray(f)||f.length>10000||f.some(x=>typeof x!=='string'||x.length>256))throw Error('관심 상품 형식 오류');out.favorites=f;
    out.dark=payload.data.dark===true;out.extraTheme=payload.data.extraTheme==='dark'?'dark':'light';return out;
  }
  return {year,day,num,loanMetric,refinance,keys,cleanHolding,cleanBackup};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=RP3;
if(typeof document!=='undefined')(()=>{
  const $3=id=>document.getElementById(id),keys=RP3.keys;
  const rd=(k,f)=>{try{const v=localStorage.getItem(k);return v===null?f:JSON.parse(v)}catch{return f}};
  function put(k,v){try{localStorage.setItem(k,JSON.stringify(v));return true}catch{return false}}
  function list(kind){const raw=rd(keys[kind],[]);if(!Array.isArray(raw))return [];return raw.slice(0,500).flatMap(h=>{try{return [RP3.cleanHolding(h,kind)]}catch{return []}})}
  const holdings={loans:list('loans'),irp:list('irp')};
  const label={loans:'대출',irp:'IRP'};
  const E=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
  const f=(n,d=0)=>Math.abs(n).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d});
  const money=(n,d=0,signed=false)=>(n<0?'−':signed&&n>0?'+':'')+'₩'+f(n,d);
  const cost=(n,d=4)=>'−₩'+f(n,d);
  const set=(id,value)=>{const el=$3(id);if(el&&el.textContent!==value)el.textContent=value;};
  function localDate(d){return rpLocal(d)}
  function sign(id,value,d=4,suffix=''){
    set(id,money(value,d,true)+suffix);const el=$3(id);if(el){el.classList.toggle('rp3-negative',value<0);el.classList.toggle('rp3-zero',value===0);}
  }
  function save(kind){if(!put(keys[kind],holdings[kind]))set('rp3BackupStatus','브라우저 저장 공간 부족 또는 저장 차단: 새로고침 전에 개인 백업을 받으세요.');}
  function add(kind){if(holdings[kind].length>=500){alert('최대 500개까지 등록할 수 있습니다.');return;}
    const now=new Date(), start=localDate(now);const h={type:kind==='loans'?'loan':'irp',name:kind==='loans'?'내 대출':'내 IRP 상품',amount:'',rate:'',start};
    if(kind==='irp'){h.end=localDate(rpMonth(now,12));h.method='simple';h.demo=false;}
    holdings[kind].push(h);save(kind);render(kind);tick();$3('rp3'+(kind==='loans'?'Loan':'Irp')+'Rows').querySelector('.rp3-holding:last-child input[data-field="name"]')?.focus();
  }
  function render(kind){const box=$3(kind==='loans'?'rp3LoanRows':'rp3IrpRows');
    const field=(i,h,key,title,type,attrs='')=>`<label>${title}<input type="${type}" data-idx="${i}" data-field="${key}" value="${E(h[key])}" ${attrs}></label>`;
    box.innerHTML=holdings[kind].length?holdings[kind].map((h,i)=>`<article class="rp3-holding"><div class="rp3-holdinghead"><div><b>${label[kind]} ${i+1}</b> <span class="minor" id="rp3-${kind}-${i}-status">입력 확인</span></div><button type="button" class="btn" data-delete="${i}" aria-label="${label[kind]} ${i+1} 삭제">삭제</button></div><div class="rp3-fields">${field(i,h,'name',kind==='loans'?'대출명 / 금융기관':'상품명 / 금융기관','text','maxlength="100"')}${field(i,h,'amount',kind==='loans'?'현재 남은 원금 (원)':'보유 원금 (원)','number','min="0" max="1000000000000" step="1"')}${field(i,h,'rate','실제 연 약정금리 (%)','number','min="0" max="100" step="0.001"')}${field(i,h,'start',kind==='loans'?'이자 계산 기준일':'가입일','datetime-local')}${kind==='irp'?field(i,h,'end','만기일','datetime-local'):''}</div><div class="rp3-holdingfoot"><b id="rp3-${kind}-${i}-total">—</b><span id="rp3-${kind}-${i}-speed">—</span></div></article>`).join(''):`<div class="rp3-empty">등록한 ${label[kind]}이 없습니다. 위 등록 버튼을 눌러 실제 보유 상품을 추가하세요.</div>`;
    box.oninput=e=>{const k=e.target.dataset.field,i=Number(e.target.dataset.idx),h=holdings[kind][i];if(!h||!['name','amount','rate','start','end'].includes(k))return;h[k]=e.target.value;save(kind);tick();};
    box.onclick=e=>{const b=e.target.closest('[data-delete]');if(!b)return;const i=Number(b.dataset.delete);if(!holdings[kind][i]||!confirm(label[kind]+' '+(i+1)+'번을 삭제할까요?'))return;holdings[kind].splice(i,1);save(kind);render(kind);tick();};
  }
  function tick(){
    const now=Date.now(), midnight=new Date(now);midnight.setHours(0,0,0,0);const m0=midnight.getTime();
    let total=0,income=0,velocity=0,valid=0,invalid=0,demos=0,irpTotal=0,irpEarned=0,irpSpeed=0,debt=0,expense=0,loanSpeed=0,loanAccrued=0,loanCount=0;
    // Use existing deposit/saving/DC contractual models; today's amount is accrued difference, not extrapolated speed.
    for(const [kind,items] of Object.entries({...rpHold,irp:holdings.irp})){
      items.forEach((h,i)=>{
        const m=rpMetrics(h,now),prefix=`rp3-${kind}-${i}-`;
        if(!m){invalid++;if(kind==='irp'){set(prefix+'status','입력 확인 필요');set(prefix+'total','—');set(prefix+'speed','—');}return;}
        const before=rpMetrics(h,m0),today=Math.max(0,m.earned-(before?.earned||0));
        total+=m.total;income+=today;velocity+=m.velocity;valid++;if(h.demo)demos++;
        if(kind==='irp'){irpTotal+=m.total;irpEarned+=m.earned;irpSpeed+=m.velocity;set(prefix+'status',m.status);set(prefix+'total','예상액 '+money(m.total,4));set(prefix+'speed',money(m.velocity,5,true)+' / 초');}
      });
    }
    holdings.loans.forEach((h,i)=>{
      const m=RP3.loanMetric(h,now,m0),prefix=`rp3-loans-${i}-`;
      if(!m){invalid++;set(prefix+'status','잔액·금리·기준일 확인 필요');set(prefix+'total','—');set(prefix+'speed','—');return;}
      loanCount++;debt+=m.balance;expense+=m.today;loanSpeed+=m.speed;loanAccrued+=m.accrued;
      set(prefix+'status','단리 추정 · 현재 잔액 고정');set(prefix+'total','누적 비용 '+cost(m.accrued));set(prefix+'speed',cost(m.speed,5)+' / 초');
    });
    const net=income-expense, speed=velocity-loanSpeed;
    sign('rp3NetToday',net);sign('rp3NetSecond',speed,5,' / 초');sign('rp3NetDay',speed*RP3.day,2,' / 일');sign('rp3NetYear',speed*RP3.year,0);
    set('rp3NetWorth',money(total-debt));set('rp3NetWorthDesc','예상 금융자산 '+money(total)+' − 대출 '+money(debt));
    set('rp3IncomeToday',money(income,4,true));set('rp3IncomeSpeed',money(velocity,5,true)+' / 초');set('rp3IncomePrincipal','현재 예상 금융자산 '+money(total));
    set('rp3CostToday',cost(expense));set('rp3CostSpeed',cost(loanSpeed,5)+' / 초');set('rp3DebtPrincipal','현재 대출잔액 '+money(debt));
    const sum=velocity+loanSpeed,share=sum?velocity/sum*100:0,out=sum?100-share:0;
    $3('rp3InBar').style.width=share+'%';$3('rp3OutBar').style.width=out+'%';set('rp3InShare',f(share,1)+'%');set('rp3OutShare',f(out,1)+'%');
    set('rp3LoanBalance',money(debt));set('rp3LoanAccrued',cost(loanAccrued));set('rp3LoanDay',cost(loanSpeed*RP3.day,2));
    set('rp3IrpBalance',money(irpTotal));set('rp3IrpEarned',money(irpEarned,4,true));set('rp3IrpDay',money(irpSpeed*RP3.day,2,true));
    set('rp3State',`계산 대상 자산 ${valid}개 · 대출 ${loanCount}개${demos?' · 예시 '+demos+'개 포함':''}${invalid?' · 미완료 '+invalid+'개 제외':''} · 실제 계좌 미연동`);
    set('rp3Clock','PC 시각 '+new Date(now).toLocaleString('ko-KR',{hour12:false}));
    return {debt,loanSpeed};
  }
  function compare(){const r=RP3.refinance($3('rp3RefBalance').value,$3('rp3RefOld').value,$3('rp3RefNew').value);for(const [id,k] of [['rp3RefDay','day'],['rp3RefMonth','month'],['rp3RefYear','annual']]){set(id,r?money(r[k],0,true):'—');$3(id).classList.toggle('rp3-loss',!!r&&r[k]<0);}}
  function backupData(){return {regular:[...rpHold.deposit,...rpHold.saving],dc:rpHold.dc,irp:holdings.irp,loans:holdings.loans,favorites:[...favorites],dark:document.body.classList.contains('dark'),extraTheme:(()=>{try{return localStorage.getItem(keys.extraTheme)==='dark'?'dark':'light'}catch{return 'light'}})()};}
  function download(){try{const payload={format:'RATEPICK-local-backup',version:1,exported_at:new Date().toISOString(),data:backupData()},blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='RATEPICK-private-backup-'+new Date().toISOString().slice(0,10)+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);set('rp3BackupStatus','개인 백업 파일 다운로드를 요청했습니다. 안전한 장소에 보관하세요.');}catch{set('rp3BackupStatus','백업 생성 실패. 브라우저 설정을 확인하세요.');}}
  async function restore(file){if(!file)return;try{
    if(file.size>5*1024*1024)throw Error('파일 크기 제한 5MB');const clean=RP3.cleanBackup(JSON.parse(await file.text()));
    if(!confirm(`개인 백업을 복원할까요? 현재 이 브라우저의 보유상품·대출·즐겨찾기 및 테마 설정을 덮어씁니다.\n예·적금 ${clean.regular.length}개 / DC ${clean.dc.length}개 / IRP ${clean.irp.length}개 / 대출 ${clean.loans.length}개`))return;
    const previous=new Map();for(const k of Object.values(keys))previous.set(k,localStorage.getItem(k));
    try{for(const [kind,k] of Object.entries(keys)){if(kind==='extraTheme')localStorage.setItem(k,clean[kind]);else localStorage.setItem(k,JSON.stringify(clean[kind]));}}catch(e){for(const [k,v] of previous)try{if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v)}catch{}throw Error('브라우저 저장 실패. 원래 데이터를 복원하려고 시도했습니다.');}
    location.reload();
  }catch(e){set('rp3BackupStatus','복원 실패: '+String(e.message||'파일 형식 확인'));}finally{$3('rp3File').value='';}}
  $3('rp3AddLoan').onclick=()=>add('loans');$3('rp3AddIrp').onclick=()=>add('irp');
  for(const id of ['rp3RefBalance','rp3RefOld','rp3RefNew'])$3(id).oninput=compare;
  $3('rp3UseDebt').onclick=()=>{const m=tick();$3('rp3RefBalance').value=m.debt;$3('rp3RefOld').value=m.debt?(m.loanSpeed*RP3.year/m.debt*100).toFixed(4):'';compare();};
  $3('rp3Export').onclick=download;$3('rp3Import').onclick=()=>$3('rp3File').click();$3('rp3File').onchange=e=>restore(e.target.files?.[0]);
  render('loans');render('irp');tick();compare();setInterval(tick,100);
  if(location.hash==='#rp3Loans'||location.hash==='#rp3Irp')requestAnimationFrame(()=>document.querySelector(location.hash)?.scrollIntoView({block:'start'}));
})();
