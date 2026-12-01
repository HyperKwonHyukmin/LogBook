r"""Hi-TESS 메인 페이지 첫 화면의 실제 선체(static/hull-lng.bin)를 BDF 와 OP2 에서 만든다(2026-12-01).

개발 PC 에서 한 번 돌리는 변환 도구다. 서버(145)에는 결과 파일만 올라간다. 필요한 패키지는 LogBook 가상환경에 없으니
임시 가상환경을 따로 만든다:  python -m venv <임시>\venv && <임시>\venv\Scripts\pip install pyNastran
사용:  <임시>\venv\Scripts\python backend/scripts/hero_hull.py 모델.bdf 결과.op2 backend/app/portal/static/hull-lng.bin
       도중에 브라우저로 열 주소를 알려 준다(겉면을 GPU 로 가려내는 페이지). 그 페이지가 끝나면 변환이 이어진다.

하는 일
1. BDF 의 판 요소(CQUAD4, CTRIA3)와 OP2 의 요소 응력(막 응력 = 두 섬유 평균), 절점 변위를 읽는다.
   Bulk 구간의 'SET n = …' 줄은 pyNastran 이 못 읽어 뺀 사본을 임시로 쓴다.
2. 요소 좌표계 응력을 전체 X(배 길이) 방향으로 돌린다(CQUAD4 x 축 = 두 대각선의 이등분, CTRIA3 = G1→G2).
3. 겉면만 고른다: 브라우저(WebGL)에서 요소마다 다른 색으로 모델을 수백 방향에서 그려, 실제로 보이는 화소 수를 센다.
   자기 넓이의 일정 비율(기본 25%) 이상 보인 방향이 전체 방향의 2% 이상인 요소가 겉면이다. 이중 선체 안쪽, 화물창 안쪽 벽,
   겉판 뒤에 붙은 늑골은 빠진다. 방향 수를 보는 까닭: 갑판의 작은 개구부로는 방향마다 안쪽 바닥의 다른 자리가 보여서,
   '한 방향이라도 보이면 겉면'으로 하면 화물창 안쪽 바닥이 통째로 겉면이 된다(처음에 그랬다). 좁은 틈으로만 보이는 면은 뺀다.
   (2026-12-01 첫 판은 칸 채우기 어림과 삼각형 줄이기를 썼다가 거주구가 찢어지고 등고선이 각져서 버렸다.)
4. 메시는 줄이지 않는다. 판 요소 전부(내부 구조 포함)를 원래 사각형, 삼각형 그대로 싣고 겉면 요소를 앞에 둔다
   (첫 화면이 선체를 단면으로 잘라 안을 보여 준다). 정점은 매끈하게 이어진 면마다 나눠, 응력이 다른 부재끼리 섞이지 않는다.
5. 처짐은 강체 이동(이동 3, 회전 3)을 최소제곱으로 뺀 뒤 길이 64칸의 평균 수직 변위로 선체 거더 처짐 곡선만 남긴다
   (떠 있는 모델이라 절점 변위 대부분이 강체 이동이고, 선수 같은 국부 변형을 그대로 과장하면 모양이 깨진다).
파일은 gzip 한 덩어리이고 형식은 static/hero.js loadHull 과 같다. 숫자는 정규화해 넣는다(응력은 p98, 처짐은 최대 1).
"""
import argparse
import gzip
import json
import os
import struct
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

THREE_DIR = Path(__file__).resolve().parents[1] / "app" / "portal" / "static" / "three-0.184.0"


