// Hi-TESS 메인 페이지 첫 화면 — 선체 하나를 두 프로그램의 눈으로 나눠 그린다(2026-11-30).
// 왼쪽 = WorkBench 가 본 선체(요소망 + 응력 색띠), 오른쪽 = LogBook 이 본 선체(유리 선체 + 구역 칸).
// 배는 멤브레인형 LNG 운반선이다(트렁크 갑판, 구상 선수, 탱크 4개). 특정 호선의 도색과 이름은 싣지 않는다.
// 같은 카메라로 장면 두 개를 가위(scissor)로 나눠 그리므로 이음매를 어디로 옮겨도 선체가 이어진다.
// 응력 분포는 선체 거더 굽힘(호깅, 새깅)과 전단을 흉내 낸 설명용 그림이다. 실제 해석 결과가 아니다.
// 구역 경계는 LogBook 선박 지도(frontend/src/lib/shipZones.js)와 같은 값이다.
import * as THREE from './three-0.184.0/three.module.min.js';

const host = document.querySelector('[data-hero]');
const canvas = host && host.querySelector('canvas');
if (host && canvas) start();

function start() {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (err) {
    return;                                   // WebGL 이 없으면 정적인 선체 그림(SVG)이 그대로 남는다
  }
  renderer.setClearColor(0x000000, 0);
  renderer.autoClear = false;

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
  function hullPoint(u, s) {
    const [z0, y0] = midSection(s);
    const t = y0 / D;
    const bow = Math.pow(sm(0.72 + 0.12 * t, 1, u), 1.3);                 // 위로 갈수록 늦게 좁아진다(플레어)
    const low = sm(0, 0.26 - 0.12 * t, u);
    const stern = low + (1 - low) * 0.66 * t * t;                          // 아래가 먼저 좁아지고 갑판은 넓게 남는다
    const rise = keelRise(u);
    return {
      x: (u - 0.5) * LEN + 0.5 * Math.pow(t, 1.3) * sm(0.9, 1, u),
      y: rise + t * (deckAt(u) - rise),
      z: z0 * (1 - bow) * stern,
      t,
    };
  }

  const NU = 120, NS = 18;
  const ACROSS = [-1, -TRUNK.foot, -TRUNK.top, -0.2, 0.2, TRUNK.top, TRUNK.foot, 1];   // 갑판을 가로지르는 꺾임 자리
  const pos = [], aU = [], aT = [], aHot = [], aKind = [], idx = [], edge = [];
  const bump = (u, at, w) => Math.exp(-Math.pow((u - at) / w, 2));
  const push = (p, u, t, hot, kind) => { pos.push(p.x, p.y, p.z); aU.push(u); aT.push(t); aHot.push(hot); aKind.push(kind); return pos.length / 3 - 1; };
  const line = (a, b) => edge.push(pos[a * 3], pos[a * 3 + 1], pos[a * 3 + 2], pos[b * 3], pos[b * 3 + 1], pos[b * 3 + 2]);

  for (const sign of [1, -1]) {               // 우현, 좌현 겉판
    const base = pos.length / 3;
    for (let i = 0; i <= NU; i++) for (let j = 0; j <= NS; j++) {
      const u = i / NU, p = hullPoint(u, j / NS);
      let hot = 0;                             // 격벽(코퍼댐)이 겉판 위쪽과 만나는 자리
      for (const e of holdEdges) hot += 0.4 * bump(u, e, 0.009);
      push({ x: p.x, y: p.y, z: p.z * sign }, u, p.t, hot * sm(0.84, 1, p.t), 0);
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
      // 응력이 몰리는 자리: 트렁크 갑판이 끝나는 앞뒤(가장 큼)와 격벽 위
      let hot = 0;
      if (af >= TRUNK.top && af <= TRUNK.foot) {
        hot = bump(u, TRUNK.from + TRUNK.ramp / 2, 0.012) + bump(u, TRUNK.to - TRUNK.ramp / 2, 0.012);
        for (const e of holdEdges.slice(1, -1)) hot += 0.45 * bump(u, e, 0.008);
      }
      push({ x: p.x, y: p.y + h + 0.02 * (1 - f * f), z: p.z * f }, u, 1 + h / D, hot, 2);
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
    for (let i = 0; i < p.count; i++) push({ x: p.getX(i), y: p.getY(i), z: p.getZ(i) }, p.getX(i) / LEN + 0.5, p.getY(i) / D, 0, kind);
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
  {                                           // 구상 선수 — 물 아래로 앞으로 내민 둥근 코
    const SW = 12, SH = 8, g = new THREE.SphereGeometry(1, SW, SH);
    g.rotateZ(Math.PI / 2);                    // 극점을 배 길이 방향으로
    g.scale(0.5, 0.19, 0.17);
    g.translate(LEN / 2 - 0.2, 0.25, 0);
    const p = g.getAttribute('position'), gi = g.getIndex(), base = pos.length / 3;
    for (let i = 0; i < p.count; i++) push({ x: p.getX(i), y: p.getY(i), z: p.getZ(i) }, Math.min(1, p.getX(i) / LEN + 0.5), p.getY(i) / D, 0, 0);
    for (let i = 0; i < gi.count; i++) idx.push(base + gi.getX(i));
    for (let r = 0; r <= SH; r++) for (let c = 0; c < SW; c++) {
      const v = base + r * (SW + 1) + c;
      if (r > 0 && r < SH) line(v, v + 1);
      if (r < SH) line(v, v + SW + 1);
    }
  }
  const HOUSE_TOP = D * 1.66, BRIDGE_TOP = D * 1.84, TRUNK_TOP = D + TRUNK.height;
  box(ux(0.112), ux(0.196), deckAt(0.15), HOUSE_TOP, B * 0.66, 5, 4, 4);              // 거주구
  box(ux(0.15), ux(0.19), HOUSE_TOP, BRIDGE_TOP, B * 0.92, 2, 1, 6);                  // 선교와 날개
  box(ux(0.058), ux(0.094), deckAt(0.08), D * 1.72, B * 0.24, 2, 5, 2);               // 연돌
  box(ux(0.285), ux(0.335), TRUNK_TOP, TRUNK_TOP + 0.17, B * 0.2, 3, 1, 2, 3, B * 0.3);   // 화물 기기실
  for (const zc of [B * 0.38, -B * 0.38]) box(ux(0.56) - 0.03, ux(0.56) + 0.03, TRUNK_TOP, TRUNK_TOP + 0.34, 0.03, 1, 3, 1, 3, zc);   // 매니폴드 크레인 기둥
  for (let i = 0; i < TANKS; i++) {            // 탱크마다 벤트 마스트
    const u = (holdEdges[i] + holdEdges[i + 1]) / 2 + 0.03;
    box(ux(u) - 0.035, ux(u) + 0.035, TRUNK_TOP, TRUNK_TOP + 0.58, 0.035, 1, 4, 1, 3);
  }
  box(ux(0.935) - 0.03, ux(0.935) + 0.03, deckAt(0.935), deckAt(0.935) + 0.5, 0.03, 1, 3, 1, 3);   // 선수 마스트

  const hull = new THREE.BufferGeometry();
  hull.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  hull.setAttribute('aU', new THREE.Float32BufferAttribute(aU, 1));
  hull.setAttribute('aT', new THREE.Float32BufferAttribute(aT, 1));
  hull.setAttribute('aHot', new THREE.Float32BufferAttribute(aHot, 1));
  hull.setAttribute('aKind', new THREE.Float32BufferAttribute(aKind, 1));
  hull.setIndex(idx);
  hull.computeVertexNormals();
  const mesh = new THREE.BufferGeometry();
  mesh.setAttribute('position', new THREE.Float32BufferAttribute(edge, 3));

  // ── 재료 ───────────────────────────────────────────────────────
  const uBend = { value: 0 }, uWave = { value: 0.9 }, uSel = { value: -1 };
  const BEND = 'uniform float uBend;\nvec3 bend(vec3 p){float u=clamp(p.x/' + LEN.toFixed(1) + '+.5,0.,1.);p.y+=uBend*(sin(3.14159*u)-.6366);return p;}\n';
  const VERT = BEND + 'attribute float aU,aT,aHot,aKind;varying float vU,vT,vHot,vKind;varying vec3 vN,vV;\n'
    + 'void main(){vU=aU;vT=aT;vHot=aHot;vKind=aKind;vec4 mv=modelViewMatrix*vec4(bend(position),1.);vN=normalMatrix*normal;vV=-mv.xyz;gl_Position=projectionMatrix*mv;}';

  const stressMat = new THREE.ShaderMaterial({
    uniforms: { uBend, uWave },
    vertexShader: VERT,
    fragmentShader: 'uniform float uWave;varying float vU,vT,vHot,vKind;varying vec3 vN,vV;\n'
      + 'vec3 ramp(float x){float t=clamp(x,0.,1.)*5.;vec3 c=mix(vec3(.086,.212,.502),vec3(.118,.427,.816),clamp(t,0.,1.));'
      + 'c=mix(c,vec3(.094,.706,.647),clamp(t-1.,0.,1.));c=mix(c,vec3(.553,.820,.286),clamp(t-2.,0.,1.));'
      + 'c=mix(c,vec3(.965,.769,.271),clamp(t-3.,0.,1.));c=mix(c,vec3(.933,.353,.212),clamp(t-4.,0.,1.));return c;}\n'
      + 'void main(){float m=abs(uWave)*pow(sin(3.14159*vU),1.25);float y=(vT-.42)/.92;'
      + 'float s=m*abs(y)*.95+abs(uWave)*abs(cos(3.14159*vU))*max(0.,1.-y*y)*.3+vHot*(.25+.5*m);'
      + 'if((vKind>.5&&vKind<1.5)||vKind>2.5)s=.12;s=clamp(s,0.,1.);'
      + 'float q=s*12.;vec3 col=ramp(floor(q)/11.);float f=fract(q);float w=fwidth(q);'
      + 'col*=1.-(1.-smoothstep(0.,w*1.6,min(f,1.-f)))*.3;'
      + 'vec3 n=normalize(vN);if(!gl_FrontFacing)n=-n;float d=dot(n,normalize(vec3(-.35,.8,.5)))*.5+.5;'
      + 'float fr=pow(1.-abs(dot(n,normalize(vV))),3.);gl_FragColor=vec4(col*(.58+.5*d)+fr*.10,1.);}',
    side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
  });

  const glassMat = new THREE.ShaderMaterial({
    uniforms: { uBend, uSel },
    vertexShader: VERT,
    fragmentShader: 'uniform float uSel;varying float vU,vT,vKind;varying vec3 vN,vV;\n'
      + 'float zoneOf(){if(vKind>1.5)return 3.;if(vKind>.5)return 2.;if(vU<.1)return 0.;if(vU<.24)return 1.;if(vU>.88)return 6.;return vT<.12?5.:4.;}\n'
      + 'float rule(float v,float at){float w=max(fwidth(v)*1.4,1e-4);return 1.-smoothstep(0.,w,abs(v-at));}\n'
      + 'void main(){float z=zoneOf();vec3 base=mix(vec3(.184,.322,.533),vec3(.369,.576,.839),mod(z,2.)*.55+(z>3.5?.2:0.));'
      + 'float sel=1.-step(.5,abs(z-uSel));vec3 col=mix(base,vec3(.42,.91,.757),sel*.7);'
      + 'vec3 n=normalize(vN);if(!gl_FrontFacing)n=-n;float fr=pow(1.-abs(dot(n,normalize(vV))),2.);'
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
  shipA.add(new THREE.LineSegments(mesh, lineMat(0x00183b, 0.5)));
  shipB.add(new THREE.Mesh(hull, glassMat));
  shipB.add(new THREE.LineSegments(mesh, lineMat(0x98c0f8, 0.13)));

  {                                           // 구역을 나누는 가로 격벽과 이중저 안쪽 바닥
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
    else if (key === '거주구') p = new THREE.Vector3(ux(0.13), HOUSE_TOP, B * 0.66);
    else if (key === '상갑판') p = new THREE.Vector3(ux(0.43), TRUNK_TOP + 0.02, B * TRUNK.top * 0.5);
    else if (zonePos[key]) { const h = hullPoint(zonePos[key][0], zonePos[key][1]); p = new THREE.Vector3(h.x, h.y, h.z); }
    if (p) anchors.push({ el, p, zone: el.dataset.zone !== undefined, index: Number(el.dataset.zone) });
  });
  const select = (i) => { uSel.value = i; dirty = true; };
  anchors.filter((a) => a.zone).forEach((a) => {
    a.el.addEventListener('pointerenter', () => select(a.index));
    a.el.addEventListener('pointerleave', () => select(-1));
    a.el.addEventListener('focus', () => select(a.index));
    a.el.addEventListener('blur', () => select(-1));
  });

  // ── 카메라와 이음매 ────────────────────────────────────────────
  const camera = new THREE.PerspectiveCamera(22, 1, 0.1, 100);
  const view = { az: 0.22, el: 0.25, px: 0, py: 0, tx: 0, ty: 0 };
  const stage = canvas.parentElement, lede = host.querySelector('.lede'), bench = host.querySelector('.bench');
  let W = 1, H = 1, dirty = true;
  const band = { top: 0, bottom: 1 };                      // 선체를 둘 세로 띠(제목 아래 ~ 두 프로그램 칸 위), 화면 높이에 대한 비
  function frameCamera() {
    const narrow = W < 760;
    const vt = Math.tan((camera.fov * Math.PI) / 360), hf = Math.atan(vt * camera.aspect);
    const azBase = narrow ? 0.6 : view.az, elBase = narrow ? 0.3 : view.el;
    const fitW = (LEN * (narrow ? 0.52 : 0.72)) / Math.tan(hf);
    const fitH = 3.7 / (2 * vt * Math.max(0.12, band.bottom - band.top));   // 선교 꼭대기부터 뱃머리 아래 눈금까지가 띠 안에 들게
    const dist = Math.max(9, fitW, fitH);
    const az = azBase + view.px * 0.07, el = elBase - view.py * 0.035;
    const centre = 1 - (band.top + band.bottom);           // 띠 가운데의 화면 좌표(-1 아래 ~ 1 위)
    const ty = 0.7 - centre * dist * vt;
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
  function draw(time) {
    const wave = reduce ? 0.9 : 0.72 + 0.28 * Math.sin(time * 0.55);
    uWave.value = wave; uBend.value = 0.055 * wave;
    const pitch = reduce ? 0 : 0.006 * Math.sin(time * 0.43), heave = reduce ? 0 : 0.02 * Math.sin(time * 0.37 + 1);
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
      const show = a.zone ? x > sx + 14 : true;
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
