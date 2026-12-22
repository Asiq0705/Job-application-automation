"use strict";
const HRDraft = (() => {
  const emailPattern=/^[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$/;
  function email(value){const s=String(value||"").trim();if(!emailPattern.test(s)||s.length>254)throw Error("Invalid email");return s;}
  function source(value){const u=new URL(String(value));if(u.protocol!=="https:"||u.username||u.password)throw Error("HTTPS evidence URL required");return u.href;}
  function recipients(contacts){
    if(!Array.isArray(contacts)||contacts.length>20)throw Error("Invalid contacts");
    const good=contacts.filter(c=>c.approved===true&&c.purpose==="applications"&&["recruitment","hr"].includes(c.kind)).map(c=>({kind:c.kind,email:email(c.email),source:source(c.source),evidence:String(c.evidence||"").trim()}));
    if(good.some(c=>!c.evidence||c.evidence.length>500))throw Error("Add short source evidence for every approved contact");
    const r=good.find(c=>c.kind==="recruitment"), h=good.find(c=>c.kind==="hr");
    if(!r&&!h)throw Error("No verified application contact");
    return {to:(r||h).email,cc:r&&h&&r.email.toLowerCase()!==h.email.toLowerCase()?h.email:"",contacts:[r,h].filter(Boolean)};
  }
  function payload({job,kind,cycle,contacts,subject,body,approved,checks,originalMessageId=""}){
    if(approved!==true||checks!==true)throw Error("Review and confirm this exact draft first");
    if(!["application","followup"].includes(kind)||!job?.id||!job.company||!job.role)throw Error("Missing job context");
    if(kind==="followup"&&!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(cycle))throw Error("Follow-up cycle date required");
    const s=String(subject||"").trim(),b=String(body||"").trim();
    if(!s||s.length>120||/[\x00-\x1f\x7f]/.test(s)||!b||b.length>6000)throw Error("Invalid subject or body");
    if(originalMessageId&&!/^<[^<>\s\x00-\x1f]+@[^<>\s\x00-\x1f]+>$/.test(originalMessageId))throw Error("Expected original RFC Message-ID, including angle brackets");
    return {version:1,id:String(job.id),company:String(job.company),role:String(job.role),kind,cycle:kind==="application"?"initial":cycle,...recipients(contacts),subject:s,body:b,originalMessageId,approved:true};
  }
  function prompt(job,kind,profile){
    return ["Research public recruitment channels for the company and exact role below. Search beyond the configured employer list: official careers pages, job advertisements/PDFs, public recruiter posts, job boards and accessible professional/social profiles, and official recruitment agencies. Respect access restrictions. Do not infer email patterns. Distinguish application inboxes from help, fraud, accommodation, sales and general inquiries. Return source URLs and short supporting evidence for each address. If unavailable, provide a profile/portal link instead. Do not send anything.",
      "Then write a concise "+(kind==="followup"?"follow-up to my confirmed application; do not claim a response or original email unless supplied":"application email")+" addressed Dear Sir/Madam. Use confirmed candidate details only. Return subject and body separately. Do not claim an attachment.",
      "Company: "+job.company,"Role: "+job.role,"Location: "+(job.location||""),"Job listing: "+(job.url||""),"Candidate profile: "+(profile||"")].join("\n\n");
  }
  return {recipients,payload,prompt};
})();
if(typeof module!=="undefined")module.exports=HRDraft;