def read_model(bdf_path: str, op2_path: str, subcase: int):
    from pyNastran.bdf.bdf import read_bdf
    from pyNastran.op2.op2 import read_op2

    with open(bdf_path, "r", errors="replace") as f, tempfile.NamedTemporaryFile("w", suffix=".bdf", delete=False) as g:
        for line in f:
            if not line.startswith("SET "):
                g.write(line)
        clean = g.name
    try:
        bdf = read_bdf(clean, xref=False, punch=False, debug=None)
    finally:
        os.unlink(clean)
    nid = np.array(sorted(bdf.nodes))
    xyz = np.array([bdf.nodes[n].xyz for n in nid], dtype=np.float64)
    quad, qe, tri, te = [], [], [], []
    for eid, e in bdf.elements.items():
        if e.type == "CQUAD4":
            quad.append(e.node_ids); qe.append(eid)
        elif e.type == "CTRIA3":
            tri.append(e.node_ids); te.append(eid)
    op2 = read_op2(op2_path, build_dataframe=False, debug=None)
    disp = op2.displacements[subcase]
    idx = np.full(nid.max() + 1, -1, np.int64); idx[nid] = np.arange(len(nid))
    m = dict(xyz=xyz, quad=idx[np.array(quad)], quad_eid=np.array(qe), tri=idx[np.array(tri)], tri_eid=np.array(te))
    for name, res in (("quad", op2.op2_results.stress.cquad4_stress), ("tri", op2.op2_results.stress.ctria3_stress)):
        s = res[subcase]
        en, data = s.element_node, s.data[0]
        cen = en[:, 1] == 0                          # 요소 중심(BILIN 이면 꼭짓점 줄도 있다)
        u, inv = np.unique(en[cen, 0], return_inverse=True)
        acc = np.zeros((len(u), data.shape[1])); np.add.at(acc, inv, data[cen])
        m[name + "_s_eid"] = u
        m[name + "_s"] = acc / np.bincount(inv)[:, None]     # 두 섬유 평균 = 막 응력. 열: fiber, oxx, oyy, txy, …
    D = np.zeros_like(xyz); D[idx[disp.node_gridtype[:, 0]]] = disp.data[0][:, :3]
    m["disp"] = D
    m["label"] = np.array(f"SUBCASE {subcase} {getattr(disp, 'subtitle', '')}".strip())
    return m


def element_frames(m):
    """요소마다 법선, 요소 x 축, 중심, 넓이. 사각형 다음에 삼각형 순서(파일과 겉면 표가 모두 이 순서를 쓴다)."""
    P = m["xyz"]
    q = [P[m["quad"][:, i]] for i in range(4)]
    d13, d24 = q[2] - q[0], q[3] - q[1]
    nq = np.cross(d13, d24)
    exq = d13 / np.linalg.norm(d13, axis=1, keepdims=True) - d24 / np.linalg.norm(d24, axis=1, keepdims=True)
    t = [P[m["tri"][:, i]] for i in range(3)]
    nt = np.cross(t[1] - t[0], t[2] - t[0]); ext = t[1] - t[0]
    n = np.concatenate([nq, nt]); ex = np.concatenate([exq, ext])
    area = np.linalg.norm(n, axis=1) / 2
    n = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)
    ex = ex - (ex * n).sum(1, keepdims=True) * n
    ex = ex / (np.linalg.norm(ex, axis=1, keepdims=True) + 1e-12)
    c = np.concatenate([sum(q) / 4, sum(t) / 3])
    return n, ex, c, area


def longitudinal_stress(m, n, ex):
    def rows(seid, s, want):
        pos = np.searchsorted(seid, want)
        ok = (pos < len(seid)) & (seid[np.minimum(pos, len(seid) - 1)] == want)
        out = np.zeros((len(want), s.shape[1])); out[ok] = s[pos[ok]]
        return out

    S = np.concatenate([rows(m["quad_s_eid"], m["quad_s"], m["quad_eid"]), rows(m["tri_s_eid"], m["tri_s"], m["tri_eid"])])
    ey = np.cross(n, ex)
    p = np.array([1.0, 0, 0])[None, :] - n[:, :1] * n          # 전체 X 를 판 위로 내린 것
    pl = (p * p).sum(1); cc = (p * ex).sum(1); ss = (p * ey).sum(1)
    return np.where(pl > 0.05, (S[:, 1] * cc ** 2 + S[:, 2] * ss ** 2 + 2 * S[:, 3] * cc * ss) / np.maximum(pl, 1e-9), 0.0)


