// Hi-TESS 메인 페이지 첫 화면 — 실제 선체 하나를 단면으로 갈라 두 프로그램의 눈으로 보여 준다.
// 왼쪽(선미 쪽) = WorkBench 가 본 선체: 실제 FE 모델(판 요소 전부, 내부 구조 포함)에 OP2 길이 방향 응력을 칠한다.
// 오른쪽(선수 쪽) = LogBook 이 본 선체: 겉면만 유리처럼, 구역 칸과 이름표.
// 가운데 선은 화면을 나누는 선이 아니라 선체를 실제로 자르는 스테이션 평면이다(2026-12-01). 선을 끌면 절단 위치가 움직이고,
// 잘린 자리로 이중 선체, 늑골, 거더, 격벽이 들여다보인다. 그 자리의 횡단면은 오른쪽 위에 2D 도면으로 따로 그린다.
// 모델은 static/hull-lng.bin(변환 backend/scripts/hero_hull.py). 숫자(MPa)는 보이지 않는다.
//   응력과 처짐은 선형 정적 해석이라 하중 배율에 비례하므로, 움직임은 하중이 오르내리는 것으로 그린다(처짐은 과장).
// 파일을 못 받거나 WebGL 이 없으면 아무것도 하지 않는다. 페이지의 정적인 선체 그림(SVG)이 그대로 남는다.
// 구역 경계는 LogBook 선박 지도(frontend/src/lib/shipZones.js)와 같은 값이다.
import * as THREE from './three-0.184.0/three.module.min.js';

const host = document.querySelector('[data-hero]');
const canvas = host && host.querySelector('canvas');
if (host && canvas) start();

// 선체 파일(gzip): 'HULL' + 머리 길이(u32) + JSON 머리 + 위치(u16×3, 상자 안 정규화) + 사각형(u32×4) + 삼각형(u32×3)
// + 응력(i8) + 부재 종류(u8). 배열마다 4바이트 정렬. 사각형과 삼각형은 겉면 요소가 앞에 온다.
// 원래 FE 요소 그대로다. 삼각형 수를 줄이면 거주구가 찢어지고 등고선이 각진다(2026-12-01 첫 판)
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
    if (head.format !== 'hitess-hull-3') return null;
    let off = 8 + hl;
    const take = (Ctor, n) => { const a = new Ctor(buf, off, n); off += Math.ceil(a.byteLength / 4) * 4; return a; };
    const q = take(Uint16Array, head.verts * 3), quads = take(Uint32Array, head.quads * 4), tris = take(Uint32Array, head.tris * 3);
    const stress = take(Int8Array, head.verts), kind = take(Uint8Array, head.verts);
    return { head, q, quads, tris, stress, kind };
  } catch (err) {
    return null;
  }
}

