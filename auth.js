"use strict";
(() => {
  const $=id=>document.getElementById(id);
  let busy=false, factorId=null, pendingFactors=[], enrollment=false, timer=null, expires=0, lastTouch=0, checking=false;
  const status=t=>{$("auth-status").textContent=t;};
  const clearSetup=()=>{$("qr").removeAttribute("src");$("qr").hidden=true;$("setup-secret").textContent="";$("qr-block").hidden=true;$("otp").value="";$("factor").replaceChildren();$("password").value="";factorId=null;pendingFactors=[];enrollment=false;};
  const showLogin=()=>{clearTimeout(timer);expires=0;lastTouch=0;Dashboard.clear();clearSetup();$("auth").hidden=false;$("login-panel").hidden=false;$("setup-panel").hidden=true;$("verify-panel").hidden=true;$("logout").hidden=true;};
  function lock(on){busy=on;document.querySelectorAll("#auth button,#logout").forEach(b=>b.disabled=on);}
  const unwrap=({data,error})=>{if(error)throw error;return data;};
  const errorText=e=>e?.message||"Request failed. Please try again.";
  async function run(action){if(busy)return;lock(true);status("");try{await action();}catch(e){status(errorText(e));}finally{lock(false);}}
  async function openDashboard(){
    status("Checking trusted browser access…");
    if(!await Dashboard.load())return false;
    expires=Dashboard.expiresAt();saveActivity(Date.now());lastTouch=Date.now();
    clearTimeout(timer);timer=setTimeout(checkExpiry,Math.min(30000,Math.max(0,expires-Date.now())));
    clearSetup();$("auth").hidden=true;$("logout").hidden=false;status("");
    return true;
  }
  async function registerDevice(){
    const token=makeDevice();
    unwrap(await client.rpc("career_register_device",{p_token:token}));
    saveDevice(token);
    if(!await openDashboard())throw new Error("Could not verify trusted browser. Sign out and try again.");
  }
  async function endSession(message,forget=false){
    if(forget)clearDevice();
    clearActivity();showLogin();
    const {error}=await client.auth.signOut({scope:"local"});
    if(error){
      try{localStorage.removeItem(AUTH_KEY);}catch{}
      status("Local session cleared; remote sign-out could not be confirmed. Reload before signing in.");return;
    }
    status(message);
  }
  async function checkExpiry(){
    if(!expires||checking)return;
    clearTimeout(timer);
    checking=true;
    try{
      const now=Date.now();
      if(now>=expires){await endSession("Your session expired. Please sign in and verify if requested.");return;}
      if(isIdle(now)){await endSession("Inactive for one hour. Please enter your password again.");return;}
      // Renew the server lease only after recent human activity.
      // No background renewal when the tab is hidden or inactive.
      if(!document.hidden && now-lastTouch>=60000 && readActivity()>lastTouch){
        const {data,error}=await client.rpc("career_touch_session",{p_token:readDevice()});
        if(error||!data){await endSession("Your session expired. Please sign in again.");return;}
        const serverExpiry=Date.parse(data);
        if(Number.isFinite(serverExpiry))expires=Math.min(expires,serverExpiry);
        lastTouch=now;
      }
    }catch{await endSession("Connection interrupted. Please sign in again.");}
    finally{checking=false;if(expires)timer=setTimeout(checkExpiry,Math.min(30000,Math.max(0,expires-Date.now())));}
  }
  function recordActivity(){
    if(!expires||document.hidden)return;
    const now=Date.now();
    if(isIdle(now)||now>=expires){void checkExpiry();return;}
    if(now-readActivity()>=5000)saveActivity(now);
  }
  ["pointerdown","keydown","touchstart","scroll"].forEach(name=>document.addEventListener(name,recordActivity,{passive:true,capture:true}));
  function showVerify(factors){
    $("verify-panel").hidden=false;$("factor-choice").hidden=factors.length<2;
    $("factor").replaceChildren();
    for(const f of factors){const o=document.createElement("option");o.value=f.id;o.textContent=f.friendly_name||"Authenticator";$("factor").append(o);}
    factorId=factors[0]?.id||null;$("otp").focus();
  }
  async function chooseMfa(){
    const assurance=unwrap(await client.auth.mfa.getAuthenticatorAssuranceLevel());
    if(readDevice()&&await openDashboard())return;
    status("");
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
    await registerDevice();
  });});
  $("logout").addEventListener("click",()=>run(()=>endSession("Signed out. Your trusted browser can be used until its verification expires.")));
  window.addEventListener("focus",checkExpiry);
  document.addEventListener("visibilitychange",checkExpiry);
  document.addEventListener("career-access-expired",()=>run(()=>endSession("Access could not be verified. Sign in again.")));
  $("theme").addEventListener("click",()=>{const light=document.documentElement.classList.toggle("light");$("theme").textContent=light?"Dark mode":"Light mode";});
  if(!client){status("Authentication library could not load. Check your connection and reload.");$("login-form").querySelector("button").disabled=true;return;}
  client.auth.onAuthStateChange(event=>{if(event==="SIGNED_OUT"){showLogin();}});
  showLogin();
  run(async()=>{
    status("Checking saved session…");
    const saved=unwrap(await client.auth.getSession());
    if(!saved?.session){status("");return;}
    if(!isIdle()&&readDevice()&&await openDashboard())return;
    await endSession("Please sign in again.");
  });
})();
