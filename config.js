"use strict";
// This is the public client configuration. Never add a secret/service-role key.
const PROJECT_URL = "https://akyvmnkosigyadculsus.supabase.co";
const PUBLISHABLE_KEY = "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o";
const client = typeof window.supabase?.createClient === "function"
  ? window.supabase.createClient(PROJECT_URL, PUBLISHABLE_KEY, {
      auth: { persistSession: false, autoRefreshToken: true, detectSessionInUrl: false }
    })
  : null;
