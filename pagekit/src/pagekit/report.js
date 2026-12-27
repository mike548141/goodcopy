/* The report page's script (see reportview.py). Comments are stripped before it ships.

   What may be written as HTML, and what may not. Everything in the view is text from
   outside, so it goes through esc() or num() on its way into markup. Three things are
   written as they come:
     - the fields that may carry Markdown (HTML_FIELDS in reportview.py), which that
       module has already turned into safe HTML or escaped;
     - the page's own words (say, para), whose tags that module limits to a short list,
       and whose fields must be given escaped;
     - the caller's own sections (after).
   So a new `${x}` in a template is esc(x), unless x is one of those. */
const PAGE=JSON.parse(document.getElementById('report-data').textContent);
const DATA=PAGE.rows, SUMMARY=PAGE.summary, META=PAGE.observation, DIFF=PAGE.diff;
const STAGES=PAGE.stages, EVIDENCE=PAGE.evidence, LABELS=PAGE.labels;
const BODIES=PAGE.bodies, STAMP=PAGE.stamp, WORDS=PAGE.words, SECTIONS=PAGE.sections;
const el=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const _ENT={'&amp;':'&','&lt;':'<','&gt;':'>','&quot;':'"','&#x27;':"'","&#39;":"'"};
const plain=h=>String(h==null?'':h).replace(/<[^>]*>/g,'')
  .replace(/&(amp|lt|gt|quot|#x27|#39);/g,m=>_ENT[m]);
const EX=STAGES.executive||{}, AR=STAGES.architect||{};
const {org:organisation}=PAGE;
const ORG=esc(organisation||'the organisation');
/* A word of the page with its {fields} filled. The values are HTML: escape them first. */
const say=(k,v)=>WORDS[k].replace(/\{(\w+)\}/g,(m,n)=>n==='org'?ORG:v&&n in v?v[n]:m);
/* Leaves out a heading or a paragraph with nothing in it, such as one whose word is empty. */
const tidy=h=>h.replace(/<(p|h[2-4])(?: [^<>]*)?><\/\1>/g,'');
/* The same as plain text, for a tooltip or a drawing, where a tag has no place. */
const said=(k,v)=>esc(plain(say(k,v)));
/* The caller's own section that follows a section of the page, or nothing. */
const after=(stage,section)=>SECTIONS[stage+':'+section]||'';
const SAME_FACT=LABELS.same_fact, DECIDED=LABELS.basis_decided;
const SRC_LABELS=LABELS.sources||{};
const srcLabel=k=>SRC_LABELS[k]||k;
const LANG=document.documentElement.lang||undefined;
const num=n=>n==null?'—':esc(n.toLocaleString(LANG));
const verdictHelp=v=>{const k='verdict_'+(v==='n/a'?'na':v);return k in WORDS?said(k):'';};
const VERDICT_LABEL={unknown:'gap'};
const vlabel=v=>VERDICT_LABEL[v]||v;
const vslug=v=>String(v).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'x';
const bv=SUMMARY.by_verdict||{};
const VERDICT_ORDER=LABELS.verdicts||[];
const vrank=v=>{const i=VERDICT_ORDER.indexOf(v);return i<0?VERDICT_ORDER.length:i;};
el('cards').innerHTML=
  `<div class="cardhead">${say('verdicts_heading')}</div><div class="cardrow">`
 +Object.entries(bv).sort((a,b)=>vrank(a[0])-vrank(b[0]))
   .map(([k,v],i)=>`<div class="card v-${vslug(k)}${i===0&&v?' worst':''}" title="${verdictHelp(k)}">`
      +`<div class="n vtext-${vslug(k)}">${esc(v)}</div><div class="l">${esc(vlabel(k))} assets</div></div>`).join('')
 +`<div class="card" title="${said('verdicts_total')}"><div class="n">${esc(SUMMARY.total_assets)}</div>`
    +`<div class="l">total assets</div></div></div>`;
const pill=v=>`<span class="pill v-${vslug(v)}" title="${verdictHelp(v)}">${esc(vlabel(v))}</span>`;
const stdPill=d=>d.standards_verdict
  ?`<span class="std-pill" title="${esc(d.standards_requirement)} ${said('standard_unmet')}">⚠ ${esc(d.standards_verdict)}</span>`:'';
const cat=d=>(d.extra&&d.extra.category)||'—';
const svc=d=>{const p=d.protocol||'—';const n=String(d.port||'').split('/')[0];
  return n?`${p}/${n}`:p;};
function warningsMarkup(){
 let html='';
 if(META.degraded)
   html+=`<div class="diffwarn stop">${say('degraded')}`
       +(((META.failed_collectors||[]).length)?' '+say('degraded_which',{sources:META.failed_collectors.map(s=>esc(srcLabel(s))).join(', ')}):'')
       +`</div>`;
 if(!DIFF)return html;
 const lost=DIFF.coverage_lost||[];
 if(lost.length)
   html+=`<div class="diffwarn">${say('lost',{n:lost.length})}<ul>`
       +lost.map(x=>`<li>${say('lost_source',{source:esc(srcLabel(x.source))})} <span class="l">(${x.reason?esc(x.reason):say('lost_reason')})</span>`
          +`</li>`).join('')
       +`</ul>${say('lost_note')}</div>`;
 return html;
}
el('banners').innerHTML=warningsMarkup();

/* ── where the findings come from, and which copy this is ── */
function sourcesMarkup(){
 const rows=(BODIES||[]).map(b=>
   `<dt>${esc(String(b.name).replace(/^the /,'The '))}</dt><dd>${esc(b.what)}</dd>`).join('');
 let h=rows?`<h2>${say('sources_heading')}</h2><p>${say('sources_intro')}</p><dl class="srcbodies">${rows}</dl>`:'';
 const st=STAMP||{};
 const bits=[];
 if(st.observed)bits.push(`<dt>${say('copy_measured')}</dt><dd>${esc(st.observed)}</dd>`);
 if(st.scans_measured)
   bits.push(`<dt>${say('copy_scans')}</dt><dd>${esc(st.scans_measured)}</dd>`);
 for(const r of (st.rereads||[]))
   bits.push(`<dt>${say('copy_reread',{at:esc(r.at)})}</dt><dd>${esc(r.readers||'')}</dd>`);
 if(st.rendered_at)bits.push(`<dt>${say('copy_applied')}</dt><dd>${esc(st.rendered_at)}</dd>`);
 if(st.decisions_applied)
   bits.push(`<dt>${say('copy_set')}</dt><dd class="mono">${esc(st.decisions_applied)}</dd>`);
 if(st.tool)bits.push(`<dt>${say('copy_tool')}</dt><dd class="mono">${esc(st.tool)}</dd>`);
 if(st.grading)bits.push(`<dt>${say('copy_grading')}</dt><dd class="mono">${esc(st.grading)}</dd>`);
 if(bits.length){
  h+=`<h3>${say('copy_heading')}</h3>`;
  h+=`<p>${say('copy_note')}</p>`;
  h+=`<dl class="srcstamp">${bits.join('')}</dl>`;
 }
 return h;
}
el('sources').innerHTML=tidy(sourcesMarkup());

/* ── the engineer part: gaps, tabs and the inventory ── */
/* The gap lists are parallel: one value per gap in each. */
const GAPS=SUMMARY.gaps||[];
const GAP_KINDS=SUMMARY.gap_kinds||[];
const GAP_IMPACTS=SUMMARY.gap_impacts||[];
const GAP_IMPACT_KINDS=SUMMARY.gap_impact_kinds||[];
const GAP_HARVESTS=SUMMARY.gap_harvests||[];
const GAP_LABELS=LABELS.gaps.kinds;
const GAP_IMPACT_LABELS=LABELS.gaps.impacts;
const GAP_IMPACT_UNWRITTEN=LABELS.gaps.impact_unwritten.text;
const GAP_UNWRITTEN_KIND=LABELS.gaps.impact_unwritten.kind;
const GAP_NATURES=SUMMARY.gap_natures||[];
const GAP_NATURE_LABELS=LABELS.gaps.natures;
const GAP_NATURE_UNSTATED=LABELS.gaps.nature_unstated.text;
const GAP_UNSTATED_NATURE=LABELS.gaps.nature_unstated.kind;
function gapGroups(){
 const buckets=Object.create(null);
 GAPS.forEach((g,i)=>{
  const k=GAP_KINDS[i]&&GAP_LABELS[GAP_KINDS[i]]?GAP_KINDS[i]:'unclassified';
  const ik=GAP_IMPACT_LABELS[GAP_IMPACT_KINDS[i]]?GAP_IMPACT_KINDS[i]:GAP_UNWRITTEN_KIND;
  const nt=GAP_NATURE_LABELS[GAP_NATURES[i]]?GAP_NATURES[i]:GAP_UNSTATED_NATURE;
  (buckets[k]=buckets[k]||[]).push({text:g,impact:GAP_IMPACTS[i]||'',
    impact_kind:ik,harvest:GAP_HARVESTS[i]||'',nature:nt});
 });
 return Object.keys(GAP_LABELS).filter(k=>buckets[k]&&buckets[k].length)
   .map(k=>({kind:k,heading:(GAP_LABELS[k]||[])[0],gloss:(GAP_LABELS[k]||[])[1],items:buckets[k]}));
}
function gapItemMarkup(it){
 const unwritten=it.impact_kind===GAP_UNWRITTEN_KIND||!it.impact;
 const nature=GAP_NATURE_LABELS[it.nature]||[];
 const label=(GAP_IMPACT_LABELS[it.impact_kind]||[])[0];
 return `<li>${it.text}<div class="gapimpact${unwritten?' unwritten':''}"><span class="ikind ${esc(it.impact_kind)}">${esc(label)}</span> ${unwritten?esc(GAP_IMPACT_UNWRITTEN):esc(it.impact)}</div><div class="gapnature${it.nature===GAP_UNSTATED_NATURE?' unwritten':''}"><span class="nkind ${esc(it.nature)}">${esc(nature[0])}</span> ${it.nature===GAP_UNSTATED_NATURE?esc(GAP_NATURE_UNSTATED)
      :esc(nature[1])}</div>`
  +(it.harvest?`<div class="gapharvest">${say('gap_close',{harvest:it.harvest})}</div>`:'')
  +`</li>`;
}
function gapsMarkup(){
 const groups=gapGroups();
 if(!groups.length)return '';
 return groups.map(g=>'<div class="gaps"><b>⚠️ '+esc(g.heading)+` (${g.items.length})</b>`+
   `<div class="gapgloss">${esc(g.gloss)}</div><ul>`+
   g.items.map(gapItemMarkup).join('')+'</ul></div>').join('');
}
el('gaps').style.display='none';
function workUnitCount(){
 const T=((STAGES.architect||{}).remediation||{}).totals||{};
 return T.work_units||0;
}
function tabViews(){
 const v=[{k:'inventory',label:said('tab_inventory')}];
 if(workUnitCount())v.push({k:'work',label:said('tab_work',{n:esc(workUnitCount())})});
 if(GAPS.length)v.push({k:'gaps',label:said('tab_gaps',{n:GAPS.length})});
 return v.length>1?v:[];
}
function tabsMarkup(){
 return tabViews().map((v,i)=>`<button role="tab" id="tab-${v.k}" aria-controls="panel-${v.k}"`+
   ` aria-selected="${i===0?'true':'false'}">${v.label}</button>`).join('');
}
function selectTab(k){
 tabViews().forEach(v=>{
  const on=v.k===k;
  el('panel-'+v.k).hidden=!on;
  el('tab-'+v.k).setAttribute('aria-selected',on?'true':'false');
 });
}
function renderTabs(){
 const views=tabViews();
 if(!views.length)return;
 el('tabs').hidden=false;
 el('tabs').innerHTML=tabsMarkup();
 el('panel-work').innerHTML=tidy(workMarkup());
 el('panel-gaps').innerHTML=tidy(gapsMarkup());
 views.forEach((v,i)=>{
  const p=el('panel-'+v.k);
  p.setAttribute('role','tabpanel');
  p.setAttribute('aria-labelledby','tab-'+v.k);
  const b=el('tab-'+v.k);
  b.onclick=()=>selectTab(v.k);
  b.onkeydown=e=>{
   const d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;
   if(!d)return;
   e.preventDefault();
   const n=views[(i+d+views.length)%views.length].k;
   selectTab(n);el('tab-'+n).focus();
  };
 });
 selectTab('inventory');
}
[...new Set(DATA.map(d=>d.data_state))].forEach(s=>el('state').add(new Option(s,s)));
[...new Set(DATA.map(d=>d.verdict))].forEach(s=>el('verdict').add(new Option(s,s)));
[...new Set(DATA.map(d=>d.source_class).filter(Boolean))].forEach(s=>el('srcclass').add(new Option(s,s)));
[...new Set(DATA.map(d=>d.disposition).filter(Boolean))].forEach(s=>el('disposition').add(new Option(s,s)));
function srcPill(d){
 if(!d.source_class)return '';
 const cls=(d.source_class==='public'||d.source_class==='private')?d.source_class:'unknown';
 const title=(d.source_name||'source not recorded')+' · collected '+(d.collected_at||'date unknown');
 return `<span class="pill src-${cls}" title="${esc(title)}">${esc(d.source_class)}</span>`;
}
const DISP_LABELS=LABELS.tracks||{};
const ENDCOND=LABELS.end_conditions;
function endCondition(d){
 const until=String(d.disposition_until||'').trim();
 if(until)return {state:'until',
   text:ENDCOND.until_template.replace('{until}',until),note:ENDCOND.until_note};
 if((ENDCOND.acceptance_tracks||[]).indexOf(d.disposition)>=0)
   return {state:'open-ended',text:ENDCOND.open_text,note:ENDCOND.open_note};
 return {state:'not-applicable',text:'',note:''};
}
function dispPill(d){
 if(!d.disposition)return '';
 const decided=d.disposition_basis===DECIDED;
 const label=(DISP_LABELS[d.disposition]||d.disposition)+(decided?'':' · proposed');
 const title=`${d.disposition} — `+(d.disposition_reason?plain(d.disposition_reason)+' — ':'')+
   plain(say(decided?'track_decided':'track_proposed'))+
   (d.disposition_until?plain(say('track_until',{until:esc(d.disposition_until)})):'')+
   (d.pqc_deadline?plain(say('track_quantum',{deadline:esc(d.pqc_deadline)})):'');
 return `<span class="disp-pill ${vslug(d.disposition)} ${decided?'decided':'proposed'}" title="${esc(title)}">${esc(label)}</span>`;
}
const EFFORT_RANK={S:1,M:2,L:3,XL:4};
function effortBadge(d){
 if(!d.effort)return '';
 const r=EFFORT_RANK[d.effort]||0;
 const segs=[1,2,3,4].map(i=>`<i class="seg${i<=r?' on':''}"></i>`).join('');
 return `<span class="effort" title="Effort: ${esc(d.effort)}"><span class="bar">${segs}</span><b>${esc(d.effort)}</b></span>`;
}
function effortSummary(items){
 const counts=Object.create(null),shared=Object.create(null),seen=new Set();
 items.forEach(i=>{
  if(!i.effort)return;
  if(i.effort_group){
   if(seen.has(i.effort_group))return;
   seen.add(i.effort_group);
   shared[i.effort]=(shared[i.effort]||0)+1;
  }else counts[i.effort]=(counts[i.effort]||0)+1;
 });
 const parts=Object.keys(counts).sort((a,b)=>(EFFORT_RANK[b]||0)-(EFFORT_RANK[a]||0)).map(k=>`${counts[k]}×${k}`)
  .concat(Object.keys(shared).sort((a,b)=>(EFFORT_RANK[b]||0)-(EFFORT_RANK[a]||0)).map(k=>`${shared[k]}×${k} shared`));
 return parts.join(', ');
}
const usageHelp=d=>{const k='usage_'+d.usage_band;return k in WORDS?said(k):'';};
function usageChip(d){
 if(!usageHelp(d))return '';
 return `<span class="flag usage-${vslug(d.usage_band)}" title="${usageHelp(d)}">usage: ${esc(d.usage_band)}</span>`;
}
function usageCell(d){
 if(!d.usage_band)return esc(d.usage_count||'');
 if(d.usage_band==='unknown')
   return `<span class="usage-unknown" title="${said('usage_unknown')}">not measured</span>`;
 return `<b>${esc(d.usage_band)}</b>`+(d.usage_count?` <span class="l" style="color:var(--mut)">${esc(d.usage_count)}</span>`:'');
}
function groupUsage(items){
 const n=items.reduce((s,i)=>s+(Number(i.usage_count)||0),0);
 const blind=items.filter(i=>i.usage_band==='unknown').length;
 if(!n&&!blind)return '';
 return (n?num(n):'—')
   +(blind?` <span class="l usage-unknown" title="${said('uncounted_usage',{n:num(blind)})}">(${blind} not measured)</span>`:'');
}
function identity(d){
 const head=esc(d.host||d.name);
 const bits=[];
 if(d.port)bits.push(`<span class="where">port ${esc(d.port)}</span>`);
 if(d.role)bits.push(d.role);
 if(d.serial&&d.verdict!=='strong')bits.push(`serial ${esc(d.serial)}`);
 return head+(bits.length?`<span class="role">${bits.join(' · ')}</span>`:'');
}
function detail(d){
 const rows=[];
 if(d.notes)rows.push(`<div class="d-finding">${d.notes}</div>`);
 const facts=[];
 if(d.protocol_versions&&d.protocol_versions.length)
   facts.push('<span class="mono">'+esc(d.protocol_versions.join(' '))+'</span>');
 (d.flags||[]).forEach(f=>facts.push(`<span class="flag">${esc(f)}</span>`));
 if(d.usage_band)facts.push(usageChip(d));
 if(facts.length)rows.push(`<div class="d-facts">${facts.join('')}</div>`);
 if(d.standards_verdict)rows.push(
   `<div class="d-std"><b>Fails ${esc(d.standards_requirement)}</b>`
   +(d.standards_observed?`<div>Observed: <span class="mono">${esc(d.standards_observed)}</span></div>`:'')
   +(d.standards_citation?`<span class="cite">Authority: ${esc(d.standards_citation)}</span>`:'')
   +`<span class="cite">${esc(SAME_FACT)}</span></div>`);
 const ec=endCondition(d);
 if(ec.text)rows.push(`<div class="d-until"><b>${esc(ec.text)}</b> <span style="color:var(--mut)">${esc(ec.note)}</span></div>`);
 const prov=[];
 if(d.source_class)prov.push(`<span>${esc(d.source_name||'source not recorded')}</span>`
    +`<span>collected ${esc(d.collected_at||'date unknown')}</span>`);
 if(d.disposition)prov.push(`<span>${d.disposition_basis===DECIDED?'decided':'proposed'}${d.disposition_reason?': '+d.disposition_reason:''}</span>`);
 if(prov.length)rows.push(`<div class="d-prov">${prov.join('')}</div>`);
 let s=[rows.join('')];
 if(d.pqc_deadline){const fl=d.flags||[],
   kx=fl.indexOf('quantum-vulnerable-kex')>=0, sg=fl.indexOf('quantum-vulnerable-signature')>=0,
   why=kx&&sg?say('quantum_both')
     :kx?say('quantum_exchange')
     :sg?say('quantum_signature')
     :say('quantum_other');
  s.push(`<span class="pqc-meta" title="${said('quantum_title',{why:why,deadline:esc(d.pqc_deadline)})}">${say('quantum_pill',{deadline:esc(d.pqc_deadline)})}</span>`);}
 return s.filter(Boolean).join(' ');}

/* ── the second level under a row: what proved it, the fix, the flows, the standards ── */
/* The evidence rows are in the same order as the inventory's. */
const EVI_INDEX=new Map();DATA.forEach((d,i)=>EVI_INDEX.set(d,i));
const EVI_MAX_FACTS=14;
const EVI_TOOL_KEYS=new Set(['plugin']);
function eviFacts(d){
 const ex=d.extra||{},keys=Object.keys(ex).filter(k=>!EVI_TOOL_KEYS.has(k));
 if(!keys.length)return `<p class="sub">${say('particulars_none')}</p>`;
 const shown=keys.slice(0,EVI_MAX_FACTS);
 let h='<dl>'+shown.map(k=>{
   const v=ex[k];
   const t=(v==null)?'—':(Array.isArray(v)?v.join(', '):String(v));
   return `<dt>${esc(k)}</dt><dd>${esc(t)||'—'}</dd>`;
 }).join('')+'</dl>';
 if(keys.length>shown.length)
   h+=`<p class="sub">${say('particulars_more',{n:keys.length-shown.length})}</p>`;
 return h;
}
function eviProved(d,r){
 const kind=(EVIDENCE.kinds||{})[r.k]||'';
 let h=`<h4>${say('evidence_heading')}</h4>`;
 h+=`<p class="sub">${esc(d.source_name||(d.source?srcLabel(d.source):'')||'source not recorded')} · collected ${esc(d.collected_at||'date unknown')}</p>`;
 h+=`<div class="lbl">${say('evidence_values')}</div>`+eviFacts(d);
 if(r.cmd&&r.cmd.length){
  h+=`<div class="lbl">${say('evidence_rerun')}</div>`;
  h+=r.cmd.map(c=>`<pre>${esc(c)}</pre>`).join('');
 }
 if(r.raw&&r.raw.length){
  h+=`<div class="lbl">${EVIDENCE.raw_verified?say('evidence_raw')
    :say('evidence_raw_absent')}</div>`;
  h+=`<p class="sub">`+r.raw.map(f=>`<span class="mono">raw/${esc(f)}</span>`).join('<br>')
    +`</p>`;
 }
 if(kind)h+=`<p class="caution">${esc(kind)}</p>`;
 return h;
}
function eviFix(r){
 const f=(EVIDENCE.fixes||{})[r.fix]||(EVIDENCE.fixes||{})['']||{};
 const state=f.state||'unresearched';
 const label=((EVIDENCE.states||{})[state])||state;
 let h=`<h4>${say('fix_heading')}</h4>`;
 h+=`<p><span class="state ${esc(state)}">${esc(label)}</span>`
   +(f.protocol?` <span class="sub">${esc(f.protocol)} on ${esc(f.port)}</span>`:'')+`</p>`;
 if(f.verdict)h+=`<div class="lbl">Verdict</div><div class="body">${f.verdict}`
   +(f.gloss?` ${f.gloss}.`:'')+`</div>`;
 if(f.switch)h+=`<div class="lbl">${say('fix_switch')}</div><div class="body">${f.switch}</div>`;
 if(f.breaks)h+=`<div class="lbl">${say('fix_breaks')}</div><div class="body">${f.breaks}</div>`;
 if(f.why)h+=`<div class="body">${f.why}</div>`;
 if(f.note)h+=`<div class="lbl">${say('fix_protocol')}</div><div class="body">${f.note}</div>`;
 if(f.cite)h+=`<p class="sub">${say('fix_source',{source:f.cite})}</p>`;
 return h;
}
function eviFlows(r){
 const f=r.fl;
 if(!f)return '';
 let h=`<h4>${say('row_flows_heading')}</h4>`;
 h+=`<p class="sub">${say('row_flows_basis')}</p>`;
 h+=`<p>${say('row_flows',{flows:num(f.flows),parties:num(f.parties),sensitive:f.sensitive_flows?say('row_flows_sensitive',{n:num(f.sensitive_flows)}):''})}</p>`;
 if((f.channels||[]).length)
   h+=`<div class="lbl">Channels</div><p class="sub">${f.channels.map(c=>esc(c)).join(' · ')}</p>`;
 if((f.shown||[]).length){
  h+=`<div class="lbl">Examples</div><dl>`+f.shown.map(x=>
    `<dt>${esc(x.party||'party not recorded')}</dt>`
       +`<dd>${esc(x.direction||'direction not recorded')} · ${esc(x.classification||'unclassified')}${x.certain?'':say('row_flows_uncertain')}</dd>`).join('')+`</dl>`;
  if(f.not_shown)
    h+=`<p class="sub">${say('row_flows_more',{n:num(f.not_shown)})}</p>`;
 }
 if((f.data_requests||[]).length)
   h+=`<p class="caution">${say('row_flows_open',{requests:f.data_requests.map(x=>esc(x)).join(', ')})}</p>`;
 return h;
}
const STD=EVIDENCE.standards||{};
const EVI_MAX_CITES=12;
function citeText(c){
 let h=(c.control?`<b>${esc(c.control)}</b> — `:'')+esc(c.document);
 if(/^https?:\/\//i.test(c.index||''))h+=` <a href="${esc(c.index)}" rel="noopener noreferrer" target="_blank">open</a>`;
 const tail=[];
 if(c.publisher)tail.push(esc(c.publisher));
 if(c.checked)tail.push(`checked ${esc(c.checked)}`);
 const warn=(STD.status_notes||{})[c.status]||'';
 if(warn)tail.push(esc(warn));
 if(c.note)h+=`<div class="cite-note">${c.note}</div>`;
 if(tail.length)h+=`<div class="cite-meta">${tail.join(' · ')}</div>`;
 return h;
}
function eviStandards(d){
 const keys=(d.citations||[]).filter(k=>(STD.cites||{})[k]);
 if(!keys.length)return '';
 let h=`<h4>${say('row_standards_heading')}</h4>`;
 h+=`<p class="sub">${say('row_standards_basis')}</p>`;
 const shown=keys.slice(0,EVI_MAX_CITES);
 h+='<dl>'+shown.map(k=>{
   const parts=String(k).split('/');
   const row=parts.shift()+' · '+parts.join('/');
   return `<dt>${esc(row)}</dt><dd>`
    +STD.cites[k].map(c=>`<div class="cite-one">${citeText(c)}</div>`).join('')
    +`</dd>`;
 }).join('')+'</dl>';
 if(keys.length>shown.length)
   h+=`<p class="sub">${say('row_standards_more',{n:keys.length-shown.length})}</p>`;
 return h;
}
function eviRow(d,gi){
 const i=EVI_INDEX.get(d);
 const r=((EVIDENCE.rows||[])[i])||{k:'',cmd:[],raw:[],fix:''};
 const fl=eviFlows(r);
 const st=eviStandards(d);
 return `<tr class="evirow" id="evi-${i}" data-g="${gi}"><td colspan="9"><div class="evi${fl?' three':''}"><div>${eviProved(d,r)}</div>`
    +`<div>${eviFix(r)}</div>${fl?`<div>${fl}</div>`:''}</div>${st?`<div class="evi evicite">${st}</div>`:''}</td></tr>`;
}
const CHEV='<svg class="chev" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false"><path d="M5.75 3.5 10.25 8 5.75 12.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
function eviButton(d,gi){
 const i=EVI_INDEX.get(d);
 return `<button type="button" class="evibtn disc" data-g="${gi}" aria-expanded="false" aria-controls="evi-${i}">${CHEV}<span>${say('evidence_button')}</span>`
    +`</button>`;
}
function closeEvidence(gi){
 document.querySelectorAll('.evirow[data-g="'+gi+'"]').forEach(r=>r.classList.remove('open'));
 document.querySelectorAll('.evibtn[data-g="'+gi+'"]').forEach(b=>b.setAttribute('aria-expanded','false'));
}

/* Draws the whole inventory again for the filters in force; rows of a group stay hidden until opened. */
function render(){
 const q=el('q').value.toLowerCase(),fs=el('state').value,fv=el('verdict').value,
   fsc=el('srcclass').value,fd=el('disposition').value,gk=el('group').value;
 let rows=DATA.filter(d=>(!fs||d.data_state===fs)&&(!fv||d.verdict===fv)&&
   (!fsc||d.source_class===fsc)&&(!fd||d.disposition===fd)&&
   (!q||JSON.stringify(d).toLowerCase().includes(q)));
 const groups=Object.create(null);rows.forEach(d=>{const k=(gk==='category'?cat(d):gk==='service'?svc(d):d[gk])||'—';(groups[k]=groups[k]||[]).push(d)});
 let html='';Object.keys(groups).sort().forEach((k,gi)=>{
   const items=groups[k];items.sort((a,b)=>vrank(a.verdict)-vrank(b.verdict));
   const worst=items.map(i=>i.verdict).sort((a,b)=>vrank(a)-vrank(b))[0];
   const es=gk==='disposition'?effortSummary(items):'';
   const hosts=new Set(items.map(i=>i.host).filter(Boolean)).size;
   const gid=`grp-${gi}`;
   const label=`<button type="button" class="disc" data-g="${gi}" aria-expanded="false" aria-controls="${gid}">${CHEV}<span>${esc(k)} <span class="count">(${items.length} asset${items.length===1?'':'s'}${hosts?` · ${hosts} host${hosts===1?'':'s'}`:''}${es?' · '+esc(es):''})</span>`
      +`</span></button>`;
   html+=`<tbody><tr class="grp"><td>${label}</td><td>${pill(worst)}</td><td></td><td></td><td></td><td></td><td></td><td>${groupUsage(items)}</td>`
      +`<td></td></tr></tbody><tbody class="grpbody" id="${gid}">`;
   items.forEach(d=>{html+=`<tr class="child"><td style="padding-left:26px">${identity(d)}<br>${eviButton(d,gi)}</td><td>${pill(d.verdict)}${stdPill(d)}</td><td>${srcPill(d)}</td><td>${dispPill(d)}</td><td>${effortBadge(d)}</td><td>${esc(d.protocol||'')}</td><td>${esc(d.version||'')}</td><td>${usageCell(d)}</td><td>${detail(d)}</td></tr>`
     +eviRow(d,gi);});
   html+='</tbody>';
 });
 const tbl=el('invtable');
 tbl.querySelectorAll('tbody').forEach(b=>b.remove());
 tbl.insertAdjacentHTML('beforeend',tidy(html));
 tbl.querySelectorAll('.grp .disc').forEach(b=>b.onclick=()=>{
   const open=b.getAttribute('aria-expanded')!=='true';
   b.setAttribute('aria-expanded',open?'true':'false');
   const body=el(b.getAttribute('aria-controls'));
   if(body)body.classList.toggle('open',open);
   if(!open)closeEvidence(b.dataset.g);
 });
 tbl.querySelectorAll('.evibtn').forEach(b=>b.onclick=()=>{
   const row=el(b.getAttribute('aria-controls'));
   const open=b.getAttribute('aria-expanded')!=='true';
   b.setAttribute('aria-expanded',open?'true':'false');
   if(row)row.classList.toggle('open',open);
 });
}
['q','state','verdict','srcclass','disposition','group'].forEach(id=>el(id).oninput=render);
render();

/* ── the executive part ── */
const pct=x=>Math.round((x||0)*100)+'%';
/* A chart's colours are the brand's, not the verdicts': one attention colour, and the rest calm. */
const VB={weak:'var(--brand-attention)',acceptable:'var(--brand-primary)',
  strong:'var(--brand-secondary)',pqc:'color-mix(in srgb,var(--brand-secondary) 55%,white)',
  unknown:'var(--brand-neutral)','n/a':'var(--brand-divider)'};
const VORDER=['weak','acceptable','strong','pqc','unknown','n/a'];
function barsMarkup(pairs,colour){
 if(!pairs.length)return '';
 const max=Math.max(...pairs.map(p=>p[1]))||1;
 return `<div class="bars">`+pairs.map(([k,v])=>
   `<div class="row"><div class="lab">${esc(k)}</div><div class="track">`
      +`<div class="fill" style="width:${Math.max(2,Math.round(v/max*100))}%;background:${colour}"></div></div><div class="val">${num(v)}</div>`
      +`</div>`).join('')+`</div>`;
}
const vcount=o=>(o&&typeof o==='object')?o.count:o;
const vlabel2=(o,v)=>(o&&typeof o==='object'&&o.label)?o.label:v;
function depthMarkup(D){
 if(!D||!D.population)return '';
 let h=`<h2>${say('depth_heading')}</h2>`;
 h+=`<p>${esc(D.sentence)}</p>`;
 h+=`<p>${esc(D.assurance_sentence)}</p>`;
 h+=`<table class="exectable"><thead><tr><th>${say('depth_column_level')}</th><th>${say('depth_column_meaning')}</th><th class="num">Items</th></tr></thead><tbody>`;
 (D.rows||[]).forEach(r=>{
  h+=`<tr><td><b>${r.rung?`${esc(r.rung)} · `:''}${esc(r.label)}</b></td><td>${esc(r.means)}</td>`
     +`<td class="num">${num(r.count)}${r.share!=null?` (${pct(r.share)})`:''}</td></tr>`;
 });
 h+=`</tbody></table>`;
 if(D.not_applicable)
  h+=`<p class="note">${say('depth_outside',{n:num(D.not_applicable)})}</p>`;
 return h;
}
function stackMarkup(byVerdict,total){
 if(!total||!byVerdict)return '';
 const segs=VORDER.filter(v=>vcount(byVerdict[v])).map(v=>
   `<div title="${num(vcount(byVerdict[v]))} ${esc(vlabel2(byVerdict[v],v))}" data-v="${esc(v)}" style="flex:${Number(vcount(byVerdict[v]))||0};background-color:${VB[v]}">`
      +`</div>`).join('');
 const legend=VORDER.filter(v=>vcount(byVerdict[v])).map(v=>
   `<span><i data-v="${esc(v)}" style="background-color:${VB[v]}"></i>${num(vcount(byVerdict[v]))} ${esc(vlabel2(byVerdict[v],v))}</span>`).join('');
 return `<div class="stack">${segs}</div><div class="legend">${legend}</div>`;
}
function horizonMarkup(H){
 if(!H||!H.findings)return '';
 let h=`<h2>${say('migration_heading')}</h2>`;
 h+=`<p>${say('migration_intro')}</p>`;
 h+=`<p>${say('migration_split',{findings:num(H.findings),hardware:num(H.hardware),hardware_share:pct(H.hardware_share),software:num(H.software),software_share:pct(H.software_share),unknown:num(H.unknown),unknown_share:pct(H.unknown_share)})}</p>`;
 if(Object.keys(H.software_by_class||{}).length){
  h+=`<p>${say('migration_software')}</p>`;
  h+=barsMarkup(Object.entries(H.software_by_class),'var(--brand-attention)');
 }
 if(Object.keys(H.hardware_by_class||{}).length){
  h+=`<p>${say('migration_hardware')}</p>`;
  h+=barsMarkup(Object.entries(H.hardware_by_class),'var(--brand-primary)');
 }
 if((H.unplaced||[]).length)
  h+=`<p class="note">${say('migration_unplaced',{classes:H.unplaced.map(u=>esc(u.class)+(u.reason?` (${esc(u.reason)})`:'')).join(' · ')})}</p>`;
 h+=`<p class="note">${esc(H.caveat)}</p>`;
 return h;
}
function flowsMarkup(IS){
 if(!IS||!(IS.matrix||[]).length)return '';
 const T=IS.totals||{}, H=IS.headline||{}, OU=H.outbound_unmeasured_hop||{},
   UM=H.unmeasurable||{}, R=IS.register||{}, FLOOR=esc(IS.sensitivity_floor||'sensitive');
 let h=`<h2>${say('sharing_heading')}</h2>`;
 h+=`<p class="lede">${say('sharing_intro')}</p>`;
 h+=`<p>${say('sharing_totals',{flows:num(T.flows),parties:num(T.parties),inbound:num(T.inbound),outbound:num(T.outbound),sensitive:num(T.sensitive_flows),floor:FLOOR,uncertain:T.uncertain_flows?say('sharing_uncertain',{n:num(T.uncertain_flows)}):''})}</p>`;
 h+=`<div class="bigrow"><div class="big"><div class="n">${num(T.joined)}</div><div class="l">${say('sharing_tile_measured')}</div></div>`
    +`<div class="big alert"><div class="n">${num(UM.flows)}</div><div class="l">${say('sharing_tile_unmeasured')}</div></div>`
    +`<div class="big"><div class="n">${num(T.parties_joined)}</div><div class="l">${say('sharing_tile_parties')}</div></div></div>`;
 if(OU.flows)
   h+=`<p class="note">${say('sharing_outbound',{flows:num(OU.flows),parties:num(OU.parties),sensitive:num(OU.sensitive_flows),floor:FLOOR,channels:(OU.channels||[]).map(c=>esc(c)).join(' and ')})}</p>`;
 if(UM.flows){
  const self=Object.entries(UM.by_compliance||{}).map(([k,v])=>`${num(v)} as “${esc(k)}”`).join(', ');
  h+=`<p class="note">${say('sharing_unmeasurable',{flows:num(UM.flows),parties:num(UM.parties),channels:(UM.channels||[]).map(c=>esc(c)).join(', '),sensitive:num(UM.sensitive_flows),floor:FLOOR,recorded:self})}</p>`;
 }
 h+=`<h3>${say('sharing_channels_heading')}</h3>`;
 h+=`<table class="exectable"><thead><tr><th>Channel</th><th>${say('sharing_column_evidence')}</th><th class="num">Flows</th>`
    +`<th class="num">Organisations</th><th class="num">${FLOOR}+</th><th class="num">In / out</th><th>${say('sharing_column_grade')}</th>`
    +`<th>${say('sharing_column_missing')}</th></tr></thead><tbody>`
  +IS.matrix.map(r=>{
    const legs=(r.legs_unjoined?`<div class="l" style="color:var(--brand-attention)">${say('sharing_legs',{n:num(r.legs_unjoined),declared:num(r.legs_declared)})}</div>`:'');
    return `<tr><td><b>${esc(r.channel)}</b>${legs}</td><td><span class="fkind ${esc(r.kind)}">${esc(r.kind_label)}</span></td>`
       +`<td class="num">${num(r.flows)}</td><td class="num">${num(r.parties)}</td><td class="num">${num(r.sensitive_flows)}</td>`
       +`<td class="num">${num(r.inbound)} / ${num(r.outbound)}</td>`
       +`<td>${r.worst_verdict?esc(r.worst_verdict):'<span style="color:var(--mut)">nothing measured</span>'}</td>`
       +`<td>${(r.data_requests||[]).map(x=>esc(x)).join(', ')||'—'}</td></tr>`;}).join('')
  +`</tbody></table>`;
 h+=Object.entries(IS.kind_labels||{}).filter(([k,v])=>v).map(([k,v])=>
   `<p class="note"><span class="fkind ${esc(k)}">${esc(v.label)}</span> ${esc(v.gloss)}.</p>`).join('');
 h+=`<p class="note">${say('sharing_note')}</p>`;
 const RQ=IS.requests||[];
 if(RQ.length){
  h+=`<h3>${say('sharing_requests_heading')}</h3>`;
  h+=`<p>${say('sharing_requests_intro')}</p>`;
  h+=RQ.map(r=>`<div class="freq"><b>${esc(r.id)} — ${esc(r.title)}</b><div class="o">${say(r.asked?'sharing_request_asked':'sharing_request_open',{date:esc(r.asked),owner:esc(r.owner||'nobody recorded')})}</div>`
   +(r.note?`<div class="o">${r.note}</div>`:'')
   +`<div class="c">${say('sharing_request_reach',{flows:num(r.flows),sensitive:num(r.sensitive_flows),floor:FLOOR,channels:(r.channels||[]).map(c=>esc(c)).join(', ')})}</div>`
      +`</div>`).join('');
 }
 const CAT=IS.by_external_category||{}, TYP=IS.by_information_type||{};
 if(Object.keys(CAT).length){
  h+=`<h3>${say('sharing_parties_heading')}</h3>`;
  h+=barsMarkup(Object.entries(CAT),'var(--brand-primary)');
 }
 if(Object.keys(TYP).length){
  h+=`<h3>${say('sharing_types_heading')}</h3>`;
  h+=barsMarkup(Object.entries(TYP).map(([k,v])=>[k.length>90?k.slice(0,88)+'…':k,v]),
    'var(--brand-primary)');
 }
 h+=`<p class="note">Source: ${R.source?esc(R.source):say('sharing_register')}`
  +(R.issued?`, issued ${esc(R.issued)}`:'')+(R.read_at?`, read ${esc(R.read_at)}`:'')
  +`. ${say('sharing_mapping')}</p>`;
 return h;
}
function lensesMarkup(D){
 if(!D||!D.length)return '';
 const graded=r=>r.applies==null?num(r.graded)
  :`${num(r.graded)} of ${num(r.applies)}${r.graded_share!=null?` (${pct(r.graded_share)})`:''}`;
 let h=`<h3>${say('lenses_heading')}</h3>`;
 h+=`<table class="exectable"><thead><tr><th>${say('lenses_column')}</th><th>${say('lenses_column_question')}</th><th class="num">${say('lenses_column_facts')}</th>`
    +`<th class="num">${say('lenses_column_graded')}</th><th class="num">${say('lenses_column_outside')}</th><th class="num">Below baseline</th></tr></thead><tbody>`
  +D.map(r=>`<tr><td><b>${esc(r.label)}</b></td><td>${esc(r.question)}</td><td class="num">${num(r.facts)}</td><td class="num">${graded(r)}</td>`
     +`<td class="num">${r.not_applicable==null?'':num(r.not_applicable)}</td><td class="num">${num(r.below_baseline)}</td></tr>`).join('')
  +`</tbody></table>`;
 h+=`<p class="note">${say('lenses_note')}</p>`;
 return h;
}

function executiveMarkup(){
 const P=EX.posture, M=EX.missing_encryption||{}, W=EX.work||[], WARN=EX.warnings||{};
 const H=EX.migration_horizon||{};
 let h='';
 if(P){
  h+=`<h2>${say('where_heading')}</h2>`;
  h+=`<p class="lede">${say('where_intro',{total:num(P.total)})}</p>`;
  h+=`<p>${say('where_graded',{graded:num(P.graded),share:pct(P.graded_share),weak:num(P.weak),ungraded:num(P.ungraded)})}</p>`;
  h+=lensesMarkup(EX.lenses||[]);
  h+=stackMarkup(P.by_verdict,P.total);
  h+=depthMarkup(EX.depth||{});
  h+=`<div class="bigrow"><div class="big alert"><div class="n">${num(P.weak)}</div><div class="l">${say('findings_tile')}</div></div>`
     +`<div class="big"><div class="n">${num(W.reduce((n,r)=>n+r.units,0))}</div><div class="l">${say('work_tile')}</div></div>`
     +`<div class="big"><div class="n">${num((EX.decisions||[]).length)}</div><div class="l">${say('decisions_tile')}</div></div><div class="big">`
     +`<div class="n">${num((EX.not_measured||[]).reduce((n,g)=>n+g.count,0))}</div><div class="l">${say('gaps_tile')}</div></div>`
     +`</div>`;
  if(!WARN.complete)
    h+=`<p class="note">${say('incomplete')}</p>`;
  if(!WARN.active_scan)
    h+=`<p class="note">${say('no_scan')}</p>`;
  else if((WARN.scans_measured||[]).length)
    h+=`<p class="note">${say('scans_carried',{dates:esc(WARN.scans_measured.join(', '))})}</p>`;
 }
 h+=after('executive','headline');

 if(M.measured||M.unverified){
  h+=`<h2>${say('missing_heading')}</h2>`;
  h+=`<p>${say('missing_intro')}</p>`;
  if(M.measured){
   h+=`<p>${say('missing_measured',{n:num(M.measured)})}</p>`;
   h+=barsMarkup(Object.entries(M.measured_by_protocol||{}),'var(--brand-attention)');
   if(Object.keys(M.exposes||{}).length){
    h+=`<p>${say('missing_exposes')}</p>`;
    h+=barsMarkup(Object.entries(M.exposes),'var(--brand-primary)');
   }
   if(M.no_alternative)
    h+=`<p class="note">${say('missing_no_alternative',{n:num(M.no_alternative)})}</p>`;
  }
  if(M.unverified){
   h+=`<p class="note">${say('missing_unverified',{n:num(M.unverified)})}</p>`;
   h+=barsMarkup(Object.entries(M.unverified_by_protocol||{}),'var(--brand-neutral)');
  }
 }

 h+=after('executive','missing')+flowsMarkup(EX.information_sharing)+after('executive','sharing');

 if(W.length){
  h+=`<h2>${say('work_heading')}</h2>`;
  h+=`<p>${say('work_intro')}</p>`;
  h+=`<table class="exectable"><thead><tr><th>Track</th><th class="num">Findings</th><th class="num">Units of work</th><th>Size</th>`
     +`<th>Decided by</th></tr></thead><tbody>`
   +W.map(r=>{
     const eff=Object.entries(r.effort||{}).map(([k,v])=>`${esc(v)}×${esc(k)}`).join(' · ')||'—';
     const by=r.decided&&!r.proposed?say('work_by_person'):(r.proposed&&!r.decided?say('work_by_rule'):
       (r.proposed?say('work_by_both',{decided:num(r.decided),proposed:num(r.proposed)}):'—'));
     return `<tr>`
        +`<td>${esc(r.label)}${r.act_out_of_cycle?' <b>· act now</b>':''}${r.deadline?` <span class="l" style="color:var(--mut)">· by ${esc(r.deadline)}</span>`:''}</td>`
        +`<td class="num">${num(r.findings)}</td><td class="num"><b>${num(r.units)}</b></td><td>${eff}</td><td>${by}</td></tr>`;}).join('')
   +`</tbody></table>`;
  h+=`<p class="note">${say('work_size')}</p>`;
 }

 h+=after('executive','work')+horizonMarkup(H)+after('executive','migration');

 const ES=EX.estate||{};
 if(ES.declared_classes){
  h+=`<h2>${say('estate_heading')}</h2>`;
  h+=`<p>${say('estate_counts',{declared:num(ES.declared_classes),dark:num(ES.dark_count),of:num(ES.declared_classes)})}</p>`;
  if((ES.reasons||[]).length){
   h+=`<p>${say('estate_reasons')}</p>`;
   h+=ES.reasons.map(r=>`<div class="kind"><b>${esc(r.heading)} — ${num(r.count)}</b><div class="g">${esc(r.action)}</div></div>`).join('');
  }
  if(ES.stale_declarations)
   h+=`<p class="note">${say('estate_stale',{n:num(ES.stale_declarations)})}</p>`;
 }
 h+=after('executive','estate');
 const NM=EX.not_measured||[];
 if(NM.length){
  h+=`<h2>${say('gaps_heading')}</h2>`;
  h+=`<p>${say('gaps_intro')}</p>`;
  h+=`<p>${say('gaps_cost')}</p>`;
  h+=NM.map(g=>`<div class="kind"><b>${esc(g.heading)} — ${num(g.count)}</b><div class="g">${esc(g.gloss)}</div>`
   +(g.impact_split?`<div class="g">${esc(g.impact_split)}</div>`:'')
   +(g.nature_split?`<div class="g">${esc(g.nature_split)}</div>`:'')+`</div>`).join('');
 }

 h+=after('executive','gaps');
 const D=EX.decisions||[];
 if(D.length){
  h+=`<h2>${say('decisions_heading')}</h2>`;
  h+=D.map(d=>`<div class="ask"><b>🎯 ${esc(d.ask)}</b><div class="d">${esc(d.detail)}</div>`
     +`<div class="c">${num(d.count)} ${d.kind==='accept-incomplete'?'open gap(s)':'finding(s)'}`
   +(Object.keys(d.by_track||{}).length?' — '+Object.entries(d.by_track).map(([k,v])=>`${esc(k)}: ${num(v)}`).join(' · '):'')
   +`</div></div>`).join('');
 }
 h+=after('executive','decisions');
 return h;
}

/* ── the architect part ── */
/* Wraps at the same width as _lines() in reportview.py, which sizes the boxes. */
function svgWrap(s,max){
 const words=String(s||'').split(/\s+/).filter(Boolean); const out=[]; let cur='';
 for(const w of words){
  if(!cur){cur=w;continue}
  if((cur+' '+w).length<=max){cur+=' '+w}else{out.push(cur);cur=w}
 }
 if(cur)out.push(cur);
 return out;
}

function nodeFigure(n){
 if(n.state_declared)return said('box_unmeasured');
 const v={n:num(n.matched),below:num(n.below),measured:num(n.measured),
  found:(n.matched&&n.matched!==n.measured)?say('box_found',{n:num(n.matched)}):''};
 if(n.state==='below-baseline')return n.measured?said('box_below',v):said('box_unknown',v);
 if(n.state==='holding')return said('box_holding',v);
 return n.matched?said('box_ungraded',v):said('box_nothing');
}

function pictureMarkup(P){
 if(!P||!P.bands||!P.bands.length)return '';
 let s=`<div class="pic"><svg viewBox="0 0 ${esc(P.width)} ${esc(P.height)}" width="100%" role="img" aria-label="${P.title?esc(P.title):said('picture_title')}">`;
 (P.bands||[]).forEach(b=>{
  s+=`<rect class="band" x="${b.x+4}" y="${b.y}" width="${b.w-8}" height="${b.h}" rx="8"/>`;
  s+=`<text class="bandlab" x="${b.x+18}" y="${b.y+19}">${esc(b.label)}</text>`;
  if(b.note)s+=`<text class="bandnote" x="${b.x+18+String(b.label||'').length*8.8}" y="${b.y+19}">${esc(b.note)}</text>`;
  (b.nodes||[]).forEach(n=>{
   s+=`<rect class="box s-${esc(n.state)}" x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="6"`
    +(n.outline==='dashed'?' stroke-dasharray="6 4"':n.outline==='dotted'?' stroke-dasharray="2 3"':'')+`/>`;
   let ty=n.y+20;
   svgWrap(n.label,30).forEach(l=>{s+=`<text class="nlab" x="${n.x+10}" y="${ty}">${esc(l)}</text>`;ty+=18});
   const sub=(n.state_declared||n.state==='unmeasured')?(n.note||n.detail):(n.detail||n.note);
   svgWrap(sub,32).forEach(l=>{s+=`<text class="ndet" x="${n.x+10}" y="${ty}">${esc(l)}</text>`;ty+=17});
   s+=`<text class="nfig s-${esc(n.state)}" x="${n.x+10}" y="${n.y+n.h-9}">${nodeFigure(n)}</text>`;
  });
 });
 s+=`</svg></div>`;
 s+=`<div class="piclegend">`+(P.legend||[]).map(l=>{
  const fill=l.state==='holding'?'background:var(--brand-primary);opacity:.35'
   :l.state==='below-baseline'?'background:var(--brand-attention);opacity:.35'
   :'background:transparent;border:2px solid var(--brand-neutral)';
  return `<span><i style="${fill}"></i>${esc(l.label)}</span>`}).join('')+`</div>`;
 if((P.edges||[]).length){
  s+=`<table class="exectable"><thead><tr><th>${say('picture_column_between')}</th><th>${say('picture_column_meaning')}</th><th>${say('picture_column_known')}</th></tr></thead><tbody>`
   +P.edges.map(e=>`<tr><td style="white-space:nowrap"><b>${esc(e.frm)}</b> → ${esc(e.to)}</td><td>${esc(e.label)}</td>`
      +`<td>${esc(e.how_known_label||'')}</td></tr>`).join('')+`</tbody></table>`;
 }
 if(P.overlay&&P.overlay.label){
  s+=`<div class="ask"><b>${esc(P.overlay.label)}</b><div class="d">${say('picture_spans',{names:esc((P.overlay.spans||[]).join(', ')),note:esc(P.overlay.excludes_note||'')})}</div></div>`;
 }
 if((P.caveats||[]).length)
  s+=`<p class="note">`+P.caveats.map(esc).join(' ')+`</p>`;
 return s;
}

function openingMarkup(){
 const O=(AR.opening)||{}; if(!O.context&&!O.picture)return '';
 const CX=O.context||{}, KC=O.keep_and_change||{}, B=CX.finding_binding||{};
 let h='';

 h+=`<h2>${say('context_heading')}</h2>`;
 h+=`<p>${say('context_intro')}</p>`;
 const bh=B.hardware||0, bs=B.software||0, bu=B.unknown||0;
 if(bh||bs){
  h+=`<p>${say('binding',{hardware:num(bh),software:num(bs),unknown:bu?say('binding_unknown',{n:num(bu)}):''})}</p>`;
  if(CX.binding_caveat)h+=`<p class="note">⚠️ ${esc(CX.binding_caveat)}</p>`;
 }
 const PT=CX.partners||[];
 if(PT.length){
  h+=`<p>${say('partners',{partners:PT.map(p=>`<b>${esc(p.name)}</b>`).join(', ')})}</p>`;
  h+=`<table class="exectable"><thead><tr><th>${say('partners_column_name')}</th><th>${say('partners_column_runs')}</th></tr></thead><tbody>`
   +PT.map(p=>`<tr><td><b>${esc(p.name)}</b></td><td>${esc((p.operates||[]).join(' · '))}</td></tr>`).join('')
   +`</tbody></table>`;
 }

 if(O.picture&&(O.picture.bands||[]).length){
  h+=`<h2>${O.picture.title?esc(O.picture.title):say('picture_title')}</h2>`;
  h+=`<p>${say('picture_intro')}</p>`;
  h+=pictureMarkup(O.picture);
 }

 const RG=O.reading_guide||[];
 if(RG.length){
  h+=`<h2>${say('reading_heading')}</h2>`;
  h+=`<ul>`+RG.map(r=>`<li>${esc(r.text)}</li>`).join('')+`</ul>`;
 }

 const wk=KC.working||[], nw=KC.not_working||[];
 if(wk.length||nw.length){
  h+=`<h2>${say('working_heading')}</h2>`;
  h+=`<p>${say('working_intro')}</p>`;
  h+=`<div class="kc"><div class="keep"><h3>${say('working_keep')}</h3><table><tbody>`
   +wk.map(r=>{
     const bad=(r.by_verdict||{}).weak||0;
     return `<tr>`
        +`<td>${esc(r.evidence)}${bad?`<span class="of">${say('working_below',{n:num(bad)})}</span>`:''}</td>`
        +`<td class="num">${num(r.measured)}<span class="of">measured</span></td></tr>`}).join('')
   +`</tbody></table></div>`;
  h+=`<div class="change"><h3>${say('working_fix')}</h3><table><tbody>`
   +nw.map(r=>`<tr><td>${esc(r.evidence)}</td><td class="num">${num(r.count)}<span class="of">of ${num(r.of)} ${esc(r.unit||'')}</span></td>`
      +`</tr>`).join('')
   +`</tbody></table></div></div>`;
 }

 return h;
}

function architectMarkup(){
 const L=AR.lifecycle||{}, C=AR.by_class||[], F=AR.finding_classes||{};
 let h='<div class="exec">';
 h+=openingMarkup()+after('architect','opening');
 h+=`<h2>${say('classes_heading')}</h2>`;
 h+=`<p>${say('classes_intro')}</p>`;
 h+=`<table class="exectable"><thead><tr><th>Class</th><th class="num">Assets</th><th>Grades</th><th class="num">${say('classes_column_internet')}</th>`
    +`<th class="num">${say('classes_column_outside')}</th></tr></thead><tbody>`
  +C.map(r=>`<tr><td><b>${esc(r.label)}</b><div class="l" style="color:var(--mut)">${esc(r.state)}</div></td><td class="num">${num(r.total)}</td>`
     +`<td style="min-width:220px">${stackMarkup(r.by_verdict,r.total)}</td><td class="num">${num(r.internet_facing)}</td>`
     +`<td class="num">${num(r.public_evidence)}</td></tr>`).join('')
  +`</tbody></table>`;

 h+=after('architect','classes');
 if(Object.keys(F).length){
  h+=`<h2>${say('findings_heading')}</h2>`;
  h+=`<p>${say('findings_intro')}</p>`;
  h+=barsMarkup(Object.entries(F).slice(0,14),'var(--brand-attention)');
 }

 h+=after('architect','findings');

 h+=`<h2>${say('lifecycle_heading')}</h2>`;
 h+=`<p>${say('lifecycle_intro',{share:pct(L.declared_share)})}</p>`;
 const strat=Object.entries(L.by_migration_strategy||{});
 const sup=Object.entries(L.by_support_status||{});
 if(strat.length)h+=`<h3 style="font-size:16px;margin:14px 0 2px">${say('lifecycle_strategy_heading')}</h3>`+barsMarkup(strat,'var(--brand-primary)');
 if(sup.length){
  h+=`<h3 style="font-size:16px;margin:14px 0 2px">${say('lifecycle_support_heading')}</h3>`;
  if(L.support_derived)
   h+=`<p class="note">${say('lifecycle_derived',{derived:num(L.support_derived),declared:num(L.support_declared||0)})}</p>`;
  h+=barsMarkup(sup,'var(--brand-secondary)');
 }
 if(L.unpatchable)
  h+=`<p class="note">${say('lifecycle_unpatchable',{n:num(L.unpatchable)})}</p>`;

 h+=after('architect','lifecycle');
 const P=AR.programme||[];
 if(P.length){
  h+=`<h2>${say('programme_heading')}</h2>`;
  h+=`<table class="exectable"><thead><tr><th>Track</th><th class="num">Findings</th><th class="num">Units</th><th class="num">Shared units</th>`
     +`<th>Deadline</th><th>Basis</th></tr></thead><tbody>`
   +P.map(r=>`<tr><td>${esc(r.label)}</td><td class="num">${num(r.findings)}</td><td class="num">${num(r.units)}</td>`
      +`<td class="num">${num(r.shared_units)}</td><td>${esc(r.deadline||'—')}</td><td>${num(r.decided)} decided · ${num(r.proposed)} proposed</td>`
      +`</tr>`).join('')
   +`</tbody></table>`;
  h+=`<p class="note">${say('programme_note')}</p>`;
 }

 h+=after('architect','programme')+remediationMarkup(AR.remediation||{})+after('architect','plan');

 const DI=AR.declared_infrastructure||[];
 if(DI.length){
  h+=`<h2>${say('declared_heading')}</h2>`;
  h+=`<p>${say('declared_intro')}</p>`;
  h+=`<table class="exectable"><thead><tr><th>${say('declared_column_name')}</th><th>${say('declared_column_crypto')}</th><th>${say('declared_column_instrument')}</th></tr></thead><tbody>`
   +DI.map(e=>`<tr><td>${esc(e.name)}</td><td>${esc((e.crypto||[]).join(' · '))}</td><td>${esc(String(e.collect||'').split('/').map(x=>srcLabel(x.trim()))
      .join(' · '))||'—'}</td></tr>`).join('')+`</tbody></table>`;
 }
 h+=after('architect','declared')+noControlMarkup(AR.no_control||{})+after('architect','suppliers');
 const SC=AR.standards_conformance||{};
 const STD=SC.standard||{};
 if(STD.name){
  const c=SC.counts||{};
  h+=`<h2>${say('conformance_heading',{standard:esc(STD.name)})}</h2>`;
  h+=`<p>${say('conformance_intro',{standard:`<b>${esc(STD.name)}</b>`,short:STD.short?say('conformance_short',{short:esc(STD.short)}):'',
   version:STD.version?` v${esc(STD.version)}`:'',issuer:STD.issuer?`, ${esc(STD.issuer)}`:'',domains:num((SC.domains||[]).length),
   ceiling:STD.classification_ceiling?say('conformance_ceiling',{ceiling:esc(STD.classification_ceiling)}):'',
   applies:STD.applies_to?say('conformance_applies',{bodies:esc(STD.applies_to)}):''})}</p>`;
  if(STD.deadline)
   h+=`<p class="note">${say('conformance_deadline',{deadline:esc(STD.deadline),replaces:STD.replaces?say('conformance_replaces',{standard:esc(STD.replaces)}):'',note:STD.deadline_note?` ${esc(STD.deadline_note)}`:''})}</p>`;
  h+=`<div class="bigrow"><div class="big alert"><div class="n">${num(c.fail||0)}</div><div class="l">${say('conformance_tile_failed')}</div></div>`
     +`<div class="big"><div class="n">${num(c['pass']||0)}</div><div class="l">${say('conformance_tile_met')}</div></div><div class="big">`
     +`<div class="n">${num(c['not-measured']||0)}</div>`
     +`<div class="l">${say('conformance_tile_unchecked',{n:num((c.fail||0)+(c['pass']||0)+(c['not-measured']||0))})}</div></div>`
     +`</div>`;
  const failing=SC.failing||[];
  if(failing.length){
   h+=`<h3 style="font-size:16px;margin:18px 0 2px">${say('conformance_failing',{n:num(failing.length),domains:num((SC.domains||[]).length)})}</h3>`;
   h+=`<p class="note">${say('conformance_failing_note')}</p>`;
   h+=`<table class="exectable"><thead><tr><th>Requirement</th><th>Level</th><th class="num">Domains</th><th>${say('conformance_column_change')}</th>`
      +`<th>Authority</th></tr></thead><tbody>`
    +failing.map((g,i)=>{
      const id=`conf-${esc(g.requirement)}`;
      const disc=`<button type="button" class="disc" aria-expanded="false" aria-controls="${id}">${CHEV}<span>${num(g.subject_count)}</span>`
         +`</button>`;
      return `<tr><td><b>${esc(g.requirement)}</b><div class="l" style="color:var(--mut)">${esc(g.title)}</div></td><td>${g.level==='must'?'<b>mandatory</b>':esc(g.level)}</td><td class="num">${disc}</td><td>${g.reasons_differ
          ? `<i>${say('conformance_differs')}</i>`
          : esc(g.reason)}</td><td class="l" style="color:var(--mut)">${esc(g.source)}</td></tr><tr class="confrow" id="${id}"><td colspan="5"><span class="l" style="color:var(--mut)">Applies to:</span> `
       +(g.subjects||[]).map(s=>`<span class="flag">${esc(s)}</span>`).join('')
       +` <button type="button" class="drill" data-req="${esc(g.requirement)}">${say('conformance_records')}</button></td></tr>`;
     }).join('')
    +`</tbody></table>`;
  }
  const unmeasurable=SC.unmeasurable||[];
  if(unmeasurable.length){
   const n=unmeasurable.reduce((s,g)=>s+g.subject_count,0);
   h+=`<h3 style="font-size:16px;margin:18px 0 2px">${say('conformance_gaps',{n:num(unmeasurable.length),subjects:num(n)})}</h3>`;
   h+=`<p class="note">${say('conformance_gaps_note')}</p>`;
   h+=`<table class="exectable"><thead><tr><th>Requirement</th><th>Level</th><th class="num">Subjects</th><th>Why not</th></tr></thead><tbody>`
    +unmeasurable.map(g=>{
      const id=`confu-${esc(g.requirement)}`;
      const disc=`<button type="button" class="disc" aria-expanded="false" aria-controls="${id}">${CHEV}<span>${num(g.subject_count)}</span>`
         +`</button>`;
      return `<tr><td><b>${esc(g.requirement)}</b><div class="l" style="color:var(--mut)">${esc(g.title)}</div></td><td>${g.level==='must'?'<b>mandatory</b>':esc(g.level)}</td><td class="num">${disc}</td><td>${g.reasons_differ?`<i>${say('conformance_differs_subject')}</i>`
          :`${esc(g.reason_label||g.reason)}`
           +(g.details_differ
             ?`<div class="l" style="color:var(--mut)"><i>${say('conformance_unread_differs')}</i></div>`
             :(g.detail?`<div class="l" style="color:var(--mut)">${esc(g.detail)}</div>`:''))}</td></tr><tr class="confrow" id="${id}"><td colspan="4"><span class="l" style="color:var(--mut)">Applies to:</span> `
       +(g.subjects||[]).map(s=>`<span class="flag">${esc(s)}</span>`).join('')
       +Object.entries(g.subject_notes||{}).map(([s,n])=>
          `<div class="l" style="color:var(--mut);margin-top:4px"><b>${esc(s)}</b> — ${esc(n)}</div>`).join('')
       +`</td></tr>`;
     }).join('')
    +`</tbody></table>`;
  }
  const met=SC.met||[];
  if(met.length){
   h+=`<h3 style="font-size:16px;margin:18px 0 2px">${say('conformance_met',{n:num(met.length),domains:num((SC.domains||[]).length)})}</h3>`;
   h+=`<p class="note">${say('conformance_met_note')}</p>`;
   h+=`<table class="exectable"><thead><tr><th>Requirement</th><th>Level</th><th class="num">Domains</th><th>Authority</th></tr></thead><tbody>`
    +met.map(g=>{
      const id=`confm-${esc(g.requirement)}`;
      const disc=`<button type="button" class="disc" aria-expanded="false" aria-controls="${id}">${CHEV}<span>${num(g.subject_count)}</span>`
         +`</button>`;
      const authority=g.citations_differ
        ? `<i>${say('conformance_differs')}</i>`
        : esc(g.citation||g.source);
      return `<tr><td><b>${esc(g.requirement)}</b><div class="l" style="color:var(--mut)">${esc(g.title)}</div></td>`
         +`<td>${g.level==='must'?'<b>mandatory</b>':esc(g.level)}</td><td class="num">${disc}</td>`
         +`<td class="l" style="color:var(--mut)">${authority}</td></tr><tr class="confrow" id="${id}"><td colspan="4">`
         +`<span class="l" style="color:var(--mut)">Applies to:</span> `
       +(g.subjects||[]).map(s=>`<span class="flag">${esc(s)}</span>`).join('')
       +` <button type="button" class="drill" data-req="${esc(g.requirement)}">${say('conformance_records')}</button></td></tr>`;
     }).join('')
    +`</tbody></table>`;
  }
 }
 h+=after('architect','conformance');
 const SK=AR.shared_keys||{};
 if(SK.keys)
  h+=`<h2>${say('keys_heading')}</h2><p>${say('keys_text',{keys:num(SK.keys),assets:num(SK.assets)})}</p>`;
 h+=after('architect','keys')+`<p class="note">${say('architect_end')}</p>`;
 return h+'</div>';
}

/* How a count of work was reached: each chip has a note under its table. */
const BASIS_CHIP={
 'single-asset':{cls:'one',label:'1 action',fn:'a'},
 'unverified':  {cls:'unv',label:'unverified',fn:'b'},
 'ruled-shared':{cls:'shr',label:'shared',fn:'c'},
 'single-unit': {cls:'na', label:'—',fn:''}};
function basisChip(a){
 a=a||{};
 const b=BASIS_CHIP[a.basis]||BASIS_CHIP['single-unit'];
 if(!b.fn)return '<span class="basis na">—</span>';
 const ub=(a.upper_bound>1)?`<span class="ubound">≤${num(a.upper_bound)}</span>`:'';
 return `<span class="basis ${b.cls}">${b.label}<a class="fnref" href="#cb-${b.fn}" aria-describedby="cb-${b.fn}"><sup>${b.fn}</sup></a></span>${ub}`;
}
function basisNotes(bases){
 const used=[...new Set(bases.map(b=>(BASIS_CHIP[b]||{}).fn).filter(Boolean))].sort();
 if(!used.length)return '';
 return `<dl class="basisnotes">`
  +used.map(f=>`<dt id="cb-${f}">${f}</dt><dd>${say('count_'+f)}</dd>`).join('')
  +`</dl>`;
}
function remOrderNote(O){
 if(!O||!O.note)return '';
 return `<p class="note">${say('order_note',{principle:O.principle||'',sorted:esc(O.sorted_by||''),note:O.note})}</p>`;
}
function remCoverageNote(CV){
 if(!CV||!CV.note)return '';
 let h=`<p class="note">${say('coverage_note',{note:esc(CV.note),tracked:num(CV.assets_with_a_track),total:num(CV.assets_in_observation),dark:CV.dark_classes?say('coverage_dark',{n:num(CV.dark_classes),declared:num(CV.declared_classes)}):''})}</p>`;
 const bs=Object.entries(CV.by_source||{});
 if(bs.length)h+=`<p class="note">${say('coverage_sources',{sources:bs.map(([k,v])=>`${esc(srcLabel(k))} (${num(v)})`).join(' · ')})}</p>`;
 return h;
}
function remTotalsMarkup(T){
 return `<div class="bigrow"><div class="big"><div class="n">${num(T.findings)}</div><div class="l">${say('plan_tile_findings')}</div></div>`
    +`<div class="big"><div class="n">${num(T.units)}</div><div class="l">${say('plan_tile_units')}</div></div><div class="big">`
    +`<div class="n">${num(T.kinds)}</div><div class="l">${say('plan_tile_kinds')}</div></div><div class="big alert">`
    +`<div class="n">${num(T.unverified_units)}</div><div class="l">${say('plan_tile_unverified')}</div></div></div>`;
}
function remIntegrityMarkup(problems){
 return (problems||[]).map(p=>
  `<p class="note">${say('integrity',{entry:esc(p.entry),detail:esc(p.detail),affected:p.affected?say('integrity_affected',{n:num(p.affected),over:num(p.inflated_units_by)}):''})}</p>`).join('');
}
function remAxesMarkup(AX){
 if(!AX||!AX.length)return '';
 let h=`<h3 style="font-size:16px;margin:18px 0 2px">${say('axes_heading')}</h3>`;
 h+=`<p class="note">${say('axes_intro')}</p>`;
 h+=`<table class="exectable"><thead><tr><th>Axis</th><th>State</th><th>${say('axes_column_source')}</th></tr></thead><tbody>`
  +AX.map(x=>`<tr><td><b>${esc(x.axis)}</b></td>`
     +`<td>${x.state==='modelled'?'✅ modelled':(x.state==='partly-modelled'?'⚠️ partly':'❌ not modelled')}</td>`
     +`<td>${x.source?`<span class="mono">${x.source}</span><br>`:''}${x.note||''}</td></tr>`).join('')
  +`</tbody></table>`;
 return h;
}
function leverBadges(r){
 const L=r.levers||[];
 if(!L.length)return `<span class="lever undecided">${say('lever_undecided')}</span>`;
 return L.map(lv=>{
  const basis=lv.basis===DECIDED?'':' · '+(lv.basis||'proposed');
  const cls=lv.available===false?'unavailable':esc(lv.basis||'proposed');
  const tail=lv.available===false?' · '+plain(say('lever_unavailable')):basis;
  const badge=`<span class="lever ${esc(lv.lever)} ${cls}">${esc(lv.name||lv.lever)}${esc(tail)}</span>`;
  const scope=lv.scope?`<div class="lvscope"><b>Reaches:</b> ${esc(lv.scope)}</div>`:'';
  const win=lv.available===false?'':`<div class="lvscope"><b>When:</b> ${esc(lv.window_name||'not established')}`
   +(lv.window_basis&&lv.window_basis!=='evidenced'?` (${esc(lv.window_basis)})`:'')
   +(lv.window_detail?` — ${esc(lv.window_detail)}`:'')+`</div>`;
  const op=lv.operated_by?`<div class="lvscope"><b>${say('lever_operated')}</b> ${esc(lv.operated_by)}</div>`:'';
  const why=lv.available===false&&lv.unavailable_reason
   ?`<div class="lvscope">${esc(lv.unavailable_reason)}</div>`:'';
  return badge+scope+win+op+why+(lv.reason?`<div class="ncwhy">${esc(lv.reason)}</div>`:'');
 }).join('');
}
function classChip(r){
 const c=r.supplier_class||'unclassified';
 const label=r.class_label||c;
 const chip=`<span class="sclass ${esc(c)}">${esc(label)}</span>`;
 return chip+(r.class_reason?`<div class="lvscope">${esc(r.class_reason)}</div>`:'');
}
function noControlEvidence(r){
 const bits=[], FLOOR=esc((EX.information_sharing||{}).sensitivity_floor||'sensitive');
 const c=r.carries||{}, m=r.measured||{};
 const s=n=>n===1?'':'s';
 if(c.flows)bits.push(say('suppliers_flows',{n:num(c.flows),s:s(c.flows),
  parties:c.parties?say('suppliers_flows_parties',{n:num(c.parties),s:s(c.parties)}):'',
  sensitive:c.sensitive?say('suppliers_flows_sensitive',{n:num(c.sensitive),floor:FLOOR}):''}));
 bits.push(m.assets?say('suppliers_measured',{n:num(m.assets),s:s(m.assets),grade:esc(m.worst||'ungraded')}):say('suppliers_unmeasured'));
 if(r.lookups)bits.push(say('suppliers_lookups',{n:num(r.lookups)}));
 if(r.pq_roadmap)bits.push(r.pq_roadmap==='unrecorded'?say('suppliers_quantum_none'):say('suppliers_quantum',{plan:esc(r.pq_roadmap)}));
 return bits.join(' · ');
}
function noControlMarkup(NC){
 const R=NC.rows||[], L=NC.levers||[], G=NC.gaps||[], HO=NC.handoff||[];
 const C=NC.counts||{}, U=NC.undeclared||{};
 if(!R.length)return '';
 const CL=NC.classes||[], PV=NC.passive||{};
 let h=`<h2>${say('suppliers_heading')}</h2>`;
 h+=`<p>${say('suppliers_intro')}</p>`;
 h+=`<table class="exectable"><thead><tr><th>${say('suppliers_column_lever')}</th><th>${say('suppliers_column_meaning')}</th><th>${say('suppliers_column_when')}</th></tr></thead><tbody>`
  +L.map(l=>`<tr><td><b>${esc(l.name)}</b></td><td>${esc(l.means)}</td><td>${esc(l.applies)}</td></tr>`).join('')+`</tbody></table>`;
 h+=`<p class="note">${say('suppliers_nothing')}</p>`;

 if(CL.length){
  h+=`<h3 style="font-size:16px;margin:26px 0 4px">${say('suppliers_kinds_heading')}</h3>`;
  h+=`<p>${say('suppliers_kinds_intro')}</p>`;
  h+=`<table class="exectable"><thead><tr><th>${say('suppliers_column_class')}</th><th>${say('suppliers_column_meaning')}</th><th>${say('suppliers_column_test')}</th></tr></thead>`
     +`<tbody>`
   +CL.map(c=>`<tr><td><b>${esc(c.name)}</b></td><td>${esc(c.means)}</td><td>${esc(c.test)}</td></tr>`).join('')+`</tbody></table>`;
 }
 if(PV.name){
  h+=`<p class="note">${say('suppliers_passive',{name:esc(PV.name),means:esc(PV.means),why:esc(PV.why_not_a_lever)})}</p>`;
 }
 h+=`<p class="note">${say('suppliers_several')}</p>`;
 h+=`<p class="note">${say('suppliers_questions')}</p>`;

 h+=`<h3 style="font-size:16px;margin:26px 0 4px">${say('suppliers_order_heading')}</h3>`;
 h+=`<p>${say('suppliers_order_intro')}</p>`;
 h+=`<div class="bigrow"><div class="big"><div class="n">${num(C.declared||0)}</div>`
    +`<div class="l">${say('suppliers_tile')}</div></div><div class="big">`
    +`<div class="n">${num(C.carrying_flows||0)}</div><div class="l">${say('suppliers_tile_flows')}</div></div><div class="big alert">`
    +`<div class="n">${num((C.declared||0)-(C.measured||0))}</div>`
    +`<div class="l">${say('suppliers_tile_unmeasured',{n:num(C.declared||0)})}</div></div></div>`;
 h+=`<table class="exectable"><thead><tr><th>Supplier</th><th>${say('suppliers_column_use')}</th><th>${say('suppliers_column_evidence')}</th><th>${say('suppliers_column_kind')}</th>`
    +`<th>${say('suppliers_column_step')}</th></tr></thead><tbody>`
  +R.map(r=>`<tr><td><b>${esc(r.name)}</b><span class="role">${esc(r.tier_label)}</span></td><td>${esc((r.uses||[]).join(' · '))}</td>`
     +`<td>${noControlEvidence(r)}<div class="ncwhy">${esc(r.why)}</div></td><td>${classChip(r)}</td><td>${leverBadges(r)}`
   +(r.lever_gap?`<div class="lvscope"><b>${say('lever_open')}</b> ${esc(r.lever_gap)}</div>`:'')
   +`</td></tr>`).join('')+`</tbody></table>`;
 h+=`<p class="note">${say('suppliers_legend')}</p>`;

 const REG=NC.register||[];
 if(REG.length){
  h+=`<h3 style="font-size:16px;margin:26px 0 4px">${say('suppliers_first_heading')}</h3>`;
  if(NC.register_note)h+=`<p><b>${esc(NC.register_note)}</b></p>`;
  h+=`<p>${say('suppliers_first_intro')}</p>`;
  h+=`<table class="exectable"><thead><tr><th>${say('suppliers_column_closes')}</th><th>Supplier</th><th>${say('suppliers_column_action')}</th><th>${say('suppliers_column_scope')}</th></tr></thead><tbody>`
   +REG.map(x=>`<tr><td><b>${esc(x.window_name)}</b>`
    +(x.window_basis&&x.window_basis!=='evidenced'
      ?`<span class="role">${esc(x.window_basis)}</span>`:'')
    +(x.window_detail?`<div class="lvscope">${esc(x.window_detail)}</div>`:'')+`</td><td><b>${esc(x.supplier)}</b>`
       +`<span class="role">${esc(x.tier_label)}</span></td><td>${esc(x.lever_name)}`
    +(x.basis!==DECIDED?` <i>(${esc(x.basis)})</i>`:'')
    +(x.operated_by?`<div class="lvscope"><b>${say('lever_operated')}</b> ${esc(x.operated_by)}</div>`:'')+`</td>`
       +`<td>${x.scope?esc(x.scope):say('suppliers_scope_all')}</td></tr>`).join('')
   +`</tbody></table>`;
  h+=`<p class="note">${say('suppliers_first_note')}</p>`;
 }
 if(G.length){
  h+=`<div class="gaps"><h3 style="font-size:16px;margin:0 0 6px">${say('suppliers_gaps_heading')}</h3>`;
  G.forEach(g=>{h+=`<p class="gapgloss">`
     +`<b>${esc(g.label)}</b> — ${esc(g.kind)}. ${esc(g.detail)}${g.names&&g.names.length?` <i>${esc(g.names.join(' · '))}</i>`:''}</p>`;});
  h+=`</div>`;
 }
 if(U.count){
  h+=`<p>${say('suppliers_undeclared',{n:num(U.count),of:num(U.of_organisations||0),names:(U.loudest||[]).map(x=>`${esc(x.name)} (${num(x.lookups)})`).join(' · ')})}</p>`;
 }
 if(HO.length){
  h+=`<h3 style="font-size:16px;margin:26px 0 4px">${say('suppliers_handoff_heading')}</h3>`;
  h+=`<p>${say('suppliers_handoff_intro')}</p>`;
  h+=`<table class="exectable"><thead><tr><th>${say('suppliers_column_ask')}</th><th>${say('suppliers_column_because')}</th><th>${say('suppliers_column_who')}</th></tr></thead><tbody>`
   +HO.map(x=>`<tr><td>${esc(x.ask)}</td><td>${esc(x.because)}</td><td>${esc((x.names||[]).join(' · '))}</td></tr>`).join('')+`</tbody></table>`;
 }
 return h;
}
function remediationMarkup(RM){
 const T=RM.totals||{}, K=RM.kinds||[], R=RM.rows||[], AX=RM.axes||[];
 const O=RM.order||{}, CV=RM.coverage||{};
 if(!R.length)return '';
 let h=`<h2>${say('plan_heading')}</h2>`;
 h+=`<p>${say('plan_intro')}</p>`;
 h+=remOrderNote(O)+remCoverageNote(CV)+remTotalsMarkup(T)+remIntegrityMarkup(RM.integrity);
 if(K.length){
  h+=`<h3 style="font-size:16px;margin:18px 0 2px">${say('plan_kinds_heading')}</h3>`;
  h+=`<p class="note">${say('plan_kinds_note')}</p>`;
  h+=`<table class="exectable plan"><thead><tr><th>Fix</th><th>Track</th><th class="num">Findings</th><th class="num">Units</th>`
     +`<th class="num">Hosts</th><th>Size</th><th class="num">Connections</th><th>Seen by</th><th class="c-basis">${say('plan_column_counted')}</th></tr></thead>`
     +`<tbody>`
   +K.map(k=>{
     const sz=Object.entries(k.sizes||{}).map(([a,b])=>`${num(b)}×${esc(a)}`).join(' · ')||'—';
     const g=k.grouping||{};
     const fams=Object.keys(k.finding_classes||{}).slice(0,4).map(esc).join(' · ');
     return `<tr><td><b>${fams||esc(k.track_label)}</b><div class="l" style="color:var(--mut)">${k.fix||''}</div></td><td>${esc(k.track_label)}</td>`
        +`<td class="num">${num(k.findings)}</td><td class="num"><b>${num(k.units)}</b></td><td class="num">${num(k.hosts)}</td><td>${sz}</td>`
        +`<td class="num">${k.connections?num(k.connections):'—'}</td><td class="l">${(k.sources||[]).map(s=>esc(srcLabel(s))).join(' · ')}</td>`
        +`<td>${basisChip(g)}</td></tr>`;
    }).join('')+`</tbody></table>`
   +basisNotes(K.map(k=>(k.grouping||{}).basis));
 }
 const many=R.filter(r=>r.assets_cleared>1);
 if(many.length){
  h+=`<h3 style="font-size:16px;margin:18px 0 2px">${say('plan_many_heading')}</h3>`;
  h+=`<table class="exectable plan"><thead><tr><th>Fix</th><th>Track</th><th class="num">Assets cleared</th><th class="num">Hosts</th><th>Size</th>`
     +`<th class="num">Connections</th><th class="c-basis">${say('plan_column_counted')}</th></tr></thead><tbody>`
   +many.map(r=>{
     const a=r.actions||{}, L=r.leverage||{}, E=r.end_condition||{};
     return `<tr><td>${r.fix||''}<div class="l" style="color:var(--mut)">${Object.keys(r.finding_classes||{}).slice(0,4).map(esc).join(' · ')}</div>`
      +(E.text?`<div class="l"><b>${esc(E.text)}</b></div>`:'')+`</td><td>${esc(r.track_label)}</td><td class="num"><b>${num(r.assets_cleared)}</b>`
         +`</td><td class="num">${num(r.hosts)}</td><td>${r.size?esc(r.size):'—'}${r.patch_possible?'':` <b>· ${say('plan_not_patch')}</b>`}</td>`
         +`<td class="num">${L.connections?num(L.connections):'—'}</td><td>${basisChip(a)}</td></tr>`;
    }).join('')+`</tbody></table>`
   +basisNotes(many.map(r=>(r.actions||{}).basis));
  h+=`<p class="note">${say('plan_many_note')}</p>`;
 }
 const singles=R.length-many.length;
 if(singles)
  h+=`<p class="note">${say('plan_single',{n:num(singles)})}</p>`;
 if(T.unpatchable_units)
  h+=`<p class="note">${say('plan_unpatchable',{n:num(T.unpatchable_units)})}</p>`;
 h+=remAxesMarkup(AX);
 return h;
}
function unitAssetsCell(names){
 if(!names||!names.length)return `<span class="l" style="color:var(--mut)">not recorded</span>`;
 const head=names.slice(0,6).map(esc).join(' · ');
 if(names.length<=6)return `<span class="mono">${head}</span>`;
 return `<span class="mono">${head}</span><details><summary class="l" style="color:var(--mut)">+${num(names.length-6)} more</summary>`
    +`<div class="mono l" style="color:var(--mut)">${names.slice(6).map(esc).join(' · ')}</div></details>`;
}
function remDecisionOwedMarkup(D){
 if(!D||!D.kinds)return '';
 return `<div class="diffwarn">${say('decision_owed',{kinds:num(D.kinds),units:num(D.units_at_stake+D.kinds),note:esc(D.note)})}<div style="margin-top:6px">${say('decision_owed_count',{if_one:num(D.work_units_if_each_is_one_change),now:num(D.work_units_now),difference:num(D.units_at_stake)})}</div>`
    +`<div style="margin-top:6px">${esc(D.cost)}</div></div>`;
}
function workMarkup(){
 const RM=((STAGES.architect||{}).remediation)||{};
 const UA=((STAGES.engineer||{}).work_unit_assets)||{};
 const T=RM.totals||{}, R=(RM.rows||[]).filter(r=>r.is_work);
 if(!R.length)return '';
 let h='<div class="exec">';
 h+=`<h2>${say('worklist_heading')}</h2>`;
 h+=`<p>${say('worklist_intro')}</p>`;
 h+=remOrderNote(RM.order||{})+remCoverageNote(RM.coverage||{})
   +remTotalsMarkup(T)+remIntegrityMarkup(RM.integrity)
   +remDecisionOwedMarkup(RM.decision_owed||{});
 h+=`<table class="exectable plan"><thead><tr><th>Fix</th><th>Track</th><th class="num">Assets cleared</th><th class="num">Hosts</th><th>Size</th>`
    +`<th class="c-basis">${say('plan_column_counted')}</th><th>${say('worklist_column_assets')}</th></tr></thead><tbody>`
  +R.map(r=>{
    const a=r.actions||{}, E=r.end_condition||{};
    return `<tr><td>${r.fix||''}<div class="l" style="color:var(--mut)">${Object.keys(r.finding_classes||{}).slice(0,4).map(esc).join(' · ')}</div>`
     +(E.text?`<div class="l"><b>${esc(E.text)}</b></div>`:'')+`</td><td>${esc(r.track_label)}</td><td class="num"><b>${num(r.assets_cleared)}</b>`
        +`</td><td class="num">${num(r.hosts)}</td><td>${r.size?esc(r.size_label||r.size):'—'}${r.patch_possible?'':` <b>· ${say('plan_not_patch')}</b>`}</td>`
        +`<td>${basisChip(a)}</td><td>${unitAssetsCell(UA[r.key])}</td></tr>`;
   }).join('')+`</tbody></table>`
  +basisNotes(R.map(r=>(r.actions||{}).basis));
 const notwork=(T.units||0)-(T.work_units||0);
 if(notwork>0)
  h+=`<p class="note">${say('worklist_rest',{n:num(notwork)})}</p>`;
 if(T.unpatchable_units)
  h+=`<p class="note">${say('plan_unpatchable',{n:num(T.unpatchable_units)})}</p>`;
 h+=remAxesMarkup(RM.axes||[]);
 return h+'</div>';
}

/* ── the three parts and the way between them ── */
const STAGE_DEFS=['executive','architect','engineer'].map(k=>({k:k,t:say('stage_'+k),w:say('stage_'+k+'_about')}));
function selectStage(k){
 STAGE_DEFS.forEach(s=>{
  const on=s.k===k;
  el('stage-'+s.k).hidden=!on;
  el('stagebtn-'+s.k).setAttribute('aria-selected',on?'true':'false');
 });
 if(location.hash!=='#'+k){try{history.replaceState(null,'','#'+k)}catch(e){}}
}
function renderStages(){
 el('stagenav').innerHTML=STAGE_DEFS.map((s,i)=>
  `<button role="tab" id="stagebtn-${s.k}" aria-controls="stage-${s.k}" aria-selected="${i===0}"><span class="n">${say('stage_label',{n:i+1})}</span>`
     +`<span class="t">${s.t}</span><span class="w">${s.w}</span></button>`).join('');
 el('stage-executive').innerHTML=tidy(executiveMarkup());
 el('stage-architect').innerHTML=tidy(architectMarkup());
 ['stage-executive','stage-architect'].forEach(id=>el(id).querySelectorAll('.disc').forEach(b=>b.onclick=()=>{
  const open=b.getAttribute('aria-expanded')!=='true';
  b.setAttribute('aria-expanded',open?'true':'false');
  const row=el(b.getAttribute('aria-controls'));
  if(row)row.classList.toggle('open',open);
 }));
 el('stage-architect').querySelectorAll('.drill').forEach(b=>b.onclick=()=>{
  el('q').value=b.dataset.req;
  render();
  selectStage('engineer');
  el('q').focus();
 });
 STAGE_DEFS.forEach((s,i)=>{
  const p=el('stage-'+s.k);
  p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby','stagebtn-'+s.k);
  const b=el('stagebtn-'+s.k);
  b.onclick=()=>selectStage(s.k);
  b.onkeydown=e=>{
   const d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;
   if(!d)return;e.preventDefault();
   const n=STAGE_DEFS[(i+d+STAGE_DEFS.length)%STAGE_DEFS.length].k;
   selectStage(n);el('stagebtn-'+n).focus();
  };
 });
 const want=(location.hash||'').replace('#','');
 selectStage(STAGE_DEFS.some(s=>s.k===want)?want:'executive');
}
renderStages();
renderTabs();
