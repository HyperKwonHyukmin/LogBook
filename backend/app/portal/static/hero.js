// Hi-TESS 메인 페이지 첫 화면 — 선체 하나를 두 프로그램의 눈으로 나눠 그린다(2026-11-30).
// 왼쪽 = WorkBench 가 본 선체(요소망 + 응력 색띠), 오른쪽 = LogBook 이 본 선체(유리 선체 + 구역 칸).
// 배는 멤브레인형 LNG 운반선이다(트렁크 갑판, 구상 선수, 탱크 4개). 특정 호선의 도색과 이름, 갑판 위 기둥류는 싣지 않는다.
// 같은 카메라로 장면 두 개를 가위(scissor)로 나눠 그리므로 이음매를 어디로 옮겨도 선체가 이어진다.
// 응력은 선체 거더 굽힘을 보 이론으로 계산한 예시다(2026-11-30). 길이 방향 응력 σ = M·y/I 를 부호째 칠한다.
//   M = 정수 중 굽힘 + 파랑 굽힘(파장 = 배 길이, 파정이 가운데면 호깅, 파저가 가운데면 새깅), 길이 방향 분포는 선급 규칙 모양
//   y = 중립축에서의 높이. 중립축은 그려진 중앙 단면(선저, 만곡부, 측판, 갑판, 트렁크, 내저판)을 같은 두께로 보고 계산한다
// 숫자(MPa)는 보이지 않는다. 치수와 판 두께가 실제 호선 것이 아니라 상대 크기와 인장, 압축만 맞기 때문이다.
// 국부 응력, 전단, 비틀림은 없다. 실제 구조 검토가 아니다.
// 구역 경계는 LogBook 선박 지도(frontend/src/lib/shipZones.js)와 같은 값이다.
// 2026-12-01 실제 모델: static/hull-lng.bin 이 있으면 실제 LNG 운반선 FE 모델(BDF)의 겉면과 OP2 길이 방향 응력으로 그린다
//   (변환 backend/scripts/hero_hull.py). 응력과 처짐은 선형 정적 해석이라 하중 배율에 비례하므로, 움직임은 하중이 오르내리는 것으로 그린다.
//   숫자(MPa)는 여전히 보이지 않는다. 파일을 못 받으면 위의 수식 선체로 그린다.
import * as THREE from './three-0.184.0/three.module.min.js';

const host = document.querySelector('[data-hero]');
const canvas = host && host.querySelector('canvas');
if (host && canvas) start();

// 실제 선체 파일(gzip): 'HULL' + 머리 길이(u32) + JSON 머리 + 위치(u16×3, 상자 안 정규화) + 사각형(u32×4) + 삼각형(u32×3)
// + 응력(i8) + 부재 종류(u8). 배열마다 4바이트 정렬. 원래 FE 요소 그대로라 삼각형 수를 줄이지 않는다(줄이면 거주구가 찢어진다)
async function loadHull() {
  try {
    if (typeof DecompressionStream !== 'function') return null;
    const url = new URL('hull-lng.bin' + new URL(import.meta.url).search, import.meta.url);
    const res = await fetch(url);
    if (!res.ok || !res.body) return null;
    const buf = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    const dv = new DataView(buf), td = new TextDecoder();
    if (td.decode(new Uint8Array(buf, 0, 4)) !== 'HULL') return null;
    const hl = dv.getUint32(4, true), head = JSON.parse(td.decode(new Uint8Array(buf, 8, hl)));
    if (head.format !== 'hitess-hull-2') return null;
    let off = 8 + hl;
    const take = (Ctor, n) => { const a = new Ctor(buf, off, n); off += Math.ceil(a.byteLength / 4) * 4; return a; };
    const q = take(Uint16Array, head.verts * 3), quads = take(Uint32Array, head.quads * 4), tris = take(Uint32Array, head.tris * 3);
    const stress = take(Int8Array, head.verts), kind = take(Uint8Array, head.verts);
    const index = new Uint32Array(head.quads * 6 + head.tris * 3);
    let o = 0;
    for (let i = 0; i < quads.length; i += 4) {
      const a = quads[i], b = quads[i + 1], c = quads[i + 2], d = quads[i + 3];
      index[o++] = a; index[o++] = b; index[o++] = c; index[o++] = a; index[o++] = c; index[o++] = d;
    }
    index.set(tris, o);
    return { head, q, index, stress, kind };
  } catch (err) {
    return null;
  }
}

