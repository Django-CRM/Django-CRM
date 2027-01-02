import { handleErrorWithSentry, replayIntegration } from '@sentry/sveltekit';
import * as Sentry from '@sentry/sveltekit';
import * as env from '$app/env/public';
import { isTokenPage, redactTokens } from '#lib/public-links.js';

const dsn = env.PUBLIC_SENTRY_DSN || '';

Sentry.init({
  dsn,
  // A session replay records the address, so a page whose address is a
  // credential is left out whole.
  enabled: !!dsn && !isTokenPage(location.pathname),
  tracesSampleRate: 1.0,
  beforeSend: redactTokens,
  beforeSendTransaction: redactTokens,
  beforeSendSpan: redactTokens,
  replaysSessionSampleRate: 0.1,
  replaysOnErrorSampleRate: 1.0,
  integrations: [replayIntegration()]
});

export const handleError = handleErrorWithSentry();
