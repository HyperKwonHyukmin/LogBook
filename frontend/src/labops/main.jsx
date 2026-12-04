// 80 — 연구실 운영 화면 입구(LogBook 화면과 따로 만든 입구. LogBook 로그인과 메뉴를 쓰지 않는다).
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import LabOpsApp from './LabOpsApp.jsx';
import '../index.css';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <LabOpsApp />
  </StrictMode>,
);
