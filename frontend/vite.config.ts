export default {
  build: { rollupOptions: { output: { manualChunks: { math: ['katex'] } } } },
}