# ── 겉면 고르기: 브라우저에서 요소 번호를 색으로 그려 보이는 화소를 센다 ─────────────────────────
VIS_PAGE = """<!doctype html><meta charset="utf-8"><title>hero_hull 겉면 고르기</title>
<body style="font:14px sans-serif;background:#002554;color:#fff"><p id="s">모델을 읽는 중…</p><script type="module">
import * as THREE from './three.module.min.js';
const say = (t) => { document.getElementById('s').textContent = t; };
try {
  const meta = await (await fetch('meta.json')).json();
  const [nb, qb, tb, mb] = await Promise.all(['nodes.bin', 'quads.bin', 'tris.bin', 'need.bin'].map((u) => fetch(u).then((r) => r.arrayBuffer())));
  const P = new Float32Array(nb), Q = new Uint32Array(qb), T = new Uint32Array(tb), need = new Uint32Array(mb);
  const nq = Q.length / 4, nt = T.length / 3, ne = nq + nt, ntri = nq * 2 + nt;
  const pos = new Float32Array(ntri * 9), col = new Uint8Array(ntri * 9);
  let o = 0;
  const put = (a, b, c, id) => { for (const v of [a, b, c]) { pos[o * 3] = P[3 * v]; pos[o * 3 + 1] = P[3 * v + 1]; pos[o * 3 + 2] = P[3 * v + 2];
    col[o * 3] = id & 255; col[o * 3 + 1] = (id >> 8) & 255; col[o * 3 + 2] = (id >> 16) & 255; o++; } };
  for (let i = 0; i < nq; i++) { put(Q[4 * i], Q[4 * i + 1], Q[4 * i + 2], i + 1); put(Q[4 * i], Q[4 * i + 2], Q[4 * i + 3], i + 1); }
  for (let i = 0; i < nt; i++) put(T[3 * i], T[3 * i + 1], T[3 * i + 2], nq + i + 1);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('aId', new THREE.BufferAttribute(col, 3, true));
  const mat = new THREE.ShaderMaterial({ side: THREE.DoubleSide,
    vertexShader: 'attribute vec3 aId;varying vec3 vId;void main(){vId=aId;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'varying vec3 vId;void main(){gl_FragColor=vec4(vId,1.);}' });
  const mesh = new THREE.Mesh(geo, mat); mesh.frustumCulled = false;
  const scene = new THREE.Scene(); scene.add(mesh);
  const renderer = new THREE.WebGLRenderer({ antialias: false });
  const size = Math.min(meta.size, renderer.capabilities.maxTextureSize);
  const rt = new THREE.WebGLRenderTarget(size, size, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: true });
  const R = meta.radius, cam = new THREE.OrthographicCamera(-R, R, R, -R, 0.1, 4 * R);
  const buf = new Uint8Array(size * size * 4), px = new Uint32Array(buf.buffer), cur = new Uint32Array(ne + 1), out = new Uint32Array(ne * 2);
  const best = out.subarray(0, ne), seen = out.subarray(ne);      // 가장 많이 보인 화소 수, 충분히 보인 방향 수
  renderer.setRenderTarget(rt); renderer.setClearColor(0x000000, 1);
  for (let k = 0; k < meta.dirs.length; k++) {
    const d = meta.dirs[k];
    cam.position.set(d[0] * 2 * R, d[1] * 2 * R, d[2] * 2 * R);
    cam.up.set(0, 0, 1); if (Math.abs(d[2]) > 0.95) cam.up.set(0, 1, 0);
    cam.lookAt(0, 0, 0); cam.updateMatrixWorld();
    renderer.clear(); renderer.render(scene, cam);
    renderer.readRenderTargetPixels(rt, 0, 0, size, size, buf);
    cur.fill(0);
    for (let i = 0; i < px.length; i++) cur[px[i] & 0xffffff]++;
    for (let e = 0; e < ne; e++) { const c = cur[e + 1]; if (c > best[e]) best[e] = c; if (c >= need[e]) seen[e]++; }
    if (k % 8 === 0) { say('방향 ' + (k + 1) + ' / ' + meta.dirs.length); await new Promise((r) => setTimeout(r)); }
  }
  await fetch('result?size=' + size, { method: 'POST', body: out.buffer });
  say('끝났습니다. 이 창은 닫아도 됩니다.'); window.done = true;
} catch (err) { say('실패: ' + err); window.failed = String(err); }
</script>"""


