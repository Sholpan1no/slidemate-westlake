// Builds the per-page entries under frontend/src/entries into src/slidemate/app/web/assets/dist.
// Output names are fixed (no hashes) because the Python server serves them from an explicit allowlist.
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

export default defineConfig(async ({ command }) => ({
  root: fileURLToPath(new URL('.', import.meta.url)),
  plugins: command === 'serve' ? [(await import('@preact/preset-vite')).default()] : [],
  esbuild: { jsx: 'automatic', jsxImportSource: 'preact' },
  build: {
    outDir: '../src/slidemate/app/web/assets/dist',
    emptyOutDir: true,
    sourcemap: false,
    target: 'es2020',
    rollupOptions: {
      input: { lecture: fileURLToPath(new URL('./src/entries/lecture.js', import.meta.url)) },
      output: { entryFileNames: '[name].js', chunkFileNames: '[name].js', assetFileNames: '[name][extname]' },
    },
  },
}));
