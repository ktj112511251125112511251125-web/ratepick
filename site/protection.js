/* RATEPICK protection classification. Presentation only; never changes raw disclosures.
 * See FSC 2025-07-22 Q&A: https://www.fsc.go.kr/po020201/84975
 * Postal savings: https://www.law.go.kr/LSW/lsLawLinkInfo.do?chrClsCd=010102&lsJoLnkSeq=900336628
 * DC/IRP and DB distinction: https://kbthink.com/pension/retirement/retirement-pension-deposit-protection.html
 */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RatepickProtection=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const FSC='https://www.fsc.go.kr/po020201/84975';
  const POST='https://www.law.go.kr/LSW/lsLawLinkInfo.do?chrClsCd=010102&lsJoLnkSeq=900336628';
  const DB='https://kbthink.com/pension/retirement/retirement-pension-deposit-protection.html';
  const norm=x=>String(x??'').replace(/\s+/g,'').toUpperCase();
  const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const result=(status,label,reason,regime='',url=FSC)=>({status,label,reason,regime,url});
  const unknown=(reason='상품별 보호 여부를 확인할 근거가 부족합니다.')=>result('unknown','미확인',reason);
  const no=(reason)=>result('nonprotected','비보호',reason);
  const yes=(reason,regime='예금보험공사')=>result('confirmed','공시상 보호',reason,regime);
  const type=(reason,regime='예금보험공사')=>result('type','보호 대상 유형',reason+' 상품설명서 및 보호대상 등록부에서 최종 확인하세요.',regime);
  const state=()=>result('state','국가 지급 책임','우체국예금·보험에 관한 법률 제4조. 일반 예금보험과 다른 제도입니다.','국가',POST);
  const options=[['all','전체 상품'],['eligible','보호 유형·공시 확인·국가 지급'],['confirmed','공시상 보호 확인만'],['type','보호 대상 유형만 (개별 미확인)'],['state','국가 지급 책임만'],['nonprotected','비보호 대상만'],['unknown','미확인만']];
  function explicit(r){const p=norm(r.protect);if(['보호','예금자보호','보호대상','예금자보호대상'].includes(p))return 'yes';if(['비보호','미보호','비대상','보호제외','예금자보호비대상'].includes(p))return 'no';return '';}
  function classify(r={},view='ordinary'){
    const p=explicit(r),cat=norm(r.disclosed_category||r.category||r.type),kind=norm(r.type),sector=norm(r.sector_label||r.sector),name=norm([r.issuer,r.product,r.disclosed_product,r.name,r.bank,r.institution].filter(Boolean).join(' ')),sid=String(r.source_id||'');
    if(view==='db')return result('nonprotected','DB 비보호','DB형 퇴직연금은 예금자보호법상 보호되지 않습니다. 회사가 운용하는 제도입니다.','',DB);
    // Exclusion checks use product names/categories, not provider names or broad text such as notes.
    const risk= /ELB|DLB|원리금파생상품결합사채|파생결합사채|발행어음|표지어음|환매조건부|후순위채|정부보증채|출자금/.test(cat+kind+name)||kind==='RP'||cat==='RP'||/(?:^|[^A-Z])RP(?:$|[^A-Z])/.test(String(r.disclosed_product||r.product||r.name||'').toUpperCase());
    const fund=view==='annuity'&&r.annuity_feed!=='insurance'&&(/펀드|투자신탁|ETF|집합투자|실적배당/.test(cat+name)||sector==='자산운용');
    if(view==='annuity'&&/변액/.test(cat+name)&&!risk&&!fund)return unknown('변액보험의 최저보증 부분과 그 외 부분은 보호 범위가 다를 수 있습니다. 개별 약관 확인이 필요합니다.');
    if(risk||fund){if(p==='yes')return unknown('원본 보호 표시와 비보호 상품 유형이 상충합니다. 원문 확인 전 보호로 분류하지 않습니다.');return no('예금자보호 대상이 아닌 금융투자상품 또는 출자·채권 유형입니다. 원금 지급 약정과 예금자보호는 다릅니다.');}
    if(p==='no')return no('수집 원본에 비보호로 표시된 상품입니다.');
    const postal= (view==='ordinary'&&sid==='post'&&/우체국/.test(name))||((view==='dc'||view==='irp')&&(cat==='우체국예적금'||/우체국/.test(name)&&/예금|적금/.test(cat+kind+name)));
    if(postal)return state();
    if(p==='yes')return yes('수집 원본의 예금자보호 항목에 보호로 표시되어 있습니다. 최신 약관 및 합산 한도를 확인하세요.');
    if(view==='ordinary'){
      if(!['deposit','saving'].includes(r.kind))return unknown();
      if(/^fss-(?:bank|savings)-(?:deposit|saving)$/.test(sid))return type('금융감독원 은행·저축은행 예·적금 공시 유형입니다.');
      const co={mg:'새마을금고중앙회','cu-deposit':'신협중앙회','cu-saving':'신협중앙회',cu:'신협중앙회',nh:'농협중앙회',suhyup:'수협중앙회',forest:'산림조합중앙회'};
      if(Object.hasOwn(co,sid))return type('상호금융 예·적금 공시 유형입니다. 각 조합·금고별 합산 한도를 확인하세요.',co[sid]);
    }else if(view==='dc'||view==='irp'){
      if(['은행예적금','저축은행예적금','은행정기예금','저축은행정기예금'].includes(cat)||kind==='저축은행예금'||(kind==='은행·기타예금'&&/은행/.test(name)&&!/증권금융|예탁금/.test(cat+name)))return type('DC·IRP의 은행·저축은행 예금 유형입니다. 제공 금융회사별 보호상품 합산 기준을 확인하세요.');
      if(['이율보증형보험','이율보증형보험(GIC)'].includes(cat)||kind==='이율보증형보험(GIC)')return type('DC·IRP의 이율보증형 보험(GIC) 유형입니다. 해당 계약이 보호 대상인지 확인하세요.');
    }else if(view==='annuity'){
      if(r.annuity_feed==='insurance'||(/생명보험|손해보험/.test(sector)&&/연금저축/.test(name)&&!/변액/.test(cat+name)))return type('연금저축보험 유형입니다. 보호 대상 계약 및 해약환급금 기준을 확인하세요.');
      if(sector==='은행'&&/연금저축신탁/.test(name))return type('연금저축신탁 유형입니다. 보호 대상 계약을 확인하세요.');
    }
    return unknown();
  }
  function matches(info,filter){return !filter||filter==='all'||(filter==='eligible'?['confirmed','type','state'].includes(info.status):info.status===filter);}
  function badge(info){return `<span class="rp-protection rp-protection-${esc(info.status)}" title="${esc(info.reason)}">${esc(info.label)}</span>${info.regime?`<small class="rp-protection-regime">${esc(info.regime)}</small>`:''}`;}
  function optionHTML(defaultValue='all'){return options.map(([v,l])=>`<option value="${v}"${defaultValue===v?' selected':''}>${esc(l)}</option>`).join('');}
  function summary(rows,view){const n={confirmed:0,type:0,state:0,nonprotected:0,unknown:0};for(const r of rows)n[classify(r,view).status]++;return `공시상 보호 ${n.confirmed.toLocaleString('ko-KR')} · 보호 유형 ${n.type.toLocaleString('ko-KR')} · 국가 지급 ${n.state.toLocaleString('ko-KR')} · 비보호 ${n.nonprotected.toLocaleString('ko-KR')} · 미확인 ${n.unknown.toLocaleString('ko-KR')}`;}
  return {classify,matches,badge,optionHTML,summary,FSC,POST,DB};
});
