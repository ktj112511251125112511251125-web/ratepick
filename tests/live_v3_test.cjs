/* Run locally: node --test tests/live_v3_test.cjs */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../site/live-v3.js'),'utf8');
const rp=require('../site/live-v3.js');
const now=Date.parse('2026-12-02T12:00:00Z'),midnight=Date.parse('2026-12-02T00:00:00Z');
const loan={amount:'60000000',rate:'4',start:'2026-12-01T00:00:00Z',name:'test'};
test('loan cost, date boundary and daily rate',()=>{let m=rp.loanMetric(loan,now,midnight);assert.equal(m.balance,60000000);assert.ok(Math.abs(m.speed*rp.year-2400000)<1e-8);assert.ok(Math.abs(m.today-m.speed*43200)<1e-8);assert.ok(Math.abs(m.accrued-m.speed*129600)<1e-8);});
test('loan starts today: no expense before reference',()=>{let m=rp.loanMetric({...loan,start:'2026-12-02T11:00:00Z'},now,midnight);assert.equal(m.today,m.accrued);assert.ok(Math.abs(m.today-m.speed*3600)<1e-8)});
test('invalid loan excluded; repaid or zero rate supported',()=>{for(const h of [{...loan,amount:''},{...loan,rate:''},{...loan,amount:-1},{...loan,rate:101},{...loan,start:'2030-01-01'},{...loan,start:'bad'}])assert.equal(rp.loanMetric(h,now,midnight),null);assert.equal(rp.loanMetric({...loan,amount:'0'},now,midnight).speed,0);assert.equal(rp.loanMetric({...loan,rate:'0'},now,midnight).speed,0);});
test('refinance saving and higher cost',()=>{let r=rp.refinance('100000000','4.8','3.5');assert.ok(Math.abs(r.annual-1300000)<1e-8);assert.ok(Math.abs(r.month-r.annual/12)<1e-8);assert.ok(rp.refinance(1e8,3,4).annual<0);assert.equal(rp.refinance(1e8,'',4),null)});
const holding={type:'deposit',amount:'150000000',rate:'3',start:'2026-12-01T00:00:00Z',end:'2027-12-01T00:00:00Z',method:'simple',name:'test'};
const backup={format:'RATEPICK-local-backup',version:1,data:{regular:[holding],dc:[],irp:[],loans:[loan],favorites:['abc'],dark:true,extraTheme:'dark'}};
test('backup preserves legacy savings, pension, loans and theme',()=>{let a=rp.cleanBackup(backup);assert.equal(a.regular[0].amount,holding.amount);assert.equal(a.loans[0].type,'loan');assert.equal(a.loans[0].rate,'4');assert.equal(a.dark,true);assert.equal(a.extraTheme,'dark');assert.deepEqual(a.favorites,['abc']);});
test('reject malformed backup before any writes',()=>{assert.throws(()=>rp.cleanBackup({}));assert.throws(()=>rp.cleanBackup({...backup,data:{...backup.data,loans:[{...loan,rate:101}]}}));assert.throws(()=>rp.cleanBackup({...backup,data:{...backup.data,regular:null}}));});
test('integrated UI logic with mock DOM and existing interest functions',()=>{const html=fs.readFileSync(path.join(__dirname,'../site/index.html'),'utf8');const inline=html.match(/<script>([\s\S]*?)<\/script>/)[1];const math=inline.slice(inline.indexOf('const rpSecYear='),inline.indexOf('function rpNum('));const declarations=math.slice(0,math.indexOf('function rpLoad('))+math.slice(math.indexOf('function rpPayment('));const elements=new Map(),store=new Map([[rp.keys.loans,JSON.stringify([loan])]]);const get=id=>{if(!elements.has(id))elements.set(id,{textContent:'',innerHTML:'',value:'',style:{},classList:{toggle(){}},querySelector(){return null}});return elements.get(id)};const ctx=vm.createContext({Date:class extends Date{constructor(...a){super(...(a.length?a:[now]))}static now(){return now}},document:{getElementById:get,body:{classList:{contains:()=>false}}},location:{hash:''},localStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)},rpHold:{deposit:[holding],saving:[],dc:[]},favorites:new Set(),setInterval:()=>0,console});vm.runInContext(declarations+'\n'+source,ctx);assert.match(get('rp3NetYear').textContent,/2,100,000/);assert.match(get('rp3LoanBalance').textContent,/60,000,000/);assert.match(get('rp3State').textContent,/자산 1개 · 대출 1개/);get('rp3UseDebt').onclick();get('rp3RefNew').value='3';get('rp3RefNew').oninput();assert.match(get('rp3RefYear').textContent,/600,000/);assert.match(get('rp3NetWorth').textContent,/90,018,493|90,018,49[0-9]/);assert.equal(get('rp40NetAccrued').textContent,'+₩8,630.1370');assert.equal(get('rp3NetToday').textContent,'+₩2,876.7123');assert.equal(get('rp40-income-lifetime').textContent,'+₩4,500,000.00');assert.equal(get('rp40-cost-lifetime').textContent,'—');assert.equal(get('rp40-net-lifetime').textContent,'—');assert.match(get('rp40Coverage').textContent,/자산 1\/1개 · 대출 0\/1개/);});

