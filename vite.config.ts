import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  base: './',
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.png', 'apple-touch-icon.png'],
      manifest: {
        name: 'НейроХудожник',
        short_name: 'НейроХудожник',
        description:
          'Новорождённая нейросеть пытается перерисовать ваше изображение, а «глаз» (Vision Transformer) описывает картинку художнику. Работает локально в браузере, ставится как приложение и собирается в APK через GitHub Actions.',
        lang: 'ru',
        dir: 'ltr',
        theme_color: '#0a0812',
        background_color: '#0a0812',
        display: 'standalone',
        display_override: ['standalone', 'minimal-ui'],
        start_url: './',
        scope: './',
        orientation: 'any',
        categories: ['art', 'productivity', 'utilities'],
        icons: [
          { src: 'icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        navigateFallback: 'index.html',
        globPatterns: ['**/*.{js,css,html,png,jpg,svg,woff,woff2}'],
        globIgnores: ['ort/**'],
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        runtimeCaching: [
          {
            urlPattern: /\/ort\/[^/]+\.(wasm|mjs)$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'ort-runtime-v1',
              expiration: { maxAgeSeconds: 60 * 60 * 24 * 365, maxEntries: 16 },
            },
          },
          {
            urlPattern: /\/datasets\/[^/]+\.(txt|json)$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'chatter-dataset-v1',
              expiration: { maxAgeSeconds: 60 * 60 * 24 * 365, maxEntries: 8 },
            },
          },
        ],
      },
    }),
  ],
  build: {
    target: 'es2020',
    chunkSizeWarningLimit: 6000,
    sourcemap: false,
  },
  worker: {
    format: 'es',
  },
  server: {
    host: '0.0.0.0',
    allowedHosts: true,
  },
  preview: {
    host: '0.0.0.0',
    allowedHosts: true,
  },
});
