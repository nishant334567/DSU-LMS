// Keeps the signed-in user's token in this browser, if it allows storage.

const AUTH_TOKEN_KEY = "lena:auth-token";

/** Return the saved token, or an empty string. */
export function readToken() {
  try {
    return window.localStorage.getItem(AUTH_TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

/** Save a token. */
export function saveToken(token) {
  try { window.localStorage.setItem(AUTH_TOKEN_KEY, token); } catch {}
}

/** Forget the saved token. */
export function clearToken() {
  try { window.localStorage.removeItem(AUTH_TOKEN_KEY); } catch {}
}
