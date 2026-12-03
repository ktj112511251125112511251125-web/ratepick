/* RATEPICK 3.8: contract-based loan schedule, local-only LIVE and personal backup. */
'use strict';
const RP3 = (() => {
  const year=365*86400, day=86400, maxAmount=1e12;
  const num=(v,min,max)=> (v!==null && v!==undefined && String(v).trim()!=='' && Number.isFinite(+v) && +v>=min && +v<=max)?+v:null;
  const time=v=>typeof v==='string'&&v.length<=32?new Date(v).getTime():NaN;
  // Contract model: calendar monthly installments, nominal rate/12, no fees.
  // Dates are local calendar dates; first installment defaults to one calendar month later.
  const methods=['equal','principal','bullet'];
  const int=(v,min,max)=>{const n=num(v,min,max);return n!==null&&Number.isInteger(n)?n:null};
  const optional=v=>v===undefined||v===null||String(v).trim()==='';
  function calendar(v){
    const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v??''));if(!m)return null;
    const y=+m[1],mo=+m[2],d=+m[3];if(y<1900||y>2200)return null;
    const x=new Date(y,mo-1,d);return x.getFullYear()===y&&x.getMonth()===mo-1&&x.getDate()===d?x:null;
  }
  function monthDate(d,n,day=d.getDate()){const y=d.getFullYear(),m=d.getMonth()+n;return new Date(y,m,Math.min(day,new Date(y,m+1,0).getDate()));}
  const dateText=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  function monthlyPayment(p,r,n){if(p===0)return 0;if(r===0)return p/n;return p*r/(-Math.expm1(-n*Math.log1p(r)));}
  function buildPlan(h){
    const principal=num(h.amount,1,maxAmount),rate=num(h.rate,0,100),n=int(h.term,1,600),method=h.method;
    const start=calendar(h.start),grace=optional(h.grace)?0:int(h.grace,0,599);
    if(principal===null||rate===null||n===null||!start||!methods.includes(method)||grace===null||grace>=n)return null;
    const first=optional(h.firstDue)?monthDate(start,1):calendar(h.firstDue);
    if(!first||first<=start)return null;
    const anchor=optional(h.firstDue)?start.getDate():first.getDate(),maturity=monthDate(first,n-1,anchor),r=rate/1200;
    const usePayment=method==='equal'&&!optional(h.payment);
    const overridePay=usePayment?num(h.payment,0.01,maxAmount):null;
    if(usePayment&&overridePay===null)return null;
    const hasCorrection=!optional(h.correctBalance)||!optional(h.correctRound);
    const correction=hasCorrection?num(h.correctBalance,0,maxAmount):null,round=hasCorrection?int(h.correctRound,0,n-1):null;
    if(hasCorrection&&(correction===null||round===null))return null;
    let bal=principal,paidTotal=0,interestTotal=0,adjustment=0;
    let fixedPay=method==='equal'?monthlyPayment(principal,r,n-grace):0, fixedPrincipal=principal/(n-grace);
    function adjust(at){if(!hasCorrection||at!==round)return 0;const delta=bal-correction;adjustment+=delta;bal=correction;const remain=n-Math.max(at,grace);fixedPay=monthlyPayment(bal,r,remain);fixedPrincipal=bal/remain;return delta;}
    const initialDelta=adjust(0);const opening=bal;
    const rows=[];let prev=start.getTime();
    for(let k=1;k<=n;k++){
      const due=monthDate(first,k-1,anchor).getTime();if(due<=prev)return null;
      const before=bal,interest=before*r;let repay=0;
      if(k===n)repay=before;
      else if(k>grace&&method==='principal')repay=Math.min(before,fixedPrincipal);
      else if(k>grace&&method==='equal'){
        const payment=usePayment?overridePay:fixedPay;
        if(before>0&&payment<=interest)return null;repay=Math.min(before,Math.max(0,payment-interest));
      }
      // Last installment closes numerical residue, including any contractual balloon.
      bal=Math.max(0,before-repay);paidTotal+=repay;interestTotal+=interest;
      const delta=adjust(k);rows.push({k,due,from:prev,before,principal:repay,interest,payment:repay+interest,balance:bal,adjustment:delta,interestTotal,paidTotal});prev=due;
    }
    return {principal,rate,n,method,start:start.getTime(),first:first.getTime(),maturity:maturity.getTime(),opening,initialDelta,rows,totalInterest:interestTotal,adjustment,hasCorrection,round};
  }
  const planCache=new WeakMap();
  function getPlan(h){const key=JSON.stringify([h.amount,h.rate,h.start,h.term,h.method,h.grace,h.firstDue,h.payment,h.correctRound,h.correctBalance]);let c=planCache.get(h);if(!c||c.key!==key){c={key,plan:buildPlan(h)};planCache.set(h,c);}return c.plan;}
  function contractState(plan,at){
    if(at<plan.start)return {paid:0,balance:plan.opening,accrued:0,speed:0,paidInterest:0,next:null};
    let lo=0,hi=plan.rows.length;while(lo<hi){const mid=(lo+hi)>>1;if(plan.rows[mid].due<=at)lo=mid+1;else hi=mid;}
    const paid=lo,last=paid?plan.rows[paid-1]:null,next=plan.rows[paid]||null,paidInterest=last?.interestTotal||0;
    const fraction=next?Math.max(0,Math.min(1,(at-next.from)/(next.due-next.from))):0;
    return {paid,balance:last?last.balance:plan.opening,accrued:paidInterest+(next?next.interest*fraction:0),speed:next?next.interest*1000/(next.due-next.from):0,paidInterest,next};
  }
  function loanMetric(h,now,midnight){
    if(h.mode==='contract'){
      const plan=getPlan(h);if(!plan||now<plan.start)return null;
      const state=contractState(plan,now);if(plan.hasCorrection&&plan.round>state.paid)return null;
      return {...state,today:Math.max(0,state.accrued-contractState(plan,midnight).accrued),plan,remainingInterest:Math.max(0,plan.totalInterest-state.paidInterest),contract:true};
    }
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
    if(type==='loan'&&h.mode==='contract'){
      o.mode='contract';o.method=methods.includes(h.method)?h.method:'equal';o.rateType=h.rateType==='variable'?'variable':'fixed';
      for(const k of ['term','grace','firstDue','payment','correctRound','correctBalance'])o[k]=cap(h[k],32);
      for(const [k,lo,hi] of [['term',1,600],['grace',0,599],['correctRound',0,599]])if(o[k]!==''&&int(o[k],lo,hi)===null)throw Error('상환기간/회차 범위 오류');
      for(const [k,lo] of [['payment',0.01],['correctBalance',0]])if(o[k]!==''&&num(o[k],lo,maxAmount)===null)throw Error('상환 보정값 범위 오류');
      if(o.start!==''&&!calendar(o.start)||o.firstDue!==''&&!calendar(o.firstDue))throw Error('대출일 형식 오류');
    }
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
  return {year,day,num,loanMetric,refinance,keys,cleanHolding,cleanBackup,buildPlan,contractState,dateText,monthlyPayment};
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
    if(kind==='loans')Object.assign(h,{mode:'contract',start:'',term:'',method:'equal',grace:'0',firstDue:'',rateType:'fixed',payment:'',correctRound:'',correctBalance:''});
    if(kind==='irp'){h.end=localDate(rpMonth(now,12));h.method='simple';h.demo=false;}
    holdings[kind].push(h);save(kind);render(kind);tick();$3('rp3'+(kind==='loans'?'Loan':'Irp')+'Rows').querySelector('.rp3-holding:last-child input[data-field="name"]')?.focus();
  }
  const planViews=new Map();
  const loanFields=['name','amount','rate','start','term','method','grace','firstDue','rateType','payment','correctRound','correctBalance'];
  function contractCard(h,i,field){
    const prefix=`rp3-loans-${i}-`;
    const sel=(k,title,opts)=>`<label>${title}<select data-idx="${i}" data-field="${k}">${opts.map(([v,t])=>`<option value="${v}" ${h[k]===v?'selected':''}>${t}</option>`).join('')}</select></label>`;
    const metric=(title,key,cls='')=>`<div><small>${title}</small><strong class="${cls}" id="${prefix+key}">—</strong></div>`;
    return `<article class="rp3-holding rp38-contract" data-loan-card="${i}">
      <div class="rp3-holdinghead"><div><span class="rp38-kicker">LOAN ${String(i+1).padStart(2,'0')} / CONTRACT</span><b>대출 약정정보</b> <span class="minor" id="${prefix}status">입력 확인</span></div><button type="button" class="btn" data-delete="${i}" aria-label="대출 ${i+1} 삭제">삭제</button></div>
      <div class="rp3-fields rp38-fields">${field(i,h,'name','금융기관 / 대출명','text','maxlength="100"')}${field(i,h,'amount','최초 대출원금 (원)','number','min="1" max="1000000000000" step="1" placeholder="최초 실행금액"')}${field(i,h,'rate','연 약정금리 (%)','number','min="0" max="100" step="0.001" placeholder="금리 입력"')}${field(i,h,'start','대출 실행일','date')}${field(i,h,'term','총 약정기간 (개월)','number','min="1" max="600" step="1" placeholder="30년 = 360개월"')}${sel('method','상환 방식',[['equal','원리금균등상환'],['principal','원금균등상환'],['bullet','만기일시상환']])}${field(i,h,'firstDue','첫 상환일 (선택)','date')}${field(i,h,'grace','거치기간 (개월, 총 기간에 포함)','number','min="0" max="599" step="1"')}${sel('rateType','금리 유형',[['fixed','고정금리'],['variable','변동금리 (현재 금리 기준)']])}</div>
      <div class="rp38-hint">첫 상환일을 비워두면 실행일 1개월 후로 계산합니다. 매월 같은 상환일(없는 날짜는 말일)을 사용합니다.</div>
      <details class="rp38-adjust"><summary>실제 계약과 차이가 있을 때 · 선택 보정</summary><p class="rp3-note">정상 상환 일정으로 먼저 계산합니다. 중도상환·금리 변경 등의 경우 실제 잔액과 마지막 상환 회차를 함께 입력하면 그 회차 이후를 다시 계산합니다. 과거 이자는 실제 납부내역이 아닌 추정입니다.</p><div class="rp3-fields rp38-fields">${field(i,h,'payment','실제 월 원리금 (원, 원리금균등만)','number','min="1" max="1000000000000" step="1" placeholder="비우면 자동 계산"')}${field(i,h,'correctRound','잔액 보정 기준 회차 (0 = 실행 직후)','number','min="0" max="599" step="1"')}${field(i,h,'correctBalance','해당 회차 직후 실제 잔액 (원)','number','min="0" max="1000000000000" step="1"')}</div><p class="rp3-note">보정값 두 항목은 같이 입력하세요. 변동금리의 과거 변경 이력, 수수료, 연체 및 실제 상환 여부는 자동 조회하지 않습니다.</p></details>
      <div class="rp38-dashboard"><div class="rp38-main"><div><span class="rp38-kicker">OUTSTANDING PRINCIPAL</span><small>현재 예상 대출원금</small><strong id="${prefix}balance">—</strong><div class="rp38-progress"><i id="${prefix}progress"></i></div><div class="rp38-progress-label"><span id="${prefix}progressText">계약정보 입력 후 계산</span><span id="${prefix}rounds">—</span></div></div><div class="rp38-next"><span class="rp38-kicker">NEXT PAYMENT</span><small>다음 원리금 납부액</small><strong id="${prefix}nextPayment">—</strong><small id="${prefix}nextDate">—</small><div class="rp38-split"><i id="${prefix}principalBar"></i><i id="${prefix}interestBar"></i></div><div class="rp38-progress-label"><span id="${prefix}nextPrincipal">원금 —</span><span id="${prefix}nextInterest">이자 —</span></div></div></div>
      <div class="rp38-metrics">${metric('누적 추정 이자 · LIVE','total','rp38-red')}${metric('현재 하루 예상 이자','speed','rp38-red')}${metric('경과 회차 이자 (예정)','paidInterest')}${metric('남은 예정 이자 (미납 회차)','remainingInterest')}${metric('전체 약정기간 예상 이자','allInterest')}${metric('만기 예정일','maturity')}</div></div>
      <details class="rp38-schedule" data-schedule="${i}"><summary>대출 상환 예정표 · 잔액 변화 그래프</summary><div id="${prefix}chart"></div><div class="rp38-table-wrap" id="${prefix}scheduleTable">약정정보를 입력하세요.</div><button type="button" class="btn" data-csv="${i}">↓ 상환 예정표 CSV 저장</button></details>
    </article>`;
  }
  function renderSchedule(i,m){
    const prefix=`rp3-loans-${i}-`,el=$3(prefix+'scheduleTable'),chart=$3(prefix+'chart');if(!el||!chart)return;
    if(!m?.contract){el.textContent='약정정보와 선택 보정값을 확인하세요.';chart.innerHTML='';planViews.delete(i);return;}
    const p=m.plan,prior=planViews.get(i);if(prior?.plan===p&&prior.paid===m.paid)return;planViews.set(i,{plan:p,paid:m.paid});
    const d=t=>RP3.dateText(new Date(t)), fmt=x=>money(x), max=Math.max(p.principal,p.opening,...p.rows.map(r=>r.balance),1);
    const points=[p.opening,...p.rows.map(r=>r.balance)].map((b,k)=>`${(12+k/p.n*496).toFixed(2)},${(90-b/max*72).toFixed(2)}`).join(' ');
    chart.innerHTML=`<div class="rp38-chart-label"><b>예상 잔액 추이</b><span>${fmt(p.principal)} → ${fmt(p.rows.at(-1).balance)}</span></div><svg class="rp38-chart" viewBox="0 0 520 106" role="img" aria-label="대출 잔액 상환 예정 추이"><path d="M12 18H508 M12 54H508 M12 90H508" stroke="currentColor" stroke-opacity=".13" fill="none"/><polygon points="12,90 ${points} 508,90" fill="#1aa88b" opacity=".12"/><polyline points="${points}" stroke="#1aa88b" fill="none" stroke-width="2.5" stroke-linejoin="round"/><line x1="${12+m.paid/p.n*496}" x2="${12+m.paid/p.n*496}" y1="8" y2="90" stroke="#e26b78" stroke-dasharray="4 3"/></svg><div class="rp38-chart-label"><span>${d(p.start)}</span><span>현재 예정 회차 ${m.paid}/${p.n}</span><span>${d(p.maturity)}</span></div>`;
    el.innerHTML=`<table class="rp38-table"><thead><tr><th>회차 / 상태</th><th>상환 예정일</th><th>원리금</th><th>원금</th><th>이자</th><th>잔액 보정*</th><th>상환 후 잔액</th></tr></thead><tbody>${p.rows.map(r=>`<tr class="${r.k===m.paid+1?'rp38-next-row':''}"><td>${r.k} / ${r.k<=m.paid?'경과':r.k===m.paid+1?'다음':'예정'}</td><td>${d(r.due)}</td><td>${fmt(r.payment)}</td><td>${fmt(r.principal)}</td><td class="rp3-cost">${fmt(r.interest)}</td><td>${r.adjustment?money(-r.adjustment,0,true):'—'}</td><td>${fmt(r.balance)}</td></tr>`).join('')}</tbody></table><p class="rp3-note">* 보정액은 예정 원리금과 별개로 실제 입력 잔액에 맞춘 차이입니다. 경과 회차는 정상 납부를 가정하며 실제 납부 확인이 아닙니다.</p>`;
  }
  function downloadSchedule(i){const h=holdings.loans[i],m=h&&RP3.loanMetric(h,Date.now(),Date.now());if(!m?.contract){alert('먼저 유효한 대출 약정정보를 입력하세요.');return;}
    const lines=['회차,상환예정일,원리금(원),원금(원),이자(원),잔액보정(원),상환후잔액(원)',...m.plan.rows.map(r=>[r.k,RP3.dateText(new Date(r.due)),...([r.payment,r.principal,r.interest,-r.adjustment,r.balance].map(Math.round))].join(','))];const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=`RATEPICK-loan-${i+1}-schedule.csv`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function updateContract(h,i,m){const prefix=`rp3-loans-${i}-`,v=(k,x)=>set(prefix+k,x),bar=(k,x)=>{const el=$3(prefix+k);if(el)el.style.width=x+'%';};
    if(!m){v('status','계약조건 또는 보정값 확인 필요');for(const k of ['balance','nextPayment','nextDate','nextPrincipal','nextInterest','paidInterest','remainingInterest','allInterest','maturity','total','speed','rounds'])v(k,'—');v('progressText','계약정보 입력 후 계산');for(const k of ['progress','principalBar','interestBar'])bar(k,0);return;}
    const p=m.plan,next=m.next,rawPct=(1-m.balance/p.principal)*100,pct=Math.min(100,Math.max(0,rawPct));
    v('status',m.balance===0?'예정 원금 상환 완료':`정상 상환 가정${h.rateType==='variable'?' · 현재 금리 적용':''}${p.hasCorrection?' · 잔액 보정':''}`);
    v('balance',money(m.balance));bar('progress',pct);v('progressText',`최초 원금 대비 ${Math.abs(rawPct).toFixed(2)}% ${rawPct<0?'증가':'감소'}`);v('rounds',`${m.paid} / ${p.n}회 경과`);
    v('nextPayment',next&&m.balance>0?money(next.payment):'상환 종료');v('nextDate',next&&m.balance>0?RP3.dateText(new Date(next.due))+' 예정':'예정 완납');v('nextPrincipal',next?'원금 '+money(next.principal):'원금 —');v('nextInterest',next?'이자 '+money(next.interest):'이자 —');bar('principalBar',next?.payment?next.principal/next.payment*100:0);bar('interestBar',next?.payment?next.interest/next.payment*100:0);
    v('paidInterest',money(m.paidInterest));v('remainingInterest',money(m.remainingInterest));v('allInterest',money(p.totalInterest));v('maturity',RP3.dateText(new Date(p.maturity)));v('total',cost(m.accrued));v('speed',cost(m.speed*RP3.day,2)+' / 일');
  }
  function render(kind){const box=$3(kind==='loans'?'rp3LoanRows':'rp3IrpRows');
    const field=(i,h,key,title,type,attrs='')=>`<label>${title}<input type="${type}" data-idx="${i}" data-field="${key}" value="${E(h[key])}" ${attrs}></label>`;
    if(kind==='loans')planViews.clear();
    box.innerHTML=holdings[kind].length?holdings[kind].map((h,i)=>kind==='loans'&&h.mode==='contract'?contractCard(h,i,field):`<article class="rp3-holding"><div class="rp3-holdinghead"><div><b>${label[kind]} ${i+1}</b> <span class="minor" id="rp3-${kind}-${i}-status">입력 확인</span></div><button type="button" class="btn" data-delete="${i}" aria-label="${label[kind]} ${i+1} 삭제">삭제</button></div>${kind==='loans'?`<div class="rp38-hint">기존 잔액 입력 방식 · 상환 자동계산 없음 <button type="button" class="btn" data-convert="${i}">약정정보 방식으로 변경</button></div>`:''}<div class="rp3-fields">${field(i,h,'name',kind==='loans'?'대출명 / 금융기관':'상품명 / 금융기관','text','maxlength="100"')}${field(i,h,'amount',kind==='loans'?'현재 남은 원금 (원)':'보유 원금 (원)','number','min="0" max="1000000000000" step="1"')}${field(i,h,'rate','실제 연 약정금리 (%)','number','min="0" max="100" step="0.001"')}${field(i,h,'start',kind==='loans'?'이자 계산 기준일':'가입일','datetime-local')}${kind==='irp'?field(i,h,'end','만기일','datetime-local'):''}</div><div class="rp3-holdingfoot"><b id="rp3-${kind}-${i}-total">—</b><span id="rp3-${kind}-${i}-speed">—</span></div></article>`).join(''):`<div class="rp3-empty">등록한 ${label[kind]}이 없습니다. 위 등록 버튼을 눌러 실제 보유 상품을 추가하세요.</div>`;
    box.oninput=e=>{const k=e.target.dataset.field,i=Number(e.target.dataset.idx),h=holdings[kind][i];if(!h||!(kind==='loans'?loanFields:['name','amount','rate','start','end']).includes(k))return;h[k]=e.target.value;save(kind);tick();if(kind==='loans'&&h.mode==='contract'&&box.querySelector(`details[data-schedule="${i}"]`)?.open)renderSchedule(i,RP3.loanMetric(h,Date.now(),Date.now()));};
    box.onclick=e=>{const convert=e.target.closest('[data-convert]'),csv=e.target.closest('[data-csv]');if(kind==='loans'&&csv){downloadSchedule(Number(csv.dataset.csv));return;}if(kind==='loans'&&convert){const i=Number(convert.dataset.convert),h=holdings.loans[i];if(!h||!confirm('기존 잔액·기준일 대신 최초 대출원금과 실행일을 입력해야 합니다. 변경할까요? 먼저 개인 백업을 권장합니다.'))return;Object.assign(h,{mode:'contract',amount:'',start:'',term:'',method:'equal',grace:'0',firstDue:'',rateType:'fixed',payment:'',correctRound:'',correctBalance:''});save(kind);render(kind);tick();return;}const b=e.target.closest('[data-delete]');if(!b)return;const i=Number(b.dataset.delete);if(!holdings[kind][i]||!confirm(label[kind]+' '+(i+1)+'번을 삭제할까요?'))return;holdings[kind].splice(i,1);save(kind);render(kind);tick();};
    if(kind==='loans'&&box.querySelectorAll)for(const el of box.querySelectorAll('details[data-schedule]'))el.ontoggle=()=>{if(el.open){const i=Number(el.dataset.schedule);renderSchedule(i,RP3.loanMetric(holdings.loans[i],Date.now(),Date.now()));}};
  }
  function tick(){
    const now=Date.now(), midnight=new Date(now);midnight.setHours(0,0,0,0);const m0=midnight.getTime();
    let total=0,income=0,velocity=0,valid=0,invalid=0,demos=0,irpTotal=0,irpEarned=0,irpSpeed=0,debt=0,expense=0,loanSpeed=0,loanAccrued=0,loanCount=0,contractCount=0,legacyCount=0,nextPayments=0,remainingTotal=0,weightedRates=0;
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
      if(h.mode==='contract')updateContract(h,i,m);
      if(!m){invalid++;if(h.mode!=='contract'){set(prefix+'status','잔액·금리·기준일 확인 필요');set(prefix+'total','—');set(prefix+'speed','—');}return;}
      loanCount++;debt+=m.balance;expense+=m.today;loanSpeed+=m.speed;loanAccrued+=m.accrued;weightedRates+=m.balance*Number(h.rate);
      if(m.contract){contractCount++;nextPayments+=m.next?.payment||0;remainingTotal+=m.remainingInterest;const b=$3('rp3LoanRows');if(b?.querySelector(`details[data-schedule="${i}"]`)?.open)renderSchedule(i,m);}
      else{legacyCount++;set(prefix+'status','단리 추정 · 현재 잔액 고정');set(prefix+'total','누적 비용 '+cost(m.accrued));set(prefix+'speed',cost(m.speed,5)+' / 초');}
    });
    const net=income-expense, speed=velocity-loanSpeed;
    sign('rp3NetToday',net);sign('rp3NetSecond',speed,5,' / 초');sign('rp3NetDay',speed*RP3.day,2,' / 일');sign('rp3NetYear',speed*RP3.year,0);
    set('rp3NetWorth',money(total-debt));set('rp3NetWorthDesc','예상 금융자산 '+money(total)+' − 대출 '+money(debt));
    set('rp3IncomeToday',money(income,4,true));set('rp3IncomeSpeed',money(velocity,5,true)+' / 초');set('rp3IncomePrincipal','현재 예상 금융자산 '+money(total));
    set('rp3CostToday',cost(expense));set('rp3CostSpeed',cost(loanSpeed,5)+' / 초');set('rp3DebtPrincipal','현재 대출잔액 '+money(debt));
    const sum=velocity+loanSpeed,share=sum?velocity/sum*100:0,out=sum?100-share:0;
    $3('rp3InBar').style.width=share+'%';$3('rp3OutBar').style.width=out+'%';set('rp3InShare',f(share,1)+'%');set('rp3OutShare',f(out,1)+'%');
    set('rp3LoanBalance',money(debt));set('rp3LoanAccrued',cost(loanAccrued));set('rp3LoanDay',cost(loanSpeed*RP3.day,2));
    set('rp38NextTotal',contractCount?money(nextPayments):'—');set('rp38RemainingTotal',contractCount?money(remainingTotal):'—');set('rp38LoanModes',`약정형 ${contractCount}개 · 잔액 입력형 ${legacyCount}개${legacyCount?' (다음 납부액·남은 이자 합계 제외)':''}`);
    set('rp3IrpBalance',money(irpTotal));set('rp3IrpEarned',money(irpEarned,4,true));set('rp3IrpDay',money(irpSpeed*RP3.day,2,true));
    set('rp3State',`계산 대상 자산 ${valid}개 · 대출 ${loanCount}개${demos?' · 예시 '+demos+'개 포함':''}${invalid?' · 미완료 '+invalid+'개 제외':''} · 실제 계좌 미연동`);
    set('rp3Clock','PC 시각 '+new Date(now).toLocaleString('ko-KR',{hour12:false}));
    return {debt,loanSpeed,weightedRates};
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
  $3('rp3UseDebt').onclick=()=>{const m=tick();$3('rp3RefBalance').value=m.debt;$3('rp3RefOld').value=m.debt?(m.weightedRates/m.debt).toFixed(4):'';compare();};
  $3('rp3Export').onclick=download;$3('rp3Import').onclick=()=>$3('rp3File').click();$3('rp3File').onchange=e=>restore(e.target.files?.[0]);
  render('loans');render('irp');tick();compare();setInterval(tick,100);
  if(location.hash==='#rp3Loans'||location.hash==='#rp3Irp')requestAnimationFrame(()=>document.querySelector(location.hash)?.scrollIntoView({block:'start'}));
})();
