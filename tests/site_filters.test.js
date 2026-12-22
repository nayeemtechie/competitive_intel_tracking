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
