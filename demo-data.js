"use strict";
// This dataset is fictional and constructed solely to demonstrate UI and schema.
const demoFixtures = Array.from({length:16}, (_,i)=>{
  const names=["Harbour City","Cedar Athletic","Northbridge FC","Meadow Rovers","Summit United","Rivergate Town","Oakfield Wanderers","Eastshore FC"];
  const completed=i>=12;
  const day=String(10+i).padStart(2,"0");
  return {fixture_id:i+1,home_team:names[i%8],away_team:names[(i+3+Math.floor(i/8))%8],competition:i%2?"Example Cup":"Example League",season:i<14?"Demo 2026/27":"Demo 2025/26",stage:i%2?"Round 1":"Matchweek 7",venue:"Fictional stadium",local_match_date:"2026-12-"+day,kickoff_utc:"2026-12-"+day+"T15:00:00Z",status:completed?"completed":"scheduled",home_goals_90:completed?i%3:null,away_goals_90:completed?(i+1)%3:null};
});
const demoOverview={totals:{fixtures:16,scheduled:12,completed:4,competitions:2},competitions:["Example League","Example Cup"],seasons:["Demo 2026/27","Demo 2025/26"],featured_fixture_id:1,release_at:"2026-12-24",latest_ingest:{status:"synthetic_snapshot",source:"Fictional demonstration"}};
const demoNote="All records and values are synthetic UI examples, not trained-model output, current fixtures, historical evidence or verified performance.";
function demoDetail(f) {
  if(!f) throw Error("No fictional fixture exists at this address.");
  const p=(m,v,extra={})=>({market:m,probabilities:v,model:"Illustrative UI example",mode:"synthetic demonstration",note:"Example only; not a model output.",...extra});
  return {fixture:f,forecasts:[p("1X2",{home:.48,draw:.27,away:.25}),p("goals_ou",{over:.53,under:.47},{line:2.5}),p("total_on_target",{}, {expected:8,interval90:[4,12]}),p("total_yellows",{}, {expected:3,interval90:[1,6]})],
  statistics:f.status==="completed"?[{label:"Shots",home:12,away:9},{label:"Shots on target",home:5,away:3},{label:"Corners",home:6,away:4}]:[],
  players:f.status==="completed"?[{name:"Sample Player A",team:f.home_team,started:true,minutes:90,shots:3,shots_on_target:1},{name:"Sample Player B",team:f.away_team,started:true,minutes:78,shots:2,shots_on_target:1}]:[],
  sources:[{name:"Locally authored fictional demo dataset"}],notes:[demoNote,"Scheduled and completed are sample statuses; no live feed is connected."]};
}
const demoModelItems=[
 {market:"1X2",model:"Multinomial baseline (example)",metric:"log_loss",validation:{},selected:false,split:{train:{n:null},validation:{n:null},test:{n:null}}},
 {market:"1X2",model:"Gradient boosting (example)",metric:"log_loss",validation:{},selected:false},
 {market:"goals_ou",model:"Poisson count model (example)",metric:"log_loss",validation:{},selected:false}
];
async function demoJSON(path) {
 const u=new URL(path,"https://demo.invalid");
 if(u.pathname==="/api/overview") return demoOverview;
 if(u.pathname==="/api/fixtures") {
   const p=u.searchParams;const q=(p.get("q")||"").toLowerCase();
   const all=demoFixtures.filter(f=>(!q||(f.home_team+" "+f.away_team).toLowerCase().includes(q))&&(!p.get("competition")||f.competition===p.get("competition"))&&(!p.get("season")||f.season===p.get("season"))&&(!p.get("status")||p.get("status")==="all"||f.status===p.get("status")));
   const page=Math.max(1,Number(p.get("page"))||1),size=10;
   return {items:all.slice((page-1)*size,page*size),total:all.length,page,page_size:size};
 }
 if(u.pathname.startsWith("/api/fixtures/")) return demoDetail(demoFixtures.find(f=>String(f.fixture_id)===u.pathname.split("/").pop()));
 if(u.pathname==="/api/models") return {items:demoModelItems,notes:["The model-lab interface represents validation versus held-out evaluation. No actual scores or selected winners are published here.",demoNote]};
 if(u.pathname==="/api/coverage") {
   const items=[];
   for(const competition of demoOverview.competitions)for(const season of demoOverview.seasons){const rows=demoFixtures.filter(f=>f.competition===competition&&f.season===season),done=rows.filter(f=>f.status==="completed").length;if(rows.length)items.push({competition,season,fixtures:rows.length,completed:done,scored:done});}
   return {items,notes:[demoNote],sources:[{name:"Fictional dataset supplied with this portfolio demo"}]};
 }
 if(u.pathname==="/api/monitoring") return {unresolved_records:0,feeds:[],prospective_scores:[]};
 throw Error("Demo endpoint unavailable.");
}