const contract={type:'loan',mode:'contract',name:'contract',amount:'100000000',rate:'4',start:'2024-01-01',term:'360',method:'equal',grace:'0',rateType:'fixed'};
const local=(y,m,d,h=0)=>new Date(y,m-1,d,h).getTime();
const near=(a,b,tol=.01)=>assert.ok(Math.abs(a-b)<tol,`${a} vs ${b}`);
test('30 year equal payment and full amortization',()=>{const p=rp.buildPlan(contract);near(p.rows[0].payment,477415.295465);near(p.rows[0].interest,333333.333333);near(p.rows[0].balance,99855918.037868);near(p.totalInterest,71869506.3674,1);assert.equal(p.rows.length,360);assert.equal(p.rows.at(-1).balance,0);near(p.rows.reduce((a,r)=>a+r.principal,0),1e8);});
test('principal equal and bullet methods',()=>{const c={...contract,amount:'12000000',term:'12',rate:'12'};const p=rp.buildPlan({...c,method:'principal'}),b=rp.buildPlan({...c,method:'bullet'});near(p.rows[0].payment,1120000);near(p.rows[11].payment,1010000);near(p.totalInterest,780000);near(b.rows[0].payment,120000);near(b.rows[11].payment,12120000);near(b.totalInterest,1440000);assert.equal(b.rows[10].balance,12000000);assert.equal(b.rows[11].balance,0);});
test('grace included in contractual term and zero rate',()=>{const p=rp.buildPlan({...contract,amount:'12000000',rate:'0',term:'12',grace:'2'});assert.equal(p.rows[0].principal,0);assert.equal(p.rows[1].principal,0);near(p.rows[2].payment,1200000);assert.equal(p.totalInterest,0);assert.equal(p.rows.at(-1).balance,0);const q=rp.buildPlan({...contract,term:'12',grace:'2'});near(q.rows[0].interest,1e8*.04/12);near(q.rows[1].balance,1e8);});
test('calendar month-end anchoring, explicit first due and leap year',()=>{const p=rp.buildPlan({...contract,start:'2024-01-31',term:'3'});assert.deepEqual(p.rows.map(r=>rp.dateText(new Date(r.due))),['2024-02-29','2024-03-31','2024-04-30']);const q=rp.buildPlan({...contract,start:'2024-01-10',firstDue:'2024-02-25',term:'3'});assert.deepEqual(q.rows.map(r=>rp.dateText(new Date(r.due))),['2024-02-25','2024-03-25','2024-04-25']);});
test('LIVE monthly proration and automatic principal drop at payment boundary',()=>{const a=local(2024,2,1),before=rp.loanMetric(contract,a-1,local(2024,1,31)),after=rp.loanMetric(contract,a, a),p=rp.buildPlan(contract);near(before.balance,1e8);near(after.balance,p.rows[0].balance);near(after.accrued,p.rows[0].interest);assert.equal(after.paid,1);assert.equal(after.today,0);near(before.accrued,after.accrued,.01);assert.equal(after.next.k,2);const end=rp.loanMetric(contract,p.maturity+86400000,p.maturity);assert.equal(end.balance,0);assert.equal(end.speed,0);near(end.accrued,p.totalInterest);});
test('balance correction keeps historical modeled interest and recalculates remaining term',()=>{const c={...contract,term:'12',correctRound:'2',correctBalance:'50000000'},p=rp.buildPlan(c),base=rp.buildPlan({...contract,term:'12'});near(p.rows[1].interestTotal,base.rows[1].interestTotal);near(p.rows[1].balance,5e7);near(p.rows[2].interest,5e7*.04/12);assert.equal(p.rows.at(-1).balance,0);assert.equal(rp.loanMetric(c,local(2024,2,1),local(2024,2,1)),null);near(rp.loanMetric(c,local(2024,3,1),local(2024,3,1)).balance,5e7);});
test('actual monthly payment and residual final installment',()=>{const p=rp.buildPlan({...contract,amount:'1000000',term:'3',payment:'300000'});near(p.rows[0].payment,300000);near(p.rows[1].payment,300000);assert.ok(p.rows[2].payment>300000);assert.equal(p.rows.at(-1).balance,0);assert.equal(rp.buildPlan({...contract,payment:'1'}),null);});
test('incomplete or invalid contract is not counted',()=>{for(const c of [{...contract,amount:''},{...contract,term:'0'},{...contract,term:'2.5'},{...contract,start:'2024-02-30'},{...contract,firstDue:'2023-12-31'},{...contract,grace:'360'},{...contract,correctRound:'2'},{...contract,method:'unknown'}])assert.equal(rp.buildPlan(c),null);assert.equal(rp.loanMetric(contract,local(2023,12,31),local(2023,12,31)),null);});
test('contract and existing balance loan roundtrip personal backup',()=>{const c={...contract,firstDue:'2024-02-25',correctRound:'2',correctBalance:'90000000',payment:'500000',rateType:'variable'};const restored=rp.cleanBackup({...backup,data:{...backup.data,loans:[loan,c]}}).loans;assert.equal(restored[0].amount,loan.amount);assert.equal(restored[1].mode,'contract');for(const k of ['term','method','firstDue','correctRound','correctBalance','payment','rateType'])assert.equal(restored[1][k],c[k]);});

