// Stub for SvelteKit's $app/env/private, which does not exist outside a Vite/SvelteKit build.
// Unset by default, like a server with nothing configured. Module exports are read-only, so a
// test that needs a value calls a setter below and clears it with `setter(undefined)`.

export let RELAY_SECRET: string | undefined;

export function setRelaySecret(value: string | undefined) {
  RELAY_SECRET = value;
}

export let GOOGLE_CLIENT_ID: string | undefined;
export let MICROSOFT_CLIENT_ID: string | undefined;
export let GOOGLE_LOGIN_DOMAIN: string | undefined;
export let NODE_ENV: string | undefined;

export function setGoogleClientId(value: string | undefined) {
  GOOGLE_CLIENT_ID = value;
}

export function setMicrosoftClientId(value: string | undefined) {
  MICROSOFT_CLIENT_ID = value;
}

export function setGoogleLoginDomain(value: string | undefined) {
  GOOGLE_LOGIN_DOMAIN = value;
}
