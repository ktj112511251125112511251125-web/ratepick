/* RATEPICK 4.2: principal repayment accounting; interest timeline and cumulative net LIVE; partial prepayment history, contract-based loan schedule, local-only LIVE and personal backup. */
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
  const prepayModes=['payment','term'];
  function readPrepays(raw){
    if(raw===undefined||raw===null)return [];
    if(!Array.isArray(raw)||raw.length>100)return null;
    const out=[];
    for(const e of raw){
      if(!e||typeof e!=='object'||Array.isArray(e))return null;
      const date=calendar(e.date),amount=int(e.amount,1,maxAmount);
      if(!date||amount===null||!prepayModes.includes(e.mode))return null;
      out.push({date:dateText(date),at:date.getTime(),amount,mode:e.mode});
    }
    return out.sort((a,b)=>a.at-b.at);
  }
  // Monthly nominal interest is allocated over the actual calendar period.
  // On a scheduled due date, scheduled payment occurs before prepayment.
  // No actual bank transactions, fees or historical variable rates are inferred.
  function prepayPlan(h,base,events){
    if(base.hasCorrection||events.some(e=>e.at<base.start||e.at>=base.maturity||base.method==='bullet'&&e.mode==='term'))return null;
    const {principal,rate,n,method,start,first,maturity}=base,r=rate/1200;
    const grace=optional(h.grace)?0:Number(h.grace),override=method==='equal'&&!optional(h.payment)?Number(h.payment):null;
    let bal=principal,fixedPay=override??monthlyPayment(principal,r,n-grace),fixedPrincipal=principal/(n-grace),pos=0,prev=start,interestTotal=0,paidTotal=0,prepayTotal=0;
    const rows=[],applied=[];
    function apply(e,paid){
      if(e.amount>=bal)return false; // this feature records partial principal repayment only
      bal-=e.amount;prepayTotal+=e.amount;applied.push({...e,balance:bal});
      if(e.mode==='payment'){
        const remain=n-Math.max(paid,grace);
        if(remain<=0)return false;
        fixedPay=monthlyPayment(bal,r,remain);fixedPrincipal=bal/remain;
      }
      return true;
    }
    for(const scheduled of base.rows){
      const {k,due}=scheduled,before=bal,duration=due-prev,segments=[];let cursor=prev,interest=0,extra=0;
      function segment(end){if(end>cursor){const cost=bal*r*(end-cursor)/duration;segments.push({from:cursor,to:end,balance:bal,interest:cost});interest+=cost;cursor=end;}}
      while(pos<events.length&&events[pos].at<due){
        const e=events[pos++];segment(e.at);if(!apply(e,k-1))return null;extra+=e.amount;
      }
      segment(due);
      let repay=0;
      if(k===n)repay=bal;
      else if(k>grace&&method==='principal')repay=Math.min(bal,fixedPrincipal);
      else if(k>grace&&method==='equal'){
        if(bal>0&&fixedPay<=interest){
          // Recast during a period: keep accrued interest due, rather than capitalizing it.
          if(override!==null&&!applied.some(e=>e.mode==='payment'))return null;
          repay=Math.min(bal,Math.max(0,fixedPay-bal*r));
        }else repay=Math.min(bal,Math.max(0,fixedPay-interest));
      }
      bal=Math.max(0,bal-repay);if(bal<1e-7)bal=0;
      paidTotal+=repay;interestTotal+=interest;
      while(pos<events.length&&events[pos].at===due){const e=events[pos++];if(!apply(e,k))return null;extra+=e.amount;}
      rows.push({k,due,from:prev,before,principal:repay,interest,payment:repay+interest,balance:bal,adjustment:0,prepayment:extra,segments,interestTotal,paidTotal,prepayTotal});
      prev=due;
      if(bal===0)break;
    }
    if(pos!==events.length||!rows.length||bal!==0)return null;
    return {...base,rows,maturity:rows.at(-1).due,originalMaturity:maturity,totalInterest:interestTotal,prepayments:applied,prepayTotal,interestSaved:base.totalInterest-interestTotal,monthsSaved:n-rows.length};
  }
  function buildPlan(h){
    const events=readPrepays(h.prepayments);if(!events)return null;
    const base=buildBasePlan(h);if(!base||!events.length)return base;
    return prepayPlan(h,base,events);
  }
  function buildBasePlan(h){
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
  function getPlan(h){const key=JSON.stringify([h.amount,h.rate,h.start,h.term,h.method,h.grace,h.firstDue,h.payment,h.correctRound,h.correctBalance,h.prepayments]);let c=planCache.get(h);if(!c||c.key!==key){c={key,plan:buildPlan(h)};planCache.set(h,c);}return c.plan;}
  function contractState(plan,at){
    if(at<plan.start)return {paid:0,balance:plan.opening,accrued:0,speed:0,paidInterest:0,next:null};
    let lo=0,hi=plan.rows.length;while(lo<hi){const mid=(lo+hi)>>1;if(plan.rows[mid].due<=at)lo=mid+1;else hi=mid;}
    const paid=lo,last=paid?plan.rows[paid-1]:null,next=plan.rows[paid]||null,paidInterest=last?.interestTotal||0;
    const fraction=next?Math.max(0,Math.min(1,(at-next.from)/(next.due-next.from))):0;
    let balance=last?last.balance:plan.opening,periodInterest=next?next.interest*fraction:0,speed=next?next.interest*1000/(next.due-next.from):0;
    if(next?.segments){
      periodInterest=0;speed=0;
      for(const seg of next.segments){
        const duration=seg.to-seg.from;
        if(at>=seg.to)periodInterest+=seg.interest;
        else if(at>=seg.from){balance=seg.balance;periodInterest+=seg.interest*(at-seg.from)/duration;speed=seg.interest*1000/duration;break;}
        else break;
      }
    }
    return {paid,balance,accrued:paidInterest+periodInterest,speed,paidInterest,next};
  }
  // Overdraft ledger: opening USED balance, actual dated draws and repayments.
  // Interest is an estimate on the recorded daily balance (365 days), not a bank statement.
  function readOverdraftEvents(raw){
    if(raw==null)return [];
    if(!Array.isArray(raw)||raw.length>500)return null;
    const events=[];
    for(const e of raw){
      if(!e||typeof e!=='object'||Array.isArray(e))return null;
      const d=calendar(e.date),amount=int(e.amount,1,maxAmount);
      if(!d||amount===null||!['draw','repay'].includes(e.kind))return null;
      events.push({date:dateText(d),at:d.getTime(),kind:e.kind,amount});
    }
    return events.sort((a,b)=>a.at-b.at);
  }
  function overdraftPlan(h){
    const limit=int(h.limit,1,maxAmount),opening=int(h.amount,0,maxAmount),rate=num(h.rate,0,100),start=calendar(h.start),maturity=optional(h.maturity)?null:calendar(h.maturity),events=readOverdraftEvents(h.transactions);
    if(limit===null||opening===null||opening>limit||rate===null||!start||(!optional(h.maturity)&&(!maturity||maturity<start))||!events)return null;
    let balance=opening;const entries=[];
    for(const e of events){
      if(e.at<start.getTime())return null;
      balance+=e.kind==='draw'?e.amount:-e.amount;
      if(balance<0||balance>limit)return null;
      entries.push({...e,balance});
    }
    return {limit,opening,rate,start:start.getTime(),maturity:maturity?.getTime()??null,entries};
  }
  const overdraftCache=new WeakMap();
  function getOverdraftPlan(h){const key=JSON.stringify([h.limit,h.amount,h.rate,h.start,h.maturity,h.transactions]);let c=overdraftCache.get(h);if(!c||c.key!==key){c={key,plan:overdraftPlan(h)};overdraftCache.set(h,c);}return c.plan;}
  function overdraftState(p,at){
    if(at<p.start)return {balance:0,accrued:0,speed:0,drawn:0,repaid:0};
    const factor=p.rate/100/year;let balance=p.opening,accrued=0,prev=p.start,drawn=0,repaid=0;
    for(const e of p.entries){if(e.at>at)break;accrued+=balance*factor*(e.at-prev)/1000;prev=e.at;balance=e.balance;if(e.kind==='draw')drawn+=e.amount;else repaid+=e.amount;}
    accrued+=balance*factor*(at-prev)/1000;
    return {balance,accrued,speed:balance*factor,drawn,repaid};
  }
  // Scheduled principal and dated prepayments are repayments; a balance correction
  // is an unexplained difference, not proof of a cash payment. Never add it twice.
  function repaymentState(plan,state,at){
    const scheduledPrincipal=state.paid?plan.rows[state.paid-1].paidTotal:0;
    const prepaidPrincipal=(plan.prepayments||[]).reduce((sum,e)=>sum+(e.at<=at?e.amount:0),0);
    const correctionDelta=plan.hasCorrection&&plan.round<=state.paid
      ? (plan.round===0?plan.initialDelta:plan.rows[plan.round-1].adjustment) : 0;
    const principalPaid=scheduledPrincipal+prepaidPrincipal;
    return {scheduledPrincipal,prepaidPrincipal,principalPaid,correctionDelta,
      principalReduction:principalPaid+correctionDelta,paidTotal:principalPaid+state.paidInterest};
  }
  function repaymentSummary(metrics){
    const sum={contracts:0,overdrafts:0,unknown:0,corrected:0,principalPaid:0,paidInterest:0,paidTotal:0,principalReduction:0,correctionDelta:0,overdraftRepaid:0};
    for(const m of metrics){
      if(!m){sum.unknown++;continue;}
      if(m.contract){sum.contracts++;if(m.plan.hasCorrection)sum.corrected++;for(const k of ['principalPaid','paidInterest','paidTotal','principalReduction','correctionDelta'])sum[k]+=m[k];}
      else if(m.overdraft){sum.overdrafts++;sum.overdraftRepaid+=m.repaid;}
      else sum.unknown++;
    }
    return sum;
  }
  function loanMetric(h,now,midnight){
    if(h.mode==='overdraft'){
      const p=getOverdraftPlan(h);if(!p||now<p.start||p.entries.some(e=>e.at>now))return null;
      const state=overdraftState(p,now),month=new Date(now);month.setDate(1);month.setHours(0,0,0,0);
      return {...state,overdraft:true,plan:p,available:p.limit-state.balance,today:Math.max(0,state.accrued-overdraftState(p,midnight).accrued),monthInterest:Math.max(0,state.accrued-overdraftState(p,month.getTime()).accrued),expired:p.maturity!==null&&dateText(new Date(now))>dateText(new Date(p.maturity))};
    }
    if(h.mode==='contract'){
      const plan=getPlan(h);if(!plan||now<plan.start)return null;
      const state=contractState(plan,now);if(plan.hasCorrection&&plan.round>state.paid)return null;
      return {...state,...repaymentState(plan,state,now),today:Math.max(0,state.accrued-contractState(plan,midnight).accrued),plan,remainingInterest:Math.max(0,plan.totalInterest-state.paidInterest),contract:true};
    }
    const balance=num(h.amount,0,maxAmount), rate=num(h.rate,0,100), start=time(h.start);
    if(balance===null||rate===null||!Number.isFinite(start)||start>now)return null;
    const speed=balance*rate/100/year;
    return {balance,speed,accrued:speed*(now-start)/1000,today:speed*Math.max(0,now-Math.max(start,midnight))/1000};
  }
  // Today's interest is part of accrued interest, not an additional cost/income.
  // Forecasts cover each registered product's own end date, never a common calendar period.
  function assetTimeline(metric,today){
    const accrued=metric.earned,total=metric.maturityInterest;
    return {today,accrued,future:Number.isFinite(total)?Math.max(0,total-accrued):null};
  }
  function loanTimeline(metric,now){
    let future=null;
    if(metric.contract)future=Math.max(0,metric.plan.totalInterest-metric.accrued);
    else if(metric.overdraft&&metric.plan.maturity!==null&&metric.plan.maturity>=now)
      future=metric.speed*(metric.plan.maturity-now)/1000;
    // Legacy balance-only loans and expired/undated overdrafts have no valid horizon.
    return {today:metric.today,accrued:metric.accrued,future};
  }
  function interestSummary(items){
    const sum={count:items.length,known:0,today:0,accrued:0,future:0,lifetime:0};
    for(const m of items){sum.today+=m.today;sum.accrued+=m.accrued;
      if(Number.isFinite(m.future)&&m.future>=0){sum.known++;sum.future+=m.future;sum.lifetime+=m.accrued+m.future;}}
    return {...sum,future:sum.known||!sum.count?sum.future:null,lifetime:sum.known||!sum.count?sum.lifetime:null,complete:sum.known===sum.count};
  }
  function netTimeline(income,cost){
    const complete=income.complete&&cost.complete;
    return {today:income.today-cost.today,accrued:income.accrued-cost.accrued,
      future:complete?income.future-cost.future:null,lifetime:complete?income.lifetime-cost.lifetime:null,complete};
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
    if(type==='loan'&&h.mode==='overdraft'){
      o.mode='overdraft';o.limit=cap(h.limit,32);o.maturity=cap(h.maturity,32);
      if(o.limit!==''&&int(o.limit,1,maxAmount)===null||o.amount!==''&&int(o.amount,0,maxAmount)===null)throw Error('Invalid overdraft amount');
      if(o.start!==''&&!calendar(o.start)||o.maturity!==''&&!calendar(o.maturity))throw Error('Invalid overdraft date');
      const events=readOverdraftEvents(h.transactions);if(!events)throw Error('Invalid overdraft history');
      o.transactions=events.map(({date,kind,amount})=>({date,kind,amount}));
    }
    if(type==='loan'&&h.mode==='contract'){
      o.mode='contract';o.method=methods.includes(h.method)?h.method:'equal';o.rateType=h.rateType==='variable'?'variable':'fixed';
      for(const k of ['term','grace','firstDue','payment','correctRound','correctBalance'])o[k]=cap(h[k],32);
      for(const [k,lo,hi] of [['term',1,600],['grace',0,599],['correctRound',0,599]])if(o[k]!==''&&int(o[k],lo,hi)===null)throw Error('상환기간/회차 범위 오류');
      for(const [k,lo] of [['payment',0.01],['correctBalance',0]])if(o[k]!==''&&num(o[k],lo,maxAmount)===null)throw Error('상환 보정값 범위 오류');
      if(o.start!==''&&!calendar(o.start)||o.firstDue!==''&&!calendar(o.firstDue))throw Error('대출일 형식 오류');
      if(h.prepayments!==undefined){const events=readPrepays(h.prepayments);if(!events)throw Error('중도상환 이력 형식 오류');o.prepayments=events.map(({date,amount,mode})=>({date,amount,mode}));}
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
  return {year,day,num,loanMetric,refinance,keys,cleanHolding,cleanBackup,buildPlan,contractState,dateText,monthlyPayment,overdraftPlan,overdraftState,assetTimeline,loanTimeline,interestSummary,netTimeline,repaymentState,repaymentSummary};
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
  const cost=(n,d=4)=>(n>0?'−':'')+'₩'+f(n,d);
  const set=(id,value)=>{const el=$3(id);if(el&&el.textContent!==value)el.textContent=value;};
  function localDate(d){return rpLocal(d)}
  function sign(id,value,d=4,suffix=''){
    set(id,money(value,d,true)+suffix);const el=$3(id);if(el){el.classList.toggle('rp3-negative',value<0);el.classList.toggle('rp3-zero',value===0);}
  }
  function save(kind){if(!put(keys[kind],holdings[kind]))set('rp3BackupStatus','브라우저 저장 공간 부족 또는 저장 차단: 새로고침 전에 개인 백업을 받으세요.');}
  function add(kind,mode='contract'){if(holdings[kind].length>=500){alert('최대 500개까지 등록할 수 있습니다.');return;}
    const now=new Date(), start=localDate(now);const h={type:kind==='loans'?'loan':'irp',name:kind==='loans'?'내 대출':'내 IRP 상품',amount:'',rate:'',start};
    if(kind==='loans'&&mode!=='overdraft')Object.assign(h,{mode:'contract',start:'',term:'',method:'equal',grace:'0',firstDue:'',rateType:'fixed',payment:'',correctRound:'',correctBalance:'',prepayments:[]});
    if(kind==='loans'&&mode==='overdraft')Object.assign(h,{mode:'overdraft',name:'마이너스통장',limit:'',amount:'',start:'',maturity:'',transactions:[]});
    if(kind==='irp'){h.end=localDate(rpMonth(now,12));h.method='simple';h.demo=false;}
    holdings[kind].push(h);save(kind);render(kind);tick();$3('rp3'+(kind==='loans'?'Loan':'Irp')+'Rows').querySelector('.rp3-holding:last-child input[data-field="name"]')?.focus();
  }
  const planViews=new Map();
  const loanFields=['name','amount','rate','start','term','method','grace','firstDue','rateType','payment','correctRound','correctBalance','limit','maturity'];
  function overdraftCard(h,i,field){
    const prefix=`rp3-loans-${i}-`,metric=(title,key,cls='')=>`<div><small>${title}</small><strong class="${cls}" id="${prefix+key}">—</strong></div>`;
    const entries=RP3.overdraftPlan(h)?.entries||[];
    return `<article class="rp3-holding rp38-contract rp39-overdraft" data-overdraft-card="${i}">
      <div class="rp3-holdinghead"><div><span class="rp38-kicker">CREDIT LINE ${String(i+1).padStart(2,'0')} / OVERDRAFT</span><b>\uB9C8\uC774\uB108\uC2A4\uD1B5\uC7A5</b> <span class="minor" id="${prefix}status">\uC785\uB825 \uD655\uC778</span></div><button type="button" class="btn" data-delete="${i}">\uC0AD\uC81C</button></div>
      <div class="rp3-fields rp38-fields">${field(i,h,'name','\uAE08\uC735\uAE30\uAD00 / \uB300\uCD9C\uBA85','text','maxlength="100"')}${field(i,h,'limit','\uB300\uCD9C \uD55C\uB3C4 (\uC6D0)','number','min="1" max="1000000000000" step="1" placeholder="\uC57D\uC815 \uD55C\uB3C4"')}${field(i,h,'amount','\uAE30\uC900\uC77C \uC0AC\uC6A9\uC794\uC561 (\uC6D0)','number','min="0" max="1000000000000" step="1" placeholder="\uC2E4\uC81C \uC0AC\uC6A9\uC561"')}${field(i,h,'rate','\uC5F0 \uC57D\uC815\uAE08\uB9AC (%)','number','min="0" max="100" step="0.001"')}${field(i,h,'start','\uC774\uC790 \uACC4\uC0B0 \uAE30\uC900\uC77C','date')}${field(i,h,'maturity','\uB9CC\uAE30\uC77C (\uC120\uD0DD)','date')}</div>
      <p class="rp3-note">\uCD5C\uCD08 \uAC1C\uC124\uC77C\uBD80\uD130 \uAE30\uB85D\uD558\uAC70\uB098, \uC624\uB298 \uB0A8\uC740 \uC0AC\uC6A9\uC794\uC561\uC73C\uB85C \uC2DC\uC791\uD558\uC138\uC694. \uAE30\uC900\uC77C \uC774\uC804 \uC774\uC790\uB294 \uCD94\uC815\uD558\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4.</p>
      <div class="rp38-dashboard rp39-credit-dashboard"><div class="rp38-main"><div><span class="rp38-kicker">USED CREDIT / LIVE</span><small>\uD604\uC7AC \uC0AC\uC6A9 \uC794\uC561</small><strong id="${prefix}balance">—</strong><div class="rp38-progress rp39-util"><i id="${prefix}progress"></i></div><div class="rp38-progress-label"><span id="${prefix}usage">—</span><span id="${prefix}limitText">—</span></div></div><div class="rp38-next"><span class="rp38-kicker">AVAILABLE CREDIT</span><small>\uB0A8\uC740 \uB300\uCD9C \uD55C\uB3C4 (\uCD94\uC815)</small><strong id="${prefix}available">—</strong><small id="${prefix}maturity">—</small></div></div>
      <div class="rp38-metrics">${metric('\uB204\uC801 \uCD94\uC815 \uC774\uC790 \u00B7 LIVE','total','rp38-red')}${metric('\uD604\uC7AC \uD558\uB8E8 \uC774\uC790','speed','rp38-red')}${metric('\uC774\uBC88 \uB2EC \uBC1C\uC0DD \uC774\uC790','month','rp38-red')}${metric('\uC624\uB298 \uBC1C\uC0DD \uC774\uC790','today','rp38-red')}${metric('\uCD94\uAC00 \uC778\uCD9C \uD569\uACC4','drawn')}${metric('누적 원금 상환 (기록 기준)','repaid','rp42-green')}</div></div>
      <section class="rp39-prepay"><div class="rp39-head"><div><span class="rp38-kicker">DRAW & REPAY / HISTORY</span><b>\uC0AC\uC6A9 \u00B7 \uC0C1\uD658 \uC774\uB825</b><p>\uCD94\uAC00 \uC0AC\uC6A9\uD558\uAC70\uB098 \uAC1A\uC558\uC744 \uB54C\uB9C8\uB2E4 \uC774\uB825\uC744 \uCD94\uAC00\uD558\uC138\uC694.</p></div></div>
      <div class="rp39-entry rp3-fields"><label>\uAC70\uB798\uC77C<input type="date" id="${prefix}eventDate" value="${RP3.dateText(new Date())}" max="${RP3.dateText(new Date())}" min="${E(h.start)}"></label><label>\uAC70\uB798 \uC720\uD615<select id="${prefix}eventKind"><option value="draw">\uCD94\uAC00 \uC778\uCD9C (+)</option><option value="repay">\uC0C1\uD658 (−)</option></select></label><label>\uAE08\uC561 (\uC6D0)<input type="number" min="1" max="1000000000000" step="1" id="${prefix}eventAmount" placeholder="\uAC70\uB798 \uAE08\uC561"></label><button type="button" class="btn rp39-add" data-od-add="${i}">+ \uC774\uB825 \uB4F1\uB85D</button></div>
      <div class="rp39-history">${(h.transactions||[]).length?(h.transactions||[]).map((e,j)=>`<div class="rp39-history-row"><span>${E(e.date)}</span><b class="${e.kind==='draw'?'rp3-cost':''}">${e.kind==='draw'?'+':'−'}${money(Number(e.amount))}</b><span>${e.kind==='draw'?'\uC778\uCD9C':'\uC0C1\uD658'} <small>\u00B7 \uC794\uC561 <span id="${prefix}eventBalance${j}">${entries[j]?money(entries[j].balance):'—'}</span></small></span><button type="button" class="btn" data-od-remove="${i}" data-event="${j}">\uC0AD\uC81C</button></div>`).join(''):'<span class="rp3-note">\uB4F1\uB85D\uB41C \uAC70\uB798\uAC00 \uC5C6\uC2B5\uB2C8\uB2E4.</span>'}</div>
      <p class="rp3-note">\uAE30\uB85D\uD55C \uAC70\uB798\uC77C 0\uC2DC\uBD80\uD130 \uC794\uC561\uC744 \uBCC0\uACBD\uD558\uACE0 365\uC77C \uB2E8\uB9AC\uB85C \uCD94\uC815\uD569\uB2C8\uB2E4. \uC774\uC790\uB294 \uD604\uC7AC \uC785\uB825\uD55C \uAE08\uB9AC\uB97C \uC804 \uAE30\uAC04\uC5D0 \uC801\uC6A9\uD569\uB2C8\uB2E4. \uC774\uC790 \uC790\uB3D9 \uCD9C\uAE08\uC774\uB098 \uD55C\uB3C4 \uC5F0\uC7A5\uC740 \uBC18\uC601\uD558\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4.</p></section></article>`;
  }
  function updateOverdraft(h,i,m){
    const prefix=`rp3-loans-${i}-`,v=(k,x)=>set(prefix+k,x),bar=$3(prefix+'progress');
    if(!m){v('status','\uD55C\uB3C4 \u00B7 \uC0AC\uC6A9\uC794\uC561 \u00B7 \uAE30\uC900\uC77C \u00B7 \uAC70\uB798 \uD655\uC778');for(const k of ['balance','available','usage','limitText','maturity','total','speed','month','today','drawn','repaid'])v(k,'—');if(bar)bar.style.width='0%';for(let j=0;j<(h.transactions||[]).length;j++)v('eventBalance'+j,'\u2014');return;}
    const pct=m.balance/m.plan.limit*100;for(let j=0;j<m.plan.entries.length;j++)v('eventBalance'+j,money(m.plan.entries[j].balance));
    v('status',m.expired?'\uB9CC\uAE30 \uACBD\uACFC \u00B7 \uC2E4\uC81C \uC5F0\uC7A5/\uC0C1\uD658 \uD655\uC778':'\uC0AC\uC6A9 \uC794\uC561 \uAE30\uC900 \uCD94\uC815');v('balance',money(m.balance));v('available',m.expired?'\u2014':money(m.available));v('usage',`\uD55C\uB3C4 \uC0AC\uC6A9\uB960 ${pct.toFixed(1)}%`);v('limitText','\uD55C\uB3C4 '+money(m.plan.limit));v('maturity',m.plan.maturity===null?'\uB9CC\uAE30 \uBBF8\uC785\uB825':'\uB9CC\uAE30 '+RP3.dateText(new Date(m.plan.maturity)));if(bar)bar.style.width=pct+'%';v('total',cost(m.accrued));v('speed',cost(m.speed*RP3.day,2)+' / \uC77C');v('month',cost(m.monthInterest,2));v('today',cost(m.today,4));v('drawn',money(m.drawn));v('repaid',money(m.repaid));
  }
  function contractCard(h,i,field){
    const prefix=`rp3-loans-${i}-`;
    const sel=(k,title,opts)=>`<label>${title}<select data-idx="${i}" data-field="${k}">${opts.map(([v,t])=>`<option value="${v}" ${h[k]===v?'selected':''}>${t}</option>`).join('')}</select></label>`;
    const metric=(title,key,cls='')=>`<div><small>${title}</small><strong class="${cls}" id="${prefix+key}">—</strong></div>`;
    return `<article class="rp3-holding rp38-contract" data-loan-card="${i}">
      <div class="rp3-holdinghead"><div><span class="rp38-kicker">LOAN ${String(i+1).padStart(2,'0')} / CONTRACT</span><b>대출 약정정보</b> <span class="minor" id="${prefix}status">입력 확인</span></div><button type="button" class="btn" data-delete="${i}" aria-label="대출 ${i+1} 삭제">삭제</button></div>
      <div class="rp3-fields rp38-fields">${field(i,h,'name','금융기관 / 대출명','text','maxlength="100"')}${field(i,h,'amount','최초 대출원금 (원)','number','min="1" max="1000000000000" step="1" placeholder="최초 실행금액"')}${field(i,h,'rate','연 약정금리 (%)','number','min="0" max="100" step="0.001" placeholder="금리 입력"')}${field(i,h,'start','대출 실행일','date')}${field(i,h,'term','총 약정기간 (개월)','number','min="1" max="600" step="1" placeholder="30년 = 360개월"')}${sel('method','상환 방식',[['equal','원리금균등상환'],['principal','원금균등상환'],['bullet','만기일시상환']])}${field(i,h,'firstDue','첫 상환일 (선택)','date')}${field(i,h,'grace','거치기간 (개월, 총 기간에 포함)','number','min="0" max="599" step="1"')}${sel('rateType','금리 유형',[['fixed','고정금리'],['variable','변동금리 (현재 금리 기준)']])}</div>
      <div class="rp38-hint">첫 상환일을 비워두면 실행일 1개월 후로 계산합니다. 매월 같은 상환일(없는 날짜는 말일)을 사용합니다.</div>
      <details class="rp38-adjust"><summary>실제 계약과 차이가 있을 때 · 선택 보정</summary><p class="rp3-note">정상 상환 일정으로 먼저 계산합니다. 실제 잔액만 알고 있을 때 마지막 상환 회차와 잔액을 입력하면 그 이후를 다시 계산합니다. 중도상환 이력과 동시에 사용할 수 없습니다. 변동금리 이력은 아직 지원하지 않습니다. 입력 금리를 과거에도 동일하게 적용한 추정값입니다. 과거 이자는 실제 납부내역이 아닙니다.</p><div class="rp3-fields rp38-fields">${field(i,h,'payment','실제 월 원리금 (원, 원리금균등만)','number','min="1" max="1000000000000" step="1" placeholder="비우면 자동 계산"')}${field(i,h,'correctRound','잔액 보정 기준 회차 (0 = 실행 직후)','number','min="0" max="599" step="1"')}${field(i,h,'correctBalance','해당 회차 직후 실제 잔액 (원)','number','min="0" max="1000000000000" step="1"')}</div><p class="rp3-note">보정값 두 항목은 같이 입력하세요. 변동금리의 과거 변경 이력, 수수료, 연체 및 실제 상환 여부는 자동 조회하지 않습니다.</p></details>
      <section class="rp39-prepay" aria-label="중도상환 이력"><div class="rp39-head"><div><span class="rp38-kicker">EARLY REPAYMENT / HISTORY</span><b>중도상환 이력</b><p>최초 계약은 그대로 두고 실제 갚은 원금만 추가하세요.</p></div><div class="rp39-total"><small>등록한 중도상환 원금</small><strong id="${prefix}prepayTotal">—</strong></div></div>
      <div class="rp39-entry rp3-fields"><label>중도상환일<input type="date" id="${prefix}prepayDate" max="${RP3.dateText(new Date())}" min="${E(h.start)}"></label><label>상환한 원금 (원)<input type="number" min="1" max="1000000000000" step="1" id="${prefix}prepayAmount" placeholder="실제 원금 상환액"></label><label>상환 후 방식<select id="${prefix}prepayMode"><option value="payment">만기 유지 · 월 납부액 감소</option><option value="term">월 납부액/원금 유지 · 기간 단축</option></select></label><button type="button" class="btn rp39-add" data-prepay-add="${i}">+ 중도상환 등록</button></div>
      <p class="rp3-note">은행에서 적용한 방식을 선택하세요. 만기일시상환은 만기 유지 방식만 가능합니다. 회차 보정과 중도상환 이력은 중복 적용할 수 없습니다.</p><div class="rp39-history">${(h.prepayments||[]).length?(h.prepayments||[]).map((e,j)=>`<div class="rp39-history-row"><span>${E(e.date)}</span><b>−${money(Number(e.amount))}</b><span>${e.mode==='term'?'기간 단축':'만기 유지'}</span><button type="button" class="btn" data-prepay-remove="${i}" data-event="${j}">삭제</button></div>`).join(''):'<span class="rp3-note">등록된 중도상환 이력이 없습니다.</span>'}</div>
      <div class="rp39-savings"><div><small>예상 이자 절감액 · 중도상환 미실시 대비</small><strong id="${prefix}prepaySaved">—</strong></div><div><small>예상 단축 기간</small><strong id="${prefix}monthsSaved">—</strong></div></div></section>
      <div class="rp38-dashboard"><div class="rp38-main"><div><span class="rp38-kicker">OUTSTANDING PRINCIPAL</span><small>현재 예상 대출원금</small><strong id="${prefix}balance">—</strong><div class="rp38-progress"><i id="${prefix}progress"></i></div><div class="rp38-progress-label"><span id="${prefix}progressText">계약정보 입력 후 계산</span><span id="${prefix}rounds">—</span></div></div><div class="rp38-next"><span class="rp38-kicker">NEXT PAYMENT</span><small>다음 원리금 납부액</small><strong id="${prefix}nextPayment">—</strong><small id="${prefix}nextDate">—</small><div class="rp38-split"><i id="${prefix}principalBar"></i><i id="${prefix}interestBar"></i></div><div class="rp38-progress-label"><span id="${prefix}nextPrincipal">원금 —</span><span id="${prefix}nextInterest">이자 —</span></div></div></div>
      <section class="rp42-paid" aria-label="현재까지 상환내역"><div class="rp42-paid-title"><span>REPAYMENT / TO DATE</span><b>현재까지 갚은 금액</b></div><div class="rp42-paid-grid">${metric('누적 원금 상환 (추정)','principalPaid','rp42-green')}${metric('누적 납부 이자 (추정)','paidInterest','rp38-red')}${metric('누적 원리금 납부 (추정)','paidTotal')}</div><div class="rp42-breakdown"><span>정기상환 원금 <b id="${prefix}scheduledPrincipal">—</b></span><span>중도상환 원금 <b id="${prefix}prepaidPrincipal">—</b></span></div><p class="rp42-correction" id="${prefix}correctionNote" hidden></p><p class="rp42-note">경과 회차 정상 납부 가정 · 실제 등록한 중도상환 포함 · 아직 납부하지 않은 경과 이자 및 잔액 보정 차액 제외</p></section>
      <div class="rp38-metrics">${metric('누적 추정 이자 · LIVE','total','rp38-red')}${metric('현재 하루 예상 이자','speed','rp38-red')}${metric('최초 대출원금','initialPrincipal')}${metric('남은 예정 이자 (미납 회차)','remainingInterest')}${metric('전체 약정기간 예상 이자','allInterest')}${metric('만기 예정일','maturity')}</div></div>
      <details class="rp38-schedule" data-schedule="${i}"><summary>대출 상환 예정표 · 잔액 변화 그래프</summary><div id="${prefix}chart"></div><div class="rp38-table-wrap" id="${prefix}scheduleTable">약정정보를 입력하세요.</div><button type="button" class="btn" data-csv="${i}">↓ 상환 예정표 CSV 저장</button></details>
    </article>`;
  }
  function renderSchedule(i,m){
    const prefix=`rp3-loans-${i}-`,el=$3(prefix+'scheduleTable'),chart=$3(prefix+'chart');if(!el||!chart)return;
    if(!m?.contract){el.textContent='약정정보와 선택 보정값을 확인하세요.';chart.innerHTML='';planViews.delete(i);return;}
    const p=m.plan,prior=planViews.get(i);if(prior?.plan===p&&prior.paid===m.paid)return;planViews.set(i,{plan:p,paid:m.paid});
    const d=t=>RP3.dateText(new Date(t)), fmt=x=>money(x), max=Math.max(p.principal,p.opening,...p.rows.map(r=>r.balance),1);
    const points=[p.opening,...p.rows.map(r=>r.balance)].map((b,k)=>`${(12+k/p.rows.length*496).toFixed(2)},${(90-b/max*72).toFixed(2)}`).join(' ');
    chart.innerHTML=`<div class="rp38-chart-label"><b>예상 잔액 추이</b><span>${fmt(p.principal)} → ${fmt(p.rows.at(-1).balance)}</span></div><svg class="rp38-chart" viewBox="0 0 520 106" role="img" aria-label="대출 잔액 상환 예정 추이"><path d="M12 18H508 M12 54H508 M12 90H508" stroke="currentColor" stroke-opacity=".13" fill="none"/><polygon points="12,90 ${points} 508,90" fill="#1aa88b" opacity=".12"/><polyline points="${points}" stroke="#1aa88b" fill="none" stroke-width="2.5" stroke-linejoin="round"/><line x1="${12+m.paid/p.rows.length*496}" x2="${12+m.paid/p.rows.length*496}" y1="8" y2="90" stroke="#e26b78" stroke-dasharray="4 3"/></svg><div class="rp38-chart-label"><span>${d(p.start)}</span><span>현재 예정 회차 ${m.paid}/${p.rows.length}</span><span>${d(p.maturity)}</span></div>`;
    el.innerHTML=`<table class="rp38-table"><thead><tr><th>회차 / 상태</th><th>상환 예정일</th><th>원리금</th><th>원금</th><th>이자</th><th>중도상환 원금</th><th>잔액 보정*</th><th>상환 후 잔액</th></tr></thead><tbody>${p.rows.map(r=>`<tr class="${r.k===m.paid+1?'rp38-next-row':''}"><td>${r.k} / ${r.k<=m.paid?'경과':r.k===m.paid+1?'다음':'예정'}</td><td>${d(r.due)}</td><td>${fmt(r.payment)}</td><td>${fmt(r.principal)}</td><td class="rp3-cost">${fmt(r.interest)}</td><td>${r.prepayment?fmt(r.prepayment):'—'}</td><td>${r.adjustment?money(-r.adjustment,0,true):'—'}</td><td>${fmt(r.balance)}</td></tr>`).join('')}</tbody></table><p class="rp3-note">* 보정액은 예정 원리금과 별개로 실제 입력 잔액에 맞춘 차이입니다. 중도상환은 해당 회차에 합산 표시하며 개별 날짜는 위 이력에서 확인하세요. 경과 회차는 정상 납부 가정입니다.</p>`;
  }
  function downloadSchedule(i){const h=holdings.loans[i],m=h&&RP3.loanMetric(h,Date.now(),Date.now());if(!m?.contract){alert('먼저 유효한 대출 약정정보를 입력하세요.');return;}
    const lines=['회차,상환예정일,원리금(원),원금(원),이자(원),중도상환원금(원),잔액보정(원),상환후잔액(원)',...m.plan.rows.map(r=>[r.k,RP3.dateText(new Date(r.due)),...([r.payment,r.principal,r.interest,r.prepayment||0,-r.adjustment,r.balance].map(Math.round))].join(','))];const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=`RATEPICK-loan-${i+1}-schedule.csv`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function updateContract(h,i,m){const prefix=`rp3-loans-${i}-`,v=(k,x)=>set(prefix+k,x),bar=(k,x)=>{const el=$3(prefix+k);if(el)el.style.width=x+'%';};
    if(!m){v('status','계약조건 또는 보정값 확인 필요');for(const k of ['balance','nextPayment','nextDate','nextPrincipal','nextInterest','paidInterest','principalPaid','paidTotal','scheduledPrincipal','prepaidPrincipal','initialPrincipal','remainingInterest','allInterest','maturity','total','speed','rounds','prepayTotal','prepaySaved','monthsSaved'])v(k,'—');v('progressText','계약정보 입력 후 계산');const note=$3(prefix+'correctionNote');if(note){note.hidden=true;note.textContent='';}for(const k of ['progress','principalBar','interestBar'])bar(k,0);return;}
    const p=m.plan,next=m.next,rawPct=(1-m.balance/p.principal)*100,pct=Math.min(100,Math.max(0,rawPct));
    v('status',m.balance===0?'예정 원금 상환 완료':`정상 상환 가정${h.rateType==='variable'?' · 입력 금리 전 기간 동일 적용':''}${p.hasCorrection?' · 잔액 보정':''}${p.prepayments?.length?' · 중도상환 반영':''}`);
    v('balance',money(m.balance));bar('progress',pct);v('progressText',`최초 원금 대비 ${Math.abs(rawPct).toFixed(2)}% ${rawPct<0?'증가':'감소'}`);v('rounds',`${m.paid} / ${p.rows.length}회 경과`);v('prepayTotal',money(m.prepaidPrincipal));v('prepaySaved',money(p.interestSaved||0,0,true));v('monthsSaved',`${p.monthsSaved||0}개월`);
    v('nextPayment',next&&m.balance>0?money(next.payment):'상환 종료');v('nextDate',next&&m.balance>0?RP3.dateText(new Date(next.due))+' 예정':'예정 완납');v('nextPrincipal',next?'원금 '+money(next.principal):'원금 —');v('nextInterest',next?'이자 '+money(next.interest):'이자 —');bar('principalBar',next?.payment?next.principal/next.payment*100:0);bar('interestBar',next?.payment?next.interest/next.payment*100:0);
    v('initialPrincipal',money(p.principal));v('principalPaid',money(m.principalPaid));v('scheduledPrincipal',money(m.scheduledPrincipal));v('prepaidPrincipal',money(m.prepaidPrincipal));v('paidInterest',money(m.paidInterest));v('paidTotal',money(m.paidTotal));
    const note=$3(prefix+'correctionNote');if(note){note.hidden=!p.hasCorrection;if(p.hasCorrection)v('correctionNote',`잔액 보정 차액 ${money(m.correctionDelta,0,true)} · 최초 대비 원금 감소액 ${money(m.principalReduction)} (보정 포함). 보정 차액은 상환 여부가 확인되지 않아 누적 원리금 납부에서 제외합니다.`);}
    v('remainingInterest' ,money(m.remainingInterest));v('allInterest',money(p.totalInterest));v('maturity',RP3.dateText(new Date(p.maturity)));v('total',cost(m.accrued));v('speed',cost(m.speed*RP3.day,2)+' / 일');
  }
  function render(kind){const box=$3(kind==='loans'?'rp3LoanRows':'rp3IrpRows');
    const field=(i,h,key,title,type,attrs='')=>`<label>${title}<input type="${type}" data-idx="${i}" data-field="${key}" value="${E(h[key])}" ${attrs}></label>`;
    if(kind==='loans')planViews.clear();
    box.innerHTML=holdings[kind].length?holdings[kind].map((h,i)=>kind==='loans'&&h.mode==='overdraft'?overdraftCard(h,i,field):kind==='loans'&&h.mode==='contract'?contractCard(h,i,field):`<article class="rp3-holding"><div class="rp3-holdinghead"><div><b>${label[kind]} ${i+1}</b> <span class="minor" id="rp3-${kind}-${i}-status">입력 확인</span></div><button type="button" class="btn" data-delete="${i}" aria-label="${label[kind]} ${i+1} 삭제">삭제</button></div>${kind==='loans'?`<div class="rp38-hint">기존 잔액 입력 방식 · 상환 자동계산 없음 <button type="button" class="btn" data-convert="${i}">약정정보 방식으로 변경</button></div>`:''}<div class="rp3-fields">${field(i,h,'name',kind==='loans'?'대출명 / 금융기관':'상품명 / 금융기관','text','maxlength="100"')}${field(i,h,'amount',kind==='loans'?'현재 남은 원금 (원)':'보유 원금 (원)','number','min="0" max="1000000000000" step="1"')}${field(i,h,'rate','실제 연 약정금리 (%)','number','min="0" max="100" step="0.001"')}${field(i,h,'start',kind==='loans'?'이자 계산 기준일':'가입일','datetime-local')}${kind==='irp'?field(i,h,'end','만기일','datetime-local'):''}</div><div class="rp3-holdingfoot"><b id="rp3-${kind}-${i}-total">—</b><span id="rp3-${kind}-${i}-speed">—</span></div></article>`).join(''):`<div class="rp3-empty">등록한 ${label[kind]}이 없습니다. 위 등록 버튼을 눌러 실제 보유 상품을 추가하세요.</div>`;
    box.oninput=e=>{const k=e.target.dataset.field,i=Number(e.target.dataset.idx),h=holdings[kind][i];if(!h||!(kind==='loans'?loanFields:['name','amount','rate','start','end']).includes(k))return;h[k]=e.target.value;if(kind==='loans'&&k==='start'){for(const suffix of ['eventDate','prepayDate']){const d=$3(`rp3-loans-${i}-${suffix}`);if(d)d.min=h.start;}}save(kind);tick();if(kind==='loans'&&h.mode==='contract'&&box.querySelector(`details[data-schedule="${i}"]`)?.open)renderSchedule(i,RP3.loanMetric(h,Date.now(),Date.now()));};
    box.onclick=e=>{const addPre=e.target.closest('[data-prepay-add]'),removePre=e.target.closest('[data-prepay-remove]');
      const addOD=e.target.closest('[data-od-add]'),removeOD=e.target.closest('[data-od-remove]');
      if(kind==='loans'&&addOD){
        const i=Number(addOD.dataset.odAdd),h=holdings.loans[i];if(h?.mode!=='overdraft')return;
        const prefix=`rp3-loans-${i}-`,date=$3(prefix+'eventDate').value,amount=Number($3(prefix+'eventAmount').value),type=$3(prefix+'eventKind').value;
        if(!date||date>RP3.dateText(new Date())||!Number.isInteger(amount)||amount<=0){alert('\uC624\uB298 \uC774\uC804 \uB610\uB294 \uC624\uB298\uC758 \uAC70\uB798\uC77C\uACFC \uC591\uC218 \uAE08\uC561\uC744 \uC785\uB825\uD558\uC138\uC694.');return;}
        const next=[...(h.transactions||[]),{date,kind:type,amount}].sort((a,b)=>a.date.localeCompare(b.date));
        if(!RP3.overdraftPlan({...h,transactions:next})){alert('\uD55C\uB3C4\uC640 \uC0AC\uC6A9\uC794\uC561, \uAE30\uC900\uC77C \uB610\uB294 \uAC70\uB798 \uAE08\uC561\uC744 \uD655\uC778\uD558\uC138\uC694. \uC0AC\uC6A9\uC794\uC561\uC740 0\uC6D0 \uC774\uC0C1, \uB300\uCD9C \uD55C\uB3C4 \uC774\uD558\uC5EC\uC57C \uD569\uB2C8\uB2E4.');return;}
        h.transactions=next;save(kind);render(kind);tick();return;
      }
      if(kind==='loans'&&removeOD){
        const i=Number(removeOD.dataset.odRemove),j=Number(removeOD.dataset.event),h=holdings.loans[i];if(h?.mode!=='overdraft'||!h.transactions?.[j])return;
        const next=h.transactions.filter((_,k)=>k!==j);
        if(!RP3.overdraftPlan({...h,transactions:next})){alert('\uB2E4\uB978 \uAC70\uB798\uC640 \uC794\uC561\uC774 \uB9DE\uC9C0 \uC54A\uC544 \uC0AD\uC81C\uD560 \uC218 \uC5C6\uC2B5\uB2C8\uB2E4.');return;}
        if(!confirm('\uC774 \uAC70\uB798\uB97C \uC0AD\uC81C\uD560\uAE4C\uC694?'))return;
        h.transactions=next;save(kind);render(kind);tick();return;
      }
      if(kind==='loans'&&addPre){
        const i=Number(addPre.dataset.prepayAdd),h=holdings.loans[i];if(!h)return;
        const prefix=`rp3-loans-${i}-`,date=$3(prefix+'prepayDate').value,amount=$3(prefix+'prepayAmount').value,mode=$3(prefix+'prepayMode').value;
        if(!date||date>RP3.dateText(new Date())||!Number.isInteger(Number(amount))||Number(amount)<=0){alert('오늘 이전 또는 오늘의 실제 상환일과 원금 금액을 입력하세요.');return;}
        const next=[...(h.prepayments||[]),{date,amount:Number(amount),mode}].sort((a,b)=>a.date.localeCompare(b.date));
        if(!RP3.buildPlan({...h,prepayments:next})){alert('등록할 수 없습니다. 최초 계약정보, 상환일, 당시 잔액보다 작은 원금, 상환 방식 또는 기존 잔액 보정값을 확인하세요.');return;}
        h.prepayments=next;save(kind);render(kind);tick();return;
      }
      if(kind==='loans'&&removePre){const i=Number(removePre.dataset.prepayRemove),j=Number(removePre.dataset.event),h=holdings.loans[i];if(!h?.prepayments?.[j]||!confirm('이 중도상환 이력을 삭제하고 예정표를 다시 계산할까요?'))return;h.prepayments=h.prepayments.filter((_,k)=>k!==j);save(kind);render(kind);tick();return;}
      const convert=e.target.closest('[data-convert]'),csv=e.target.closest('[data-csv]');if(kind==='loans'&&csv){downloadSchedule(Number(csv.dataset.csv));return;}if(kind==='loans'&&convert){const i=Number(convert.dataset.convert),h=holdings.loans[i];if(!h||!confirm('기존 잔액·기준일 대신 최초 대출원금과 실행일을 입력해야 합니다. 변경할까요? 먼저 개인 백업을 권장합니다.'))return;Object.assign(h,{mode:'contract',amount:'',start:'',term:'',method:'equal',grace:'0',firstDue:'',rateType:'fixed',payment:'',correctRound:'',correctBalance:'',prepayments:[]});save(kind);render(kind);tick();return;}const b=e.target.closest('[data-delete]');if(!b)return;const i=Number(b.dataset.delete);if(!holdings[kind][i]||!confirm(label[kind]+' '+(i+1)+'번을 삭제할까요?'))return;holdings[kind].splice(i,1);save(kind);render(kind);tick();};
    if(kind==='loans'&&box.querySelectorAll)for(const el of box.querySelectorAll('details[data-schedule]'))el.ontoggle=()=>{if(el.open){const i=Number(el.dataset.schedule);renderSchedule(i,RP3.loanMetric(holdings.loans[i],Date.now(),Date.now()));}};
  }
  function tick(){
    const now=Date.now(), midnight=new Date(now);midnight.setHours(0,0,0,0);const m0=midnight.getTime();
    let total=0,income=0,velocity=0,valid=0,invalid=0,demos=0,irpTotal=0,irpEarned=0,irpSpeed=0,debt=0,expense=0,loanSpeed=0,loanAccrued=0,loanCount=0,contractCount=0,legacyCount=0,overdraftCount=0,nextPayments=0,remainingTotal=0,weightedRates=0;
    const periods={deposit:[],saving:[],dc:[],irp:[],contract:[],overdraft:[],legacy:[]};
    // Use existing deposit/saving/DC contractual models; today's amount is accrued difference, not extrapolated speed.
    for(const [kind,items] of Object.entries({...rpHold,irp:holdings.irp})){
      items.forEach((h,i)=>{
        const m=rpMetrics(h,now),prefix=`rp3-${kind}-${i}-`;
        if(!m){invalid++;if(kind==='irp'){set(prefix+'status','입력 확인 필요');set(prefix+'total','—');set(prefix+'speed','—');}return;}
        const before=rpMetrics(h,m0),today=Math.max(0,m.earned-(before?.earned||0));
        periods[kind].push(RP3.assetTimeline(m,today));
        total+=m.total;income+=today;velocity+=m.velocity;valid++;if(h.demo)demos++;
        if(kind==='irp'){irpTotal+=m.total;irpEarned+=m.earned;irpSpeed+=m.velocity;set(prefix+'status',m.status);set(prefix+'total','예상액 '+money(m.total,4));set(prefix+'speed',money(m.velocity,5,true)+' / 초');}
      });
    }
    const repaymentMetrics=[];
    holdings.loans.forEach((h,i)=>{
      const m=RP3.loanMetric(h,now,m0),prefix=`rp3-loans-${i}-`;repaymentMetrics.push(m);
      if(h.mode==='contract')updateContract(h,i,m);
      if(h.mode==='overdraft')updateOverdraft(h,i,m);
      if(!m){invalid++;if(h.mode!=='contract'&&h.mode!=='overdraft'){set(prefix+'status','잔액·금리·기준일 확인 필요');set(prefix+'total','—');set(prefix+'speed','—');}return;}
      periods[m.contract?'contract':m.overdraft?'overdraft':'legacy'].push(RP3.loanTimeline(m,now));
      loanCount++;debt+=m.balance;expense+=m.today;loanSpeed+=m.speed;loanAccrued+=m.accrued;weightedRates+=m.balance*Number(h.rate);
      if(m.contract){contractCount++;nextPayments+=m.next?.payment||0;remainingTotal+=m.remainingInterest;const b=$3('rp3LoanRows');if(b?.querySelector(`details[data-schedule="${i}"]`)?.open)renderSchedule(i,m);}
      else if(m.overdraft){overdraftCount++;}
      else{legacyCount++;set(prefix+'status','단리 추정 · 현재 잔액 고정');set(prefix+'total','누적 비용 '+cost(m.accrued));set(prefix+'speed',cost(m.speed,5)+' / 초');}
    });
    const assets=RP3.interestSummary([...periods.deposit,...periods.saving,...periods.dc,...periods.irp]);
    const costs=RP3.interestSummary([...periods.contract,...periods.overdraft,...periods.legacy]);
    const timeline=RP3.netTimeline(assets,costs);
    sign('rp40NetAccrued',timeline.accrued);set('rp40IncomeAccrued',money(assets.accrued,4,true));set('rp40CostAccrued',cost(costs.accrued));
    const columns=['today','accrued','future','lifetime'];
    const show=(id,value,dir=1)=>{
      const el=$3(id);if(value===null||!Number.isFinite(value)){set(id,'—');if(el){el.classList.toggle('rp40-positive',false);el.classList.toggle('rp40-negative',false);}return;}
      const n=value*dir;set(id,money(n,2,true));if(el){el.classList.toggle('rp40-positive',n>0);el.classList.toggle('rp40-negative',n<0);}
    };
    const writeRow=(key,data,dir=1)=>{for(const col of columns)show('rp40-'+key+'-'+col,data[col],dir);if('count' in data)set('rp40-'+key+'-coverage',`예측 ${data.known}/${data.count}개`);};
    writeRow('income',assets);writeRow('cost',costs,-1);writeRow('net',timeline);
    for(const [key,items] of Object.entries(periods))writeRow(key,RP3.interestSummary(items),['contract','overdraft','legacy'].includes(key)?-1:1);
    set('rp40Coverage',`만기/상환표 기반 예측 · 자산 ${assets.known}/${assets.count}개 · 대출 ${costs.known}/${costs.count}개${invalid?' · 입력 미완료 '+invalid+'개 제외':''}`);
    set('rp40ForecastNote',timeline.complete?'각 상품의 개별 만기까지 계산한 합계입니다. 동일 기간의 수익률이 아닙니다.':'예상 이자는 기간을 확인할 수 있는 상품만 합산했습니다. 일부 대출 또는 자산의 만기를 알 수 없어 예상 순이자는 표시하지 않습니다.');
    const net=income-expense, speed=velocity-loanSpeed;
    sign('rp3NetToday',net);sign('rp3NetSecond',speed,5,' / 초');sign('rp3NetDay',speed*RP3.day,2,' / 일');sign('rp3NetYear',speed*RP3.year,0);
    set('rp3NetWorth',money(total-debt));set('rp3NetWorthDesc','예상 금융자산 '+money(total)+' − 대출 '+money(debt));
    set('rp3IncomeToday','오늘 '+money(income,4,true));set('rp3IncomeSpeed',money(velocity,5,true)+' / 초');set('rp3IncomePrincipal','현재 예상 금융자산 '+money(total));
    set('rp3CostToday','오늘 '+cost(expense));set('rp3CostSpeed',cost(loanSpeed,5)+' / 초');set('rp3DebtPrincipal','현재 대출잔액 '+money(debt));
    const sum=velocity+loanSpeed,share=sum?velocity/sum*100:0,out=sum?100-share:0;
    $3('rp3InBar').style.width=share+'%';$3('rp3OutBar').style.width=out+'%';set('rp3InShare',f(share,1)+'%');set('rp3OutShare',f(out,1)+'%');
    const repayments=RP3.repaymentSummary(repaymentMetrics),contractAmount=k=>repayments.contracts?money(repayments[k]):'—';
    set('rp42PrincipalPaid',contractAmount('principalPaid'));set('rp42InterestPaid',contractAmount('paidInterest'));set('rp42PaidTotal',contractAmount('paidTotal'));set('rp42OverdraftPaid',repayments.overdrafts?money(repayments.overdraftRepaid):'—');
    set('rp42Coverage',`약정형 ${repayments.contracts}개 정상 납부 가정 · 마이너스통장 ${repayments.overdrafts}개 기록된 상환만 별도 표시${repayments.unknown?' · 잔액형/입력 미완료 '+repayments.unknown+'개 상환내역 미확인':''}.`);
    const correction=$3('rp42Correction');if(correction){correction.hidden=!repayments.corrected;if(repayments.corrected)set('rp42Correction',`약정형 최초 대비 원금 감소액 ${money(repayments.principalReduction)} (잔액 보정 포함). 보정 차액 ${money(repayments.correctionDelta,0,true)}은 상환 합계에서 제외했습니다.`);}
    set('rp3LoanBalance',money(debt));set('rp3LoanAccrued',cost(loanAccrued));set('rp3LoanDay',cost(loanSpeed*RP3.day,2));
    set('rp38NextTotal',contractCount?money(nextPayments):'—');set('rp38RemainingTotal',contractCount?money(remainingTotal):'—');set('rp38LoanModes',`\uC57D\uC815\uD615 ${contractCount}\uAC1C / \uB9C8\uC774\uB108\uC2A4 ${overdraftCount}\uAC1C / \uC794\uC561\uD615 ${legacyCount}\uAC1C${(legacyCount||overdraftCount)?' (\uB2E4\uC74C \uB0A9\uBD80\uC561\u00B7\uB0A8\uC740 \uC774\uC790\uB294 \uC57D\uC815\uD615\uB9CC)':''}`);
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
  $3('rp3AddLoan').onclick=()=>add('loans');if($3('rp39AddOD'))$3('rp39AddOD').onclick=()=>add('loans','overdraft');$3('rp3AddIrp').onclick=()=>add('irp');
  for(const id of ['rp3RefBalance','rp3RefOld','rp3RefNew'])$3(id).oninput=compare;
  $3('rp3UseDebt').onclick=()=>{const m=tick();$3('rp3RefBalance').value=m.debt;$3('rp3RefOld').value=m.debt?(m.weightedRates/m.debt).toFixed(4):'';compare();};
  $3('rp3Export').onclick=download;$3('rp3Import').onclick=()=>$3('rp3File').click();$3('rp3File').onchange=e=>restore(e.target.files?.[0]);
  render('loans');render('irp');tick();compare();setInterval(tick,100);
  if(location.hash==='#rp3Loans'||location.hash==='#rp3Irp')requestAnimationFrame(()=>document.querySelector(location.hash)?.scrollIntoView({block:'start'}));
})();
