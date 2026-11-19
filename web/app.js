"use strict";

const content = document.getElementById("content");
const announce = document.getElementById("announcer");
const formatter = new Intl.NumberFormat("en-GB");
const dateFormat = new Intl.DateTimeFormat("en-GB", {day:"numeric", month:"short", year:"numeric", timeZone:"UTC"});
const fullDateFormat = new Intl.DateTimeFormat("en-GB", {weekday:"long", day:"numeric", month:"long", year:"numeric", timeZone:"UTC"});
const timeFormat = new Intl.DateTimeFormat("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"UTC", hour12:false});
const icons = {
  fixtures:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-13 4h2m4 0h2m-8 3h2"/>',
  completed:'<path d="M8 3h8v6a4 4 0 0 1-8 0zm0 2H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 2v5m-4 2h8"/>',
  scheduled:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  competitions:'<path d="m12 3 8 3v5c0 4-4 7-8 10-4-3-8-6-8-10V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  right:'<path d="m9 5 7 7-7 7"/>', left:'<path d="m15 5-7 7 7 7"/>', down:'<path d="m6 9 6 6 6-6"/>',
  chart:'<path d="M3 4v16h18M7 16v-4m5 4V8m5 8V5"/>',
  refresh:'<path d="M20 9a8 8 0 1 0-.7 8M20 4v5h-5"/>',
  data:'<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0"/>'
};
const svg = name => '<svg viewBox="0 0 24 24" class="icon" aria-hidden="true" focusable="false">'+(icons[name]||"")+'</svg>';
const esc = value => String(value??"").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const list = value => Array.isArray(value)?value:[];
const present = v => v !== null && v !== undefined && v !== "";
const number = v => present(v) && Number.isFinite(Number(v)) ? Number(v) : null;
const num = v => number(v)===null?"—":formatter.format(Number(v));
const pct = p => number(p)===null?"—":new Intl.NumberFormat("en-GB",{style:"percent",maximumFractionDigits:1}).format(Number(p));
const cleanName = v => String(v??"").replaceAll("_"," ").replace(/\b\w/, s=>s.toUpperCase());
const unique = items => [...new Set(items.filter(present))];
const numeric = n => number(n)===null?"—":Number(n).toLocaleString("en-GB",{maximumFractionDigits:4});
function dateObj(value) {
  if (!value) return null;
  const s=String(value);
  const t=new Date(/^\d{4}-\d{2}-\d{2}$/.test(s)?s+"T12:00:00Z":s);
  return Number.isNaN(t.getTime())?null:t;
}
function dateText(s,full=false) {const d=dateObj(s);return d?(full?fullDateFormat:dateFormat).format(d):"Date unconfirmed";}
function stamp(s) {const d=dateObj(s);return d?dateFormat.format(d)+(/T|\d \d/.test(String(s))?" · "+timeFormat.format(d)+" UTC":""):"Unreported";}
function hrefSource(s) {try {const u=new URL(s);return ["https:","http:"].includes(u.protocol)?u.href:null;} catch {return null;}}
function sourceList(sources) {
  if (!sources.length) return '<p class="subtle-message">No source reference is attached to this record.</p>';
  return '<ul class="source-list">'+sources.map(s=>{
    const name=typeof s==="string"?s:(s.name||s.source||s.publisher||"Source record");
    const url=hrefSource(s.url||s.source_url);
    return '<li>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(name)+'</a>':esc(name))+
        (s.captured_at?'<small>Captured '+esc(stamp(s.captured_at))+'</small>':'')+'</li>';
  }).join("")+'</ul>';
}
function noteList(notes) {
  const safe=notes.filter(x=>typeof x==="string" && x.trim());
  return safe.length?'<ul class="notes">'+safe.map(n=>'<li>'+esc(n)+'</li>').join("")+'</ul>':'';
}
function el(id) {return document.getElementById(id);}
function selectField(id,label,items,selected,any) {
  const opt=(value,label)=>'<option value="'+esc(value)+'"'+(value===selected?" selected":"")+'>'+esc(label)+'</option>';
  return '<label class="field"><span>'+esc(label)+'</span><span class="select-wrap"><select id="'+esc(id)+'" class="control">'+
      (any?opt("",any):"")+items.map(item=>Array.isArray(item)?opt(item[0],item[1]):opt(item,item)).join("")+'</select>'+svg("down")+'</span></label>';
}
function errorBox(text,action="retry",heading="Couldn’t load this view") {
  return '<div class="error-box" role="alert"><h3>'+esc(heading)+'</h3><p>'+esc(text)+'</p><button class="btn" data-action="'+esc(action)+'">'+svg("refresh")+'Try again</button></div>';
}
const loading = message => '<p class="state-message" role="status">'+esc(message)+'</p>';
let overview=null, routeID=0, listID=0, active="matches", currentDetail=null;
let scheduleTimer=null, returnHash="#matches", modelPayload=null, coveragePayload=null, monitoringPayload=null;
let filters={status:"scheduled",competition:"",season:"",q:"",page:1};
let detailTab="forecast", reportMarket="",reportCandidate="",coverageLeague="",coverageSeason="";
async function getJSON(path) {
  const ctl=new AbortController(), timer=setTimeout(()=>ctl.abort(),30000);
  try {
    const res=await fetch(path,{headers:{"Accept":"application/json"},cache:"no-store",signal:ctl.signal});
    if (!res.ok) {
      if(res.status===404) throw Error("The local archive has no record at this address.");
      throw Error("The local service returned HTTP "+res.status+".");
    }
    return await res.json();
  } catch(e) {
    if(e.name==="AbortError") throw Error("The local service took longer than 30 seconds to respond.");
    if(e instanceof TypeError) throw Error("Check that the Paco Preds service is running on localhost.");
    throw e;
  } finally {clearTimeout(timer);}
}
const navTitles={
  matches:["Match centre","Football intelligence","Pre-match probabilities, match results and the evidence behind each forecast."],
  fixture:["Fixture analysis","Match centre",""],
  models:["Model lab","Forecast evaluation","Compare candidate models on later fixtures and inspect the metric used for each market."],
  coverage:["Data coverage","Football archive","Explore competition coverage, source records and gaps in the historical data."]
};
function setHeader(kind,title,description) {
  const [heading,kicker,desc]=navTitles[kind];
  const section=kind==="fixture"?"matches":kind;
  for(const link of document.querySelectorAll("[data-nav]")) {
    if(link.dataset.nav===section) link.setAttribute("aria-current","page"); else link.removeAttribute("aria-current");
  }
  el("mast").classList.toggle("compact",kind!=="matches");
  el("mast-kicker").innerHTML='<span class="rule"></span>'+esc(kicker);
  el("view-title").textContent=title||heading;
  el("mast-description").textContent=description??desc;
  document.title=(title||heading)+" · Paco Preds";
}
function fixturesHash() {
  const p=new URLSearchParams();
  for(const k of ["status","competition","season","q","page"]){
    if (filters[k] && !(k==="status"&&filters[k]==="scheduled") && !(k==="page"&&filters[k]===1)) p.set(k,filters[k]);
  }
  return "#matches"+(p.size?"?"+p:"");
}
function getFilters(params) {
  let s=params.get("status")||"scheduled";
  return {status:["all","scheduled","completed"].includes(s)?s:"scheduled",competition:params.get("competition")||"",season:params.get("season")||"",q:(params.get("q")||"").slice(0,120),page:Math.max(1,parseInt(params.get("page"),10)||1)};
}
function totalsCard(t) {
  const groups=[["fixtures","Fixtures"],["completed","Completed"],["scheduled","Scheduled"],["competitions","Competitions"]];
  return '<dl class="totals">'+groups.map(([key,label])=>'<div class="total"><span aria-hidden="true" class="total-icon">'+svg(key)+'</span><div><dt>'+label+'</dt><dd>'+num(t?.[key])+'</dd></div></div>').join("")+'</dl>';
}
function dataStatus() {
  const run=overview.latest_ingest||{};
  return '<section class="panel"><div class="panel-pad"><h3>Data freshness</h3><dl class="key-values">'+
      '<div><dt>Archive as of</dt><dd>'+esc(stamp(overview.release_at||overview.as_of))+'</dd></div>'+
      (run.status?'<div><dt>Ingestion</dt><dd>'+esc(cleanName(run.status))+'</dd></div>':'')+
      (run.at?'<div><dt>Last attempt</dt><dd>'+esc(stamp(run.at))+'</dd></div>':'')+
      (run.source?'<div><dt>Source</dt><dd>'+esc(run.source)+'</dd></div>':'')+'</dl></div>'+
      '<a class="focus-link" href="#coverage">Inspect coverage '+svg("right")+'</a></section>';
}
function boardLayout() {
  const comps=unique(list(overview.competitions).map(c=>typeof c==="string"?c:c.name));
  const seasons=unique(list(overview.seasons).map(c=>typeof c==="string"?c:c.label)).sort().reverse();
  content.innerHTML=totalsCard(overview.totals)+'<div class="workspace"><section class="panel" aria-labelledby="fixtures-title">'+
    '<div class="panel-title"><h2 id="fixtures-title">Fixtures</h2><div class="segment" aria-label="Fixture status">'+
    [["scheduled","Scheduled"],["completed","Results"],["all","All"]].map(([s,n])=>'<button data-status="'+s+'" aria-pressed="'+(filters.status===s)+'">'+n+'</button>').join("")+
    '</div></div><form id="fixture-filters" class="filters"><label class="field search-field"><span>Find a team</span><span class="search-wrap">'+svg("search")+'<input id="team-search" class="control" type="search" maxlength="120" placeholder="Search teams" autocomplete="off" value="'+esc(filters.q)+'"></span></label>'+
    selectField("league","Competition",comps,filters.competition,"All competitions")+selectField("season","Season",seasons,filters.season,"All seasons")+
    '</form><div id="fixture-list" aria-busy="true">'+loading("Loading fixtures…")+'</div></section>'+
    '<aside class="stack" aria-label="Match insights"><section id="focus-card" class="panel focus-card">'+loading("Loading the featured fixture…")+'</section>'+dataStatus()+'</aside></div>';
  el("fixture-filters").addEventListener("submit",e=>{e.preventDefault();clearTimeout(scheduleTimer);updateFilters({q:el("team-search").value.trim()});});
  el("league").addEventListener("change",e=>updateFilters({competition:e.target.value}));
  el("season").addEventListener("change",e=>updateFilters({season:e.target.value}));
  el("team-search").addEventListener("input",()=>{
    clearTimeout(scheduleTimer);
    scheduleTimer=setTimeout(()=>{if(active==="matches")updateFilters({q:el("team-search").value.trim()});},260);
  });
}
function updateFilters(changes) {
  filters={...filters,page:1,...changes};
  history.replaceState(null,"",fixturesHash());returnHash=fixturesHash();
  document.querySelectorAll("[data-status]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.status===filters.status)));
  loadFixtures();
}
function fixtureDates(f) {
  return f.local_match_date || (f.kickoff_utc?.slice(0,10)) || "";
}
function scoreText(f) {
  if(number(f.home_goals_90)!==null&&number(f.away_goals_90)!==null) return esc(f.home_goals_90)+" – "+esc(f.away_goals_90);
  if(f.status==="completed") return "FT";
  return dateObj(f.kickoff_utc)?timeFormat.format(dateObj(f.kickoff_utc)):"v";
}
function fixtureRows(items) {
  let html="",group=null;
  for (const f of items) {
    const d=fixtureDates(f);
    if(d!==group){html+='<h3 class="group-date">'+esc(d?dateText(d,true):"Date unconfirmed")+'</h3>';group=d;}
    const score=scoreText(f);
    const annotation=f.status==="completed"?(score==="FT"?"Regulation score unverified":"Regulation score"):(f.kickoff_utc?"Kickoff (UTC)":"Kickoff time unconfirmed");
    html+='<a class="fixture" href="#fixture/'+encodeURIComponent(f.fixture_id)+'"><span class="league">'+esc(f.competition)+'</span><span class="team home-team">'+esc(f.home_team)+'</span><span title="'+esc(annotation)+'" aria-label="'+esc(annotation+" "+score)+'" class="score '+(f.status==="completed"?"":"subtle")+'">'+score+'</span><span class="team away-team">'+esc(f.away_team)+'</span><span class="chev">'+svg("right")+'</span></a>';
  }
  return '<div class="group-list">'+html+'</div>';
}
function pager(total,page,size) {
  const start=(page-1)*size+1,end=Math.min(total,page*size);
  return '<div class="pager"><span>'+num(start)+'–'+num(end)+' of '+num(total)+'</span><div class="pager-actions"><button class="icon-btn" aria-label="Previous page" data-page="'+(page-1)+'" '+(page<=1?"disabled":"")+'>'+svg("left")+'</button><button class="icon-btn" aria-label="Next page" data-page="'+(page+1)+'" '+(end>=total?"disabled":"")+'>'+svg("right")+'</button></div></div>';
}
let focusID=0;
async function loadFixtures(){
  const token=++listID, panel=el("fixture-list");
  if(!panel) return;
  panel.setAttribute("aria-busy","true");
  const p=new URLSearchParams({status:filters.status,page:String(filters.page),page_size:"10"});
  for (const k of ["q","competition","season"]) if(filters[k])p.set(k,filters[k]);
  try {
    const data=await getJSON("/api/fixtures?"+p);
    if(active!=="matches" || token!==listID)return;
    const rows=list(data.items);const total=Number(data.total)||0;
    if(!rows.length && total>0 && filters.page>1){updateFilters({page:1});return;}
    panel.innerHTML=rows.length?fixtureRows(rows)+pager(total,Number(data.page)||filters.page,Number(data.page_size)||10):
      '<div class="state-message">No fixtures match these filters. <button class="inline-link" data-action="reset-filters">Clear filters</button></div>';
    announce.textContent=num(total)+" matching fixtures.";
    if(!focusID && !overview.featured_fixture_id && rows.length) loadFocus(rows[0].fixture_id);
  }catch(e){if(token===listID&&active==="matches")panel.innerHTML=errorBox(e.message,"fixtures","Fixtures unavailable");}
  finally{if(token===listID)panel.removeAttribute("aria-busy");}
}
function fixtureSummary(f) {
  const venue=f.venue||"",date=fixtureDates(f);
  return [f.competition,f.season,date?dateText(date):"Date unconfirmed",venue].filter(present).join(" · ");
}
const labels={"1X2":"Match result",goals_ou:"Total goals · 2.5",team_yellows:"Team yellow cards",total_yellows:"Total yellow cards",team_on_target:"Team shots on target",total_on_target:"Total shots on target",player_shots_wy:"Player shots · Wyscout",player_shots_sb:"Player shots · StatsBomb",home:"Home",draw:"Draw",away:"Away",h:"Home",d:"Draw",a:"Away",home_win:"Home",away_win:"Away",HOME:"Home",DRAW:"Draw",AWAY:"Away",over:"Over",under:"Under",yes:"Yes",no:"No",hda:"Match result",result:"Match result",result_1x2:"Match result",match_result:"Match result",btts:"Both teams to score"};
const friendly=s=>labels[s]||cleanName(s);
function marketTitle(f) {return friendly(f.label||f.market_label||f.market_name||f.market||"Market");}
function probabilities(f) {
  const p=f.probabilities;
  if(!p||typeof p!=="object") return [];
  const entries=Array.isArray(p)?p.map(x=>[x.label||x.selection,x.probability??x.value]):Object.entries(p);
  const valid=entries.filter(([k,v])=>present(k)&&number(v)!==null&&Number(v)>=0&&Number(v)<=1);
  const total=valid.reduce((acc,[,v])=>acc+Number(v),0);
  if(valid.length!==entries.length || (valid.length>=2 && Math.abs(1-total)>.001))return [];
  const order={home:0,h:0,draw:1,d:1,away:2,a:2,over:0,under:1,yes:0,no:1};
  return valid.sort(([a],[b])=>(order[String(a).toLowerCase()]??5)-(order[String(b).toLowerCase()]??5));
}
function outcomeChart(entries) {
  const sum=entries.reduce((a,b)=>a+Number(b[1]),0);
  const chart=entries.length>=2&&entries.length<=4&&Math.abs(sum-1)<=.02;
  if(!chart)return '<dl>'+entries.map(([s,p])=>'<div class="pair"><dt>'+esc(friendly(s))+'</dt><dd>'+pct(p)+'</dd></div>').join("")+'</dl>';
  let offset=0;
  const segments=entries.map(([,p],i)=>{
    const width=Number(p)*100,start=offset;offset+=width;
    return '<rect x="'+start+'" y="0" width="'+width+'" height="1" class="c'+i+'"/>';
  });
  return '<svg class="pbar" viewBox="0 0 100 1" preserveAspectRatio="none" aria-hidden="true" focusable="false">'+segments.join("")+'</svg><dl class="prob-legend">'+entries.map(([s,p],i)=>'<div><dt><span class="mark c'+i+'"></span>'+esc(friendly(s))+'</dt><dd>'+pct(p)+'</dd></div>').join("")+'</dl>';
}
function forecasts(d) {return list(d.forecasts);}
function playerFlag(f){return !!(f.subject_kind==="player"||f.player_id||f.player||f.subject_type==="player"||f.scope==="player"||/player/i.test(f.market||""));}
function resultForecast(fs){return fs.find(f=>!playerFlag(f)&&probabilities(f).length===3&&probabilities(f).some(([label])=>/^(d|draw|x)$/i.test(label)));}
async function loadFocus(id) {
  const token=routeID;
  if(!id){el("focus-card").innerHTML=loading("A featured fixture is unavailable.");return;}
  focusID=id;
  try {
    const d=await getJSON("/api/fixtures/"+encodeURIComponent(id));if(active!=="matches"||token!==routeID) return;
    const f=d.fixture||{},result=resultForecast(forecasts(d));
    el("focus-card").innerHTML='<div class="panel-pad"><div class="overline">'+svg("chart")+'Fixture spotlight</div>'+
      '<h2 class="focus-clubs">'+esc(f.home_team)+' <span class="versus">v</span><br>'+esc(f.away_team)+'</h2>'+
      '<p class="context-line">'+esc(fixtureSummary(f))+'</p><hr class="divide">'+
      (result?'<p class="prob-title">Regulation result probabilities</p>'+outcomeChart(probabilities(result)):
        '<p class="subtle-message">No saved match-result forecast is available for this fixture.</p>')+
      '</div><a class="focus-link" href="#fixture/'+encodeURIComponent(f.fixture_id)+'">Open fixture analysis '+svg("right")+'</a>';
  } catch(e){if(token===routeID&&active==="matches")el("focus-card").innerHTML=errorBox(e.message,"focus","Spotlight unavailable");}
}

function marketCard(f) {
  const ps=probabilities(f),details=[];
  if(f.model)details.push(["Model",f.model]);
  if(f.issued_at)details.push(["Issued",stamp(f.issued_at)]);
  if(f.cutoff || f.cutoff_at)details.push(["Input cutoff",stamp(f.cutoff||f.cutoff_at)]);
  if(f.mode||f.scope)details.push(["Run type",cleanName(f.mode||f.scope)]);
  if(f.origin)details.push(["Origin",cleanName(f.origin)]);
  if(f.scope&&f.scope!==f.mode&&f.mode)details.push(["Scope",cleanName(f.scope)]);
  if(f.version)details.push(["Version",f.version]);
  const subject=f.player_name||f.player||f.subject||"";
  let content='<article class="market"><h3>'+esc(marketTitle(f))+'</h3>';
  if(f.mode==="retrospective"||f.scope==="retrospective")content+='<p class="micro">Historical replay</p>';
  if(typeof subject==="string"&&subject) content+='<p class="context-line">'+esc(subject)+'</p>';
  if(number(f.expected)!==null)content+='<dl><div class="pair"><dt>'+(/minutes/i.test(f.market)?"Expected minutes":"Expected count")+'</dt><dd>'+numeric(f.expected)+'</dd></div></dl>';
  const line=number(f.line??f.threshold);
  if(line!==null)content+='<p class="prob-title">Over / under '+numeric(line)+'</p>';
  const interval=f.interval90||f.interval_90||f.interval;
  if(Array.isArray(interval)&&interval.length===2){content+='<p class="micro">90% prediction interval '+esc(interval[0])+'–'+esc(interval[1])+'</p>';}
  const settled=f.settlement;
  if(settled){
    if(present(settled.observed_label))details.push(["Settled as",friendly(settled.observed_label)]);
    if(number(settled.observed_value)!==null)details.push(["Observed value",numeric(settled.observed_value)]);
    if(settled.settled_at)details.push(["Settled",stamp(settled.settled_at)]);
  }
  content+=ps.length?outcomeChart(ps):number(f.expected)===null?'<p class="subtle-message">No probability distribution was recorded.</p>':'';
  if(details.length)content+='<details><summary>Forecast record</summary><dl>'+details.map(([k,v])=>'<div class="pair"><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join("")+'</dl></details>';
  if(present(f.observed))content+='<p class="micro">Observed '+esc(cleanName(f.observed))+'</p>';
  if(f.note)content+='<p class="micro">'+esc(f.note)+'</p>';
  return content+'</article>';
}
function panel(title,body) {return '<section class="panel"><div class="panel-title"><h2>'+esc(title)+'</h2></div><div class="panel-pad">'+body+'</div></section>';}
function statsTable(d) {
  const rows=list(d.statistics);
  if(!rows.length)return '<p class="subtle-message">Team statistics have no recorded values for this fixture.</p>';
  return '<div class="table-scroll"><table><thead><tr><th scope="col">Statistic</th><th scope="col" class="numeric">'+esc(d.fixture.home_team)+'</th><th scope="col" class="numeric">'+esc(d.fixture.away_team)+'</th></tr></thead><tbody>'+
    rows.map(r=>'<tr><th scope="row">'+esc(r.label||r.statistic)+'</th><td class="numeric">'+esc(r.home??"—")+'</td><td class="numeric">'+esc(r.away??"—")+'</td></tr>').join("")+
    '</tbody></table></div>';
}
function playersTable(rows) {
  if(!rows.length)return "";
  // Only display columns for which the data service supplies observations.
  const columns=[["name","Player"],["team","Team"],["started","Started"],["minutes","Minutes"],["shots","Shots"],["shots_on_target","On target"],["goals","Goals"]].filter(([key])=>rows.some(r=>present(r[key])));
  if(!columns.length)return "";
  return '<h3>Recorded appearances</h3><div class="table-scroll"><table><thead><tr>'+columns.map(([,name])=>'<th scope="col">'+name+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+columns.map(([key])=>'<td>'+esc(typeof r[key]==="boolean"?(r[key]?"Yes":"No"):r[key]??"—")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
function observationsTable(title,columns,rows) {
  if(!rows.length)return "";
  return '<h3>'+esc(title)+'</h3><div class="table-scroll"><table><thead><tr>'+columns.map(([,label])=>'<th scope="col">'+esc(label)+'</th>').join("")+'</tr></thead><tbody>'+
    rows.map(row=>'<tr>'+columns.map(([k])=>'<td>'+esc(k==="fetched_at"&&row[k]?stamp(row[k]):row[k]??"—")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
function oddsTable(rows) {
  if(!rows.length)return '<p class="subtle-message">No bookmaker prices are attached to this fixture.</p>';
  const columns=[["bookmaker","Bookmaker"],["market","Market"],["selection","Selection"],["line","Line"],["decimal_odds","Decimal odds"],["timing_label","Timing"],["quote_time","Quote time"]];
  const cols=columns.filter(([k])=>k==="quote_time"||rows.some(r=>present(r[k])));
  if(!cols.length)return '<p class="subtle-message">Bookmaker details are unavailable.</p>';
  return '<div class="table-scroll"><table><thead><tr>'+cols.map(([,n])=>'<th scope="col">'+n+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+cols.map(([k])=>'<td>'+esc(k==="quote_time"?(r[k]?stamp(r[k]):"Unreported"):k==="selection"||k==="market"?friendly(r[k]):r[k]??"—")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
function detailPane() {
  const d=currentDetail;if(!d)return;
  const pane=el("detail-pane"),fs=forecasts(d);
  const available=fs.filter(f=>!playerFlag(f));
  const playerFs=fs.filter(playerFlag).concat(list(d.player_forecasts));
  const archive=list(d.archive_forecasts),archiveOnly=fs.length>0&&fs.every(f=>f.origin==="archive");
  const archiveSection=archive.length&&!archiveOnly?'<details class="more"><summary>Archived forecasts ('+num(archive.length)+')</summary><div class="market-grid">'+archive.map(marketCard).join("")+'</div></details>':"";
  const archiveNote=archiveOnly?'<p class="subtle-message market-intro">These probabilities were saved in the historical release. Open the forecast record to see its model, issue time and run type.</p>':"";
  for(const b of document.querySelectorAll("[data-pane]"))b.setAttribute("aria-pressed",String(b.dataset.pane===detailTab));
  if(detailTab==="forecast"){
    pane.innerHTML=panel("Market forecasts",archiveNote+(available.length?'<div class="market-grid">'+available.map(marketCard).join("")+'</div>':
      '<p class="subtle-message">This fixture has no saved match or team forecast. Historical scores are available separately when the archive contains a regulation result.</p>')+archiveSection);
  }else if(detailTab==="players"){
    const rows=list(d.players),live=list(d.live_player_observations),squads=list(d.lineups);
    const filter=playerFs.length||rows.length||live.length||squads.length?'<label class="field player-filters"><span>Find a player</span><span class="search-wrap">'+svg("search")+'<input id="player-search" type="search" class="control" maxlength="100" autocomplete="off" placeholder="Player name"></span></label>':"";
    pane.innerHTML=panel("Player analysis",filter+'<div id="player-results"></div>');
    function showPlayer(query) {
      const match=name=>String(name||"").toLocaleLowerCase().includes(query.toLocaleLowerCase());
      const records=playerFs.filter(f=>match(f.player_name||f.subject_name||f.subject||f.player));
      const people=rows.filter(p=>match(p.name));
      const liveRows=live.filter(p=>match(p.name||p.player_name)),lineupRows=squads.filter(p=>match(p.player_name));
      if(query&&!records.length&&!people.length&&!liveRows.length&&!lineupRows.length){el("player-results").innerHTML=loading("No players match that name.");return;}
      el("player-results").innerHTML=(records.length?'<div class="market-grid">'+records.map(marketCard).join("")+'</div>':
        '<p class="subtle-message">No individual-player forecast was issued for this selection. A player forecast needs evidence of the expected lineup or playing time.</p>')+
        (people.length?'<hr class="divide">'+playersTable(people):'')+
        (lineupRows.length?'<hr class="divide">'+observationsTable("Reported lineups",[["player_name","Player"],["team","Team"],["selection_role","Role"],["position","Position"],["source","Source"],["fetched_at","Captured"]],lineupRows):'')+
        (liveRows.length?'<hr class="divide">'+observationsTable("Player observations",[["name","Player"],["team","Team"],["stat_code","Statistic"],["value","Value"],["source","Source"],["fetched_at","Captured"]],liveRows):'')+
        (!people.length&&!liveRows.length&&!lineupRows.length?'<hr class="divide"><p class="micro">No match-level player observations are available here.</p>':'');
    }
    showPlayer("");el("player-search")?.addEventListener("input",e=>showPlayer(e.target.value.trim()));
  }else if(detailTab==="statistics"){pane.innerHTML=panel("Team match statistics",statsTable(d));}
  else if(detailTab==="odds"){
    const archive=list(d.odds),live=list(d.live_odds);
    pane.innerHTML=panel("Bookmaker observations",(!archive.length&&live.length?"":oddsTable(archive))+
      (live.length?'<hr class="divide">'+observationsTable("Feed price observations",[["price_label","Source label"],["decimal_odds","Decimal odds"],["source","Source"],["fetched_at","Captured"]],live):""));
  }
  else {pane.innerHTML=panel("Source evidence",sourceList(list(d.sources))+noteList(list(d.notes)));}
}
async function showDetail(id,tab) {
  const token=routeID;
  setHeader("fixture");
  detailTab=["forecast","players","statistics","odds","sources"].includes(tab)?tab:"forecast";
  content.innerHTML=loading("Loading the fixture record…");
  const d=await getJSON("/api/fixtures/"+encodeURIComponent(id));
  if(token!==routeID)return;
  currentDetail=d;const f=d.fixture||{};setHeader("fixture",f.home_team+" v "+f.away_team,fixtureSummary(f));
  const labels=[["forecast","Forecasts"],["players","Players"],["statistics","Team stats"],["odds","Odds"],["sources","Sources"]];
  const facts=[
    ["Competition",f.competition],["Season",f.season],["Stage",f.stage],["Venue",f.venue],
    ["Kickoff (UTC)",f.kickoff_utc?stamp(f.kickoff_utc):"Time unconfirmed"],["Fixture ID",f.fixture_id]];
  const score=number(f.home_goals_90)!==null&&number(f.away_goals_90)!==null?f.home_goals_90+" – "+f.away_goals_90:"v";
  const status=f.status==="completed"?(score==="v"?"Completed · regulation score unverified":"Final · regulation time"):cleanName(f.status);
  content.innerHTML='<p class="breadcrumb"><a href="'+esc(returnHash)+'">Match centre</a> / Fixture analysis</p>'+
    '<div class="workspace"><div><section class="panel"><div class="panel-title"><h2>Match record</h2><span class="micro">'+esc(status)+'</span></div>'+
    '<div class="detail-scoreboard"><div><small>Home</small><b>'+esc(f.home_team)+'</b></div><strong>'+esc(score)+'</strong><div><small>Away</small><b>'+esc(f.away_team)+'</b></div></div></section>'+
    '<div class="detail-tabs" aria-label="Fixture sections">'+labels.map(([key,label])=>'<button data-pane="'+key+'" aria-pressed="'+(key===detailTab)+'">'+label+'</button>').join("")+'</div>'+
    '<div id="detail-pane"></div></div><aside class="stack"><section class="panel"><div class="panel-pad"><h3>Fixture details</h3><dl class="key-values">'+
    facts.filter(([,v])=>present(v)).map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join("")+'</dl></div></section>'+
    (list(d.notes).length?panel("Coverage notes",noteList(list(d.notes))):"")+'</aside></div>';
  detailPane();
}
const metricNames={count_nll:"Count log loss",accuracy:"Accuracy",interval90_coverage:"90% interval coverage",log_loss:"Log loss",logloss:"Log loss",brier:"Brier score",brier_score:"Brier score",mae:"Mean absolute error",rmse:"Root mean square error",rps:"Ranked probability score",poisson_deviance:"Poisson deviance",negative_log_likelihood:"Negative log likelihood",nll:"Negative log likelihood"};
const metricIntro={
  count_nll:"Count log loss rewards a model for assigning probability to the exact number observed.",
  log_loss:"Log loss scores the probability assigned to the observed outcome. Confident errors receive a larger penalty.",
  brier:"Brier score measures the squared distance between predicted probabilities and observed outcomes.",
  mae:"Mean absolute error measures the average size of a count error in the original units.",
  rmse:"Root mean square error gives larger count errors more influence.",
  nll:"Negative log likelihood scores how much probability a model assigned to the observed count.",
  rps:"Ranked probability score compares cumulative predicted and observed probabilities across ordered outcomes."
};
function metricLabel(s){return metricNames[s]||cleanName(s);}
const reportRows=()=>list(modelPayload?.items);
let championOnly=true;
function marketMeta(row) {
  return list(modelPayload.evaluation?.markets).find(m=>m.code===row.market_code||m.label===row.market)||{};
}
function scoreRow(r) {
  const name=String(r.model||"—"),market=String(r.market||"—"),validation=r.validation?.[r.metric];
  return '<tr class="'+(r.selected?"selected-row":"")+'"><td>'+esc(friendly(market))+'</td><td><strong>'+esc(cleanName(name))+'</strong>'+(r.selected?' <span class="chip">Selected</span>':'')+'</td><td>'+esc(metricLabel(r.metric||""))+'</td><td class="numeric">'+numeric(validation)+'</td><td class="numeric">'+numeric(r.value)+'</td><td class="numeric">'+num(r.n)+'</td><td><button class="inline-link" aria-expanded="false" data-eval="'+reportRows().indexOf(r)+'">Inspect</button></td></tr>';
}
function calibrationTable(rows) {
  const bins=list(rows).filter(r=>number(r.mean_probability)!==null&&number(r.observed_rate)!==null);
  if(!bins.length)return "";
  return '<details class="more"><summary>Probability calibration ('+num(bins.length)+' bins)</summary><p class="micro">Each bin compares the average predicted probability with the share of cases where the outcome occurred.</p><div class="table-scroll"><table><thead><tr><th>Outcome</th><th>Probability bin</th><th>Cases</th><th>Mean prediction</th><th>Observed rate</th></tr></thead><tbody>'+
    bins.map(r=>'<tr><td>'+esc(friendly(r.label))+'</td><td>'+pct(r.lower)+'–'+pct(r.upper)+'</td><td>'+num(r.n)+'</td><td>'+pct(r.mean_probability)+'</td><td>'+pct(r.observed_rate)+'</td></tr>').join("")+'</tbody></table></div></details>';
}
function inspectScore(button) {
  if(button.getAttribute("aria-expanded")==="true"){
    button.closest("tr").nextElementSibling?.remove();button.setAttribute("aria-expanded","false");return;
  }
  const row=reportRows()[Number(button.dataset.eval)];if(!row)return;
  button.setAttribute("aria-expanded","true");
  const meta=marketMeta(row),family=list(meta.models).find(m=>m.name===row.model)||{};
  const val=row.validation||{},test=row.secondary_metrics||{};
  const keys=unique([...Object.keys(val),...Object.keys(test)]).filter(k=>k!=="n"&&(number(test[k])!==null||number(val[k])!==null));
  const splits=meta.split||row.split||{},hasSplits=typeof splits==="object"&&splits!==null;
  const ranges=hasSplits?Object.entries(splits).map(([k,v])=>[k,v&&typeof v==="object"?[v.start&&v.end?dateText(v.start)+" – "+dateText(v.end):null,number(v.n)!==null?num(v.n)+" cases":null,number(v.fixtures)!==null?num(v.fixtures)+" fixtures":null].filter(Boolean).join(" · "):v]).filter(([,v])=>present(v)):[];
  const cohortEntries=row.selected?Object.entries(meta.test_by_competition||{}):[];
  const cohortTable=cohortEntries.length?'<details class="more"><summary>Test scores by competition</summary><div class="table-scroll"><table><thead><tr><th>Competition</th><th>'+esc(metricLabel(row.metric))+'</th><th>Cases</th></tr></thead><tbody>'+cohortEntries.map(([comp,metrics])=>'<tr><td>'+esc(comp)+'</td><td>'+numeric(metrics[row.metric])+'</td><td>'+num(metrics.n)+'</td></tr>').join("")+'</tbody></table></div></details>':"";
  const bins=row.calibration||family.calibration||(row.selected?meta.calibration:null);
  const detail=document.createElement("tr");detail.className="score-detail";
  detail.innerHTML='<td colspan="7"><section><h3>'+esc(friendly(row.market))+' · '+esc(cleanName(row.model))+'</h3>'+
    (typeof meta.scope==="string"?'<p class="context-line">'+esc(meta.scope)+'</p>':'')+
    (ranges.length?'<details class="more"><summary>Data split</summary><dl class="key-values">'+ranges.map(([k,v])=>'<div><dt>'+esc(cleanName(k))+'</dt><dd>'+esc(typeof v==="number"?num(v):v)+'</dd></div>').join("")+'</dl></details>':'')+
    '<div class="table-scroll"><table><thead><tr><th>Metric</th><th>Validation</th><th>Test</th></tr></thead><tbody>'+keys.map(k=>'<tr><td>'+esc(metricLabel(k))+'</td><td>'+numeric(val[k])+'</td><td>'+numeric(test[k])+'</td></tr>').join("")+'</tbody></table></div>'+
    cohortTable+calibrationTable(bins)+'</section></td>';
  button.closest("tr").after(detail);
}
function renderModels() {
  const rows=reportRows(),markets=unique(rows.map(r=>r.market)).sort();
  const candidates=unique(rows.map(r=>r.model)).sort();
  if(!markets.includes(reportMarket))reportMarket="";
  if(!candidates.includes(reportCandidate))reportCandidate="";
  const selectedExists=rows.some(r=>r.selected);
  const relevant=rows.filter(r=>(!reportMarket||r.market===reportMarket)&&(!reportCandidate||r.model===reportCandidate)&&(!championOnly||!selectedExists||r.selected));
  let body='<div class="panel-title"><h2>Evaluation results</h2>'+
    (selectedExists?'<div class="segment" aria-label="Evaluation candidates"><button data-winners="only" aria-pressed="'+championOnly+'">Selected</button><button data-winners="all" aria-pressed="'+!championOnly+'">All candidates</button></div>':'')+'</div>'+
    '<div class="data-controls">'+selectField("model-market","Market",markets.map(v=>[v,friendly(v)]),reportMarket,"All markets")+
    selectField("model-candidate","Candidate",candidates.map(v=>[v,cleanName(v)]),reportCandidate,"All candidates")+'</div>';
  if(relevant.length){
    body+='<div class="table-scroll" role="region" tabindex="0" aria-label="Scrollable evaluation table"><table id="model-table"><thead><tr><th scope="col">Market</th><th scope="col">Candidate</th><th scope="col">Metric</th><th class="numeric" scope="col">Validation</th><th class="numeric" scope="col">Test</th><th class="numeric" scope="col">Test cases</th><th scope="col">Details</th></tr></thead><tbody>'+
      relevant.map(scoreRow).join("")+'</tbody></table></div>';
  }else{body+=loading(rows.length?"No evaluation rows match these filters.":"No model evaluation has been recorded in this installation.");}
  const vintage=list(modelPayload.evaluation?.source_vintage_benchmark);
  if(vintage.length){
    const historicalNames={"PL_preseason":"Premier League","LL_preseason":"La Liga","BL_preseason":"Bundesliga","SA_preseason":"Serie A","L1_preseason":"Ligue 1"};
    body+='<details class="benchmark"><summary>July 2025 preseason benchmark</summary><p class="subtle-message">These match-result forecasts use a source revision captured before the 2025/26 season. Their evaluation covers a different period from the model comparison above.</p><div class="table-scroll"><table><thead><tr><th>Competition</th><th>Metric</th><th>Cases</th><th>Score</th></tr></thead><tbody>'+
      vintage.map(r=>'<tr><td>'+esc(historicalNames[r.cohort]||cleanName(r.cohort))+'</td><td>'+esc(cleanName(r.metric))+'</td><td>'+num(r.n)+'</td><td>'+numeric(r.value)+'</td></tr>').join("")+'</tbody></table></div></details>';
  }
  const met=unique(relevant.map(r=>r.metric));
  const explanations=met.map(m=>metricIntro[m]||metricIntro[({brier_score:"brier",logloss:"log_loss",negative_log_likelihood:"nll"})[m]]).filter(Boolean);
  const notes=list(modelPayload.notes).concat(list(modelPayload.evaluation?.notes),modelPayload.evaluation?.protocol||[]);
  content.innerHTML='<div class="section-heading"><h2>Model comparison</h2>'+(modelPayload.as_of?'<span class="micro">Evaluated '+esc(stamp(modelPayload.as_of))+'</span>':'')+'</div><div class="workspace report-workspace"><section class="panel">'+body+'</section>'+
    '<aside class="stack">'+panel("Reading the scores",'<p class="subtle-message">Models compete on validation data. The test score comes from a later period held out of model selection. Compare scores for the same market and metric.</p>'+noteList(explanations))+
    (notes.length?panel("Evaluation notes",noteList(notes)):"")+'</aside></div>';
  el("model-market").addEventListener("change",e=>{reportMarket=e.target.value;renderModels();el("model-market").focus();});
  el("model-candidate").addEventListener("change",e=>{reportCandidate=e.target.value;if(reportCandidate)championOnly=false;renderModels();el("model-candidate").focus();});
}
function coverageMeter(row) {
  const fixtures=number(row.fixtures),scored=number(row.scored);
  if(!fixtures||scored===null)return "—";
  const ratio=Math.min(1,scored/fixtures);
  return '<span class="coverage-meter"><meter min="0" max="1" value="'+ratio+'" aria-label="Fixtures with regulation scores"></meter>'+pct(ratio)+'</span>';
}
function monitoringPanel() {
  if(!monitoringPayload)return "";
  const m=monitoringPayload,runs=list(m.feeds).filter(r=>!coverageLeague||r.competition===coverageLeague);
  const scores=list(m.prospective_scores);
  const active=m.active_model||{};
  let html='<dl class="key-values"><div><dt>Records awaiting review</dt><dd>'+num(m.unresolved_records)+'</dd></div>'+
    (active.version?'<div><dt>Active model run</dt><dd>'+esc(active.version)+'</dd></div>':'')+
    (active.generated_at?'<div><dt>Model generated</dt><dd>'+esc(stamp(active.generated_at))+'</dd></div>':'')+'</dl>';
  if(runs.length) {
    html+='<details class="more"><summary>Recent feed runs ('+num(runs.length)+')</summary><ul class="run-list">'+runs.map(r=>
      '<li><strong>'+esc(r.competition||r.source)+'</strong><span>'+esc(r.status?cleanName(r.status):"Unknown")+' · '+esc(r.source||"")+'</span>'+
      '<small>'+esc(stamp(r.finished_at))+' · '+num(r.applied)+' applied · '+num(r.unchanged)+' unchanged · '+num(r.quarantined)+' held for review</small></li>').join("")+'</ul></details>';
  }
  html+='<details class="more"><summary>Settled forecast scores</summary>'+
    (scores.length?observationsTable("Prospective evaluation",[["market","Market"],["n","Cases"],["log_loss","Log loss"],["mae","Mean absolute error"]],scores.map(r=>({...r,market:friendly(r.market),log_loss:numeric(r.log_loss),mae:numeric(r.mae)}))):'<p class="micro">No prospective forecast has a verified settlement to score yet.</p>')+'</details>';
  return panel("Operations",html);
}
function renderCoverage() {
  const rows=list(coveragePayload.items);
  const comps=unique(rows.map(r=>r.competition)).sort(),seasons=unique(rows.map(r=>r.season)).sort().reverse();
  const selected=rows.filter(r=>(!coverageLeague||r.competition===coverageLeague)&&(!coverageSeason||r.season===coverageSeason));
  const cols=[["competition","Competition"],["season","Season"],["fixtures","Fixtures"],["completed","Completed"],["scored","90-min scores"],["player_shots","Player shots"],["lineups","Lineups"],["odds","Odds"]];
  const availableCols=cols.filter(([k])=>rows.some(r=>present(r[k])));
  const body='<div class="panel-title"><h2>Archive completeness</h2><span class="micro">'+num(selected.length)+' records</span></div>'+
    '<div class="data-controls">'+selectField("coverage-league","Competition",comps,coverageLeague,"All competitions")+
    (seasons.length?selectField("coverage-season","Season",seasons,coverageSeason,"All seasons"):"")+'</div>'+
    (selected.length?'<div class="table-scroll" role="region" tabindex="0" aria-label="Scrollable coverage table"><table><thead><tr>'+availableCols.map(([,v])=>'<th scope="col">'+esc(v)+'</th>').join("")+'<th scope="col">Score coverage</th></tr></thead><tbody>'+
    selected.map(r=>'<tr>'+availableCols.map(([k])=>'<td>'+esc(["competition","season"].includes(k)?r[k]??"—":num(r[k]))+'</td>').join("")+'<td>'+coverageMeter(r)+'</td></tr>').join("")+
    '</tbody></table></div>':loading("No coverage rows match these filters."));
  content.innerHTML='<div class="section-heading"><h2>Competition coverage</h2></div><div class="workspace"><section class="panel">'+body+'</section><aside class="stack">'+dataStatus()+monitoringPanel()+
    (list(coveragePayload.notes).length?panel("Coverage notes",noteList(coveragePayload.notes)):"")+
    (list(coveragePayload.sources).length?panel("Source register",sourceList(coveragePayload.sources)):"")+'</aside></div>';
  el("coverage-league").addEventListener("change",e=>{coverageLeague=e.target.value;renderCoverage();el("coverage-league").focus();});
  el("coverage-season")?.addEventListener("change",e=>{coverageSeason=e.target.value;renderCoverage();el("coverage-season").focus();});
}
async function route() {
  const token=++routeID;clearTimeout(scheduleTimer);
  const [path,qs=""]=location.hash.replace(/^#/,"").split("?"),parts=path.split("/");
  active=["fixture","models","coverage"].includes(parts[0])?parts[0]:"matches";
  currentDetail=null;content.setAttribute("aria-busy","true");content.innerHTML=loading("Loading the local archive…");setHeader(active);
  try {
    if(!overview)overview=await getJSON("/api/overview");
    if(token!==routeID)return;
    if(active==="matches"){
      filters=getFilters(new URLSearchParams(qs));returnHash=fixturesHash();focusID=0;boardLayout();
      await Promise.all([loadFixtures(),overview.featured_fixture_id?loadFocus(overview.featured_fixture_id):Promise.resolve()]);
      if(!overview.featured_fixture_id&&!focusID&&el("focus-card"))el("focus-card").innerHTML=loading("No fixture has been selected for the spotlight.");
    } else if(active==="fixture"){
      if(!/^\d+$/.test(parts[1]||""))throw Error("Choose a fixture from the match centre.");
      await showDetail(parts[1],parts[2]);
    } else if(active==="models"){
      modelPayload=await getJSON("/api/models");if(token===routeID)renderModels();
    } else{
      const [archive,monitor]=await Promise.all([getJSON("/api/coverage"),getJSON("/api/monitoring").catch(()=>null)]);
      if(token===routeID){coveragePayload=archive;monitoringPayload=monitor;renderCoverage();}
    }
  } catch(e){if(token===routeID)content.innerHTML=errorBox(e.message);}
  finally{if(token===routeID)content.removeAttribute("aria-busy");}
}
document.addEventListener("click",e=>{
  const skip=e.target.closest(".skip");
  if(skip){e.preventDefault();el("main").focus();el("main").scrollIntoView();return;}
  const btn=e.target.closest("button");
  if(!btn||btn.disabled)return;
  if(btn.dataset.eval!==undefined){inspectScore(btn);return;}
  if(btn.dataset.winners){championOnly=btn.dataset.winners==="only";reportCandidate="";renderModels();document.querySelector('[data-winners="'+btn.dataset.winners+'"]').focus();return;}
  if(btn.dataset.status)updateFilters({status:btn.dataset.status});
  else if(btn.dataset.page){updateFilters({page:Number(btn.dataset.page)});el("fixtures-title")?.scrollIntoView({block:"nearest"});}
  else if(btn.dataset.pane&&currentDetail){
    detailTab=btn.dataset.pane;
    history.replaceState(null,"","#fixture/"+encodeURIComponent(currentDetail.fixture.fixture_id)+(detailTab==="forecast"?"":"/"+detailTab));
    detailPane();
  }
  else if(btn.dataset.action==="reset-filters"){if(location.hash==="#matches")route();else location.hash="matches";}
  else if(btn.dataset.action==="fixtures")loadFixtures();
  else if(btn.dataset.action==="focus")loadFocus(focusID||overview?.featured_fixture_id);
  else if(btn.dataset.action==="retry")route();
});
window.addEventListener("hashchange",()=>{window.scrollTo(0,0);el("main").focus({preventScroll:true});route();});
route();
