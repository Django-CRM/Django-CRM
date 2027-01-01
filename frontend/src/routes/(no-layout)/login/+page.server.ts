/**
 * Login Page - Secure OAuth Implementation
 *
 * Security features:
 * - PKCE (Proof Key for Code Exchange) for authorization code protection
 * - Cryptographic state parameter for CSRF protection
 * - Server-side token exchange via Django backend (no client secret in frontend)
 * - Secure httpOnly cookies for sensitive data
 *
 * Django endpoints: POST /api/auth/google/callback/ and
 * POST /api/auth/microsoft/callback/. Both providers redirect back to
 * `/login`, so the state cookie that matches says which flow this is.
 */

import axios from 'axios';
import { redirect, type Actions, type Cookies } from '@sveltejs/kit';
import * as env from '$app/env/private';
import * as publicEnv from '$app/env/public';
import { generateCodeVerifier, generateCodeChallenge, generateState } from '#lib/utils/pkce.js';
import {
  DEACTIVATED_PAGE,
  deactivatedFrom,
  rememberDeactivated
} from '#lib/server/account-deletion.js';
import { describeError } from '#lib/server/log-safe.js';
import { relayHeaders } from '#lib/server/relay.js';
import { rememberSignupSource } from '#lib/server/signup-source.js';
import type { components } from '#lib/api-schema.js';
import type { PageServerLoad } from './$types';

type Schemas = components['schemas'];

const GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth';
const GOOGLE_SCOPES = ['openid', 'email', 'profile'].join(' ');
const MICROSOFT_AUTH_URL = 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize';
const MICROSOFT_SCOPES = ['openid', 'profile', 'email'].join(' ');

type Provider = 'google' | 'microsoft';

// One cookie set per provider: both authorize URLs are generated on the same
// page load, and each callback must find its own verifier, state and (for
// Microsoft) nonce untouched by the other flow.
const PROVIDER_COOKIES: Record<Provider, { state: string; verifier: string; nonce?: string }> = {
  google: { state: 'oauth_state', verifier: 'oauth_code_verifier' },
  microsoft: {
    state: 'microsoft_oauth_state',
    verifier: 'microsoft_oauth_code_verifier',
    nonce: 'microsoft_oauth_nonce'
  }
};

// Cookie configuration
const COOKIE_OPTIONS = {
  path: '/',
  httpOnly: true,
  sameSite: 'lax'
};

/**
 * Get secure cookie options based on environment
 * @param maxAge Cookie max age in seconds
 * @returns Cookie options with secure flag for production
 */
function getCookieOptions(maxAge: number): object {
  return {
    ...COOKIE_OPTIONS,
    secure: env.NODE_ENV === 'production',
    maxAge
  };
}

export const load: PageServerLoad = async ({ url, cookies, locals, getClientAddress, request }) => {
  const code = url.searchParams.get('code');
  const returnedState = url.searchParams.get('state');
  const error = url.searchParams.get('error');
  const errorDescription = url.searchParams.get('error_description');

  // Handle OAuth error returned from the provider
  if (error) {
    console.error('OAuth error:', error, errorDescription);
    return {
      google_url: null,
      microsoft_url: null,
      error: errorDescription || `OAuth error: ${error}`
    };
  }

  // Handle OAuth callback with authorization code. The provider is whichever
  // state cookie the returned state matches; anything else is refused as a
  // state mismatch by the Google branch.
  if (code) {
    const provider: Provider =
      returnedState && returnedState === cookies.get(PROVIDER_COOKIES.microsoft.state)
        ? 'microsoft'
        : 'google';
    return handleOAuthCallback(
      code,
      returnedState,
      cookies,
      { getClientAddress, request },
      provider
    );
  }

  // After the error and callback returns: Google's redirect back is not where
  // the person came from.
  rememberSignupSource({ url, request, cookies }, env.NODE_ENV === 'production');

  // Check if user is already authenticated
  const jwtAccess = cookies.get('jwt_access');
  if (jwtAccess) {
    throw redirect(307, locals.org ? '/' : '/org');
  }

  return {
    // Null hides the button: without a client id Google answers with an error page.
    google_url: env.GOOGLE_CLIENT_ID ? (await generateOAuthUrl(cookies)).google_url : null,
    // Microsoft's button also needs the backend half (client ID and secret),
    // which only the API can vouch for; see `microsoftConfigured`.
    microsoft_url:
      env.MICROSOFT_CLIENT_ID && (await microsoftConfigured())
        ? (await generateMicrosoftOAuthUrl(cookies)).microsoft_url
        : null
  };
};

