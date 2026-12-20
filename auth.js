"use strict";
(() => {
  const $=id=>document.getElementById(id);
  let busy=false, factorId=null, pendingFactors=[], enrollment=false, expiry=0, expiryTimer=null, lockout=false;
  const status=t=>{$("auth-status").textContent=t;};
  const clearSetup=()=>{$("qr").removeAttribute("src");$("qr").hidden=true;$("setup-secret").textContent="";$("qr-block").hidden=true;$("otp").value="";$("factor").replaceChildren();$("password").value="";factorId=null;pendingFactors=[];enrollment=false;};
  const showLogin=()=>{clearTimeout(expiryTimer);expiry=0;Dashboard.clear();clearSetup();$("auth").hidden=false;$("login-panel").hidden=false;$("setup-panel").hidden=true;$("verify-panel").hidden=true;$("logout").hidden=true;};
  function lock(on){busy=on;document.querySelectorAll("#auth button,#logout").forEach(b=>b.disabled=on);}
  const unwrap=({data,error})=>{if(error)throw error;return data;};
  const errorText=e=>e?.message||"Request failed. Please try again.";
  async function run(action){if(busy)return;lock(true);status("");try{await action();}catch(e){status(errorText(e));}finally{lock(false);}}
  async function openDashboard(){
    const aal=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(!isRecentMfa(aal))throw new Error("A fresh two-factor verification is required.");
    status("Checking private database access…");
    if(!await Dashboard.load())throw new Error("Private records could not be accessed.");
    if(!isRecentMfa(aal)) { await endSession("Your 24-hour session expired. Please sign in again."); return; }
    expiry=mfaExpiry(aal); clearTimeout(expiryTimer); expiryTimer=setTimeout(checkExpiry, Math.max(0,expiry-Date.now()));
    lockout=false;clearSetup();$("auth").hidden=true;$("logout").hidden=false;status("");
  }
  function showVerify(factors){
    $("verify-panel").hidden=false;$("factor-choice").hidden=factors.length<2;
    $("factor").replaceChildren();
    for(const f of factors){const o=document.createElement("option");o.value=f.id;o.textContent=f.friendly_name||"Authenticator";$("factor").append(o);}
    factorId=factors[0]?.id||null;$("otp").focus();
  }
  async function chooseMfa(){
    const assurance=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(isRecentMfa(assurance)){await openDashboard();return;}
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
  async function endSession(message) {
    if(lockout)return;
    lockout=true;showLogin();
    try {
      const {error}=await client.auth.signOut({scope:"local"});
      if(error)throw error;
      status(message);
    } catch {
      // A network failure must not leave a remembered browser session.
      try { localStorage.removeItem("career-workspace-auth-v2"); } catch {}
      status("Session cleared locally. Remote sign-out could not be confirmed. Reload before signing in.");
    } finally {lockout=false;}
  }
  function checkExpiry(){
    if(expiry && Date.now()>=expiry){void endSession("Your 24-hour session expired. Please sign in again.");}
  }
  $("logout").addEventListener("click",()=>run(()=>endSession("Signed out.")));
  window.addEventListener("focus",checkExpiry);
  document.addEventListener("visibilitychange",checkExpiry);
  $("theme").addEventListener("click",()=>{const light=document.documentElement.classList.toggle("light");$("theme").textContent=light?"Dark mode":"Light mode";});
  if(!client){status("Authentication library could not load. Check your connection and reload.");$("login-form").querySelector("button").disabled=true;return;}
  client.auth.onAuthStateChange(event=>{if(event==="SIGNED_OUT"){showLogin();}});
  // Restore only a previously verified, still-recent session.
  showLogin();
  run(async()=>{
    status("Checking saved session…");
    const saved=unwrap(await client.auth.getSession());
    if(!saved?.session){status("");return;}
    const aal=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(!isRecentMfa(aal)){await endSession("Please sign in and verify again.");return;}
    try{await openDashboard();}catch(e){await endSession("Saved session could not be verified. Please sign in again.");}
  });
})();
