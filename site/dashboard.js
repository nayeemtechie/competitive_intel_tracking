/* Presentation only. Loads the existing public registry and approved publication artifact. */
const $ = id => document.getElementById(id);
const el = (tag, text = '', cls = '') => {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
function link(url, label) {
  if (!IntelligenceFilters.sourceAllowed(url)) return el('span', 'Source link unavailable');
  const a = el('a', label, 'source-link');
  a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer';
  return a;
}
function options(id, values) {
  for (const value of [...new Set(values)].sort()) {
    const o = el('option', value); o.value = value; $(id).append(o);
  }
}
function dateLabel(date) {
  return date && !Number.isNaN(Date.parse(date + 'T00:00:00Z')) ? new Intl.DateTimeFormat('en-GB', {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})
    .format(new Date(date + 'T00:00:00Z')) : 'Not published yet';
}
function bars(id, groups, key) {
  const max = Math.max(1, ...groups.map(x => x[key]));
  $(id).replaceChildren(...groups.map(x => {
    const row = el('div', '', 'bar-row');
    row.dataset.segment = x.segment;
    const head = el('div', '', 'bar-head');
    head.append(el('span', x.segment), el('strong', String(x[key])));
    const track = el('div', '', 'bar-track'), fill = el('div', '', 'bar-fill');
    track.setAttribute('aria-hidden','true'); fill.style.width = (x[key] / max * 100) + '%';
    track.append(fill); row.append(head, track); return row;
  }));
}
function empty(title, body) {
  const box = el('div', '', 'empty');
  box.append(el('h3',title), el('p',body)); return box;
}
function finding(x) {
  const card = el('article','',x.priority==='lead'?'finding lead':'finding');
  card.dataset.segment = x.segment;
  const meta = el('div','','finding-meta');
  meta.append(el('p',x.company,'company'),el('p',dateLabel(x.published_at),'date'),el('p',x.segment,'segment'));
  const type = x.intelligence_type === 'engineering' ? 'Engineering research' : x.maturity;
  if (type && type !== 'unknown') meta.append(el('p',type,'type'));
  const content = el('div','','finding-content');
  const heading = el('h3');
  if (x.slug) { const a = el('a',x.title); a.href = '/d/'+encodeURIComponent(x.slug)+'/'; heading.append(a); } else heading.textContent = x.title;
  content.append(heading,el('p',x.summary,'summary'));
  if (x.why_it_matters) { const why = el('div','','why'); why.append(el('h4','Why it matters'),el('p',x.why_it_matters)); content.append(why); }
  const bottom = el('div','','finding-bottom');
  if(x.technology_topics?.length){
    const topics=el('div','','topics'); topics.append(...x.technology_topics.map(t=>el('span',t,'topic'))); bottom.append(topics);
  }
  bottom.append(link(x.source_url,'View original source ↗')); content.append(bottom);
  const perspectives = el('div','','perspectives');
  for(const [title,value] of [['Product owner perspective',x.owner_value],['Architecture perspective',x.architecture]]) {
    if (!value) continue;
    const p = el('div', '', title === 'Product owner perspective' ? 'product-perspective' : 'architecture-perspective'); p.append(el('h4',title),el('p',value)); perspectives.append(p);
  }
  if(perspectives.childElementCount){
    const details=el('details','','analysis');
    details.append(el('summary','Product & architecture perspectives'),perspectives);
    content.append(details);
  }
  card.append(meta,content); return card;
}
function weekLabel(start) {
  const a=new Date(start+'T00:00:00Z'), b=new Date(a); b.setUTCDate(b.getUTCDate()+6);
  const end=b.toISOString().slice(0,10);
  const from=a.getUTCMonth()===b.getUTCMonth()?String(a.getUTCDate()):a.getUTCFullYear()===b.getUTCFullYear()?dateLabel(start).replace(/ \d{4}$/,''):dateLabel(start);
  return {end,text:'Week of '+from+'–'+dateLabel(end)};
}
function grouped(rows) {
  const out=[]; let current='';
  for (const x of rows) {
    const start=IntelligenceFilters.weekStart(x.published_at);
    if (start!==current) {
      current=start; const w=weekLabel(start), h=el('h3','','week-heading'), a=el('a',w.text);
      a.href='/weeks/'+w.end+'/'; h.append(a); out.push(h);
    }
    out.push(finding(x));
  }
  return out;
}
async function init() {
  const [vendors, updates] = await Promise.all(['vendors.json','updates.json'].map(async path => {
    const r = await fetch(path); if (!r.ok) throw Error(path); const data=await r.json(); if(!Array.isArray(data))throw Error(path); return data;
  }));
  const approved=IntelligenceFilters.approvedUpdates(updates);
  const summary=IntelligenceFilters.summarize(vendors,approved);
  for(const [id,value] of Object.entries({'org-total':summary.organizations,
      'finding-total':summary.findings,'active-total':summary.active,'latest':dateLabel(summary.latest)})) $(id).textContent=value;
  bars('footprint',summary.groups,'organizations'); bars('activity',summary.groups,'findings');
  $('activity').classList.add('activity');
  $('activity-note').textContent=approved.length?'Counts include all published findings, not unreviewed candidate articles.':'No approved findings have been published. This does not indicate an absence of market activity.';
  options('update-company',vendors.map(x=>x.name)); options('update-segment',summary.groups.map(x=>x.segment));
  options('segment',summary.groups.map(x=>x.segment)); options('update-topic',approved.flatMap(x=>x.technology_topics||[]));
  const fields=['update-query','update-company','update-segment','update-topic','update-from','update-to'];
  const pageSize=8;
  let page=0, filteredRows=[], printing=false;
  function renderUpdates(reset=false){
    if(reset) page=0;
    filteredRows=IntelligenceFilters.filterUpdates(approved,{query:$(fields[0]).value,company:$(fields[1]).value,
      segment:$(fields[2]).value,topic:$(fields[3]).value,from:$(fields[4]).value,to:$(fields[5]).value});
    const pages=Math.max(1,Math.ceil(filteredRows.length/pageSize));
    page=Math.min(page,pages-1);
    const start=page*pageSize;
    const visible=printing?filteredRows:filteredRows.slice(start,start+pageSize);
    $('update-count').textContent=filteredRows.length+' of '+approved.length+' approved findings';
    const advanced=fields.slice(3).filter(id=>$(id).value).length;
    $('advanced-count').textContent=advanced?'('+advanced+' active)':'';
    const message=!approved.length?empty('Awaiting first approved publication','Weekly research is reviewed before it appears here. No unapproved or illustrative findings are shown.'):
      empty('No matching findings','Adjust the filters or clear them to view all published developments.');
    $('updates').replaceChildren(...(visible.length?grouped(visible):[message]));
    $('pagination').hidden=pages<=1;
    $('page-info').textContent=filteredRows.length?'Showing '+(start+1)+'–'+Math.min(start+pageSize,filteredRows.length)+' of '+filteredRows.length:'';
    $('prev-page').disabled=page===0;
    $('next-page').disabled=page>=pages-1;
  }
  if(approved.length>pageSize) $('filter-toggle').open=true;
  fields.forEach(id=>$(id).addEventListener('input',()=>renderUpdates(true)));
  $('clear-updates').addEventListener('click',()=>{fields.forEach(id=>$(id).value='');renderUpdates(true)});
  for (const [id,delta] of [['prev-page',-1],['next-page',1]]) {
    $(id).addEventListener('click',()=>{page+=delta;renderUpdates();$('intelligence').scrollIntoView({block:'start'});});
  }
  let printState=[], openAnalysis=[];
  window.addEventListener('beforeprint',()=>{
    if(printing) return;
    printing=true;
    printState=[...document.querySelectorAll('details[open]')].filter(d=>!d.classList.contains('analysis'));
    openAnalysis=[...document.querySelectorAll('.analysis')].map(d=>d.open);
    renderUpdates();
    document.querySelectorAll('.analysis,.coverage,.vendor').forEach(d=>d.open=true);
  });
  window.addEventListener('afterprint',()=>{
    if(!printing) return;
    printing=false;
    document.querySelectorAll('.analysis,.coverage,.vendor').forEach(d=>d.open=false);
    renderUpdates();
    printState.filter(d=>d.isConnected).forEach(d=>d.open=true);
    document.querySelectorAll('.analysis').forEach((d,i)=>d.open=!!openAnalysis[i]);
  });
  function renderVendors(){
    const q=$('query').value.trim().toLowerCase(), seg=$('segment').value;
    const data=vendors.filter(v=>v.name.toLowerCase().includes(q)&&(!seg||v.segments.includes(seg)));
    $('count').textContent=data.length+' of '+vendors.length+' organizations';
    $('vendors').replaceChildren(...(data.length?data.map(v=>{
      const c=el('details','','vendor');
      if (v.segments.length === 1) c.dataset.segment = v.segments[0];
      const sources=v.sources.filter(s=>!seg||s.segment===seg);
      const heading=el('summary');
      heading.append(el('span',v.name,'vendor-name'),el('span',v.segments.join(' · '),'category'),
        el('span',sources.length+(sources.length===1?' source':' sources'),'source-count'));
      c.append(heading);
      const list=el('ul');
      for(const s of sources) {
        const li=el('li'); li.dataset.segment = s.segment; let label='Registered source';
        try{label=new URL(s.url).hostname}catch{}
        li.append(link(s.url,label),el('span',s.segment));list.append(li);
      }
      c.append(list);return c;
    }):[empty('No matching organizations','Try a different search or segment.')]));
  }
  $('query').addEventListener('input',renderVendors); $('segment').addEventListener('input',renderVendors);
  renderUpdates();renderVendors();
}
function highlightNav() {
  const hash=location.hash;
  const target=['#organizations','#methodology'].includes(hash)?hash:'#overview';
  for(const view of document.querySelectorAll('.view')) view.hidden='#'+view.id!==target;
  for(const a of document.querySelectorAll('.nav-link')) {
    if(a.getAttribute('href')===target)a.setAttribute('aria-current','location');
    else a.removeAttribute('aria-current');
  }
  if(hash==='#intelligence') $('intelligence').scrollIntoView({block:'start'});
  else window.scrollTo(0,0);
}
window.addEventListener('hashchange',highlightNav);
highlightNav();
$('print').addEventListener('click',()=>window.print());
init().catch(()=>{
  $('load-error').hidden=false;
  $('load-error').textContent='Unable to load the public intelligence data. Refresh the page to try again.';
  $('latest').textContent='Unavailable';$('update-count').textContent='Data unavailable';$('activity-note').textContent='Data unavailable';
});