/**
 * Whether the API has Microsoft's client ID and secret, without which the
 * button stays hidden. Fails closed: an unreachable API hides the button
 * rather than offering a sign-in that cannot complete.
 */
async function microsoftConfigured(): Promise<boolean> {
  try {
    const response = await axios.get<Schemas['AuthProvidersResponse']>(
      `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/providers/`,
      { timeout: 5000 }
    );
    return response.data.microsoft === true;
  } catch (error) {
    console.error('Auth providers check failed:', describeError(error));
    return false;
  }
}

/**
 * Handle the OAuth callback when a provider redirects back with an authorization code
 * @param code Authorization code from the provider
 * @param returnedState State parameter returned from the provider
 * @param cookies SvelteKit cookies
 * @param visitor Who the API's audit row records
 * @param provider Which provider's cookie set and callback endpoint to use
 * @returns Always redirects, to `/org` or back to `/login` with an error
 */
async function handleOAuthCallback(
  code: string,
  returnedState: string | null,
  cookies: Cookies,
  visitor: { getClientAddress: () => string; request: Request },
  provider: Provider
): Promise<never> {
  const names = PROVIDER_COOKIES[provider];
  // Retrieve and immediately clear OAuth cookies (one-time use)
  const savedState = cookies.get(names.state);
  const codeVerifier = cookies.get(names.verifier);
  const nonce = names.nonce ? cookies.get(names.nonce) : undefined;

  // Clear every provider's OAuth cookies regardless of outcome
  for (const each of Object.values(PROVIDER_COOKIES)) {
    cookies.delete(each.state, { path: '/' });
    cookies.delete(each.verifier, { path: '/' });
    if (each.nonce) cookies.delete(each.nonce, { path: '/' });
  }

  // Validate state parameter (CSRF protection)
  if (!savedState || savedState !== returnedState) {
    console.error('OAuth state mismatch - possible CSRF attack');
    console.error('Expected:', savedState?.substring(0, 10) + '...');
    console.error('Received:', returnedState?.substring(0, 10) + '...');
    throw redirect(307, '/login?error=state_mismatch');
  }

  // Validate code verifier (and Microsoft's nonce) exists
  if (!codeVerifier || (provider === 'microsoft' && !nonce)) {
    console.error('Missing PKCE code verifier - session may have expired');
    throw redirect(307, '/login?error=session_expired');
  }

  const redirect_uri = env.GOOGLE_LOGIN_DOMAIN + '/login';

  try {
    // Exchange code for tokens via Django backend. The backend handles the
    // actual token exchange with the provider using the client secret.
    const apiUrl = publicEnv.PUBLIC_DJANGO_API_URL;
    const headers = {
      // The sign-in audit row, success or failure, records who signed in,
      // and failures are capped per address; see `#lib/server/relay.js`.
      'Content-Type': 'application/json',
      ...relayHeaders(visitor)
    };
    const response =
      provider === 'microsoft'
        ? await axios.post<Schemas['MicrosoftOAuthResponse']>(
            `${apiUrl}/api/auth/microsoft/callback/`,
            {
              code,
              code_verifier: codeVerifier,
              redirect_uri,
              nonce: nonce ?? ''
            } satisfies Schemas['MicrosoftOAuthRequestRequest'],
            { headers, timeout: 30000 }
          )
        : await axios.post<Schemas['GoogleOAuthResponse']>(
            `${apiUrl}/api/auth/google/callback/`,
            {
              code,
              code_verifier: codeVerifier,
              redirect_uri
            } satisfies Schemas['GoogleOAuthRequestRequest'],
            { headers, timeout: 30000 }
          );

    const { access_token, refresh_token } = response.data;

    // Store JWT tokens in secure httpOnly cookies
    cookies.set('jwt_access', access_token, getCookieOptions(60 * 60 * 24)); // 1 day
    cookies.set('jwt_refresh', refresh_token, getCookieOptions(60 * 60 * 24 * 365)); // 1 year
  } catch (error) {
    const deactivated = deactivatedFrom(error);
    if (deactivated) {
      rememberDeactivated(cookies, deactivated);
      throw redirect(307, DEACTIVATED_PAGE);
    }
    // Never log the raw error or the response body: the axios `config.data` for
    // this call is the authorization code plus the PKCE code_verifier, and a
    // token endpoint's response body can carry tokens.
    console.error('OAuth token exchange failed:', describeError(error));
    const failure = error as { response?: { data?: { error?: unknown } }; message?: unknown };
    const errorMessage = failure.response?.data?.error || failure.message || 'Unknown error';

    // Provide user-friendly error messages
    let userError = 'auth_failed';
    const errStr = String(errorMessage);
    if (errStr.includes('code_verifier')) {
      userError = 'pkce_failed';
    } else if (errStr.includes('expired')) {
      userError = 'code_expired';
    }
    // Log the classification, not errorMessage: that string comes from the
    // token endpoint's response body, which does not belong in logs.
    console.error('OAuth failure classified as:', userError);

    throw redirect(307, `/login?error=${userError}`);
  }

  // Success - redirect to organization selection
  throw redirect(307, '/org');
}