async function start() {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const file = await loadHull();
  if (!file) return;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (err) {
    return;
  }
  renderer.setClearColor(0x000000, 0);
  renderer.autoClear = false;

  const LEN = 10;                              // 배 길이를 10 으로 맞춘다(축척 하나)
  const BOUNDS = { stern: 0.1, engine: 0.24, bow: 0.88, doubleBottom: 0.12 };   // shipZones.js 와 같다
  const TANKS = 4;                             // 화물 탱크 수(LogBook 선박 지도는 5칸으로 그리지만 구역은 같은 '화물창' 하나다)
  const holdEdges = Array.from({ length: TANKS + 1 }, (_, i) => BOUNDS.engine + ((BOUNDS.bow - BOUNDS.engine) * i) / TANKS);
  const ux = (u) => (u - 0.5) * LEN;

  // ── 선체: 선미 0 → 선수 1 을 u, 높이는 갑판 = 1 을 t 로 둔다 ─────
  const head = file.head, n = head.verts;
  const [lo, hi] = head.bbox_mm, span = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
  const sc = LEN / span[0], deck = head.deck_mm, deckY = deck * sc, HALF = (span[1] * sc) / 2;
  const P = new Float32Array(n * 3), U = new Float32Array(n), Tt = new Float32Array(n), K = new Float32Array(n);
  const S = new Float32Array(n), Wd = new Float32Array(n);
  {
    // 부재 종류: 파일(0 선체 1 거주구 2 갑판 3 갑판 위 설비) → 셰이더(0 선체 1 갑판과 설비 2 거주구).
    // 정점 값이 면 위에서 이어지므로, 맞닿는 선체와 갑판이 이웃한 숫자여야 경계에 엉뚱한 구역 띠가 생기지 않는다
    const KIND = [0, 2, 1, 1], wc = head.deflection, m = wc.length, q = file.q;
    for (let i = 0; i < n; i++) {
      const ui = q[3 * i] / 65535, Y = lo[1] + (q[3 * i + 1] / 65535) * span[1], Z = lo[2] + (q[3 * i + 2] / 65535) * span[2];
      P[3 * i] = (ui - 0.5) * LEN; P[3 * i + 1] = Z * sc; P[3 * i + 2] = Y * sc;
      U[i] = ui; Tt[i] = Z / deck; K[i] = KIND[file.kind[i]]; S[i] = file.stress[i] / 127;
      const f = Math.min(m - 1, Math.max(0, ui * m - 0.5)), j = Math.floor(f), g = f - j;   // 선체 거더 처짐 곡선 보간
      Wd[i] = wc[j] * (1 - g) + wc[Math.min(m - 1, j + 1)] * g;
    }
  }
  const QD = file.quads, TR = file.tris, nq = head.quads, nt = head.tris, oq = head.outer_quads, ot = head.outer_tris, ne = nq + nt;
  const corner = (e, k) => (e < nq ? QD[e * 4 + k] : TR[(e - nq) * 3 + k]);     // 요소 번호: 사각형 다음에 삼각형
  const isOuter = (e) => (e < nq ? e < oq : e - nq < ot);
  const xmin = new Float32Array(ne), xmax = new Float32Array(ne);
  let longest = 0;
  for (let e = 0; e < ne; e++) {
    let a = Infinity, b = -Infinity;
    for (let k = 0, m = e < nq ? 4 : 3; k < m; k++) { const x = P[3 * corner(e, k)]; if (x < a) a = x; if (x > b) b = x; }
    xmin[e] = a; xmax[e] = b; if (b - a > longest) longest = b - a;
  }
  // 요소를 스테이션 순서로 늘어놓는다(겉면, 내부 따로). 그릴 때 절단 위치에 맞는 구간만 그린다:
  // 판 요소가 27만 개라 전부 그리면 느리다(2026-12-01 실측 초당 61장 → 35장). 잘려 나간 쪽과 안쪽 깊숙한 내부는 건너뛴다
  const NBK = 1024, bkw = LEN / NBK, bk = (x) => Math.min(NBK - 1, Math.max(0, Math.floor((x + LEN / 2) / bkw)));
  function ordered(want) {
    const off = new Uint32Array(NBK + 1);
    for (let e = 0; e < ne; e++) if (isOuter(e) === want) off[bk(xmin[e]) + 1] += e < nq ? 6 : 3;
    for (let i = 0; i < NBK; i++) off[i + 1] += off[i];
    const idx = new Uint32Array(off[NBK]), at = off.slice(0, NBK);
    for (let e = 0; e < ne; e++) {
      if (isOuter(e) !== want) continue;
      const b = bk(xmin[e]); let o = at[b];
      if (e < nq) { const i = e * 4, p0 = QD[i], p1 = QD[i + 1], p2 = QD[i + 2], p3 = QD[i + 3]; idx[o++] = p0; idx[o++] = p1; idx[o++] = p2; idx[o++] = p0; idx[o++] = p2; idx[o++] = p3; }
      else { const i = (e - nq) * 3; idx[o++] = TR[i]; idx[o++] = TR[i + 1]; idx[o++] = TR[i + 2]; }
      at[b] = o;
    }
    return { idx, off, attr: new THREE.BufferAttribute(idx, 1) };
  }
  const outer = ordered(true), inner = ordered(false), index = outer.idx, OUTER = index.length;
  const SPAN = Math.ceil(longest / bkw) + 1, DEPTH = 2.2;      // 가장 긴 요소가 걸치는 칸 수, 절단면 뒤로 내부를 그리는 깊이
  const attrs = { position: new THREE.BufferAttribute(P, 3), aU: new THREE.BufferAttribute(U, 1), aT: new THREE.BufferAttribute(Tt, 1),
    aKind: new THREE.BufferAttribute(K, 1), aS: new THREE.BufferAttribute(S, 1), aW: new THREE.BufferAttribute(Wd, 1) };
  // 법선은 넣지 않는다(조각 셰이더가 면마다 구한다)
  const makeGeo = (indexAttr) => { const g = new THREE.BufferGeometry(); for (const k in attrs) g.setAttribute(k, attrs[k]); g.setIndex(indexAttr); return g; };
  const geoOut = makeGeo(outer.attr), geoIn = makeGeo(inner.attr), geoGlass = makeGeo(outer.attr);
  function setRanges(x) {
    const b = bk(x), from = bk(x - DEPTH), back = Math.max(0, b - SPAN);
    geoOut.setDrawRange(0, outer.off[b + 1]);
    geoIn.setDrawRange(inner.off[from], inner.off[b + 1] - inner.off[from]);
    geoGlass.setDrawRange(outer.off[back], OUTER - outer.off[back]);
  }
  const outerVert = new Uint8Array(n);
  for (let i = 0; i < OUTER; i++) outerVert[index[i]] = 1;

  // ── 재료 ───────────────────────────────────────────────────────
  // uCut = 절단 스테이션(선체 x), uLoad = 하중 배율, uBend = 처짐 과장
  const uBend = { value: 0 }, uLoad = { value: 1 }, uCut = { value: 0 }, uSel = { value: -1 };
  // 바다(2026-12-01): 흘수는 만재 11.5m 로 가정했다(이 선종의 일반적인 설계 흘수. 실제 값을 알면 DRAFT 만 바꾼다).
  // 파는 파장 = 배 길이, 파저가 배 중앙에 오는 새깅 파형이고 하중 배율과 함께 커진다. 진폭은 배 길이 300m 급의 규칙 파고(약 10.8m) 절반쯤으로 잡았다(이 해석의 파고가 아님)
  const DRAFT = 11500 * sc, WAVE = 0.18;
  const uSea = { value: DRAFT }, uAmp = { value: WAVE }, uTime = { value: 0 };
  const ETA = 'float eta(float x){return -uAmp*cos(6.28318*x/' + LEN.toFixed(1) + ');}\n';
  // 선체에 긋는 흘수선: 그 자리의 수면 높이와 만나는 곳
  const WLINE = '(1.-smoothstep(fwidth(vW.y)*.9,fwidth(vW.y)*2.2+.002,abs(vW.y-uSea-eta(vW.x))))';
  const VERT = 'uniform float uBend;attribute float aU,aT,aKind,aS,aW;varying float vU,vT,vKind,vS;varying vec3 vP,vV,vW;\n'
    + 'void main(){vU=aU;vT=aT;vKind=aKind;vS=aS;vP=position;vec3 p=position;p.y+=uBend*aW;'
    + 'vec4 wp=modelMatrix*vec4(p,1.);vW=wp.xyz;vec4 mv=viewMatrix*wp;vV=-mv.xyz;gl_Position=projectionMatrix*mv;}';
  // uCam = 선체 좌표로 본 카메라 자리, uBox = 절단 위치 단면의 (반폭, 가장 낮은 곳, 가장 높은 곳)
  const uCam = { value: new THREE.Vector3() }, uBox = { value: new THREE.Vector3() };
  const MINT = 'vec3(.42,.91,.757)';
  const stressMat = (inner) => new THREE.ShaderMaterial({
    uniforms: { uBend, uLoad, uCut, uCam, uBox, uSea, uAmp, uInner: { value: inner } },
    vertexShader: VERT,
    fragmentShader: 'uniform float uLoad,uCut,uInner,uSea,uAmp;uniform vec3 uCam,uBox;varying float vS;varying vec3 vP,vV,vW;\n' + ETA
      // 겉면의 망선: 실제 요소는 화면에서 3화소쯤이라, 약 3.3m 간격의 스테이션, 수선, 버톡 선을 면 위에 그린다
      + 'float grid(float v){float q=v*9.;float f=fract(q);float w=max(fwidth(q),1e-4);return 1.-smoothstep(0.,w*1.3,min(f,1.-f));}\n'
      // 압축(파랑) ← 0(옅은 회색) → 인장(주황, 빨강)
      + 'vec3 ramp(float x){float a=abs(x);vec3 mid=x<0.?vec3(.369,.608,.878):vec3(.953,.651,.353);vec3 far=x<0.?vec3(.106,.310,.659):vec3(.851,.263,.184);'
      + 'return a<.5?mix(vec3(.914,.933,.957),mid,a*2.):mix(mid,far,(a-.5)*2.);}\n'
      + 'void main(){float d=uCut-vP.x;if(d<0.)discard;'
      // 색 단계는 0 을 가운데로(응력이 0 근처인 거주구와 늑골이 부호에 따라 두 색으로 얼룩지지 않게)
      + 'float q=clamp(vS*uLoad,-1.,1.)*6.+.5;vec3 col=ramp(floor(q)/6.);float f=fract(q);float w=max(fwidth(q),1e-4);'
      + 'col*=1.-(1.-smoothstep(0.,w*1.6,min(f,1.-f)))*.26;'
      + 'if(uInner<.5){vec3 no=normalize(cross(dFdx(vP),dFdy(vP)));float up=no.y*no.y;col*=1.-max(grid(vP.x),max(grid(vP.y)*(1.-up),grid(vP.z)*up))*.2;}'
      + 'vec3 n=normalize(cross(dFdx(vV),dFdy(vV)));float l=dot(n,normalize(vec3(-.35,.8,.5)))*.5+.5;'
      + 'float fr=pow(1.-abs(dot(n,normalize(vV))),3.);col=col*(.6+.46*l)+fr*.08;'
      // 내부 구조는 절단면에서 멀수록 어둡게 가라앉힌다(깊이감, 안쪽이 어지럽지 않게)
      // 절단면의 열린 자리를 통해 보이는 면만 깊을수록 가라앉힌다(내부는 깊이 ' + DEPTH + ' 까지만 그린다).
      // 판정: 카메라에서 이 점으로 가는 시선이 절단 평면을 선체 단면 안에서 지나는가. 창이나 갑판 개구부로 보이는 면은
      // 건드리지 않는다(2026-12-01: 그것까지 가라앉혔더니 거주구 창과 연돌 사이가 검은 구멍처럼 보였다)
      + 'vec3 Q=uCam+(vP-uCam)*((uCut-uCam.x)/(vP.x-uCam.x));'
      + 'float thru=step(abs(Q.z),uBox.x)*step(uBox.y,Q.y)*step(Q.y,uBox.z);'
      + 'col=mix(col,mix(vec3(0.,.07,.19),col,(.25+.75*exp(-d*1.6))*(1.-smoothstep(1.5,' + DEPTH.toFixed(1) + ',d))),thru);'
      + 'if(uInner<.5){float sub=smoothstep(0.,.02,uSea+eta(vW.x)-vW.y);col=mix(col,col*vec3(.74,.84,.96),sub*.55);col=mix(col,vec3(.93,.98,1.),' + WLINE + '*.95);}'
      // 잘린 자리는 민트로 빛난다
      + 'float cw=max(fwidth(vP.x)*1.7,.007);col=mix(col,' + MINT + ',(1.-smoothstep(0.,cw,d))*.9);'
      + 'gl_FragColor=vec4(col,1.);}',
    side: THREE.DoubleSide,
  });

  const glassMat = new THREE.ShaderMaterial({
    uniforms: { uBend, uSel, uCut, uSea, uAmp },
    vertexShader: VERT,
    fragmentShader: 'uniform float uSel,uCut,uSea,uAmp;varying float vU,vT,vKind;varying vec3 vP,vV,vW;\n' + ETA
      + 'float zoneOf(){if(vKind>1.5)return 2.;if(vKind>.5)return 3.;if(vU<.1)return 0.;if(vU<.24)return 1.;if(vU>.88)return 6.;return vT<.12?5.:4.;}\n'
      + 'float rule(float v,float at){float w=max(fwidth(v)*1.4,1e-4);return 1.-smoothstep(0.,w,abs(v-at));}\n'
      + 'void main(){float d=vP.x-uCut;if(d<0.)discard;'
      + 'float z=zoneOf();vec3 base=mix(vec3(.184,.322,.533),vec3(.369,.576,.839),mod(z,2.)*.55+(z>3.5?.2:0.));'
      + 'float sel=1.-step(.5,abs(z-uSel));vec3 col=mix(base,' + MINT + ',sel*.7);'
      + 'vec3 n=normalize(cross(dFdx(vV),dFdy(vV)));float fr=pow(1.-abs(dot(n,normalize(vV))),2.);'
      + 'float e=0.;if(vKind<.5){e=max(max(rule(vU,.1),rule(vU,.24)),rule(vU,.88));'
      + 'if(vU>.24&&vU<.88){e=max(e,rule(vT,.12));for(int i=1;i<4;i++)e=max(e,rule(vU,.24+.16*float(i))*.55);}}'
      + 'float cw=max(fwidth(vP.x)*1.7,.007);float g=1.-smoothstep(0.,cw,d);'
      + 'float wl=' + WLINE + ';'
      + 'float a=.13+fr*.5+sel*.16+e*.55;gl_FragColor=vec4(mix(col*(.8+fr*.9)+e*vec3(.55,.72,.95)+wl*vec3(.5,.6,.7),' + MINT + ',g),max(max(a,wl*.7),g*.9));}',
    side: THREE.DoubleSide, transparent: true, depthWrite: false,
  });

  // ── 장면: A = 해석(절단면 뒤, 불투명), B = 보관(절단면 앞, 유리) ──
  const sceneA = new THREE.Scene(), sceneB = new THREE.Scene();
  const shipA = new THREE.Group(), shipB = new THREE.Group();
  sceneA.add(shipA); sceneB.add(shipB);
  const skin = new THREE.Mesh(geoOut, stressMat(0)), guts = new THREE.Mesh(geoIn, stressMat(1)), glass = new THREE.Mesh(geoGlass, glassMat);
  for (const m of [skin, guts, glass]) m.frustumCulled = false;   // 경계 상자를 구하지 않는다(정점이 30만 개)
  skin.renderOrder = 0; guts.renderOrder = 1;                      // 겉판을 먼저 그려 가려진 내부 화소를 일찍 버린다
  shipA.add(skin, guts); shipB.add(glass);

  {                                           // 보관 쪽: 구역을 나누는 자리의 실제 단면 윤곽(처짐을 따라가게 aW 도 넣는다)
    const rim = [], rw = [];
    for (const u0 of [BOUNDS.stern, ...holdEdges]) {
      for (let f = 0; f < OUTER; f += 3) {
        const v = [index[f], index[f + 1], index[f + 2]], pts = [];
        for (let e = 0; e < 3; e++) {
          const i = v[e], j = v[(e + 1) % 3], di = U[i] - u0, dj = U[j] - u0;
          if ((di < 0) !== (dj < 0)) {
            const r = di / (di - dj);
            pts.push(P[3 * i] + (P[3 * j] - P[3 * i]) * r, P[3 * i + 1] + (P[3 * j + 1] - P[3 * i + 1]) * r, P[3 * i + 2] + (P[3 * j + 2] - P[3 * i + 2]) * r, Wd[i] + (Wd[j] - Wd[i]) * r);
          }
        }
        if (pts.length === 8) { rim.push(pts[0], pts[1], pts[2], pts[4], pts[5], pts[6]); rw.push(pts[3], pts[7]); }
      }
    }
    const rg = new THREE.BufferGeometry();
    rg.setAttribute('position', new THREE.Float32BufferAttribute(rim, 3));
    rg.setAttribute('aW', new THREE.Float32BufferAttribute(rw, 1));
    const lines = new THREE.LineSegments(rg, new THREE.ShaderMaterial({
      uniforms: { uBend, uCut },
      vertexShader: 'uniform float uBend;attribute float aW;varying float vX;void main(){vX=position.x;vec3 p=position;p.y+=uBend*aW;gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',
      fragmentShader: 'uniform float uCut;varying float vX;void main(){if(vX<uCut)discard;gl_FragColor=vec4(.863,.933,1.,.55);}',
      transparent: true, depthWrite: false,
    }));
    lines.frustumCulled = false;
    shipB.add(lines);
  }

  {                                           // 바다: 흘수 높이의 수면과 파형. 도면처럼 그린다(반투명한 면과 격자 선, 물보라나 반사는 없다)
    // 수면이 선체 안쪽으로 들어오지 않게 스테이션마다 수선 반폭을 구해 둔다(그 안쪽의 수면은 그리지 않는다)
    const NW = 96, wl = new Float32Array(NW);
    for (let i = 0; i < n; i++) {
      if (!outerVert[i]) continue;
      const yw = DRAFT - WAVE * 0.775 * Math.cos(2 * Math.PI * (U[i] - 0.5));
      if (Math.abs(P[3 * i + 1] - yw) > 0.03) continue;
      const b = Math.min(NW - 1, Math.floor(U[i] * NW)), z = Math.abs(P[3 * i + 2]);
      if (z > wl[b]) wl[b] = z;
    }
    for (let b = 1; b < NW - 1; b++) if (!wl[b] && wl[b - 1] && wl[b + 1]) wl[b] = (wl[b - 1] + wl[b + 1]) / 2;
    const water = new THREE.Mesh(new THREE.PlaneGeometry(26, 14, 320, 1), new THREE.ShaderMaterial({
      uniforms: { uSea, uAmp, uTime, uWl: { value: wl } },
      vertexShader: 'uniform float uSea,uAmp,uTime;varying vec3 vP;\n' + ETA
        + 'void main(){vec3 p=vec3(position.x,0.,-position.y);p.y=uSea+eta(p.x)+.01*sin(p.x*2.3+p.z*.7-uTime*1.1);vP=p;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);}',
      fragmentShader: 'uniform float uSea,uAmp,uTime;uniform float uWl[' + NW + '];varying vec3 vP;\n'
        + 'float rule(float v){float f=fract(v);float w=max(fwidth(v),1e-4);return 1.-smoothstep(0.,w*1.2,min(f,1.-f));}\n'
        + 'void main(){float u=vP.x/' + LEN.toFixed(1) + '+.5;'
        + 'if(u>0.&&u<1.){float f=u*' + (NW - 1) + '.;int i=int(floor(f));if(abs(vP.z)<mix(uWl[i],uWl[min(i+1,' + (NW - 1) + ')],fract(f))-.012)discard;}'
        + 'float fade=1.-smoothstep(1.2,4.8,length(vP.xz*vec2(.52,1.)));'
        // 격자는 선수에서 선미로 흘러간다(배가 나아가는 느낌, 약 19노트). 파형은 배와 함께 간다
        + 'float g=max(rule((vP.x+uTime*.33)*2.),rule(vP.z*2.));'
        + 'float crest=clamp((vP.y-uSea)/max(uAmp,.01)*.5+.5,0.,1.);'
        + 'vec3 col=mix(vec3(.09,.24,.48),vec3(.27,.49,.80),crest*.65);'
        + 'gl_FragColor=vec4(col+g*vec3(.25,.36,.46),(.07+crest*.1+g*.3)*fade);}',
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
    }));
    water.frustumCulled = false; water.renderOrder = 3;
    sceneB.add(water);
    // 스테이션 눈금(A.P. 0 → F.P. 20)은 기선 높이에 둔다. 물 아래로 비쳐 보인다
    const t = [], zr = HALF + 0.16, x0 = ux(0.03), x1 = ux(0.97);
    t.push(x0, 0, zr, x1, 0, zr);
    for (let i = 0; i <= 20; i++) { const x = x0 + ((x1 - x0) * i) / 20, h = i % 5 === 0 ? 0.2 : 0.09; t.push(x, 0, zr, x, 0, zr + h); }
    const tg = new THREE.BufferGeometry(); tg.setAttribute('position', new THREE.Float32BufferAttribute(t, 3));
    const ruler = new THREE.LineSegments(tg, new THREE.LineBasicMaterial({ color: 0x97a9c2, transparent: true, opacity: 0.55 }));
    ruler.position.y = -0.06; sceneA.add(ruler);
  }

  // ── 횡단면 도면(2D) ────────────────────────────────────────────
  // 절단 스테이션을 지나는 판 요소를 잘라 선분으로 그린다(종통 부재는 응력 색). 바로 뒤의 늑골이나 격벽은 옅은 면으로 비친다.
  const sect = (() => {
    const box = host.querySelector('[data-sect]'), cv = box && box.querySelector('canvas'), label = box && box.querySelector('[data-sect-x]');
    if (!cv) return null;
    const NB = 512, bw = LEN / NB, count = new Uint32Array(NB + 1);     // 칸마다 그 칸에 걸치는 요소 목록
    const bucket = (x) => Math.min(NB - 1, Math.max(0, Math.floor((x + LEN / 2) / bw)));
    for (let e = 0; e < ne; e++) for (let i = bucket(xmin[e]), j = bucket(xmax[e]); i <= j; i++) count[i + 1]++;
    for (let i = 0; i < NB; i++) count[i + 1] += count[i];
    const list = new Uint32Array(count[NB]), fill = count.slice(0, NB);
    for (let e = 0; e < ne; e++) for (let i = bucket(xmin[e]), j = bucket(xmax[e]); i <= j; i++) list[fill[i]++] = e;
    const FLAT = 2e-4, SLAB = 3400 * sc;        // 스테이션 평면에 누운 요소(늑골, 격벽) 판정, 절단면 뒤로 비쳐 보는 거리
    const ctx = cv.getContext('2d');
    const BAND = [];
    for (let i = -6; i <= 6; i++) {
      const x = i / 6, a = Math.abs(x), mid = x < 0 ? [0.369, 0.608, 0.878] : [0.953, 0.651, 0.353], far = x < 0 ? [0.106, 0.31, 0.659] : [0.851, 0.263, 0.184];
      const c = a < 0.5 ? [0.914, 0.933, 0.957].map((v, k) => v + (mid[k] - v) * a * 2) : mid.map((v, k) => v + (far[k] - v) * (a - 0.5) * 2);
      BAND.push('rgb(' + c.map((v) => Math.round(v * 255)).join(',') + ')');
    }
    const ext = [0, 0, 0];                      // 이 단면의 범위: 반폭, 가장 낮은 곳, 가장 높은 곳
    let segs = new Float32Array(0), ns = 0, polys = [], at = NaN, top = deckY * 1.07, need = 0;   // top = 도면에 담는 높이, need = 이 단면의 가장 높은 곳
    function cut(x) {
      if (Math.abs(x - at) < 1e-4) return;
      at = x; ns = 0; polys = []; stale = true;
      const b = bucket(x), room = (count[b + 1] - count[b]) * 6;
      if (segs.length < room) segs = new Float32Array(room * 2);
      for (let i = count[b]; i < count[b + 1]; i++) {
        const e = list[i];
        if (x < xmin[e] || x > xmax[e] || xmax[e] - xmin[e] < FLAT) continue;
        const m = e < nq ? 4 : 3; let got = 0;
        for (let k = 0; k < m && got < 2; k++) {
          const va = corner(e, k), vb = corner(e, (k + 1) % m), da = P[3 * va] - x, db = P[3 * vb] - x;
          if ((da < 0) === (db < 0)) continue;
          const r = da / (da - db);
          segs[ns++] = P[3 * va + 2] + (P[3 * vb + 2] - P[3 * va + 2]) * r;
          segs[ns++] = P[3 * va + 1] + (P[3 * vb + 1] - P[3 * va + 1]) * r;
          segs[ns++] = S[va] + (S[vb] - S[va]) * r; got++;
        }
        if (got === 1) ns -= 3;
      }
      let near = -Infinity; const flat = [];      // 절단면 바로 뒤에 누운 요소 가운데 가장 가까운 한 겹
      for (let bb = Math.max(0, bucket(x - SLAB)); bb <= b; bb++) for (let i = count[bb]; i < count[bb + 1]; i++) {
        const e = list[i];
        if (xmax[e] - xmin[e] >= FLAT || xmax[e] > x || xmax[e] < x - SLAB || bucket(xmin[e]) !== bb) continue;
        flat.push(e); if (xmax[e] > near) near = xmax[e];
      }
      for (const e of flat) {
        if (near - xmax[e] > 0.008) continue;
        const m = e < nq ? 4 : 3, pg = new Float32Array(m * 2);
        for (let k = 0; k < m; k++) { const v = corner(e, k); pg[2 * k] = P[3 * v + 2]; pg[2 * k + 1] = P[3 * v + 1]; }
        polys.push(pg);
      }
      need = 0; ext[0] = 0; ext[1] = Infinity;
      for (let i = 0; i < ns; i += 3) { const z = Math.abs(segs[i]), y = segs[i + 1]; if (z > ext[0]) ext[0] = z; if (y < ext[1]) ext[1] = y; if (y > need) need = y; }
      for (const pg of polys) for (let i = 1; i < pg.length; i += 2) if (pg[i] > need) need = pg[i];
      ext[2] = ns ? need : -Infinity;
      const X = lo[0] + ((x + LEN / 2) / LEN) * span[0];
      if (label) label.textContent = ns || polys.length ? 'A.P. ' + (X >= 0 ? '+' : '−') + Math.abs(X / 1000).toFixed(1) + ' m' : '';   // 선체 밖이면 비운다
    }
    // 바탕(기준선과 비쳐 보이는 늑골)은 절단 위치나 크기가 바뀔 때만 다시 그려 둔다. 매 장마다 그리면 느리다
    // (늑골 한 겹이 요소 수천 개다. 2026-12-01 실측: 매번 칠하면 초당 60장 → 18장)
    const base = document.createElement('canvas'), bctx = base.getContext('2d');
    let stale = true, fit = null, shown = -1, skipped = 0;
    function paintBase(w, h, dpr) {
      base.width = w; base.height = h;
      const pad = 10 * dpr, k = Math.min((w - 2 * pad) / (2 * HALF), (h - 2 * pad) / top);
      const X = (z) => w / 2 + z * k, Y = (y) => h - pad - y * k;
      fit = { X, Y };
      const g = bctx;
      g.lineWidth = dpr; g.strokeStyle = 'rgba(74,106,151,.9)';              // 기준선(B.L.)과 중심선(C.L.)
      g.beginPath(); g.moveTo(X(-HALF) - pad * 0.6, Y(0)); g.lineTo(X(HALF) + pad * 0.6, Y(0)); g.stroke();
      g.setLineDash([7 * dpr, 3 * dpr, 1.5 * dpr, 3 * dpr]); g.beginPath(); g.moveTo(X(0), Y(0) + pad * 0.6); g.lineTo(X(0), Y(top)); g.stroke(); g.setLineDash([]);
      g.font = Math.round(10 * dpr) + 'px "JetBrains Mono",ui-monospace,monospace'; g.fillStyle = 'rgba(151,169,194,.95)';
      g.textAlign = 'left'; g.textBaseline = 'top'; g.fillText('C.L.', X(0) + 4 * dpr, Y(top));
      g.textAlign = 'right'; g.fillText('B.L.', X(-HALF) - 3 * dpr, Y(0) - 11 * dpr);
      g.fillStyle = 'rgba(152,192,248,.13)';
      for (const pg of polys) {               // 하나씩 칠한다(수천 개를 한 경로로 묶으면 훨씬 느리다)
        g.beginPath(); g.moveTo(X(pg[0]), Y(pg[1])); for (let i = 2; i < pg.length; i += 2) g.lineTo(X(pg[i]), Y(pg[i + 1])); g.closePath(); g.fill();
      }
    }
    function draw(load) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
      if (!w || !h) return;
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; stale = true; }
      // 거주구나 갑판 위 설비를 지나는 단면은 더 높다. 잘리지 않게 담는 높이를 부드럽게 맞춘다
      const fitTo = Math.max(deckY * 1.07, need * 1.05);
      if (Math.abs(fitTo - top) > 0.003) { top += (fitTo - top) * 0.3; stale = true; }
      // 색은 하중을 따라 천천히 바뀐다. 하중이 조금 바뀔 때마다만 다시 그리고, 끄는 동안에는 두 장에 한 번 그린다
      if (!stale && Math.abs(load - shown) < 0.012) return;
      if (stale && skipped < 1 && shown >= 0) { skipped++; return; }
      skipped = 0; shown = load;
      if (stale) { paintBase(w, h, dpr); stale = false; }
      ctx.clearRect(0, 0, w, h); ctx.drawImage(base, 0, 0);
      const { X, Y } = fit;
      if (ns) {                               // 수선(W.L.): 이 스테이션의 수면 높이
        const yw = Y(DRAFT - WAVE * load * Math.cos((2 * Math.PI * at) / LEN)), x0 = X(-HALF) - 8 * dpr, x1 = X(HALF) + 8 * dpr;
        ctx.lineWidth = dpr; ctx.strokeStyle = 'rgba(120,170,235,.7)'; ctx.setLineDash([4 * dpr, 3 * dpr]);
        ctx.beginPath(); ctx.moveTo(x0, yw); ctx.lineTo(x1, yw); ctx.stroke(); ctx.setLineDash([]);
        ctx.font = Math.round(10 * dpr) + 'px "JetBrains Mono",ui-monospace,monospace'; ctx.fillStyle = 'rgba(151,169,194,.95)';
        ctx.textAlign = 'right'; ctx.textBaseline = 'bottom'; ctx.fillText('W.L.', x0 + 5 * dpr, yw - 2 * dpr);
      }
      ctx.lineWidth = 1.35 * dpr;
      for (let band = 0; band <= 12; band++) {
        ctx.beginPath(); let any = false;
        for (let i = 0; i < ns; i += 6) {
          const s = Math.min(1, Math.max(-1, ((segs[i + 2] + segs[i + 5]) / 2) * load));
          if (Math.floor(s * 6 + 0.5) + 6 !== band) continue;
          ctx.moveTo(X(segs[i]), Y(segs[i + 1])); ctx.lineTo(X(segs[i + 3]), Y(segs[i + 4])); any = true;
        }
        if (any) { ctx.strokeStyle = BAND[band]; ctx.stroke(); }
      }
    }
    return { cut, draw, ext };
  })();

  // ── 이름표(HTML) — 3D 자리를 화면 좌표로 옮긴다 ─────────────────
  const anchors = [];
  const station = (i) => new THREE.Vector3(ux(0.03) + ((ux(0.97) - ux(0.03)) * i) / 20, -0.06, HALF + 0.4);
  const zonePos = { '선미부': [0.05, 0.74], '기관실': [0.19, 0.5], '화물창': [0.64, 0.52], '이중저': [0.4, 0.06], '선수부': [0.94, 0.7] };
  // 카메라 쪽(+z) 겉면에서 그 u, t 에 가장 가까운 정점
  function anchorOf(key) {
    const pick = (ok, score) => { let best = -1, bs = Infinity; for (let i = 0; i < n; i++) if (outerVert[i] && ok(i)) { const s = score(i); if (s < bs) { bs = s; best = i; } } return best; };
    let i = -1;
    if (key === '거주구') i = pick((j) => K[j] === 2 && P[3 * j + 2] > 0, (j) => Math.abs(Tt[j] - 1.22) * 4 - P[3 * j + 2]);
    else if (key === '상갑판') return { p: new THREE.Vector3(ux(0.43), deckY + 0.02, 0.25), u: 0.43 };
    else if (zonePos[key]) { const [u0, t0] = zonePos[key]; i = pick((j) => K[j] === 0 && P[3 * j + 2] > 0, (j) => Math.abs(U[j] - u0) * 4 + Math.abs(Tt[j] - t0) - P[3 * j + 2] * 0.05); }
    return i >= 0 ? { p: new THREE.Vector3(P[3 * i], P[3 * i + 1], P[3 * i + 2]), u: U[i] } : null;
  }
  host.querySelectorAll('[data-anchor]').forEach((el) => {
    const key = el.dataset.anchor;
    const a = key === 'ap' ? { p: station(0) } : key === 'mid' ? { p: station(10) } : key === 'fp' ? { p: station(20) } : anchorOf(key);
    if (a) anchors.push({ el, p: a.p, u: a.u, zone: el.dataset.zone !== undefined, index: Number(el.dataset.zone) });
  });
  const select = (i) => { uSel.value = i; dirty = true; };
  anchors.filter((a) => a.zone).forEach((a) => {
    a.el.addEventListener('pointerenter', () => select(a.index));
    a.el.addEventListener('pointerleave', () => select(-1));
    a.el.addEventListener('focus', () => select(a.index));
    a.el.addEventListener('blur', () => select(-1));
  });

  // ── 카메라와 절단면 ────────────────────────────────────────────
  // 뱃머리 쪽에서 비스듬히 본다. 선미 쪽 반쪽의 잘린 면이 카메라를 향해, 안이 들여다보인다
  const query = new URLSearchParams(location.search), num = (k, d) => (query.get(k) !== null && isFinite(Number(query.get(k))) ? Number(query.get(k)) : d);
  const camera = new THREE.PerspectiveCamera(22, 1, 0.1, 100);
  const view = { az: 0.46, el: 0.25, px: 0, py: 0, tx: 0, ty: 0 };
  const stage = canvas.parentElement, lede = host.querySelector('.lede'), bench = host.querySelector('.bench');
  let W = 1, H = 1, dirty = true;
  const band = { top: 0, bottom: 1 };                      // 선체를 둘 세로 띠(제목 아래 ~ 두 프로그램 칸 위), 화면 높이에 대한 비
  function frameCamera() {
    const narrow = W < 760;
    const vt = Math.tan((camera.fov * Math.PI) / 360), hf = Math.atan(vt * camera.aspect);
    const azBase = narrow ? 0.6 : view.az, elBase = narrow ? 0.3 : view.el;
    const fitW = (LEN * (narrow ? 0.58 : 0.5)) / Math.tan(hf);
    const fitH = 2.95 / (2 * vt * Math.max(0.12, band.bottom - band.top));   // 선교 꼭대기부터 뱃머리 아래 눈금까지가 띠 안에 들게(제목 글과 겹치지 않게)
    const dist = Math.max(9, fitW, fitH);
    const az = azBase + view.px * 0.07, el = elBase - view.py * 0.035;
    const centre = 1 - (band.top + band.bottom);           // 띠 가운데의 화면 좌표(-1 아래 ~ 1 위)
    const ty = 0.78 - centre * dist * vt, cx = 0.25;
    camera.position.set(Math.sin(az) * Math.cos(el) * dist + cx, ty + Math.sin(el) * dist, Math.cos(az) * Math.cos(el) * dist);
    camera.lookAt(cx, ty, 0);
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

  const v3 = new THREE.Vector3();
  // 화면 가로 자리(0~1) → 그 자리에 선체 중심선이 보이는 스테이션 u. 가운데 선(HTML)과 절단면을 맞춘다
  function stationAt(frac) {
    let a = -0.04, b = 1.04;
    for (let i = 0; i < 20; i++) { const m = (a + b) / 2; v3.set(ux(m), deckY * 0.45, 0).project(camera); if (v3.x * 0.5 + 0.5 < frac) a = m; else b = m; }
    return (a + b) / 2;
  }

  const seam = host.querySelector('[data-seam]');
  const split = { cur: reduce ? 0.5 : 0.04, user: null, hover: null, drag: false };
  const clamp01 = (v) => Math.min(0.94, Math.max(0.06, v));
  const fixed = num('split', 0);                           // 점검용: ?split=50 이면 그 자리에서 시작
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
      const step = { ArrowLeft: -0.02, ArrowRight: 0.02, PageDown: -0.1, PageUp: 0.1 }[ev.key];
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
  // 이 해석의 하중 경우는 둘 다 새깅이다. 상태 글자는 한 번만 적는다
  const stateEl = host.querySelector('[data-state]'), stateNote = host.querySelector('[data-state-note]');
  if (stateEl) stateEl.textContent = 'Sagging';
  if (stateNote) stateNote.textContent = '파저가 중앙, 갑판 압축';
  const fixedPhase = query.get('phase') !== null ? (num('phase', 0) * Math.PI) / 180 : null;   // 점검용: ?phase=180 이면 하중 최대에서 멈춘다
  function draw(time) {
    // 하중 배율 0.55 ~ 1(위상 180도에서 1). 응력과 처짐이 함께 커진다
    const phase = fixedPhase !== null ? fixedPhase : reduce ? Math.PI : time * 0.62;
    const load = 0.775 - 0.225 * Math.cos(phase);
    uLoad.value = load; uBend.value = 0.09 * load; uAmp.value = WAVE * load; uTime.value = reduce ? 0 : time;
    const pitch = reduce ? 0 : 0.004 * Math.sin(phase + 1.2), heave = reduce ? 0 : 0.015 * Math.sin(phase + 0.4);
    for (const s of [shipA, shipB]) { s.rotation.z = pitch; s.position.y = heave; }
    frameCamera();
    const cutU = stationAt(split.cur);
    uCut.value = ux(cutU);
    setRanges(uCut.value);
    if (sect) { sect.cut(uCut.value); const bx = sect.ext; if (isFinite(bx[1]) && isFinite(bx[2])) uBox.value.set(bx[0], bx[1] - 0.01, bx[2] + 0.01); else uBox.value.set(0, 1, -1); }
    shipA.updateMatrixWorld(); shipA.worldToLocal(uCam.value.copy(camera.position));
    renderer.clear();
    renderer.render(sceneA, camera);
    renderer.render(sceneB, camera);                        // 깊이는 지우지 않는다(유리가 불투명한 반쪽 뒤로 가려지게)
    if (sect) sect.draw(load);

    host.style.setProperty('--split', (split.cur * 100).toFixed(2) + '%');
    if (seam) { seam.setAttribute('aria-valuenow', String(Math.round(split.cur * 100))); seam.setAttribute('aria-valuetext', '선미에서 ' + Math.round(Math.min(1, Math.max(0, cutU)) * 100) + '% 자리의 단면'); }
    for (const a of anchors) {
      v3.copy(a.p); if (a.zone) { v3.y += heave; }
      v3.project(camera);
      const x = (v3.x * 0.5 + 0.5) * W, y = (-v3.y * 0.5 + 0.5) * H;
      a.el.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px)';
      const show = a.zone ? a.u > cutU + 0.012 : y < band.bottom * H - 10;   // 구역 이름표는 유리 쪽(절단면 앞)에서만, 눈금 이름은 아래 칸과 겹치면 숨긴다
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
    const idle = reduce ? 0.5 : 0.5 + 0.035 * Math.sin(t * 0.33);     // 가만히 두면 절단면이 천천히 오가며 단면이 바뀐다
    const target = split.drag ? split.user : split.hover ?? split.user ?? idle;
    const k = split.drag || reduce ? 1 : 1 - Math.exp(-dt * (split.user === null && split.hover === null ? 2.2 : 4.2));   // 처음 열릴 때는 천천히 훑는다
    const before = split.cur;
    split.cur += (target - split.cur) * k;
    view.px += (view.tx - view.px) * (1 - Math.exp(-dt * 3)); view.py += (view.ty - view.py) * (1 - Math.exp(-dt * 3));
    if (!reduce || dirty || Math.abs(before - split.cur) > 0.0005) { draw(t); dirty = false; }
    if (!started) { started = true; host.classList.add('gl-on'); }
    if (!queued && (!reduce || dirty || Math.abs(target - split.cur) > 0.0005)) { queued = true; requestAnimationFrame(tick); }
  }
  const wake = () => { if (!queued) { queued = true; requestAnimationFrame(tick); } };
  if (reduce) {                               // 움직임 줄이기: 조작이 있을 때만 다시 그린다
    ['pointerenter', 'pointerleave', 'pointermove', 'pointerdown', 'keydown', 'focusin', 'focusout'].forEach((name) => host.addEventListener(name, wake, true));
    new ResizeObserver(wake).observe(stage);
  }
  resize();
  requestAnimationFrame(tick);
}
