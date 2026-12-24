const {test} = require("node:test");
const assert = require("node:assert/strict");
const {approvedUpdates,filterUpdates} = require("../site/intelligence.js");
const rows = [
  {status:"approved",company:"A",segment:"Search & Discovery",title:"Vector search",summary:"Hybrid retrieval",source_url:"https://a.example/release",published_at:"2026-12-27",technology_topics:["AI"]},
  {status:"approved",company:"B",segment:"Content Personalization",title:"Email targeting",summary:"Automation",source_url:"https://b.example/release",published_at:"2026-12-20",technology_topics:["Marketing"]},
  {status:"draft",company:"B",segment:"Content Personalization",title:"Private finding",source_url:"https://b.example/private",published_at:"2026-12-28"},
  {status:"approved",company:"A",title:"Unsafe link",source_url:"https://user:pass@a.example/release",published_at:"2026-12-27"}
];
test("only approved HTTPS source rows are displayed",()=>assert.deepEqual(approvedUpdates(rows).map(r=>r.title),["Vector search","Email targeting"]));
test("filters combine organization, category, topic, query and inclusive dates",()=>{
  assert.equal(filterUpdates(rows,{company:"A",segment:"Search & Discovery",topic:"AI",query:"HYBRID",from:"2026-12-27",to:"2026-12-27"}).length,1);
  assert.deepEqual(filterUpdates(rows,{company:"A",topic:"Marketing"}),[]);
  assert.deepEqual(filterUpdates(rows,{from:"2026-12-28"}),[]);
});
test("all approved history remains accessible newest first",()=>{
  assert.deepEqual(filterUpdates([...rows].reverse()).map(r=>r.published_at),["2026-12-27","2026-12-20"]);
  assert.deepEqual(filterUpdates([],{}),[]);
});
test("executive metrics count only approved rows and preserve overlapping segments",()=>{
  const {summarize}=require("../site/intelligence.js");
  const vendors=[{name:"A",segments:["Search & Discovery","Content Personalization"]},{name:"B",segments:["Content Personalization"]}];
  const stats=summarize(vendors,rows);
  assert.deepEqual(stats,{organizations:2,segments:2,findings:2,active:2,latest:"2026-12-27",groups:[
    {segment:"Search & Discovery",organizations:1,findings:1},
    {segment:"Content Personalization",organizations:2,findings:1}
  ]});
  assert.equal(summarize(vendors,[]).latest,null);
  assert.equal(summarize(vendors,[]).findings,0);
  assert.equal(summarize(vendors,[]).active,0);
});
test("real watchlist has 29 organizations, 31 segment memberships, four segments",()=>{
  const {summarize}=require("../site/intelligence.js");
  const stats=summarize(require("../site/vendors.json"),[]);
  assert.equal(stats.organizations,29);assert.equal(stats.segments,4);
  assert.equal(stats.groups.reduce((n,x)=>n+x.organizations,0),31);
});
test("retracted records never reach the public view",()=>{
  assert.deepEqual(approvedUpdates([{...rows[0],status:"retracted"}]),[]);
});
test("weeks are newest first, then editorial priority",()=>{
  const {weekStart}=require("../site/intelligence.js");
  assert.equal(weekStart("2026-12-13"),"2026-12-07");assert.equal(weekStart("2027-01-01"),"2026-12-28");
  const make=(title,published_at,priority)=>({...rows[0],title,published_at,priority});
  assert.deepEqual(filterUpdates([make("a","2026-12-10","brief"),make("b","2026-12-07","lead"),make("c","2026-12-14")]).map(r=>r.title),["c","b","a"]);
});
