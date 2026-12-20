"use strict";
const Dashboard = (() => {
  const $ = id => document.getElementById(id);
  let data = null, view = "overview", generation = 0;
  const headings = {
    overview:["Overview","Review the opportunities stored in your private database."],
    automatic:["Automatic applications","Portals classified as eligible for automation. Submission is disabled."],
    manual:["Manual applications","Open official application links and apply personally."],
    pending:["Pending verification","These portals have not been classified. No automated action is allowed."],
    applications:["Application history","Read-only tracking of your application methods and statuses."],
    drafts:["Draft review","Review stored draft content. Editing, approval and sending are disabled."]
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
    generation++;data=null;view="overview";$("search").value="";$("records").replaceChildren();$("metrics").replaceChildren();$("data-status").textContent="";$("dashboard").hidden=true;
  }
  function render(){
    if(!data || $("dashboard").hidden) return;
    document.querySelectorAll("[data-view]").forEach(b=>b.getAttribute("data-view")===view?b.setAttribute("aria-current","page"):b.removeAttribute("aria-current"));
    $("view-title").textContent=headings[view][0];$("view-description").textContent=headings[view][1];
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
  async function load(){
    const ticket=++generation;data=null;$("records").replaceChildren();$("metrics").replaceChildren();$("refresh").disabled=true;$("data-status").textContent="Loading private records…";
    try{
      const {data:aal,error:aalError}=await client.auth.mfa.getAuthenticatorAssuranceLevel();
      if(aalError||aal?.currentLevel!=="aal2")throw new Error("MFA session is not verified.");
      const {data:userData,error:userError}=await client.auth.getUser();
      if(userError||!userData?.user)throw new Error("Session could not be verified.");
      const uid=userData.user.id;
      const {data:profile,error:profileError}=await client.from("profiles").select("id").eq("id",uid).maybeSingle();
      if(profileError||!profile||profile.id!==uid)throw new Error("Authorized profile was not accessible. Check UID and MFA policies.");
      const results=await Promise.all([
        client.from("jobs").select("id,company,job_title,location,job_description,job_url,application_url,match_score,match_reason,portal_type,restriction_reason,status,discovered_at").eq("user_id",uid).order("discovered_at",{ascending:false}),
        client.from("applications").select("id,job_id,application_method,status,applied_at,notes,created_at").eq("user_id",uid).order("created_at",{ascending:false}),
        client.from("drafts").select("id,application_id,draft_type,recipient,subject,body,form_answers,version,created_at").eq("user_id",uid).order("created_at",{ascending:false})
      ]);
      if(ticket!==generation)return false;
      if(results.some(r=>r.error))throw new Error("Records could not be read. Check database grants and connection.");
      data={jobs:results[0].data??[],applications:results[1].data??[],drafts:results[2].data??[]};$("dashboard").hidden=false;$("data-status").textContent="";render();return true;
    }catch(e){if(ticket===generation){$("data-status").textContent=e.message||"Unable to load records.";if($("dashboard").hidden)throw e;}return false;}
    finally{if(ticket===generation)$("refresh").disabled=false;}
  }
  document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>{view=b.dataset.view;$("search").value="";render();}));
  $("search").addEventListener("input",render);$("refresh").addEventListener("click",()=>load().catch(()=>{}));
  return {load,clear};
})();