const od={type:'loan',mode:'overdraft',name:'credit line',limit:'50000000',amount:'10000000',rate:'5',start:'2026-12-01',maturity:'2027-12-01',transactions:[]};
test('overdraft interest on used balance, never the limit',()=>{const m=rp.loanMetric(od,local(2026,12,2,12),local(2026,12,2));assert.equal(m.balance,1e7);assert.equal(m.available,4e7);near(m.speed*rp.day,1e7*.05/365);near(m.today,1e7*.05/365/2);near(m.accrued,1.5*1e7*.05/365);});
test('overdraft draw and repayment dates preserve earlier interest',()=>{const h={...od,transactions:[{date:'2026-12-03',kind:'draw',amount:5000000},{date:'2026-12-05',kind:'repay',amount:3000000}]};const m=rp.loanMetric(h,local(2026,12,6),local(2026,12,6));near(m.accrued,(2*1e7+2*15e6+12e6)*.05/365);assert.equal(m.balance,12e6);assert.equal(m.available,38e6);assert.equal(m.drawn,5e6);assert.equal(m.repaid,3e6);near(m.speed*rp.day,12e6*.05/365);const old=rp.overdraftState(m.plan,local(2026,12,2));assert.equal(old.balance,1e7);near(old.accrued,1e7*.05/365);});
test('overdraft zero usage, complete repayment, and redrawing',()=>{const h={...od,amount:'0',transactions:[{date:'2026-12-02',kind:'draw',amount:10000000},{date:'2026-12-03',kind:'repay',amount:10000000},{date:'2026-12-05',kind:'draw',amount:2000000}]};const m=rp.loanMetric(h,local(2026,12,4),local(2026,12,4));assert.equal(m,null);const p=rp.overdraftPlan(h);assert.equal(rp.overdraftState(p,local(2026,12,4)).balance,0);assert.equal(rp.overdraftState(p,local(2026,12,4)).speed,0);near(rp.overdraftState(p,local(2026,12,6)).accrued,12e6*.05/365);const empty=rp.loanMetric({...od,amount:'0'},local(2026,12,2),local(2026,12,2));assert.equal(empty.speed,0);assert.equal(empty.available,5e7);});
test('overdraft ledger validates limit, balance, dates and ordering',()=>{for(const h of [{...od,limit:'0'},{...od,amount:'50000001'},{...od,start:'2026-02-30'},{...od,transactions:[{date:'2026-11-30',kind:'draw',amount:1}]},{...od,transactions:[{date:'2026-12-02',kind:'repay',amount:10000001}]},{...od,transactions:[{date:'2026-12-02',kind:'draw',amount:40000001}]}])assert.equal(rp.overdraftPlan(h),null);const h={...od,transactions:[{date:'2026-12-03',kind:'repay',amount:20000000},{date:'2026-12-02',kind:'draw',amount:20000000}]};assert.equal(rp.overdraftPlan(h).entries.at(-1).balance,1e7);});
test('overdraft past maturity does not erase actual used balance',()=>{const m=rp.loanMetric({...od,maturity:'2026-12-02'},local(2026,12,3),local(2026,12,3));assert.equal(m.expired,true);assert.equal(m.balance,1e7);assert.ok(m.speed>0);});
test('overdraft current month interest independent of lifetime accrual',()=>{const h={...od,start:'2026-11-01'};const m=rp.loanMetric(h,local(2026,12,2,12),local(2026,12,2));near(m.monthInterest,1.5*1e7*.05/365);near(m.accrued,31.5*1e7*.05/365);});
test('backup preserves overdraft ledger alongside previous loans',()=>{const h={...od,transactions:[{date:'2026-12-02',kind:'draw',amount:2000000}]};const a=rp.cleanBackup({...backup,data:{...backup.data,loans:[loan,contract,h]}}).loans;assert.equal(a[0].amount,loan.amount);assert.equal(a[1].mode,'contract');assert.equal(a[2].mode,'overdraft');assert.equal(a[2].limit,h.limit);assert.deepEqual(a[2].transactions,h.transactions);});
test('partial repayment recasts payment or shortens maturity',()=>{const base=rp.buildPlan(contract),e={date:'2024-03-01',amount:20000000};const keep=rp.buildPlan({...contract,prepayments:[{...e,mode:'payment'}]}),short=rp.buildPlan({...contract,prepayments:[{...e,mode:'term'}]});assert.equal(keep.rows.length,360);assert.ok(keep.rows[2].payment<base.rows[2].payment);near(short.rows[2].payment,base.rows[2].payment);assert.ok(short.rows.length<360);assert.ok(short.totalInterest<keep.totalInterest);for(const p of [keep,short]){near(p.rows[1].interestTotal,base.rows[1].interestTotal);near(p.rows[1].balance,base.rows[1].balance-e.amount);near(p.rows.reduce((a,r)=>a+r.principal,0)+p.prepayTotal,1e8);assert.equal(p.rows.at(-1).balance,0);assert.ok(p.interestSaved>0);}});
test('mid-period and multiple partial repayments lower live cost immediately',()=>{const c={...contract,method:'bullet',term:'12',prepayments:[{date:'2024-01-16',amount:20000000,mode:'payment'},{date:'2024-02-16',amount:10000000,mode:'payment'}]};const p=rp.buildPlan(c),t=local(2024,1,16),a=rp.loanMetric(c,t-1,local(2024,1,15)),b=rp.loanMetric(c,t,t);near(a.balance,1e8);near(b.balance,8e7);near(a.accrued,b.accrued,.01);near(b.speed/a.speed,.8);near(p.prepayTotal,3e7);near(rp.loanMetric(c,local(2024,2,16),local(2024,2,16)).balance,7e7);assert.ok(p.totalInterest<rp.buildPlan({...c,prepayments:[]}).totalInterest);});
test('prepayments reject invalid combinations and preserve backup history',()=>{const e={date:'2024-02-16',amount:20000000,mode:'payment'},h={...contract,prepayments:[e]};assert.deepEqual(rp.cleanHolding(h,'loans').prepayments,[e]);for(const c of [{...h,correctRound:'1',correctBalance:'90000000'},{...h,prepayments:[{...e,amount:100000000}]},{...h,prepayments:[{...e,date:'2023-12-31'}]},{...h,method:'bullet',prepayments:[{...e,mode:'term'}]}])assert.equal(rp.buildPlan(c),null);});

