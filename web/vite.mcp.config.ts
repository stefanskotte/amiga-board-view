import { defineConfig } from 'vite'

// The MCP server (mcp/handler.ts) as one file for Vercel, dist/api/mcp.mjs, everything bundled: the deployed site has no
// node_modules. tools/build.py puts its board data beside it.
export default defineConfig({
  publicDir: false,
  ssr: { noExternal: true, target: 'node' },
  build: { ssr: 'mcp/handler.ts', outDir: '../dist/api', emptyOutDir: false, target: 'node22', rollupOptions: { output: { entryFileNames: 'mcp.mjs', inlineDynamicImports: true } } },
})
