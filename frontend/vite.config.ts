import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { contentSecurityPolicy } from './csp.ts'
import { bootScript, rootCss } from './src/theme/css.ts'
import { tokens } from './src/theme/tokens.ts'

export default defineConfig(({ mode }) => {
  const apiUrl = loadEnv(mode, import.meta.dirname).VITE_API_URL
  if (process.env.VERCEL && !apiUrl) {
    throw new Error('Set VITE_API_URL in the Vercel project settings, then deploy again.')
  }
  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        // Tokens and saved colours go into the page head, so the first paint is already themed.
        name: 'theme',
        transformIndexHtml: () => [
          {
            tag: 'meta',
            injectTo: 'head',
            attrs: { name: 'theme-color', content: tokens.color.bg },
          },
          { tag: 'style', injectTo: 'head', children: rootCss() },
          { tag: 'script', injectTo: 'head', children: bootScript },
        ],
      },
      {
        // Not in development: Vite's own live reload needs inline scripts and a web socket.
        name: 'csp',
        apply: 'build',
        transformIndexHtml: () => [
          {
            tag: 'meta',
            injectTo: 'head-prepend',
            attrs: {
              'http-equiv': 'Content-Security-Policy',
              content: contentSecurityPolicy(
                apiUrl || 'http://localhost:8000',
                bootScript,
                rootCss(),
              ),
            },
          },
        ],
      },
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
        manifest: {
          name: 'Plates and Barbells',
          short_name: 'Plates',
          description: 'Workout log, progression and weekly menu',
          theme_color: tokens.color.bg,
          background_color: tokens.color.bg,
          display: 'standalone',
          orientation: 'portrait',
          start_url: '/',
          icons: [
            { src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml' },
            { src: 'icon-192.png', sizes: '192x192', type: 'image/png' },
            { src: 'icon-512.png', sizes: '512x512', type: 'image/png' },
            {
              src: 'icon-maskable-512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          // The app shell works offline. API data is cached by the app itself (IndexedDB),
          // so the service worker never serves stale API responses.
          navigateFallback: '/index.html',
          globPatterns: ['**/*.{js,css,html,svg,woff2}'],
        },
      }),
    ],
    test: {
      environment: 'jsdom',
      setupFiles: ['src/test/setup.ts'],
      restoreMocks: true,
    },
  }
})
