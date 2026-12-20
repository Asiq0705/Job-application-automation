"use strict";
// This is the public client configuration. Never add a secret/service-role key.
const PROJECT_URL = "https://akyvmnkosigyadculsus.supabase.co";
const PUBLISHABLE_KEY = "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o";
const client = typeof window.supabase?.createClient === "function"
  ? window.supabase.createClient(PROJECT_URL, PUBLISHABLE_KEY, {
      auth: { persistSession: true, storageKey: "career-workspace-auth-v3", autoRefreshToken: true, detectSessionInUrl: false }
    })
  : null;

const AUTH_KEY="career-workspace-auth-v3";
const ACTIVITY_KEY="career-workspace-activity-v3";
const IDLE_LIMIT=60*60*1000;
const DEVICE_KEY = "career-workspace-trusted-v3";
function readDevice(){try{return localStorage.getItem(DEVICE_KEY)||"";}catch{return "";}}
function clearDevice(){try{localStorage.removeItem(DEVICE_KEY);}catch{}}
function makeDevice(){
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), n=>n.toString(16).padStart(2,"0")).join("");
}
function saveDevice(token){localStorage.setItem(DEVICE_KEY,token);}

function readActivity(){try{return Number(localStorage.getItem(ACTIVITY_KEY))||0;}catch{return 0;}}
function saveActivity(now){try{localStorage.setItem(ACTIVITY_KEY,String(now));}catch{}}
function clearActivity(){try{localStorage.removeItem(ACTIVITY_KEY);}catch{}}
function isIdle(now=Date.now()){const last=readActivity();return !last || last>now+60000 || now-last>=IDLE_LIMIT;}
