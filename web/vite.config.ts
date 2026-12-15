import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

// One inlined index.html that works under any path prefix and from file://.
export default defineConfig({
  base: './',
  publicDir: 'public',
  plugins: [viteSingleFile({ removeViteModuleLoader: true })],
  build: { outDir: '../dist', emptyOutDir: true },
})
