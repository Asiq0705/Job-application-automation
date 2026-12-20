"use strict";
// This is the public client configuration. Never add a secret/service-role key.
const PROJECT_URL = "https://akyvmnkosigyadculsus.supabase.co";
const PUBLISHABLE_KEY = "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o";
const client = typeof window.supabase?.createClient === "function"
  ? window.supabase.createClient(PROJECT_URL, PUBLISHABLE_KEY, {
      auth: { persistSession: true, storageKey: "career-workspace-auth-v2", autoRefreshToken: true, detectSessionInUrl: false }
    })
  : null;

// Use the timestamp of the actual TOTP verification, not token refresh time.
const SESSION_MAX_MS = 24 * 60 * 60 * 1000;
function mfaExpiry(assurance) {
  if (assurance?.currentLevel !== "aal2") return 0;
  const stamps = (assurance.currentAuthenticationMethods || [])
    .filter(x => x?.method === "totp" && Number.isFinite(x.timestamp))
    .map(x => x.timestamp * 1000);
  const latest = Math.max(0, ...stamps);
  return latest > 0 ? latest + SESSION_MAX_MS : 0;
}
function isRecentMfa(assurance) {
  return mfaExpiry(assurance) > Date.now();
}
