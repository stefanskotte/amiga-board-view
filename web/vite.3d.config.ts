import { defineConfig } from 'vite'

// The 3D view and three.js as one classic script, dist/3d.js, that sets globalThis.ABV3D. The site loads it the first
// time 3D is opened; tools/make_offline.py puts it inside the offline file.
export default defineConfig({
  publicDir: false,
  build: {
    outDir: '../dist', emptyOutDir: false, copyPublicDir: false,
    lib: { entry: 'src/three3d.ts', name: 'ABV3D', formats: ['iife'], fileName: () => '3d.js' },
  },
})