// 4.0 interest timeline: use accrued interest, never total account balance or unpaid principal.
const html40=fs.readFileSync(path.join(__dirname,'../site/index.html'),'utf8');
const inline40=html40.match(/<script>([\s\S]*?)<\/script>/)[1];
const math40=inline40.slice(inline40.indexOf('const rpSecYear='),inline40.indexOf('function rpNum('));
const assetContext=vm.createContext({});vm.runInContext(math40.slice(0,math40.indexOf('function rpLoad('))+math40.slice(math40.indexOf('function rpPayment(')),assetContext);
const metric40=(h,t)=>assetContext.rpMetrics(h,t);
test('deposit maturity interest, cumulative and today remain distinct',()=>{const m=metric40(holding,now),m0=metric40(holding,midnight),a=rp.assetTimeline(m,m.earned-m0.earned);near(a.accrued,4500000*1.5/365);near(a.today,4500000*.5/365);near(a.future,4500000-a.accrued);const s=rp.interestSummary([a]);near(s.lifetime,4500000);assert.equal(s.complete,true);});
test('installment savings forecast excludes every future principal payment',()=>{const h={...holding,type:'saving',amount:'1000000',rate:'6',start:'2026-01-01T00:00:00',end:'2027-01-01T00:00:00'},m=metric40(h,local(2026,4,1)),a=rp.assetTimeline(m,0);assert.equal(m.paid,4);assert.equal(m.scheduled,12);near(a.accrued+a.future,m.maturity-12e6);assert.ok(a.future>0);assert.ok(a.accrued>0);assert.ok(m.maturityInterest<1e6);});
test('matured and future assets do not accrue outside their term',()=>{const before=metric40(holding,now-3*86400000),after=metric40(holding,Date.parse('2028-01-01T00:00:00Z'));near(rp.assetTimeline(before,0).accrued,0);near(rp.assetTimeline(before,0).future,4500000);near(rp.assetTimeline(after,0).accrued,4500000);near(rp.assetTimeline(after,0).future,0);});
test('contract future interest excludes current period already accrued',()=>{const at=local(2024,1,16),m=rp.loanMetric(contract,at,at),a=rp.loanTimeline(m,at);near(a.accrued+a.future,m.plan.totalInterest);assert.ok(a.future<m.remainingInterest);assert.ok(a.accrued>0);const finished=rp.loanMetric(contract,m.plan.maturity,m.plan.maturity);near(rp.loanTimeline(finished,m.plan.maturity).future,0);});
test('partial repayment influences remaining interest without rewriting prior accrual',()=>{const at=local(2024,3,1),c={...contract,prepayments:[{date:'2024-03-01',amount:20000000,mode:'payment'}]},m=rp.loanMetric(c,at,at),base=rp.loanMetric(contract,at,at);const a=rp.loanTimeline(m,at),b=rp.loanTimeline(base,at);near(a.accrued,b.accrued);assert.ok(a.future<b.future);near(a.accrued+a.future,m.plan.totalInterest);});
test('overdraft forecast requires future maturity and uses used balance only',()=>{const at=local(2026,12,2),m=rp.loanMetric(od,at,at),a=rp.loanTimeline(m,at);near(a.future,1e7*.05/365*((m.plan.maturity-at)/86400000));for(const maturity of ['', '2026-12-01']){const h={...od,maturity},m=rp.loanMetric(h,at,at);assert.equal(rp.loanTimeline(m,at).future,null);}assert.equal(rp.loanTimeline(rp.loanMetric(loan,now,midnight),now).future,null);});
test('partial forecast never masquerades as entire portfolio or future net',()=>{const i=rp.interestSummary([{today:1,accrued:50,future:150}]),c=rp.interestSummary([{today:3,accrued:30,future:70},{today:4,accrued:20,future:null}]),n=rp.netTimeline(i,c);assert.equal(c.known,1);assert.equal(c.count,2);assert.equal(c.lifetime,100);assert.equal(c.accrued,50);assert.equal(c.future,70);assert.equal(n.today,-6);assert.equal(n.accrued,0);assert.equal(n.future,null);assert.equal(n.lifetime,null);});
test('complete forecasts, empty portfolio, and zero-interest contracts',()=>{const i=rp.interestSummary([{today:4,accrued:100,future:200}]),c=rp.interestSummary([{today:6,accrued:150,future:250}]);assert.deepEqual(rp.netTimeline(i,c),{today:-2,accrued:-50,future:-50,lifetime:-100,complete:true});const z=rp.interestSummary([]);assert.equal(z.future,0);assert.equal(z.lifetime,0);assert.equal(z.complete,true);const r=rp.interestSummary([{today:0,accrued:0,future:0}]);assert.equal(r.known,1);assert.equal(r.complete,true);});