def visibility(m, area, views: int, size: int, min_visible: float, port: int, open_browser: bool):
    """요소마다 (가장 잘 보인 방향에서 보인 넓이 / 자기 넓이, min_visible 이상 보인 방향 수). 브라우저가 화소를 세어 돌려준다."""
    P = m["xyz"]
    centre = (P.min(0) + P.max(0)) / 2
    radius = float(np.linalg.norm(P - centre, axis=1).max()) / 1000 * 1.01
    i = np.arange(views) + 0.5                      # 구 위에 고르게 퍼진 방향(피보나치)
    z = 1 - 2 * i / views; r = np.sqrt(1 - z * z); th = np.pi * (1 + 5 ** 0.5) * i
    dirs = np.stack([r * np.cos(th), r * np.sin(th), z], 1)
    files = {
        "/": ("text/html; charset=utf-8", VIS_PAGE.encode("utf-8")),
        "/meta.json": ("application/json", json.dumps({"size": size, "radius": radius, "dirs": dirs.round(6).tolist()}).encode()),
        "/nodes.bin": ("application/octet-stream", ((P - centre) / 1000).astype(np.float32).tobytes()),
        "/quads.bin": ("application/octet-stream", m["quad"].astype(np.uint32).tobytes()),
        "/tris.bin": ("application/octet-stream", m["tri"].astype(np.uint32).tobytes()),
    }
    pixel = (2 * radius * 1000 / size) ** 2                 # 화소 하나의 넓이(mm²)
    files["/need.bin"] = ("application/octet-stream", np.maximum(1, np.ceil(min_visible * area / pixel)).astype(np.uint32).tobytes())
    for name in ("three.module.min.js", "three.core.min.js"):
        files["/" + name] = ("text/javascript; charset=utf-8", (THREE_DIR / name).read_bytes())
    got = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, kind, body):
            self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            item = files.get(self.path.split("?")[0])
            if item is None:
                self.send_error(404); return
            self._send(*item)

        def do_POST(self):
            got["size"] = int(self.path.split("size=")[1])
            got["best"] = self.rfile.read(int(self.headers["Content-Length"]))
            self._send("text/plain", b"ok"); done.set()

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    print(f"겉면 고르기: 브라우저로 {url} 를 열어 주세요(WebGL 이 되는 브라우저, 1분쯤 걸립니다)", flush=True)
    if open_browser:
        webbrowser.open(url)
    ok = done.wait(1800)
    srv.shutdown(); srv.server_close()
    if not ok:
        raise SystemExit("브라우저 결과를 30분 동안 받지 못했습니다")
    if got["size"] != size:
        raise SystemExit(f"이 브라우저는 {size} 화소를 그리지 못합니다(최대 {got['size']}). --size 를 줄여 다시 돌리세요")
    best, seen = np.frombuffer(got["best"], dtype=np.uint32).reshape(2, -1)
    return np.stack([best * pixel / np.maximum(area, 1.0), seen.astype(np.float64)])


