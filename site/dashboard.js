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
    const head = el('div', '', 'bar-head');
    head.append(el('span', x.segment), el('strong', String(x[key])));
    const track = el('div', '', 'bar-track'), fill = el('div', '', 'bar-fill');
    track.setAttribute('aria-hidden','true'); fill.style.width = (x[key] / max * 100) + '%';
    track.append(fill); row.append(head, track); return row;
  }));
}
function empty(title, body) {
  const box = el('div', '', 'empty'), mark = el('span', '◎', 'empty-mark');
  mark.setAttribute('aria-hidden', 'true');
  box.append(mark, el('h3',title), el('p',body)); return box;
}
function finding(x) {
  const c = el('article','','finding');
  const type = x.intelligence_type === 'engineering' ? 'Engineering research' : x.maturity;
  c.append(el('p',[x.company,x.segment,dateLabel(x.published_at),type].filter(Boolean).join(' · '),'meta'),
    el('h3',x.title),el('p',x.summary,'summary'));
  const perspectives = el('div','','perspectives');
  for(const [title,value] of [['Product owner perspective',x.owner_value],['Architecture perspective',x.architecture]]) {
    if (!value) continue;
    const p = el('div'); p.append(el('h4',title),el('p',value)); perspectives.append(p);
  }
  if(perspectives.childElementCount)c.append(perspectives);
  if(x.technology_topics?.length){
    const topics=el('div','','topics'); topics.append(...x.technology_topics.map(t=>el('span',t,'topic'))); c.append(topics);
  }
  c.append(link(x.source_url,'View original source')); return c;
}
async function init() {
  const [vendors, updates] = await Promise.all(['vendors.json','updates.json'].map(async path => {
    const r = await fetch(path); if (!r.ok) throw Error(path); const data=await r.json(); if(!Array.isArray(data))throw Error(path); return data;
  }));
  const approved=IntelligenceFilters.approvedUpdates(updates);
  const summary=IntelligenceFilters.summarize(vendors,approved);
  for(const [id,value] of Object.entries({'org-total':summary.organizations,'segment-total':summary.segments,
      'finding-total':summary.findings,'active-total':summary.active,'latest':dateLabel(summary.latest)})) $(id).textContent=value;
  bars('footprint',summary.groups,'organizations'); bars('activity',summary.groups,'findings');
  $('activity').classList.add('activity');
  $('activity-note').textContent=approved.length?'Counts include all published findings, not unreviewed candidate articles.':'No approved findings have been published. This does not indicate an absence of market activity.';
  options('update-company',vendors.map(x=>x.name)); options('update-segment',summary.groups.map(x=>x.segment));
  options('segment',summary.groups.map(x=>x.segment)); options('update-topic',approved.flatMap(x=>x.technology_topics||[]));
  const fields=['update-query','update-company','update-segment','update-topic','update-from','update-to'];
  function renderUpdates(){
    const filtered=IntelligenceFilters.filterUpdates(approved,{query:$(fields[0]).value,company:$(fields[1]).value,
      segment:$(fields[2]).value,topic:$(fields[3]).value,from:$(fields[4]).value,to:$(fields[5]).value});
    $('update-count').textContent=filtered.length+' of '+approved.length+' approved findings';
    const message=!approved.length?empty('Awaiting first approved publication','Weekly research is reviewed before it appears here. No unapproved or illustrative findings are shown.'):
      empty('No matching findings','Adjust the filters or clear them to view all published developments.');
    $('updates').replaceChildren(...(filtered.length?filtered.map(finding):[message]));
  }
  fields.forEach(id=>$(id).addEventListener('input',renderUpdates));
  $('clear-updates').addEventListener('click',()=>{fields.forEach(id=>$(id).value='');renderUpdates()});
  function renderVendors(){
    const q=$('query').value.trim().toLowerCase(), seg=$('segment').value;
    const data=vendors.filter(v=>v.name.toLowerCase().includes(q)&&(!seg||v.segments.includes(seg)));
    $('count').textContent=data.length+' of '+vendors.length+' organizations';
    $('vendors').replaceChildren(...(data.length?data.map(v=>{
      const c=el('article','','vendor');
      c.append(el('h3',v.name),el('p',v.segments.join(' · '),'category'));
      const list=el('ul');
      for(const s of v.sources.filter(s=>!seg||s.segment===seg)) {
        const li=el('li'); let label='Registered source';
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
  const target=location.hash||'#overview';
  for(const a of document.querySelectorAll('.nav-link')) {
    if(a.getAttribute('href')===target)a.setAttribute('aria-current','location');
    else a.removeAttribute('aria-current');
  }
}
window.addEventListener('hashchange',highlightNav);
highlightNav();
$('print').addEventListener('click',()=>window.print());
init().catch(()=>{
  $('load-error').hidden=false;
  $('load-error').textContent='Unable to load the public intelligence data. Refresh the page to try again.';
  $('latest').textContent='Unavailable';$('update-count').textContent='Data unavailable';$('activity-note').textContent='Data unavailable';
});
