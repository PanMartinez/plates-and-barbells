import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vitest/config'
import { bootScript, rootCss } from './src/theme/css.ts'
import { tokens } from './src/theme/tokens.ts'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      // Tokens and saved colours go into the page head, so the first paint is already themed.
      name: 'theme',
      transformIndexHtml: () => [
        { tag: 'meta', injectTo: 'head', attrs: { name: 'theme-color', content: tokens.color.bg } },
        { tag: 'style', injectTo: 'head', children: rootCss() },
        { tag: 'script', injectTo: 'head', children: bootScript },
      ],
    },
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg'],
      manifest: {
        name: 'Plates and Barbells',
        short_name: 'Plates',
        description: 'Workout log, progression and weekly menu',
        theme_color: tokens.color.bg,
        background_color: tokens.color.bg,
        display: 'standalone',
        orientation: 'portrait',
        start_url: '/',
        icons: [{ src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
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
})
