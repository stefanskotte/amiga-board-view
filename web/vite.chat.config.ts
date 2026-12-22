import { defineConfig } from 'vite'

// The chat in the Agent tab as one classic script, dist/chat.js, that sets globalThis.ABVChat. The site loads it the
// first time the tab is opened; the offline file has no chat and does not mention it.
export default defineConfig({
  publicDir: false,
  build: {
    outDir: '../dist', emptyOutDir: false, copyPublicDir: false,
    lib: { entry: 'src/chat/ui.ts', name: 'ABVChat', formats: ['iife'], fileName: () => 'chat.js' },
  },
})
