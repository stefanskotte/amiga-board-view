import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'
import tailwindcss from '@tailwindcss/vite'

// One inlined index.html that works under any path prefix and from file://.
export default defineConfig({
  base: './',
  publicDir: 'public',
  plugins: [tailwindcss(), viteSingleFile({ removeViteModuleLoader: true })],
  build: { outDir: '../dist', emptyOutDir: true },
})