// v4.1: protection classification must never turn an unknown disclosure into a verified claim.
const protect41=require('../site/protection.js');
const cls41=(row,view='dc')=>protect41.classify(row,view);
test('v4.1 explicit DC protection and contrary ELB disclosure are distinguished',()=>{
  assert.equal(cls41({type:'은행·기타 예금',issuer:'국민은행',protect:'보호'}).status,'confirmed');
  assert.equal(cls41({type:'ELB/DLB',issuer:'SK증권 ELB',protect:'미확인'}).status,'nonprotected');
  assert.equal(cls41({type:'ELB/DLB',protect:'보호'}).status,'unknown');
  assert.equal(cls41({type:'저축은행 예금',protect:'비보호'}).status,'nonprotected');
});
test('v4.1 source category provides only a type-level classification',()=>{
  for(const category of ['은행 예적금','저축은행 예적금','이율보증형 보험']){
    assert.equal(cls41({category,protect:'미확인'},'irp').status,'type');
  }
  assert.equal(cls41({type:'은행·기타 예금',issuer:'알 수 없는 제공기관',protect:'미확인'}).status,'unknown');
  assert.equal(cls41({category:'증권금융회사 예탁금'},'irp').status,'unknown');
  assert.equal(cls41({category:'정부보증채'},'irp').status,'nonprotected');
});
test('v4.1 ELB, DLB, RP and commercial paper are excluded from protection',()=>{
  for(const category of ['원리금파생상품결합사채','발행어음 및 표지어음','환매조건부 매수계약','RP'])assert.equal(cls41({category},'irp').status,'nonprotected');
  assert.equal(cls41({category:'은행 예적금',protect:'보호'},'db').status,'nonprotected');
});
test('v4.1 ordinary savings distinguish bank, cooperatives, postal state and unknown',()=>{
  const d={kind:'deposit',name:'정기예금'};
  assert.equal(cls41({...d,source_id:'fss-bank-deposit'},'ordinary').status,'type');
  assert.equal(cls41({...d,source_id:'cu-deposit'},'ordinary').regime,'신협중앙회');
  assert.equal(cls41({...d,source_id:'mg'},'ordinary').regime,'새마을금고중앙회');
  assert.equal(cls41({...d,bank:'우체국',source_id:'post'},'ordinary').status,'state');
  assert.equal(cls41({category:'우체국 예적금'},'irp').status,'state');
  assert.equal(cls41({...d,source_id:'other'},'ordinary').status,'unknown');
  assert.equal(cls41({...d,source_id:'mg',name:'출자금'},'ordinary').status,'nonprotected');
});
test('v4.1 annuity fund and insurance use distinct labels, not guaranteed investment returns',()=>{
  assert.equal(cls41({annuity_feed:'performance',sector_label:'자산운용',product:'주식형 연금저축펀드'},'annuity').status,'nonprotected');
  assert.equal(cls41({annuity_feed:'insurance',product:'연금저축보험'},'annuity').status,'type');
  assert.equal(cls41({annuity_feed:'performance',sector_label:'생명보험',product:'변액연금저축보험'},'annuity').status,'unknown');
  assert.equal(cls41({annuity_feed:'performance',sector_label:'은행',product:'연금저축신탁'},'annuity').status,'type');
  assert.equal(cls41({guarantee_status:'원금보장',product:'알 수 없는 상품'},'annuity').status,'unknown');
});
test('v4.1 safety filter includes only known protection types, explicit and postal labels',()=>{
  for(const status of ['confirmed','type','state','nonprotected','unknown']){
    assert.equal(protect41.matches({status},'eligible'),['confirmed','type','state'].includes(status));
    assert.equal(protect41.matches({status},'confirmed'),status==='confirmed');
    assert.equal(protect41.matches({status},'all'),true);
  }
});

