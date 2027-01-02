# Microsoft sign-in

BottleCRM supports signing in with Microsoft (work and personal accounts) from the web app and
the phone app, beside Google and the emailed link or code. It is optional and off by default: a
login page shows the Microsoft button only when that client has a client ID and the API reports
its own client ID and secret set (`GET /api/auth/providers/`).

## Registering the app in Microsoft Entra ID

1. In the Microsoft Entra admin center, register a new application. For supported account types,
   choose the option that allows accounts in any organizational directory and personal Microsoft
   accounts. That is the `common` endpoint the sign-in flow uses.
2. Add a **Web** redirect URI: `https://<your-frontend-host>/login` (or
   `http://localhost:5181/login` for local development). Both Google and Microsoft return to
   `/login`; the page tells them apart by the `state` value.
   For the phone app, also add the mobile platforms to the same registration:
   **Android** with package name `io.bottlecrm` and the base64 signature hash of the key the
   app is signed with (Entra shows the resulting redirect URI,
   `msauth://io.bottlecrm/<signature-hash>`), and **iOS / macOS** with bundle ID
   `io.bottlecrm` (the redirect URI `msauth.io.bottlecrm://auth` is generated for you).
   Register the signature hash of every signing key you ship, debug and release alike, or
   MSAL refuses to return to the app.
3. Under **Token configuration**, add the optional ID-token claims `email` and `xms_edov`.
   Microsoft's `email` claim is not always verified, and BottleCRM trusts the address only when
   `xms_edov` says the email domain owner verified it. Without that claim, first sign-ins are
   refused as unverified.
4. Create a client secret under **Certificates & secrets** and note the application (client) ID.

The web flow needs no Microsoft Graph permissions beyond the OpenID Connect scopes it requests
(`openid profile email`). The phone flow signs in through MSAL, Microsoft's mobile library,
which asks for the delegated `User.Read` Graph permission an app registration carries by
default; the ID token returned alongside is what the API verifies.

## Configuration

The backend reads two variables, both defaulting to empty:

```bash
MICROSOFT_CLIENT_ID="your-application-client-id"
MICROSOFT_CLIENT_SECRET="your-client-secret"
```

The frontend needs its own copy of the client ID (never the secret), because it builds the
authorization URL:

```bash
MICROSOFT_CLIENT_ID="your-application-client-id"
```

The redirect URI is built from the frontend origin in `GOOGLE_LOGIN_DOMAIN`, the same variable the
Google flow uses despite its name, so a Microsoft-only deployment still sets it:
`GOOGLE_LOGIN_DOMAIN="https://<your-frontend-host>"`.

Leaving any of these unset keeps Microsoft sign-in off: no button on the login page, and the
callback endpoint refuses before contacting Microsoft.

The phone app takes its client ID at build time, like the Google one, plus the Android
redirect URI Entra issued for the signing key. The same signature hash goes to the Android
build so MSAL can return to the app:

```bash
flutter build apk --release \
  --dart-define=API_BASE_URL=https://<your-api-host> \
  --dart-define=MICROSOFT_CLIENT_ID="your-application-client-id" \
  --dart-define=MICROSOFT_ANDROID_REDIRECT_URI="msauth://io.bottlecrm/<signature-hash>" \
  -PMSAL_SIGNATURE_HASH="<signature-hash>"
```

An iOS build needs only the `MICROSOFT_CLIENT_ID` define; MSAL derives the redirect URI from
the bundle ID. The app's `Info.plist` already declares the `msauth.io.bottlecrm` URL scheme.
One manual step remains in Xcode: add the keychain sharing group `com.microsoft.adalcache` to
the Runner target's capabilities, which MSAL needs to reach the Authenticator app and to sign
out cleanly. A build without the client ID, or against a server that does not report Microsoft
configured, shows no Microsoft button.

## How a sign-in is decided

The phone flow is shorter: MSAL signs the person in on the device and the app posts the ID
token to `MicrosoftIdTokenView` (`POST /api/auth/microsoft/`), which verifies it exactly as
step 3 below describes, except there is no session nonce to compare — MSAL generates the
token's nonce itself and does not expose it, the same position Google's mobile flow is in.
Steps 4 to 6 then decide the sign-in identically, and the reply matches Google's mobile
endpoint (an org-less token pair plus the user's organizations).

The web flow is the authorization-code flow with PKCE, split across the frontend and
`MicrosoftOAuthCallbackView` (`POST /api/auth/microsoft/callback/`):

1. The login page generates a PKCE pair plus random `state` and `nonce` values, stores them in
   short-lived httpOnly cookies, and sends the browser to
   `https://login.microsoftonline.com/common/oauth2/v2.0/authorize`.
2. Microsoft redirects back to `/login`. The frontend checks the returned `state` against its
   cookie, then posts the code, PKCE verifier, redirect URI and nonce to the API.
3. The API exchanges the code at Microsoft's token endpoint with the client secret, then verifies
   the ID token: signature against Microsoft's JWKS, audience equal to the client ID, issuer
   `https://login.microsoftonline.com/<tid>/v2.0`, expiry, and the nonce from step 1. A token
   issued for another app, or for another visitor's session, is refused.
4. A returning user is recognised by Microsoft's permanent account identifier, the `tid` and
   `oid` pair stored on the user at first sign-in, whatever email address the token carries now.
5. On a first sign-in, the email address is the only link to an existing account, and it counts
   only when `xms_edov` marks it verified. An unverified address neither signs in to an existing
   account nor creates a new one. A verified address that matches an account already linked to a
   different Microsoft account is refused rather than relinked.
6. A deactivated account is refused with `403`, as with Google and magic links. Otherwise the API
   issues the usual org-less JWT pair and the user picks an organization next.