/**
 * Generate Google OAuth URL with PKCE parameters
 * @param cookies SvelteKit cookies
 * @returns Object containing the Google OAuth URL
 */
async function generateOAuthUrl(cookies: Cookies): Promise<{ google_url: string }> {
  // Generate PKCE parameters
  const codeVerifier = generateCodeVerifier();
  const codeChallenge = await generateCodeChallenge(codeVerifier);

  // Generate cryptographically random state for CSRF protection
  const state = generateState();

  // Store PKCE verifier and state in secure httpOnly cookies
  // These expire in 10 minutes - should be plenty for OAuth flow
  const oauthCookieMaxAge = 60 * 10; // 10 minutes

  cookies.set('oauth_code_verifier', codeVerifier, getCookieOptions(oauthCookieMaxAge));
  cookies.set('oauth_state', state, getCookieOptions(oauthCookieMaxAge));

  // Build Google OAuth URL with all required parameters
  const redirect_uri = env.GOOGLE_LOGIN_DOMAIN + '/login';

  const params = new URLSearchParams({
    client_id: env.GOOGLE_CLIENT_ID ?? '',
    redirect_uri,
    response_type: 'code',
    scope: GOOGLE_SCOPES,
    state,
    code_challenge: codeChallenge,
    code_challenge_method: 'S256',
    access_type: 'offline', // Request refresh token
    prompt: 'consent' // Always show consent screen (required for refresh token)
  });

  const google_login_url = `${GOOGLE_AUTH_URL}?${params.toString()}`;

  return { google_url: google_login_url };
}

/**
 * Generate Microsoft OAuth URL with PKCE parameters. The `common` endpoint
 * serves work and personal accounts; `state` and `nonce` are bound to this
 * visitor through httpOnly cookies, and the backend checks the nonce inside
 * the ID token against the cookie value sent with the code.
 * @param cookies SvelteKit cookies
 * @returns Object containing the Microsoft OAuth URL
 */
async function generateMicrosoftOAuthUrl(cookies: Cookies): Promise<{ microsoft_url: string }> {
  const codeVerifier = generateCodeVerifier();
  const codeChallenge = await generateCodeChallenge(codeVerifier);
  const state = generateState();
  const nonce = generateState();

  const oauthCookieMaxAge = 60 * 10; // 10 minutes
  const names = PROVIDER_COOKIES.microsoft;
  cookies.set(names.verifier, codeVerifier, getCookieOptions(oauthCookieMaxAge));
  cookies.set(names.state, state, getCookieOptions(oauthCookieMaxAge));
  if (names.nonce) cookies.set(names.nonce, nonce, getCookieOptions(oauthCookieMaxAge));

  // Same redirect URI as Google: both providers return to `/login`.
  const redirect_uri = env.GOOGLE_LOGIN_DOMAIN + '/login';

  const params = new URLSearchParams({
    client_id: env.MICROSOFT_CLIENT_ID ?? '',
    redirect_uri,
    response_type: 'code',
    response_mode: 'query',
    scope: MICROSOFT_SCOPES,
    state,
    nonce,
    code_challenge: codeChallenge,
    code_challenge_method: 'S256',
    prompt: 'select_account'
  });

  return { microsoft_url: `${MICROSOFT_AUTH_URL}?${params.toString()}` };
}

export const actions: Actions = {
  default: async ({ request, getClientAddress }) => {
    const formData = await request.formData();
    const email = String(formData.get('email') ?? '').trim();

    if (!email) {
      return { success: false, error: 'Email is required' };
    }

    try {
      const apiUrl = publicEnv.PUBLIC_DJANGO_API_URL;
      await axios.post<Schemas['MagicLinkRequestResponse']>(
        `${apiUrl}/api/auth/magic-link/request/`,
        { email } satisfies Schemas['MagicLinkRequestRequest'],
        {
          // The token records who asked for it; see `#lib/server/relay.js`.
          headers: {
            'Content-Type': 'application/json',
            ...relayHeaders({ getClientAddress, request })
          },
          timeout: 10000
        }
      );
      return { success: true };
    } catch {
      // Always show success to user (backend also returns 200 always)
      return { success: true };
    }
  }
};