def deflection_curve(P, D, bins: int = 64):
    x0 = P.mean(0); X = (P - x0) / 1000.0
    A = np.zeros((len(P) * 3, 6)); b = D.reshape(-1)
    A[0::3, 0] = A[1::3, 1] = A[2::3, 2] = 1
    A[0::3, 4] = X[:, 2]; A[0::3, 5] = -X[:, 1]
    A[1::3, 5] = X[:, 0]; A[1::3, 3] = -X[:, 2]
    A[2::3, 3] = X[:, 1]; A[2::3, 4] = -X[:, 0]
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    E = (b - A @ sol).reshape(-1, 3)                          # 강체 이동을 뺀 탄성 변위
    x_lo, x_hi = P[:, 0].min(), P[:, 0].max()
    ub = np.clip(((P[:, 0] - x_lo) / (x_hi - x_lo) * bins).astype(int), 0, bins - 1)
    w = np.bincount(ub, E[:, 2], bins) / np.maximum(np.bincount(ub, None, bins), 1)
    w = np.convolve(np.pad(w, 3, mode="edge"), np.ones(7) / 7, mode="valid")
    uu = (np.arange(bins) + 0.5) / bins; i0, i1 = 3, bins - 4
    w = w - (w[i0] + (w[i1] - w[i0]) * (uu - uu[i0]) / (uu[i1] - uu[i0]))     # 양 끝을 잇는 직선 기준
    return w / np.abs(w[i0:i1 + 1]).max()


def deck_levels(m, n, c, area, outer):
    """중앙부(길이 40~60%)의 수평 겉면을 높이별 넓이로 모아 갑판 높이를 찾는다 → (가장 넓은 갑판, 가장 낮은 갑판).
    LNG 운반선이면 트렁크 갑판과 상갑판이다. 선저와 내저판이 섞이지 않게 선체 높이의 30% 위만 본다."""
    P = m["xyz"]; x_lo, x_hi = P[:, 0].min(), P[:, 0].max()
    u = (c[:, 0] - x_lo) / (x_hi - x_lo)
    sel = outer & (u > 0.4) & (u < 0.6) & (np.abs(n[:, 2]) > 0.85) & (c[:, 2] > 0.3 * P[:, 2].max())
    hist, edges = np.histogram(c[sel, 2], bins=np.arange(0, P[:, 2].max() + 500, 500), weights=area[sel])
    top = int(np.argmax(hist))
    near = sel & (np.abs(c[:, 2] - (edges[top] + 250)) < 750)
    main = float(np.average(c[near, 2], weights=area[near]))
    lowest = float(edges[np.nonzero(hist >= 0.1 * hist[top])[0][0]])
    return main, lowest


