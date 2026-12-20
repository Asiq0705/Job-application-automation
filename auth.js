"use strict";
(() => {
  const $=id=>document.getElementById(id);
  let busy=false, factorId=null, pendingFactors=[], enrollment=false;
  const status=t=>{$("auth-status").textContent=t;};
  const clearSetup=()=>{$("qr").removeAttribute("src");$("qr").hidden=true;$("setup-secret").textContent="";$("qr-block").hidden=true;$("otp").value="";$("factor").replaceChildren();$("password").value="";factorId=null;pendingFactors=[];enrollment=false;};
  const showLogin=()=>{Dashboard.clear();clearSetup();$("auth").hidden=false;$("login-panel").hidden=false;$("setup-panel").hidden=true;$("verify-panel").hidden=true;$("logout").hidden=true;};
  function lock(on){busy=on;document.querySelectorAll("#auth button,#logout").forEach(b=>b.disabled=on);}
  const unwrap=({data,error})=>{if(error)throw error;return data;};
  const errorText=e=>e?.message||"Request failed. Please try again.";
  async function run(action){if(busy)return;lock(true);status("");try{await action();}catch(e){status(errorText(e));}finally{lock(false);}}
  async function openDashboard(){
    const aal=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(aal.currentLevel!=="aal2")throw new Error("Two-factor verification was not completed.");
    status("Checking private database access…");
    await Dashboard.load();
    clearSetup();$("auth").hidden=true;$("logout").hidden=false;status("");
  }
  function showVerify(factors){
    $("verify-panel").hidden=false;$("factor-choice").hidden=factors.length<2;
    $("factor").replaceChildren();
    for(const f of factors){const o=document.createElement("option");o.value=f.id;o.textContent=f.friendly_name||"Authenticator";$("factor").append(o);}
    factorId=factors[0]?.id||null;$("otp").focus();
  }
  async function chooseMfa(){
    const assurance=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(assurance.currentLevel==="aal2"){await openDashboard();return;}
    const factors=unwrap(await client.auth.mfa.listFactors());
    const verified=(factors.totp||[]).filter(f=>f.status==="verified");
    $("setup-panel").hidden=true;$("verify-panel").hidden=true;
    if(verified.length){enrollment=false;showVerify(verified);return;}
    if(assurance.nextLevel==="aal2")throw new Error("A verified non-TOTP factor exists. Contact your Supabase administrator; this website supports TOTP only.");
    pendingFactors=(factors.all||[]).filter(f=>f.factor_type==="totp"&&f.status==="unverified");
    $("setup-panel").hidden=false;$("enrollment-choice").hidden=false;$("qr-block").hidden=true;
    $("unfinished").hidden=!pendingFactors.length;$("restart").hidden=!pendingFactors.length;$("enroll").hidden=!!pendingFactors.length;
  }
  async function enroll(){
    const result=unwrap(await client.auth.mfa.enroll({factorType:"totp",friendlyName:"Career Workspace "+new Date().toISOString().slice(0,19)}));
    factorId=result.id;enrollment=true;$("enrollment-choice").hidden=true;$("qr-block").hidden=false;
    const qr=result.totp?.qr_code;
    // Use the SDK's data-image QR only; never load an external URL or insert SVG as HTML.
    if(typeof qr==="string" && /^data:image\/(svg\+xml|png);/i.test(qr)){
      const comma=qr.indexOf(",");const content=qr.slice(comma+1);
      $("qr").src=content.trim().startsWith("<svg") ? "data:image/svg+xml;charset=utf-8,"+encodeURIComponent(content) : qr;
      $("qr").hidden=false;
    }
    else if(typeof qr==="string" && qr.trim().startsWith("<svg")){$("qr").src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(qr);$("qr").hidden=false;}
    $("setup-secret").textContent=result.totp?.secret||"Setup key unavailable; sign out and try again.";
    $("verify-title").textContent="Confirm authenticator setup";showVerify([{id:factorId,friendly_name:"Career Workspace"}]);
  }
  $("login-form").addEventListener("submit",e=>{e.preventDefault();if(!client){status("Authentication library failed to load. Refresh the page and check internet access.");return;}
    run(async()=>{
      const email=$("email").value.trim(),password=$("password").value;$("password").value="";
      unwrap(await client.auth.signInWithPassword({email,password}));
      $("login-panel").hidden=true;$("logout").hidden=false;
      $("verify-title").textContent="Verify your identity";
      try{await chooseMfa();}catch(e){status(errorText(e)+" Sign out and try again.");}
    });
  });
  $("enroll").addEventListener("click",()=>run(enroll));
  $("restart").addEventListener("click",()=>run(async()=>{for(const f of pendingFactors)unwrap(await client.auth.mfa.unenroll({factorId:f.id}));pendingFactors=[];await enroll();}));
  $("factor").addEventListener("change",()=>{factorId=$("factor").value;});
  $("verify-form").addEventListener("submit",e=>{e.preventDefault();run(async()=>{
    const code=$("otp").value.trim();if(!/^\d{6}$/.test(code)||!factorId){status("Enter a valid six-digit code.");return;}
    $("otp").value="";
    unwrap(await client.auth.mfa.challengeAndVerify({factorId,code}));
    if(enrollment){$("qr").removeAttribute("src");$("qr").hidden=true;$("setup-secret").textContent="";$("setup-panel").hidden=true;}
    await openDashboard();
  });});
  $("logout").addEventListener("click",()=>run(async()=>{
    showLogin();const {error}=await client.auth.signOut({scope:"local"});if(error){status("Local dashboard cleared; sign-out could not be confirmed. Close this tab.");return;}
    status("Signed out.");
  }));
  $("theme").addEventListener("click",()=>{const light=document.documentElement.classList.toggle("light");$("theme").textContent=light?"Dark mode":"Light mode";});
  if(!client){status("Authentication library could not load. Check your connection and reload.");$("login-form").querySelector("button").disabled=true;return;}
  client.auth.onAuthStateChange(event=>{if(event==="SIGNED_OUT"){showLogin();}});
  // Sessions are in memory only. Reloading the page requires a new login and MFA.
  showLogin();
})();