// v4.2: cumulative principal and paid interest exclude unpaid accrued interest.
test('v4.2 repayment totals change at scheduled due date, not every live tick',()=>{
  const at=local(2024,2,1),before=rp.loanMetric(contract,at-1,at-1),after=rp.loanMetric(contract,at,at),row=after.plan.rows[0];
  assert.equal(before.principalPaid,0);assert.equal(before.paidInterest,0);assert.equal(before.paidTotal,0);assert.ok(before.accrued>0);
  near(after.principalPaid,row.principal);near(after.scheduledPrincipal,row.principal);near(after.paidTotal,row.payment);near(after.paidInterest,row.interest);near(after.principalReduction,after.plan.principal-after.balance);
  const mid=rp.loanMetric(contract,local(2024,2,15),local(2024,2,15));near(mid.paidTotal,after.paidTotal);assert.ok(mid.accrued>mid.paidInterest);
});
test('v4.2 principal equal, bullet, grace and zero rate close correctly',()=>{
  for(const method of ['equal','principal','bullet']){
    const h={...contract,amount:'12000000',term:'12',method,grace:'2',rate:'0'},p=rp.buildPlan(h),start=rp.loanMetric(h,p.rows[0].due,p.rows[0].due),last=rp.loanMetric(h,p.maturity,p.maturity);
    assert.equal(start.principalPaid,0);near(last.principalPaid,p.principal);near(last.paidTotal,p.principal);assert.equal(last.paidInterest,0);assert.equal(last.balance,0);
  }
});
test('v4.2 partial repayments count on their event dates including mid-period and due date',()=>{
  for(const mode of ['payment','term']){
    const h={...contract,prepayments:[{date:'2024-02-01',amount:20000000,mode},{date:'2024-02-16',amount:10000000,mode}]},p=rp.buildPlan(h);
    for(const at of [local(2024,1,31),local(2024,2,1),local(2024,2,15),local(2024,2,16),p.maturity]){
      const m=rp.loanMetric(h,at,at),expected=p.prepayments.filter(e=>e.at<=at).reduce((a,e)=>a+e.amount,0);
      near(m.prepaidPrincipal,expected);near(m.principalPaid,m.scheduledPrincipal+expected);near(m.principalPaid,p.principal-m.balance);near(m.paidTotal,m.principalPaid+m.paidInterest);
    }
    near(rp.loanMetric(h,p.maturity,p.maturity).principalPaid,p.principal);
  }
});
test('v4.2 balance corrections never masquerade as paid principal',()=>{
  for(const round of ['0','2'])for(const correctBalance of ['50000000','110000000']){
    const h={...contract,term:'12',correctRound:round,correctBalance},p=rp.buildPlan(h),at=local(2024,4,1),m=rp.loanMetric(h,at,at);
    near(m.principalPaid,p.rows[m.paid-1].paidTotal);near(m.correctionDelta,p.adjustment);near(m.principalReduction,p.principal-m.balance);near(m.paidTotal,m.principalPaid+m.paidInterest);assert.notEqual(m.principalPaid,m.principalReduction);
  }
});
test('v4.2 aggregate separates revolving repayments and excludes missing data',()=>{
  const at=local(2026,12,5),a=rp.loanMetric(contract,at,at),b=rp.loanMetric({...contract,method:'principal',prepayments:[{date:'2024-03-01',amount:10000000,mode:'payment'}]},at,at),o=rp.loanMetric({...od,transactions:[{date:'2026-12-02',kind:'repay',amount:3000000},{date:'2026-12-03',kind:'draw',amount:2000000}]},at,at),s=rp.repaymentSummary([a,b,o,rp.loanMetric(loan,at,at),null]);
  assert.equal(s.contracts,2);assert.equal(s.overdrafts,1);assert.equal(s.unknown,2);near(s.principalPaid,a.principalPaid+b.principalPaid);near(s.paidInterest,a.paidInterest+b.paidInterest);near(s.paidTotal,a.paidTotal+b.paidTotal);assert.equal(s.overdraftRepaid,3000000);
});
test('v4.2 loan repayment cards show totals, recorded credit repayments and correction notes in UI',()=>{
  const html=fs.readFileSync(path.join(__dirname,'../site/index.html'),'utf8'),inline=html.match(/<script>([\s\S]*?)<\/script>/)[1],math=inline.slice(inline.indexOf('const rpSecYear='),inline.indexOf('function rpNum(')),declarations=math.slice(0,math.indexOf('function rpLoad('))+math.slice(math.indexOf('function rpPayment('));
  const at=local(2026,12,5),a={...contract,correctRound:'2',correctBalance:'90000000'},b={...od,transactions:[{date:'2026-12-02',kind:'repay',amount:3000000}]};
  const elements=new Map(),store=new Map([[rp.keys.loans,JSON.stringify([a,b,loan])]]),get=id=>{if(!elements.has(id))elements.set(id,{textContent:'',innerHTML:'',value:'',style:{},classList:{toggle(){}},querySelector(){return null}});return elements.get(id)};
  const ctx=vm.createContext({Date:class extends Date{constructor(...args){super(...(args.length?args:[at]))}static now(){return at}},document:{getElementById:get,body:{classList:{contains:()=>false}}},location:{hash:''},localStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)},rpHold:{deposit:[],saving:[],dc:[]},favorites:new Set(),setInterval:()=>0,console});
  vm.runInContext(declarations+'\n'+source,ctx);
  const fmt=n=>'₩'+Math.round(n).toLocaleString('ko-KR'),m=rp.loanMetric(a,at,at);
  for(const [id,k] of [['rp42PrincipalPaid','principalPaid'],['rp42InterestPaid','paidInterest'],['rp42PaidTotal','paidTotal'],['rp3-loans-0-principalPaid','principalPaid'],['rp3-loans-0-paidTotal','paidTotal']])assert.equal(get(id).textContent,fmt(m[k]));
  assert.equal(get('rp42OverdraftPaid').textContent,'₩3,000,000');assert.equal(get('rp3-loans-1-repaid').textContent,'₩3,000,000');assert.equal(get('rp42Correction').hidden,false);assert.match(get('rp42Correction').textContent,/보정 차액/);assert.match(get('rp42Coverage').textContent,/미확인/);
  assert.match(get('rp3LoanRows').innerHTML,/현재까지 갚은 금액/);assert.match(get('rp3LoanRows').innerHTML,/누적 원금 상환/);
});
