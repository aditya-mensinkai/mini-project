import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

// Vite appends the emitted stylesheet <link> after the entry <script>.
// Browsers can execute the module before CSS finishes loading, which forces
// layout and can flash unstyled content. Move stylesheets ahead of scripts.
function stylesheetsBeforeScripts(): Plugin {
  return {
    name: 'stylesheets-before-scripts',
    enforce: 'post',
    transformIndexHtml(html) {
      const links = [...html.matchAll(/<link rel="stylesheet"[^>]*>/g)].map((m) => m[0]);
      if (links.length === 0) return html;
      let out = html.replace(/[ \t]*<link rel="stylesheet"[^>]*>\n?/g, '');
      const scriptAt = out.indexOf('<script');
      if (scriptAt === -1) return html;
      out = `${out.slice(0, scriptAt)}${links.join('\n    ')}\n    ${out.slice(scriptAt)}`;
      return out;
    },
  };
}

export default defineConfig({
  plugins: [react(), stylesheetsBeforeScripts()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'http://localhost:8000',
        ws: true,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks: {
          // Keep the heavy Plotly bundle in its own chunk so the initial JS
          // stays under ~300 kB gzip excluding Plotly.
          plotly: ['plotly.js-dist-min', 'react-plotly.js'],
        },
      },
    },
  },
});
