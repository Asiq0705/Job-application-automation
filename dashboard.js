"use strict";
const Dashboard = (() => {
  const $ = id => document.getElementById(id);
  let data = null, view = "overview", generation = 0, expiry = 0, healthGeneration = 0, health = null;
  const headings = {
    overview:["Overview","Review the opportunities stored in your private database."],
    automatic:["Automatic applications","Portals classified as eligible for automation. Submission is disabled."],
    manual:["Manual applications","Open official application links and apply personally."],
    pending:["Pending verification","These portals have not been classified. No automated action is allowed."],
    applications:["Application history","Read-only tracking of your application methods and statuses."],
    drafts:["Draft review","Review stored draft content. Editing, approval and sending are disabled."],
    health:["System Health","Monitor recorded research executions, errors and scheduled-run freshness."]
  };
  const labels = {automatic:"Automatic eligible",manual:"Manual application",pending_verification:"Pending verification"};
  const val = x => x == null || x === "" ? "Not provided" : String(x);
  const node = (tag, text, cls) => {const el=document.createElement(tag);if(text!=null)el.textContent=text;if(cls)el.className=cls;return el;};
  const safeLink = (url,label) => {
    try {
      const u = new URL(url);
      if (u.protocol !== "https:" || u.username || u.password) return null;
      const a=node("a",label); a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.referrerPolicy="no-referrer";return a;
    } catch {return null;}
  };
  const empty = text => $("records").append(node("div",text,"empty muted"));
  function clear() {
    generation++;healthGeneration++;health=null;data=null;expiry=0;view="overview";$("search").value="";$("records").replaceChildren();$("metrics").replaceChildren();$("data-status").textContent="";$("dashboard").hidden=true;
  }
  function render(){
    if(!data || $("dashboard").hidden) return;
    document.querySelectorAll("[data-view]").forEach(b=>b.getAttribute("data-view")===view?b.setAttribute("aria-current","page"):b.removeAttribute("aria-current"));
    $("view-title").textContent=headings[view][0];$("view-description").textContent=headings[view][1];
    $("workspace-notice").hidden=view==="health";
    if(view==="health"){renderHealth();return;}
    const jobs=data.jobs, applications=data.applications, drafts=data.drafts;
    const jobMap=new Map(jobs.map(j=>[j.id,j]));
    const appMap=new Map(applications.map(a=>[a.id,a]));
    $("metrics").replaceChildren();
    for(const [label,count] of [["Opportunities",jobs.length],["Automatic eligible",jobs.filter(j=>j.portal_type==="automatic").length],["Manual portals",jobs.filter(j=>j.portal_type==="manual").length],["Recorded applications",applications.length]]){
      const card=node("div",null,"metric");card.append(node("span",label),node("strong",String(count)));$("metrics").append(card);
    }
    $("filters").hidden=["applications","drafts"].includes(view);
    $("records").replaceChildren();
    if(view==="applications"){
      if(!applications.length)return empty("No applications recorded yet.");
      for(const a of applications){
        const j=jobMap.get(a.job_id);const card=node("div",null,"record");card.append(node("h3",j?val(j.job_title):"Linked job unavailable"),node("p",j?val(j.company):"","muted"),node("p",val(a.application_method).replaceAll("_"," ")+" · "+val(a.status).replaceAll("_"," ")),node("p","Applied: "+val(a.applied_at),"small"));if(a.notes)card.append(node("p",a.notes));$("records").append(card);
      }
      return;
    }
    if(view==="drafts"){
      if(!drafts.length)return empty("No application drafts have been prepared.");
      for(const d of drafts){const card=node("div",null,"record");const j=jobMap.get(appMap.get(d.application_id)?.job_id);card.append(node("h3",j?val(j.job_title)+" · "+val(j.company):"Application draft"),node("p",val(d.draft_type)+" · Version "+val(d.version),"small"));if(d.recipient)card.append(node("p","Recipient: "+d.recipient));if(d.subject)card.append(node("p","Subject: "+d.subject));if(d.body)card.append(node("pre",d.body));if(d.form_answers&&Object.keys(d.form_answers).length)card.append(node("pre",JSON.stringify(d.form_answers,null,2)));$("records").append(card);}
      return;
    }
    const category={automatic:"automatic",manual:"manual",pending:"pending_verification"}[view];
    const search=$("search").value.trim().toLowerCase();
    const filtered=jobs.filter(j=>(!category||j.portal_type===category)&&[j.company,j.job_title,j.location].some(x=>String(x??"").toLowerCase().includes(search)));
    if(!filtered.length)return empty(search?"No matching opportunities.":"No opportunities in this section yet. New records will appear when research is connected.");
    for(const j of filtered){
      const card=node("div",null,"record"), head=node("div",null,"record-head");
      head.append(node("h3",val(j.job_title)),node("span",labels[j.portal_type]||"Unknown portal type","badge "+(j.portal_type==="automatic"?"automatic":j.portal_type==="manual"?"manual":"")));
      card.append(head,node("p",val(j.company)+" · "+val(j.location),"muted"),node("p","Status: "+val(j.status).replaceAll("_"," ")+(j.match_score!=null?" · Match: "+j.match_score+"%":""),"small"));
      if(j.match_reason)card.append(node("p",j.match_reason));
      if(j.restriction_reason)card.append(node("p","Restriction: "+j.restriction_reason,"small"));
      if(j.job_description){const details=node("details");details.append(node("summary","Job description"),node("pre",j.job_description));card.append(details);}
      const footer=node("div",null,"record-footer");
      const source=safeLink(j.job_url,"View original listing");if(source)footer.append(source);
      const apply=safeLink(j.application_url,j.portal_type==="manual"?"Open application portal ↗":"View application portal ↗");if(apply&&j.portal_type!=="pending_verification")footer.append(apply);
      if(footer.childNodes.length)card.append(footer);
      if(j.portal_type==="manual"&&!apply)card.append(node("p","No verified HTTPS application link is stored.","small"));
      $("records").append(card);
    }
  }
  // The server supplies the clock and verifies the same trusted device token.
  // Never persist monitoring data, poll in the background, or render raw log HTML.
  const formatTime = new Intl.DateTimeFormat("en-IN",{
    timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric",
    hour:"numeric",minute:"2-digit",hour12:true
  });
  const timeText = ms => Number.isFinite(ms) ? formatTime.format(ms)+" IST" : "Not recorded";
  const detailsOf = log => {
    try {
      const value=typeof log.details==="string" ? JSON.parse(log.details) : log.details;
      return value && typeof value==="object" && !Array.isArray(value) ? value : {};
    } catch {return {};}
  };
  const countText = n => Number.isSafeInteger(n)&&n>=0 ? String(n) : "—";
  const statusLabel = s => ({success:"Success",partial:"Partial failure",failed:"Failed"})[s] || "Unknown";
  const statusClass = s => s==="success"?"good":s==="failed"?"bad":"warning";
  function healthMetric(label,value,note){
    const card=node("div",null,"metric health-metric");
    card.append(node("span",label),node("strong",value));
    if(note)card.append(node("p",note,"small"));
    $("metrics").append(card);
  }
  function scheduleAt(now){
    const period=6*60*60*1000, offset=17*60*1000;
    const grace=2*60*60*1000;
    return {
      next:Math.floor((now-offset)/period)*period+offset+period,
      expected:Math.floor((now-grace-offset)/period)*period+offset
    };
  }
  function renderHealth(){
    $("metrics").replaceChildren();$("records").replaceChildren();$("filters").hidden=true;
    if(!health)return;
    const logs=health.logs, now=health.serverTime, latest=logs[0];
    const lastSuccess=logs.find(l=>l.status==="success");
    const latestTime=latest?Date.parse(latest.created_at):NaN;
    const schedule=scheduleAt(now);
    const overdue=!latest || !Number.isFinite(latestTime) || latestTime<schedule.expected;
    const banner=node("div",null,"record health-banner "+(overdue?"warning":statusClass(latest.status)));
    const headline=overdue?"Research log overdue":latest.status==="success"?"Latest recorded research succeeded":latest.status==="failed"?"Latest recorded research failed":latest.status==="partial"?"Latest recorded research has source failures":"Latest research status unknown";
    banner.append(node("h3",headline),node("p",overdue?"No research log found for the latest expected window after a two-hour grace period. Check GitHub Actions.":"Research status is based on the latest Supabase log, not a live service check.","muted"),
      node("p","Checked "+timeText(now)+". Schedule delays are possible; manual runs and scheduled runs are not distinguished in these logs.","small"));
    const actions=safeLink("https://github.com/Asiq0705/Job-application-automation/actions/workflows/job-research.yml","Open GitHub Actions ↗");
    banner.append(actions);$("records").append(banner);
    healthMetric("Last successful run",lastSuccess?timeText(Date.parse(lastSuccess.created_at)):"Not recorded");
    healthMetric("Recorded research runs",String(logs.length),"Latest 50 logs maximum");
    healthMetric("Successful runs",String(logs.filter(l=>l.status==="success").length)+" / "+logs.length);
    healthMetric("Next scheduled run",timeText(schedule.next),"Nominal time; GitHub may delay");
    if(!latest){empty("No research logs have been recorded yet.");return;}
    const latestDetails=detailsOf(latest);
    const stats=node("div",null,"record");
    stats.append(node("h3","Latest run counts"),node("p","Per execution, not cumulative.","small"));
    const counts=node("div",null,"health-counts");
    for(const [label,key] of [["Priority jobs","priority"],["New jobs","inserted"],["Duplicates","duplicates"],["Further review","review"],["Source failures","source_failures"]]){
      const cell=node("div",null,"health-count");cell.append(node("span",label,"small"),node("strong",countText(latestDetails[key])));counts.append(cell);
    }
    stats.append(counts);$("records").append(stats);
    $("records").append(node("h2","Recent execution history","health-heading"));
    for(const l of logs){
      const d=detailsOf(l), card=node("div",null,"record"), head=node("div",null,"record-head");
      head.append(node("h3",timeText(Date.parse(l.created_at))),node("span",statusLabel(l.status),"badge health-status "+statusClass(l.status)));
      card.append(head,node("p","Priority: "+countText(d.priority)+" · New: "+countText(d.inserted)+" · Duplicates: "+countText(d.duplicates)+" · Source failures: "+countText(d.source_failures),"muted"));
      const id=typeof d.run_id==="string"?d.run_id:"";
      if(/^\d{1,24}$/.test(id))card.append(safeLink("https://github.com/Asiq0705/Job-application-automation/actions/runs/"+id,"View workflow details ↗"));
      $("records").append(card);
    }
    $("records").append(node("p","Overdue detection is shown here when you open or refresh this section. Separate missed-run Telegram alerts are not connected yet. A success log does not prove Telegram delivery or complete workflow success.","small"));
  }
  async function loadHealth(){
    if(view!=="health"||!data||$("dashboard").hidden)return;
    const ticket=++healthGeneration, session=generation;
    const current=()=>ticket===healthGeneration&&session===generation&&view==="health"&&!$("dashboard").hidden;
    health=null;renderHealth();$("data-status").textContent="Loading monitoring history…";
    const expired=()=>{clear();document.dispatchEvent(new Event("career-access-expired"));};
    try{
      const token=readDevice();
      if(!token || isIdle() || Date.now()>=expiry){expired();return;}
      const {data:payload,error}=await client.rpc("career_read_system_health",{p_token:token});
      if(!current())return;
      if(error)throw new Error("Monitoring data could not be loaded. Check the System Health API and retry.");
      if(!payload){expired();return;}
      const deadline=Date.parse(payload.expires_at), serverTime=Date.parse(payload.server_time);
      if(!Number.isFinite(deadline)||deadline<=Date.now()||Date.now()>=expiry||isIdle()){expired();return;}
      if(!Number.isFinite(serverTime)||!Array.isArray(payload.logs))throw new Error("Monitoring API returned an invalid response.");
      health={serverTime,logs:payload.logs.filter(l=>l&&l.task_name==="job_research").sort((a,b)=>(Date.parse(b.created_at)||0)-(Date.parse(a.created_at)||0))};
      $("data-status").textContent="";renderHealth();
    }catch(e){if(current()){$("data-status").textContent=e.message||"Monitoring data unavailable.";}}
  }
  async function load(){
    const ticket=++generation;healthGeneration++;health=null;data=null;$("records").replaceChildren();$("metrics").replaceChildren();$("refresh").disabled=true;$("data-status").textContent="Loading private records…";
    try{
      const token=readDevice();
      if(!token)return false;
      const {data:payload,error}=await client.rpc("career_read_dashboard",{p_token:token});
      if(ticket!==generation)return false;
      if(error)throw new Error("Trusted dashboard service unavailable. Check the SQL setup.");
      if(!payload)return false;
      expiry=Date.parse(payload.expires_at);
      if(!Number.isFinite(expiry)||expiry<=Date.now())return false;
      data={jobs:payload.jobs??[],applications:payload.applications??[],drafts:payload.drafts??[]};$("dashboard").hidden=false;$("data-status").textContent="";render();if(view==="health")void loadHealth();return true;
    }catch(e){if(ticket===generation){$("data-status").textContent=e.message||"Unable to load records.";if($("dashboard").hidden)throw e;}return false;}
    finally{if(ticket===generation)$("refresh").disabled=false;}
  }
  document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>{
    healthGeneration++;health=null;view=b.dataset.view;$("search").value="";
    if(data){$("data-status").textContent="";render();if(view==="health")void loadHealth();}
  }));
  $("search").addEventListener("input",render);$("refresh").addEventListener("click",async()=>{if(view==="health"){await loadHealth();return;}if(!await load().catch(()=>false)){clear();document.dispatchEvent(new Event("career-access-expired"));}});
  return {load,clear,expiresAt:()=>expiry};
})();