async function start() {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (err) {
    return;                                   // WebGL 이 없으면 정적인 선체 그림(SVG)이 그대로 남는다
  }
  renderer.setClearColor(0x000000, 0);
  renderer.autoClear = false;
  const real = await loadHull();

  // ── 선형: 멤브레인형 LNG 운반선 ────────────────────────────────
  // 가운데가 솟고 양옆이 비스듬한 트렁크 갑판, 구상 선수, 화물 탱크 4개, 선미 거주구(2026-11-30 사용자가 준 사진의 선종).
  const LEN = 10, B = 0.8, D = 1.0, R = 0.22;
  const BOUNDS = { stern: 0.1, engine: 0.24, bow: 0.88, doubleBottom: 0.12 };   // shipZones.js 와 같다
  const TANKS = 4;                             // 화물 탱크 수(LogBook 선박 지도는 5칸으로 그리지만 구역은 같은 '화물창' 하나다)
  const holdEdges = Array.from({ length: TANKS + 1 }, (_, i) => BOUNDS.engine + ((BOUNDS.bow - BOUNDS.engine) * i) / TANKS);
  const TRUNK = { from: 0.262, to: 0.862, ramp: 0.022, height: 0.34, foot: 0.88, top: 0.6 };   // 폭은 그 자리 갑판 반폭에 대한 비
  const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  const lin = (a, b, x) => Math.min(1, Math.max(0, (x - a) / (b - a)));
  const flat = B - R, arc = (R * Math.PI) / 2, side = D - R, GIRTH = flat + arc + side;

  function midSection(s) {                    // 둘레 0(용골) → 1(갑판 끝): [반폭, 높이]
    const g = s * GIRTH;
    if (g <= flat) return [g, 0];
    if (g <= flat + arc) { const a = (g - flat) / R; return [flat + R * Math.sin(a), R - R * Math.cos(a)]; }
    return [B, R + (g - flat - arc)];
  }
  const keelRise = (u) => D * (0.6 * Math.pow(1 - sm(0, 0.2, u), 2) + 0.05 * Math.pow(sm(0.95, 1, u), 2));
  const deckAt = (u) => D * (1 + 0.15 * sm(0.87, 1, u) + 0.025 * (1 - sm(0, 0.12, u)));
  const trunkAt = (u) => TRUNK.height * lin(TRUNK.from, TRUNK.from + TRUNK.ramp, u) * (1 - lin(TRUNK.to - TRUNK.ramp, TRUNK.to, u));
  // 구상 선수: 물 아래(높이 0.25 부근)에서 선수 끝이 앞으로 나오고 옆으로 부푼다. 선체 면 자체를 부풀려 매끈하게 잇는다
  const BULB = { from: 0.87, length: 0.5, radius: 0.17, at: 0.24, spread: 0.19 };
  function hullPoint(u, s) {
    const [z0, y0] = midSection(s);
    const t = y0 / D;
    const bow = Math.pow(sm(0.72 + 0.12 * t, 1, u), 1.3);                 // 위로 갈수록 늦게 좁아진다(플레어)
    const low = sm(0, 0.26 - 0.12 * t, u);
    const stern = low + (1 - low) * 0.66 * t * t;                          // 아래가 먼저 좁아지고 갑판은 넓게 남는다
    const rise = keelRise(u);
    const bell = Math.exp(-Math.pow(Math.abs(t - BULB.at) / BULB.spread, 3));   // 구상 선수가 있는 높이(끝이 뭉툭하게 3제곱)
    const v = lin(BULB.from, 1, u);                                        // 구상 선수 시작 0 → 코끝 1
    const swell = sm(0, 0.55, v) * Math.sqrt(Math.max(0, 1 - Math.pow(Math.max(0, v - 0.55) / 0.45, 2)));   // 코끝에서 둥글게 닫힌다
    return {
      x: (u - 0.5) * LEN + 0.5 * Math.pow(t, 1.3) * sm(0.9, 1, u) + BULB.length * bell * v * v,
      y: rise + t * (deckAt(u) - rise),
      z: z0 * (1 - bow) * stern + BULB.radius * bell * swell * Math.min(1, z0 / (B * 0.25)),
      t,
    };
  }

  const NU = 168, NS = 32;                    // 구상 선수가 각지지 않을 만큼 촘촘하게
  const ACROSS = [-1, -TRUNK.foot, -TRUNK.top, -0.2, 0.2, TRUNK.top, TRUNK.foot, 1];   // 갑판을 가로지르는 꺾임 자리
  const pos = [], aU = [], aT = [], aKind = [], idx = [], edge = [];
  const push = (p, u, t, kind) => { pos.push(p.x, p.y, p.z); aU.push(u); aT.push(t); aKind.push(kind); return pos.length / 3 - 1; };
  const line = (a, b) => edge.push(pos[a * 3], pos[a * 3 + 1], pos[a * 3 + 2], pos[b * 3], pos[b * 3 + 1], pos[b * 3 + 2]);

  for (const sign of [1, -1]) {               // 우현, 좌현 겉판
    const base = pos.length / 3;
    for (let i = 0; i <= NU; i++) for (let j = 0; j <= NS; j++) {
      const u = i / NU, p = hullPoint(u, j / NS);
      push({ x: p.x, y: p.y, z: p.z * sign }, u, p.t, 0);
    }
    for (let i = 0; i < NU; i++) for (let j = 0; j < NS; j++) {
      const a = base + i * (NS + 1) + j, b = a + NS + 1, c = b + 1, d = a + 1;
      if (sign > 0) idx.push(a, b, c, a, c, d); else idx.push(a, c, b, a, d, c);
      line(a, b); line(a, d);
      if (j === NS - 1) line(d, c);
      if (i === NU - 1) line(b, c);
    }
  }
  {                                           // 상갑판과 트렁크 갑판(가운데가 솟은 사다리꼴)
    const base = pos.length / 3, n = ACROSS.length;
    for (let i = 0; i <= NU; i++) for (let k = 0; k < n; k++) {
      const u = i / NU, p = hullPoint(u, 1), f = ACROSS[k], af = Math.abs(f);
      const h = af <= TRUNK.top ? trunkAt(u) : 0;
      push({ x: p.x, y: p.y + h + 0.02 * (1 - f * f), z: p.z * f }, u, 1 + h / D, 2);
    }
    for (let i = 0; i < NU; i++) for (let k = 0; k < n - 1; k++) {
      const a = base + i * n + k, b = a + n, c = b + 1, d = a + 1;
      idx.push(a, c, b, a, d, c);
      line(a, b); line(a, d);
      if (k === n - 2) line(d, c);
    }
  }
  // 상자 하나(요소망이 보이게 나눈다). kind 1 = 거주구와 연돌, 3 = 갑판 위 설비
  function box(x0, x1, y0, y1, hw, nx, ny, nz, kind = 1, zc = 0) {
    const g = new THREE.BoxGeometry(x1 - x0, y1 - y0, hw * 2, nx, ny, nz);
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, zc);
    const p = g.getAttribute('position'), gi = g.getIndex(), base = pos.length / 3;
    for (let i = 0; i < p.count; i++) push({ x: p.getX(i), y: p.getY(i), z: p.getZ(i) }, p.getX(i) / LEN + 0.5, p.getY(i) / D, kind);
    for (let i = 0; i < gi.count; i++) idx.push(base + gi.getX(i));
    const eg = new THREE.EdgesGeometry(g, 1).getAttribute('position');
    for (let i = 0; i < eg.count; i++) edge.push(eg.getX(i), eg.getY(i), eg.getZ(i));
    const z0 = zc - hw, z1 = zc + hw;
    for (let i = 1; i < nx; i++) {                       // 세로 요소 경계
      const x = x0 + ((x1 - x0) * i) / nx;
      edge.push(x, y0, z1, x, y1, z1, x, y0, z0, x, y1, z0, x, y1, z0, x, y1, z1);
    }
    for (let i = 1; i < ny; i++) {
      const y = y0 + ((y1 - y0) * i) / ny;
      edge.push(x0, y, z1, x1, y, z1, x0, y, z0, x1, y, z0, x1, y, z0, x1, y, z1, x0, y, z0, x0, y, z1);
    }
  }
  const ux = (u) => (u - 0.5) * LEN;
  const HOUSE_TOP = D * 1.66, BRIDGE_TOP = D * 1.84, TRUNK_TOP = D + TRUNK.height;
  box(ux(0.112), ux(0.196), deckAt(0.15), HOUSE_TOP, B * 0.66, 5, 4, 4);              // 거주구
  box(ux(0.15), ux(0.19), HOUSE_TOP, BRIDGE_TOP, B * 0.92, 2, 1, 6);                  // 선교와 날개
  box(ux(0.058), ux(0.094), deckAt(0.08), D * 1.72, B * 0.24, 2, 5, 2);               // 연돌
  box(ux(0.285), ux(0.335), TRUNK_TOP, TRUNK_TOP + 0.17, B * 0.2, 3, 1, 2, 3, B * 0.3);   // 화물 기기실
  // 벤트 마스트, 크레인 기둥 같은 기둥류는 그리지 않는다(2026-11-30 사용자 결정: 탱크 위를 깨끗하게)

  // 실제 모델: 길이를 LEN 으로 맞추고(축척 하나) 선미 0 → 선수 1 을 u 로, 높이는 상갑판 = 1 을 t 로 둔다
  let realInfo = null;
  function realHull(h) {
    const [lo, hi] = h.head.bbox_mm, span = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
    const sc = LEN / span[0], n = h.head.verts, deck = h.head.deck_mm, wc = h.head.deflection, m = wc.length;
    const p = new Float32Array(n * 3), u = new Float32Array(n), t = new Float32Array(n), k = new Float32Array(n);
    const s = new Float32Array(n), w = new Float32Array(n);
    // 부재 종류: 파일(0 선체 1 거주구 2 갑판 3 갑판 위 설비) → 셰이더(0 선체 1 갑판과 설비 2 거주구).
    // 정점 값이 면 위에서 이어지므로, 맞닿는 선체와 갑판이 이웃한 숫자여야 경계에 엉뚱한 구역 띠가 생기지 않는다
    const KIND = [0, 2, 1, 1];
    for (let i = 0; i < n; i++) {
      const X = lo[0] + (h.q[3 * i] / 65535) * span[0], Y = lo[1] + (h.q[3 * i + 1] / 65535) * span[1], Z = lo[2] + (h.q[3 * i + 2] / 65535) * span[2];
      const ui = (X - lo[0]) / span[0];
      p[3 * i] = (ui - 0.5) * LEN; p[3 * i + 1] = Z * sc; p[3 * i + 2] = Y * sc;
      u[i] = ui; t[i] = Z / deck; k[i] = KIND[h.kind[i]]; s[i] = h.stress[i] / 127;
      const f = Math.min(m - 1, Math.max(0, ui * m - 0.5)), j = Math.floor(f), g = f - j;   // 처짐 곡선(선체 거더) 보간
      w[i] = wc[j] * (1 - g) + wc[Math.min(m - 1, j + 1)] * g;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(p, 3));
    geo.setAttribute('aU', new THREE.BufferAttribute(u, 1));
    geo.setAttribute('aT', new THREE.BufferAttribute(t, 1));
    geo.setAttribute('aKind', new THREE.BufferAttribute(k, 1));
    geo.setAttribute('aS', new THREE.BufferAttribute(s, 1));
    geo.setAttribute('aW', new THREE.BufferAttribute(w, 1));
    geo.setIndex(new THREE.BufferAttribute(h.index, 1));   // 법선은 넣지 않는다. 조각 셰이더가 면마다 구한다(꺾인 모서리가 뭉개지지 않게)
    realInfo = { deckY: deck * sc, p, u, t, k, index: h.index };
    return geo;
  }
  let hull;
  if (real) hull = realHull(real);
  else {
    hull = new THREE.BufferGeometry();
    hull.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    hull.setAttribute('aU', new THREE.Float32BufferAttribute(aU, 1));
    hull.setAttribute('aT', new THREE.Float32BufferAttribute(aT, 1));
    hull.setAttribute('aKind', new THREE.Float32BufferAttribute(aKind, 1));
    hull.setAttribute('aW', new THREE.Float32BufferAttribute(aU.map((v) => Math.sin(Math.PI * Math.min(1, Math.max(0, v))) - 0.6366), 1));
    hull.setIndex(idx);
    hull.computeVertexNormals();
  }
  const mesh = new THREE.BufferGeometry();
  mesh.setAttribute('position', new THREE.Float32BufferAttribute(edge, 3));

  // ── 중앙 단면의 중립축 ─────────────────────────────────────────
  // 판 두께를 모두 같다고 보면 중립축 높이는 '판 길이로 잰 도심'이다(반쪽만 세어도 같다).
  const TRUNK_TOP_T = 1 + TRUNK.height / D;    // 높이는 aT 와 같은 단위(깊이 D = 1)
  const NEUTRAL_T = (() => {
    const pts = [];
    for (let j = 0; j <= 64; j++) { const [z, y] = midSection(j / 64); pts.push([z, y]); }                 // 선저, 만곡부, 측판
    pts.push([B * TRUNK.foot, D], [B * TRUNK.top, D + TRUNK.height], [0, D + TRUNK.height]);              // 갑판, 트렁크 옆면과 윗면
    let area = 0, moment = 0;
    const add = (a, b) => { const len = Math.hypot(b[0] - a[0], b[1] - a[1]); area += len; moment += len * (a[1] + b[1]) / 2; };
    for (let i = 1; i < pts.length; i++) add(pts[i - 1], pts[i]);
    add([0, BOUNDS.doubleBottom * D], [B * 0.92, BOUNDS.doubleBottom * D]);                               // 내저판
    return moment / area / D;
  })();

  // ── 재료 ───────────────────────────────────────────────────────
  // uMoment = 가운데 굽힘 모멘트(−1 새깅 ~ +1 호깅), uPhase = 파의 위상
  const uBend = { value: 0 }, uMoment = { value: 1 }, uPhase = { value: 0 }, uSel = { value: -1 };
  const uReal = { value: real ? 1 : 0 }, uLoad = { value: 1 }, uAmp = { value: 0.15 };
  const BEND = 'uniform float uBend;\nvec3 bend(vec3 p){float u=clamp(p.x/' + LEN.toFixed(1) + '+.5,0.,1.);p.y+=uBend*(sin(3.14159*u)-.6366);return p;}\n';
  // 선체는 정점마다 처짐 모양(aW)을 들고 있다. 수식 선체는 sin 모양, 실제 모델은 OP2 에서 뽑은 선체 거더 처짐 곡선
  const VERT = 'uniform float uBend;attribute float aU,aT,aKind,aS,aW;varying float vU,vT,vKind,vS;varying vec3 vN,vV,vP,vNo;\n'
    + 'void main(){vU=aU;vT=aT;vKind=aKind;vS=aS;vP=position;vNo=normal;vec3 p=position;p.y+=uBend*aW;'
    + 'vec4 mv=modelViewMatrix*vec4(p,1.);vN=normalMatrix*normal;vV=-mv.xyz;gl_Position=projectionMatrix*mv;}';

  const stressMat = new THREE.ShaderMaterial({
    uniforms: { uBend, uMoment, uReal, uLoad, uNeutral: { value: NEUTRAL_T }, uTop: { value: TRUNK_TOP_T } },
    vertexShader: VERT,
    fragmentShader: 'uniform float uMoment,uNeutral,uTop,uReal,uLoad;varying float vU,vT,vKind,vS;varying vec3 vN,vV,vP,vNo;\n'
      // 실제 모델의 망선: 요소망이 너무 촘촘해 늑골과 수평 간격(약 3.3m)의 격자를 면 위에 그린다
      + 'float grid(float v){float q=v*9.;float f=fract(q);float w=max(fwidth(q),1e-4);return 1.-smoothstep(0.,w*1.3,min(f,1.-f));}\n'
      // 압축(파랑) ← 0(옅은 회색) → 인장(주황, 빨강)
      + 'vec3 ramp(float x){float a=abs(x);vec3 mid=x<0.?vec3(.369,.608,.878):vec3(.953,.651,.353);vec3 far=x<0.?vec3(.106,.310,.659):vec3(.851,.263,.184);'
      + 'return a<.5?mix(vec3(.914,.933,.957),mid,a*2.):mix(mid,far,(a-.5)*2.);}\n'
      // 굽힘 모멘트의 길이 방향 분포(선급 규칙 모양): 선미에서 0.4L 까지 오르고 0.65L 부터 선수로 내린다
      + 'float along(float u){return clamp(min(u/.4,(1.-u)/.35),0.,1.);}\n'
      + 'void main(){float s=uReal>.5?clamp(vS*uLoad,-1.,1.):clamp(uMoment*along(vU)*(vT-uNeutral)/(uTop-uNeutral),-1.,1.);'
      + 'float q=s*6.+uReal*.5;vec3 col=ramp((floor(q)+.5-uReal*.5)/6.);float f=fract(q);float w=max(fwidth(q),1e-4);'
      + 'col*=1.-(1.-smoothstep(0.,w*1.6,min(f,1.-f)))*.26;'
      + 'if(uReal<.5&&((vKind>.5&&vKind<1.5)||vKind>2.5))col=vec3(.21,.33,.5);'          // 수식 선체: 거주구와 갑판 위 설비는 종강도 부재가 아니다
      + 'if(uReal>.5){vec3 no=normalize(cross(dFdx(vP),dFdy(vP)));float up=no.y*no.y;float g=max(grid(vP.x),max(grid(vP.y)*(1.-up),grid(vP.z)*up));col*=1.-g*.2;}'
      + 'vec3 n=uReal>.5?normalize(cross(dFdx(vV),dFdy(vV))):normalize(vN);if(uReal<.5&&!gl_FrontFacing)n=-n;float d=dot(n,normalize(vec3(-.35,.8,.5)))*.5+.5;'
      + 'float fr=pow(1.-abs(dot(n,normalize(vV))),3.);gl_FragColor=vec4(col*(.6+.46*d)+fr*.08,1.);}',
    side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
  });

  const glassMat = new THREE.ShaderMaterial({
    uniforms: { uBend, uSel, uReal },
    vertexShader: VERT,
    fragmentShader: 'uniform float uSel,uReal;varying float vU,vT,vKind;varying vec3 vN,vV;\n'
      + 'float zoneOf(){if(vKind>1.5)return uReal>.5?2.:3.;if(vKind>.5)return uReal>.5?3.:2.;if(vU<.1)return 0.;if(vU<.24)return 1.;if(vU>.88)return 6.;return vT<.12?5.:4.;}\n'
      + 'float rule(float v,float at){float w=max(fwidth(v)*1.4,1e-4);return 1.-smoothstep(0.,w,abs(v-at));}\n'
      + 'void main(){float z=zoneOf();vec3 base=mix(vec3(.184,.322,.533),vec3(.369,.576,.839),mod(z,2.)*.55+(z>3.5?.2:0.));'
      + 'float sel=1.-step(.5,abs(z-uSel));vec3 col=mix(base,vec3(.42,.91,.757),sel*.7);'
      + 'vec3 n=uReal>.5?normalize(cross(dFdx(vV),dFdy(vV))):normalize(vN);if(uReal<.5&&!gl_FrontFacing)n=-n;float fr=pow(1.-abs(dot(n,normalize(vV))),2.);'
      + 'float e=0.;if(vKind<.5){e=max(max(rule(vU,.1),rule(vU,.24)),rule(vU,.88));'
      + 'if(vU>.24&&vU<.88){e=max(e,rule(vT,.12));for(int i=1;i<4;i++)e=max(e,rule(vU,.24+.16*float(i))*.55);}}'
      + 'float a=.13+fr*.5+sel*.16+e*.55;gl_FragColor=vec4(col*(.8+fr*.9)+e*vec3(.55,.72,.95),a);}',
    side: THREE.DoubleSide, transparent: true, depthWrite: false,
  });

  const lineMat = (color, opacity) => new THREE.ShaderMaterial({
    uniforms: { uBend, uColor: { value: new THREE.Color(color) }, uOpacity: { value: opacity } },
    vertexShader: BEND + 'void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(bend(position),1.);}',
    fragmentShader: 'uniform vec3 uColor;uniform float uOpacity;void main(){gl_FragColor=vec4(uColor,uOpacity);}',
    transparent: true, depthWrite: false,
  });
  const fillMat = (color, opacity) => { const m = lineMat(color, opacity); m.side = THREE.DoubleSide; return m; };

  // ── 장면 둘: A = 해석(WorkBench), B = 보관(LogBook) ──────────────
  const sceneA = new THREE.Scene(), sceneB = new THREE.Scene();
  const shipA = new THREE.Group(), shipB = new THREE.Group();
  sceneA.add(shipA); sceneB.add(shipB);
  shipA.add(new THREE.Mesh(hull, stressMat));
  shipB.add(new THREE.Mesh(hull, glassMat));
  if (!real) {                                // 수식 선체만 요소 경계선을 따로 그린다(실제 모델은 셰이더 격자)
    shipA.add(new THREE.LineSegments(mesh, lineMat(0x00183b, 0.36)));
    shipB.add(new THREE.LineSegments(mesh, lineMat(0x98c0f8, 0.09)));
  }
  // 실제 모델의 가로 단면 윤곽: 그 u 를 지나는 삼각형마다 자른 선분(처짐을 따라가게 aW 도 넣는다)
  function sliceReal(u0) {
    const { p, u, index } = realInfo, out = [], wv = [], aw = hull.getAttribute('aW').array;
    for (let f = 0; f < index.length; f += 3) {
      const a = index[f], b = index[f + 1], c = index[f + 2], v = [a, b, c];
      const pts = [];
      for (let e = 0; e < 3; e++) {
        const i = v[e], j = v[(e + 1) % 3], di = u[i] - u0, dj = u[j] - u0;
        if ((di < 0) !== (dj < 0)) {
          const r = di / (di - dj);
          pts.push([p[3 * i] + (p[3 * j] - p[3 * i]) * r, p[3 * i + 1] + (p[3 * j + 1] - p[3 * i + 1]) * r, p[3 * i + 2] + (p[3 * j + 2] - p[3 * i + 2]) * r, aw[i] + (aw[j] - aw[i]) * r]);
        }
      }
      if (pts.length === 2) { out.push(...pts[0].slice(0, 3), ...pts[1].slice(0, 3)); wv.push(pts[0][3], pts[1][3]); }
    }
    return { out, wv };
  }

  if (real) {                                 // 실제 모델: 구역 경계 자리의 단면 윤곽만
    const rim = [], rw = [];
    for (const u of [BOUNDS.stern, ...holdEdges]) { const s = sliceReal(u); rim.push(...s.out); rw.push(...s.wv); }
    const rg = new THREE.BufferGeometry();
    rg.setAttribute('position', new THREE.Float32BufferAttribute(rim, 3));
    rg.setAttribute('aW', new THREE.Float32BufferAttribute(rw, 1));
    shipB.add(new THREE.LineSegments(rg, new THREE.ShaderMaterial({
      uniforms: { uBend },
      vertexShader: 'uniform float uBend;attribute float aW;void main(){vec3 p=position;p.y+=uBend*aW;gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',
      fragmentShader: 'void main(){gl_FragColor=vec4(.863,.933,1.,.55);}',
      transparent: true, depthWrite: false,
    })));
  } else {                                    // 구역을 나누는 가로 격벽과 이중저 안쪽 바닥
    const fill = [], rim = [];
    for (const u of [BOUNDS.stern, ...holdEdges]) {
      const ring = [];
      for (let j = NS; j >= 0; j--) { const p = hullPoint(u, j / NS); ring.push([p.x, p.y, -p.z]); }
      for (let j = 1; j <= NS; j++) { const p = hullPoint(u, j / NS); ring.push([p.x, p.y, p.z]); }
      const top = hullPoint(u, 1), c = [top.x, top.y * 0.55, 0];
      for (let i = 0; i < ring.length; i++) {
        const a = ring[i], b = ring[(i + 1) % ring.length];
        fill.push(...c, ...a, ...b); rim.push(...a, ...b);
      }
    }
    const sInner = (flat + arc + (BOUNDS.doubleBottom * D - R) * 0 + 0.0001) / GIRTH;   // 만곡부 위 끝
    for (let i = Math.round(BOUNDS.engine * NU); i < Math.round(BOUNDS.bow * NU); i++) {
      const a = hullPoint(i / NU, sInner), b = hullPoint((i + 1) / NU, sInner);
      const ya = keelRise(i / NU) + BOUNDS.doubleBottom * D, yb = keelRise((i + 1) / NU) + BOUNDS.doubleBottom * D;
      fill.push(a.x, ya, a.z, b.x, yb, b.z, b.x, yb, -b.z, a.x, ya, a.z, b.x, yb, -b.z, a.x, ya, -a.z);
    }
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(fill, 3));
    const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(rim, 3));
    shipB.add(new THREE.Mesh(fg, fillMat(0x5e93d6, 0.1)));
    shipB.add(new THREE.LineSegments(rg, lineMat(0xdceeff, 0.5)));
  }

  function ground(scene, color, opacity) {    // 바닥 기준 격자와 스테이션 눈금(A.P. 0 → F.P. 20)
    const v = [];
    for (let x = -12; x <= 12; x += 0.5) v.push(x, 0, -6, x, 0, 6);
    for (let z = -6; z <= 6; z += 0.5) v.push(-12, 0, z, 12, 0, z);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    const m = new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uOpacity: { value: opacity } },
      vertexShader: 'varying vec3 vP;void main(){vP=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader: 'uniform vec3 uColor;uniform float uOpacity;varying vec3 vP;void main(){float d=length(vP.xz*vec2(.55,1.));gl_FragColor=vec4(uColor,uOpacity*(1.-smoothstep(1.5,6.2,d)));}',
      transparent: true, depthWrite: false,
    });
    const grid = new THREE.LineSegments(g, m); grid.position.y = -0.06; scene.add(grid);
    const t = [], zr = B + 0.16, x0 = ux(0.03), x1 = ux(0.97);
    t.push(x0, 0, zr, x1, 0, zr);
    for (let i = 0; i <= 20; i++) { const x = x0 + ((x1 - x0) * i) / 20, h = i % 5 === 0 ? 0.2 : 0.09; t.push(x, 0, zr, x, 0, zr + h); }
    const tg = new THREE.BufferGeometry(); tg.setAttribute('position', new THREE.Float32BufferAttribute(t, 3));
    const ruler = new THREE.LineSegments(tg, new THREE.LineBasicMaterial({ color: 0x97a9c2, transparent: true, opacity: 0.55 }));
    ruler.position.y = -0.06; scene.add(ruler);
  }
  ground(sceneA, 0x4a6a97, 0.42);
  ground(sceneB, 0x4a6a97, 0.42);

  // 파형 — 파장이 배 길이와 같은 파가 선수에서 선미로 지나간다. 파정이 가운데 오면 호깅, 파저가 오면 새깅
  const WAVE = { amp: 0.15, level: real ? 0.4 : 0.58 };
  function wave(scene) {
    const v = [];
    for (const z of [B + 0.9, -(B + 0.9)]) for (let i = 0; i < 160; i++) {
      const x0 = -7.5 + (15 * i) / 160, x1 = -7.5 + (15 * (i + 1)) / 160;
      v.push(x0, 0, z, x1, 0, z);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    const m = new THREE.ShaderMaterial({
      uniforms: { uPhase, uAmp },
      vertexShader: 'uniform float uPhase,uAmp;varying float vX;void main(){vX=position.x;vec3 p=position;'
        + 'p.y=' + WAVE.level.toFixed(2) + '+uAmp*cos(6.28318*p.x/' + LEN.toFixed(1) + '+uPhase);gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',
      fragmentShader: 'varying float vX;void main(){gl_FragColor=vec4(.596,.753,.973,.5*(1.-smoothstep(5.2,7.4,abs(vX))));}',
      transparent: true, depthWrite: false,
    });
    scene.add(new THREE.LineSegments(g, m));
  }
  wave(sceneA); wave(sceneB);

  // ── 이름표(HTML) — 3D 자리를 화면 좌표로 옮긴다 ─────────────────
  const anchors = [];
  const station = (n) => new THREE.Vector3(ux(0.03) + ((ux(0.97) - ux(0.03)) * n) / 20, -0.06, B + 0.4);
  const zonePos = {
    '선미부': [0.05, 0.92], '기관실': [0.215, 0.74], '화물창': [0.64, 0.7], '이중저': [0.4, 0.2], '선수부': [0.94, 0.88],
  };
  host.querySelectorAll('[data-anchor]').forEach((el) => {
    const key = el.dataset.anchor;
    let p;
    if (key === 'ap') p = station(0);
    else if (key === 'mid') p = station(10);
    else if (key === 'fp') p = station(20);
    else if (real) p = realAnchor(key);
    else if (key === '거주구') p = new THREE.Vector3(ux(0.13), HOUSE_TOP, B * 0.66);
    else if (key === '상갑판') p = new THREE.Vector3(ux(0.43), TRUNK_TOP + 0.02, B * TRUNK.top * 0.5);
    else if (zonePos[key]) { const h = hullPoint(zonePos[key][0], zonePos[key][1]); p = new THREE.Vector3(h.x, h.y, h.z); }
    if (p) anchors.push({ el, p, zone: el.dataset.zone !== undefined, index: Number(el.dataset.zone) });
  });
  // 실제 모델의 이름표 자리: 카메라 쪽(+z) 겉면에서 그 u, t 에 가장 가까운 정점
  function realAnchor(key) {
    const { p, u, t, k, deckY } = realInfo;
    const pick = (ok, score) => { let best = -1, bs = Infinity; for (let i = 0; i < u.length; i++) if (ok(i)) { const s = score(i); if (s < bs) { bs = s; best = i; } } return best; };
    let i;
    if (key === '거주구') i = pick((j) => k[j] === 2 && p[3 * j + 2] > 0, (j) => Math.abs(t[j] - 1.22) * 4 - p[3 * j + 2]);   // 거주구 옆면 아래쪽(꼭대기는 제목 글과 겹친다)
    else if (key === '상갑판') return new THREE.Vector3(ux(0.43), deckY + 0.02, 0.25);
    else if (zonePos[key]) { const [u0, t0] = zonePos[key]; i = pick((j) => k[j] === 0 && p[3 * j + 2] > 0, (j) => Math.abs(u[j] - u0) * 4 + Math.abs(t[j] - t0) - p[3 * j + 2] * 0.05); }
    return i >= 0 ? new THREE.Vector3(p[3 * i], p[3 * i + 1], p[3 * i + 2]) : null;
  }
  const select = (i) => { uSel.value = i; dirty = true; };
  anchors.filter((a) => a.zone).forEach((a) => {
    a.el.addEventListener('pointerenter', () => select(a.index));
    a.el.addEventListener('pointerleave', () => select(-1));
    a.el.addEventListener('focus', () => select(a.index));
    a.el.addEventListener('blur', () => select(-1));
  });

  // ── 카메라와 이음매 ────────────────────────────────────────────
  const camera = new THREE.PerspectiveCamera(22, 1, 0.1, 100);
  const view = { az: 0.16, el: 0.24, px: 0, py: 0, tx: 0, ty: 0 };
  const stage = canvas.parentElement, lede = host.querySelector('.lede'), bench = host.querySelector('.bench');
  let W = 1, H = 1, dirty = true;
  const band = { top: 0, bottom: 1 };                      // 선체를 둘 세로 띠(제목 아래 ~ 두 프로그램 칸 위), 화면 높이에 대한 비
  function frameCamera() {
    const narrow = W < 760;
    const vt = Math.tan((camera.fov * Math.PI) / 360), hf = Math.atan(vt * camera.aspect);
    const azBase = narrow ? 0.6 : view.az, elBase = narrow ? 0.3 : view.el;
    const fitW = (LEN * (narrow ? 0.58 : 0.62)) / Math.tan(hf);
    const fitH = 3.1 / (2 * vt * Math.max(0.12, band.bottom - band.top));   // 선교 꼭대기부터 뱃머리 아래 눈금까지가 띠 안에 들게
    const dist = Math.max(9, fitW, fitH);
    const az = azBase + view.px * 0.07, el = elBase - view.py * 0.035;
    const centre = 1 - (band.top + band.bottom);           // 띠 가운데의 화면 좌표(-1 아래 ~ 1 위)
    const ty = 0.6 - centre * dist * vt;
    camera.position.set(Math.sin(az) * Math.cos(el) * dist + 0.25, ty + Math.sin(el) * dist, Math.cos(az) * Math.cos(el) * dist);
    camera.lookAt(0.25, ty, 0);
    camera.updateMatrixWorld();
  }
  function resize() {
    const r = stage.getBoundingClientRect();
    W = Math.max(1, Math.round(r.width)); H = Math.max(1, Math.round(r.height));
    band.top = 0; band.bottom = 1;
    if (lede && bench && getComputedStyle(lede).position === 'absolute') {
      const text = lede.querySelector('.wrap') || lede;
      band.top = Math.min(0.7, (text.getBoundingClientRect().bottom - r.top + 8) / H);
      band.bottom = Math.max(band.top + 0.15, (bench.getBoundingClientRect().top - r.top - 4) / H);
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.updateProjectionMatrix();
    dirty = true;
  }
  new ResizeObserver(resize).observe(stage);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(resize);   // 글꼴이 바뀌면 제목 높이가 달라진다

  const seam = host.querySelector('[data-seam]');
  const split = { cur: reduce ? 0.5 : 0.02, user: null, hover: null, drag: false };
  const clamp01 = (v) => Math.min(0.94, Math.max(0.06, v));
  const fixed = Number(new URLSearchParams(location.search).get('split'));   // 점검용: ?split=50 이면 그 자리에서 시작
  if (fixed > 0 && fixed < 100) { split.cur = clamp01(fixed / 100); split.user = split.cur; }
  const setUser = (v) => { split.user = clamp01(v); dirty = true; };
  host.querySelectorAll('[data-side]').forEach((el) => {
    const to = el.dataset.side === 'a' ? 0.72 : 0.28;
    const on = () => { split.hover = to; dirty = true; }, off = () => { split.hover = null; dirty = true; };
    el.addEventListener('pointerenter', on); el.addEventListener('pointerleave', off);
    el.addEventListener('focusin', on); el.addEventListener('focusout', off);
  });
  if (seam) {
    const at = (ev) => setUser((ev.clientX - stage.getBoundingClientRect().left) / W);
    seam.addEventListener('pointerdown', (ev) => { split.drag = true; seam.setPointerCapture(ev.pointerId); at(ev); ev.preventDefault(); });
    seam.addEventListener('pointermove', (ev) => { if (split.drag) at(ev); });
    const end = () => { split.drag = false; };
    seam.addEventListener('pointerup', end); seam.addEventListener('pointercancel', end);
    seam.addEventListener('keydown', (ev) => {
      const now = split.user ?? split.cur;
      const step = { ArrowLeft: -0.04, ArrowRight: 0.04, PageDown: -0.12, PageUp: 0.12 }[ev.key];
      if (step) { setUser(now + step); ev.preventDefault(); }
      else if (ev.key === 'Home') { setUser(0); ev.preventDefault(); }
      else if (ev.key === 'End') { setUser(1); ev.preventDefault(); }
    });
  }
  if (!reduce && matchMedia('(pointer: fine)').matches) {
    host.addEventListener('pointermove', (ev) => {
      const r = stage.getBoundingClientRect();
      view.tx = ((ev.clientX - r.left) / r.width) * 2 - 1; view.ty = ((ev.clientY - r.top) / r.height) * 2 - 1;
    });
    host.addEventListener('pointerleave', () => { view.tx = 0; view.ty = 0; });
  }

  // ── 그리기 ─────────────────────────────────────────────────────
  const v3 = new THREE.Vector3();
  const stateEl = host.querySelector('[data-state]'), stateNote = host.querySelector('[data-state-note]');
  const noteEl = host.querySelector('.note');
  if (real && noteEl) noteEl.textContent = '실제 LNG 운반선 만재 상태 해석(Nastran)의 길이 방향 응력입니다. 처짐은 과장해 그렸습니다. 가운데 선을 끌어 보세요.';
  const asked = new URLSearchParams(location.search).get('phase');           // 점검용: ?phase=180 이면 새깅에서 멈춘다(도 단위)
  const fixedPhase = asked !== null && isFinite(Number(asked)) ? (Number(asked) * Math.PI) / 180 : null;
  let state = '';
  function draw(time) {
    // 가운데 굽힘 모멘트 = 정수 중(호깅 쪽 0.18) + 파랑(호깅 0.82, 새깅은 규칙처럼 조금 더 크게 0.92). 호깅 최대를 1 로 둔다
    const phase = fixedPhase !== null ? fixedPhase : reduce ? (real ? Math.PI : 0) : time * 0.62;
    const c = Math.cos(phase), moment = real ? -(0.775 - 0.225 * c) : 0.18 + (c >= 0 ? 0.82 : 0.92) * c;
    if (real) {                               // 하중 배율 0.55 ~ 1(위상 180도에서 1). 응력과 처짐이 함께 커지고, 파저는 가운데에 머문다
      uLoad.value = -moment; uBend.value = 0.09 * -moment; uPhase.value = Math.PI; uAmp.value = WAVE.amp * -moment;
    } else { uPhase.value = phase; uMoment.value = moment; uBend.value = 0.075 * moment; }
    if (stateEl) {
      const now = moment >= 0 ? 'hog' : 'sag';
      if (now !== state) {
        state = now;
        stateEl.textContent = now === 'hog' ? 'Hogging' : 'Sagging';
        if (stateNote) stateNote.textContent = now === 'hog' ? '갑판 인장, 선저 압축' : '갑판 압축, 선저 인장';
      }
    }
    const pitch = reduce ? 0 : 0.004 * Math.sin(phase + 1.2), heave = reduce ? 0 : 0.015 * Math.sin(phase + 0.4);
    for (const s of [shipA, shipB]) { s.rotation.z = pitch; s.position.y = heave; }
    frameCamera();
    const sx = Math.round(split.cur * W);
    renderer.setScissorTest(false); renderer.clear();
    renderer.setScissorTest(true);
    renderer.setScissor(0, 0, sx, H); renderer.render(sceneA, camera);
    renderer.setScissor(sx, 0, W - sx, H); renderer.render(sceneB, camera);

    host.style.setProperty('--split', (split.cur * 100).toFixed(2) + '%');
    if (seam) seam.setAttribute('aria-valuenow', String(Math.round(split.cur * 100)));
    for (const a of anchors) {
      v3.copy(a.p); if (a.zone) { v3.y += heave; }
      v3.project(camera);
      const x = (v3.x * 0.5 + 0.5) * W, y = (-v3.y * 0.5 + 0.5) * H;
      a.el.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px)';
      const show = a.zone ? x > sx + 14 : y < band.bottom * H - 10;      // 눈금 이름은 아래 프로그램 칸과 겹치면 숨긴다
      a.el.classList.toggle('is-off', !show);
      if (a.zone) a.el.tabIndex = show ? 0 : -1;
    }
  }

  let visible = true, last = 0, started = false;
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) requestAnimationFrame(tick); }, { threshold: 0.02 }).observe(host);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) requestAnimationFrame(tick); });
  let queued = false;
  function tick(now) {
    queued = false;
    if (!visible || document.hidden) return;
    const t = now / 1000, dt = Math.min(0.05, last ? t - last : 0.016); last = t;
    const idle = reduce ? 0.5 : 0.5 + 0.03 * Math.sin(t * 0.33);
    const target = split.drag ? split.user : split.hover ?? split.user ?? idle;
    const k = split.drag || reduce ? 1 : 1 - Math.exp(-dt * 4.2);
    const before = split.cur;
    split.cur += (target - split.cur) * k;
    view.px += (view.tx - view.px) * (1 - Math.exp(-dt * 3)); view.py += (view.ty - view.py) * (1 - Math.exp(-dt * 3));
    if (!reduce || dirty || Math.abs(before - split.cur) > 0.0005) { draw(t); dirty = false; }
    if (!started) { started = true; host.classList.add('gl-on'); }
    if (!queued && (!reduce || dirty || Math.abs(target - split.cur) > 0.0005)) { queued = true; requestAnimationFrame(tick); }
  }
  const wake = () => { if (!queued) { queued = true; requestAnimationFrame(tick); } };
  if (reduce) {                               // 움직임 줄이기: 조작이 있을 때만 다시 그린다
    ['pointerenter', 'pointerleave', 'pointermove', 'pointerdown', 'keydown', 'focusin', 'focusout'].forEach((n) => host.addEventListener(n, wake, true));
    new ResizeObserver(wake).observe(stage);
  }
  resize();
  requestAnimationFrame(tick);
}