def smooth_vertices(m, n, max_angle: float = 40.0):
    """절점을 '매끈하게 이어진 면'마다 따로 둔다 → (모서리마다 정점 번호, 모서리마다 요소 번호).
    판이 꺾이거나 다른 판과 만나는 절점(외판과 늑골, 갑판과 격벽)에서 정점을 나누지 않으면 정점 응력이 서로 다른 부재끼리
    섞여, 길이 방향 응력이 0 인 늑골에 외판 색이 번진다. 변을 같이 쓰는 두 요소의 법선이 max_angle 안이면 같은 면으로 본다."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    quad, tri = m["quad"], m["tri"]; nq, nt = len(quad), len(tri)
    node = np.concatenate([quad.ravel(), tri.ravel()])                    # 모서리(요소의 꼭짓점)마다 절점
    elem = np.concatenate([np.repeat(np.arange(nq), 4), nq + np.repeat(np.arange(nt), 3)])
    qc = np.arange(nq * 4).reshape(nq, 4); tc = 4 * nq + np.arange(nt * 3).reshape(nt, 3)
    ea = np.concatenate([qc.ravel(), tc.ravel()])                         # 변의 시작 모서리
    eb = np.concatenate([np.roll(qc, -1, axis=1).ravel(), np.roll(tc, -1, axis=1).ravel()])
    na, nb = node[ea], node[eb]
    clo = np.where(na <= nb, ea, eb); chi = np.where(na <= nb, eb, ea)   # 번호가 작은 절점 쪽 모서리, 큰 절점 쪽 모서리
    key = np.minimum(na, nb).astype(np.int64) * (int(node.max()) + 1) + np.maximum(na, nb)
    order = np.argsort(key, kind="stable")
    key, clo, chi, el = key[order], clo[order], chi[order], elem[ea][order]
    cos = np.cos(np.radians(max_angle)); rows, cols = [], []
    for off in (1, 2, 3):                                                 # 한 변에 요소가 셋 넘게 붙는 곳(T 이음)도 짝을 다 본다
        i = np.nonzero(key[off:] == key[:-off])[0]; j = i + off
        ok = np.abs((n[el[i]] * n[el[j]]).sum(1)) > cos
        i, j = i[ok], j[ok]
        rows += [clo[i], chi[i]]; cols += [clo[j], chi[j]]
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    graph = coo_matrix((np.ones(len(rows), np.int8), (rows, cols)), shape=(len(node), len(node)))
    _, vert = connected_components(graph, directed=False)
    return vert, elem, node


def build(m, sx, n, outer, deck, lowest):
    """판 요소 전부(내부 구조 포함), 원래 사각형과 삼각형 그대로. 겉면 요소를 앞에 둔다(사각형: 겉면 → 내부, 삼각형도 같게).
    정점은 smooth_vertices 로 나누고, 처음 쓰인 순서로 번호를 매긴다(압축이 잘 되게)."""
    P = m["xyz"]; nq = len(m["quad"]); nt = len(m["tri"])
    vert, elem, node = smooth_vertices(m, n)
    nv = int(vert.max()) + 1
    cnt = np.bincount(vert, minlength=nv)
    s = np.bincount(vert, sx[elem], nv) / cnt
    up = np.bincount(vert, np.abs(n[elem, 2]), nv) / cnt
    first = np.zeros(nv, np.int64); first[vert[::-1]] = np.arange(len(vert))[::-1]
    V = P[node[first]]
    Q = vert[:nq * 4].reshape(nq, 4); T = vert[nq * 4:].reshape(nt, 3)
    oq, ot = outer[:nq], outer[nq:]
    Q = np.concatenate([Q[oq], Q[~oq]]); T = np.concatenate([T[ot], T[~ot]])
    flat = np.concatenate([Q.ravel(), T.ravel()])
    used, where = np.unique(flat, return_index=True)
    order = used[np.argsort(where)]
    new = np.full(nv, -1, np.int64); new[order] = np.arange(len(order))
    V, s, up = V[order], s[order], up[order]; Q, T = new[Q], new[T]
    x_lo, x_hi = P[:, 0].min(), P[:, 0].max(); u = (V[:, 0] - x_lo) / (x_hi - x_lo)
    kind = np.zeros(len(V), np.uint8)
    kind[(V[:, 2] > lowest - 900) & (V[:, 2] < deck + 1500) & (up > 0.8)] = 2   # 갑판(상갑판과 트렁크 갑판)
    above = V[:, 2] > deck + 1500
    kind[above & (u > 0.25)] = 3                                      # 갑판 위 설비
    kind[above & (u <= 0.25)] = 1                                     # 거주구와 연돌
    return V, Q, T, s, kind, int(oq.sum()), int(ot.sum())


def write(path, V, Q, T, s, kind, outer_quads, outer_tris, deck, curve, label, source):
    lo, hi = V.min(0), V.max(0)
    q = np.round((V - lo) / (hi - lo) * 65535).astype(np.uint16)
    lim = float(np.percentile(np.abs(s[np.unique(Q[:outer_quads])]), 98))      # 색 범위는 겉면 기준(내부의 국부 응력에 끌려가지 않게)
    si = np.clip(np.round(s / lim * 127), -127, 127).astype(np.int8)
    head = {"format": "hitess-hull-3", "verts": int(len(V)), "quads": int(len(Q)), "tris": int(len(T)),
            "outer_quads": outer_quads, "outer_tris": outer_tris,
            "bbox_mm": [lo.round(1).tolist(), hi.round(1).tolist()], "axes": "x=길이(선미→선수) y=폭 z=높이, 위치 u16 정규화",
            "arrays": "위치 u16×3, 사각형 u32×4(겉면 먼저), 삼각형 u32×3(겉면 먼저), 응력 i8, 부재 종류 u8(각각 4바이트 정렬)",
            "stress": "길이 방향 막 응력 / 겉면 p98", "kind": "0 선체 1 거주구 2 갑판 3 갑판 위 설비", "deck_mm": round(deck, 1),
            "deflection": [round(float(v), 4) for v in curve], "case": label, "source": source}
    hb = json.dumps(head, ensure_ascii=False).encode("utf-8"); hb += b" " * ((4 - len(hb) % 4) % 4)
    raw = bytearray(b"HULL" + struct.pack("<I", len(hb)) + hb)
    for a in (q, Q.astype(np.uint32), T.astype(np.uint32), si, kind):
        b = a.tobytes(); raw += b + b"\0" * ((4 - len(b) % 4) % 4)
    with open(path, "wb") as f:
        f.write(gzip.compress(bytes(raw), 9, mtime=0))
    return head, len(raw)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bdf"); ap.add_argument("op2"); ap.add_argument("out")
    ap.add_argument("--subcase", type=int, default=1)
    ap.add_argument("--views", type=int, default=320, help="겉면을 가려낼 때 보는 방향 수")
    ap.add_argument("--size", type=int, default=4096, help="한 방향을 그리는 화소 수(한 변)")
    ap.add_argument("--min-visible", type=float, default=0.25, help="한 방향에서 이 비율 이상 보여야 '보였다'로 센다")
    ap.add_argument("--min-share", type=float, default=0.02, help="보인 방향이 전체 방향의 이 비율 이상이어야 겉면")
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 스스로 열지 않는다(주소만 알린다)")
    ap.add_argument("--cache", help="읽은 모델과 겉면 결과를 넣어 둘 폴더(다시 돌릴 때 건너뛴다)")
    a = ap.parse_args()
    cache = Path(a.cache) if a.cache else None
    if cache and (cache / "model.npz").is_file():
        m = dict(np.load(cache / "model.npz"))
    else:
        m = read_model(a.bdf, a.op2, a.subcase)
        if cache:
            cache.mkdir(parents=True, exist_ok=True); np.savez_compressed(cache / "model.npz", **m)
    n, ex, c, area = element_frames(m)
    sx = longitudinal_stress(m, n, ex)
    if cache and (cache / "visible.npy").is_file():
        vis = np.load(cache / "visible.npy")
    else:
        vis = visibility(m, area, a.views, a.size, a.min_visible, a.port, not a.no_browser)
        if cache:
            np.save(cache / "visible.npy", vis)
    outer = vis[1] >= max(2, round(a.views * a.min_share))
    deck, lowest = deck_levels(m, n, c, area, outer)
    V, Q, T, s, kind, oq, ot = build(m, sx, n, outer, deck, lowest)
    curve = deflection_curve(m["xyz"], m["disp"])
    head, raw = write(a.out, V, Q, T, s, kind, oq, ot, deck, curve, str(m["label"]), os.path.splitext(os.path.basename(a.bdf))[0])
    print(f"겉면 요소 {int(outer.sum())} / {len(outer)}, 정점 {head['verts']}, 사각형 {head['quads']}, 삼각형 {head['tris']}, "
          f"상갑판 {head['deck_mm']}mm, 압축 전 {raw} 바이트, 파일 {os.path.getsize(a.out)} 바이트")


if __name__ == "__main__":
    main()
