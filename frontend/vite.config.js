import { sentrySvelteKit } from '@sentry/sveltekit/vite';
import tailwindcss from '@tailwindcss/vite';
import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [
      sentrySvelteKit({
        org: 'micropyramid-fa',
        project: 'bottlecrm-app',
        authToken: env.SENTRY_AUTH_TOKEN,
        autoUploadSourceMaps: !!env.PUBLIC_SENTRY_DSN
      }),
      tailwindcss(),
      // SvelteKit 3 reads its config here; svelte.config.js is gone.
      // src/instrumentation.server.ts is picked up because it exists.
      sveltekit({
        adapter: adapter(),
        // The icon package is about 1,800 modules, each a request on every dev page load.
        prebundleSvelteLibraries: true,
        // Only our own scripts run: each inline one carries this page's nonce, so
        // one slipped into a page by any other way does nothing.
        csp: {
          mode: 'nonce',
          directives: {
            'script-src': ['self', 'https://www.googletagmanager.com'],
            // Sentry compresses a session replay in a worker it makes itself.
            'worker-src': ['self', 'blob:'],
            'object-src': ['none'],
            'base-uri': ['self'],
            // The web form settings page shows its own preview in a frame.
            'frame-ancestors': ['self']
          }
        },
        version: {
          pollInterval: 60000
        },
        tracing: {
          server: true
        }
      })
    ],
    ssr: {
      // A CSS-only package: its exports offer only the `style` condition. The
      // server build otherwise tries to externalise app.css's
      // `@import 'tw-animate-css'` as a Node module and fails to resolve it.
      noExternal: ['tw-animate-css']
    },
    server: {
      port: 5181,
      strictPort: true
    }
  };
});
