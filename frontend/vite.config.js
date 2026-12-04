import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// 개발 서버(5180)는 /api 를 백엔드(9095)로 넘긴다. 운영은 백엔드가 dist 를 같은 출처로 서빙.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5180, proxy: { '/api': 'http://localhost:9095' } },
  // 80 — 연구실 운영(lab-ops.html)은 LogBook 화면과 따로 만든 입구. 백엔드 spa.py 가 /lab-ops/ 에 이 파일을 낸다
  // CSS 는 예전처럼 index-*.css 로(메인 페이지 server.font_css 가 글꼴을 이 파일에서 뽑는다)
  build: {
    rollupOptions: {
      input: { index: 'index.html', labops: 'lab-ops.html' },
      output: { assetFileNames: (a) => (a.names?.[0] || a.name || '').endsWith('.css') ? 'assets/index-[hash][extname]' : 'assets/[name]-[hash][extname]' },
    },
  },
  test: { environment: 'jsdom', setupFiles: ['./src/test/setup.js'], globals: true },
});
