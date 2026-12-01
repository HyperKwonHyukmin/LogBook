r"""Hi-TESS 메인 페이지 첫 화면의 실제 선체(static/hull-lng.bin)를 BDF 와 OP2 에서 만든다(2026-12-01).

개발 PC 에서 한 번 돌리는 변환 도구다. 서버(145)에는 결과 파일만 올라간다. 필요한 패키지는 LogBook 가상환경에 없으니
임시 가상환경을 따로 만든다:  python -m venv <임시>\venv && <임시>\venv\Scripts\pip install pyNastran pyfqmr scipy
사용:  <임시>\venv\Scripts\python backend/scripts/hero_hull.py 모델.bdf 결과.op2 backend/app/portal/static/hull-lng.bin

하는 일
1. BDF 의 판 요소(CQUAD4, CTRIA3)와 OP2 의 요소 응력(막 응력 = 두 섬유 평균), 절점 변위를 읽는다.
   Bulk 구간의 'SET n = …' 줄은 pyNastran 이 못 읽어 뺀 사본을 임시로 쓴다.
2. 요소 좌표계 응력을 전체 X(배 길이) 방향으로 돌린다(CQUAD4 x 축 = 두 대각선의 이등분, CTRIA3 = G1→G2).
3. 겉면만 고른다: 모델을 칸(기본 600mm)으로 나눠 판을 찍고, 개구부를 막도록 부풀린 뒤(기본 4칸) 바깥 공간을 채운다.
   판의 앞뒤 어느 쪽이 바깥 공간에 닿으면 겉면이다(화물창 안쪽 벽, 이중 선체 안은 빠진다).
4. quadric 단순화(pyfqmr)로 삼각형 수를 줄이고(기본 4만), 정점 응력은 가까운 원래 절점 4개에서 옮긴다.
5. 처짐은 강체 이동(이동 3, 회전 3)을 최소제곱으로 뺀 뒤 길이 64칸의 평균 수직 변위로 선체 거더 처짐 곡선만 남긴다
   (떠 있는 모델이라 절점 변위 대부분이 강체 이동이고, 선수 같은 국부 변형을 그대로 과장하면 모양이 깨진다).
파일 형식은 static/hero.js loadHull 과 같다. 숫자는 정규화해 넣는다(응력은 p98, 처짐은 최대 1).
"""
import argparse
import json
import os
import struct
import tempfile

import numpy as np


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
    stress = {}
    for name, res in (("quad", op2.op2_results.stress.cquad4_stress), ("tri", op2.op2_results.stress.ctria3_stress)):
        s = res[subcase]
        en, data = s.element_node, s.data[0]
        cen = en[:, 1] == 0                          # 요소 중심(BILIN 이면 꼭짓점 줄도 있다)
        u, inv = np.unique(en[cen, 0], return_inverse=True)
        acc = np.zeros((len(u), data.shape[1])); np.add.at(acc, inv, data[cen])
        stress[name] = (u, acc / np.bincount(inv)[:, None])   # 두 섬유 평균 = 막 응력. 열: fiber, oxx, oyy, txy, …
    idx = np.full(nid.max() + 1, -1, np.int64); idx[nid] = np.arange(len(nid))
    D = np.zeros_like(xyz); D[idx[disp.node_gridtype[:, 0]]] = disp.data[0][:, :3]
    label = f"SUBCASE {subcase} {getattr(disp, 'subtitle', '')}".strip()
    return dict(xyz=xyz, quad=idx[np.array(quad)], quad_eid=np.array(qe), tri=idx[np.array(tri)], tri_eid=np.array(te),
                stress=stress, disp=D, label=label)


def longitudinal_stress(m):
    P = m["xyz"]

    def stress_rows(seid, s, want):
        pos = np.searchsorted(seid, want)
        ok = (pos < len(seid)) & (seid[np.minimum(pos, len(seid) - 1)] == want)
        out = np.zeros((len(want), s.shape[1])); out[ok] = s[pos[ok]]
        return out

    def frame(nodes, quad):
        p = [P[nodes[:, i]] for i in range(nodes.shape[1])]
        if quad:
            d13, d24 = p[2] - p[0], p[3] - p[1]
            n = np.cross(d13, d24)
            ex = d13 / np.linalg.norm(d13, axis=1, keepdims=True) - d24 / np.linalg.norm(d24, axis=1, keepdims=True)
        else:
            n = np.cross(p[1] - p[0], p[2] - p[0]); ex = p[1] - p[0]
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        ex -= (ex * n).sum(1, keepdims=True) * n; ex /= np.linalg.norm(ex, axis=1, keepdims=True) + 1e-12
        return n, ex, sum(p) / len(p)

    nq, exq, cq = frame(m["quad"], True); nt, ext, ct = frame(m["tri"], False)
    n, ex, c = np.concatenate([nq, nt]), np.concatenate([exq, ext]), np.concatenate([cq, ct])
    S = np.concatenate([stress_rows(*m["stress"]["quad"], m["quad_eid"]), stress_rows(*m["stress"]["tri"], m["tri_eid"])])
    ey = np.cross(n, ex)
    p = np.array([1.0, 0, 0])[None, :] - n[:, :1] * n          # 전체 X 를 판 위로 내린 것
    pl = (p * p).sum(1); cc = (p * ex).sum(1); ss = (p * ey).sum(1)
    sx = np.where(pl > 0.05, (S[:, 1] * cc ** 2 + S[:, 2] * ss ** 2 + 2 * S[:, 3] * cc * ss) / np.maximum(pl, 1e-9), 0.0)
    return sx, n, c


def outer_elements(m, n, c, h: float, close: int):
    from scipy import ndimage

    P = m["xyz"]
    pad = (close + 8) * h
    lo = P.min(0) - pad; dims = np.ceil((P.max(0) + pad - lo) / h).astype(int)
    occ = np.zeros(dims, bool)
    tris = np.concatenate([m["quad"][:, [0, 1, 2]], m["quad"][:, [0, 2, 3]], m["tri"]])
    a, b, d = P[tris[:, 0]], P[tris[:, 1]], P[tris[:, 2]]
    longest = np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(d - b, axis=1), np.linalg.norm(a - d, axis=1)])
    steps = np.clip(np.ceil(longest / (h * 0.45)).astype(int), 1, 40)
    for k in np.unique(steps):
        sel = steps == k
        A, B, C = a[sel], b[sel], d[sel]
        for i in range(k + 1):
            for j in range(k + 1 - i):
                q = A + (i / k) * (B - A) + (j / k) * (C - A)
                ii = ((q - lo) / h).astype(int); occ[ii[:, 0], ii[:, 1], ii[:, 2]] = True
    occ = ndimage.binary_dilation(occ, iterations=close)
    lab, _ = ndimage.label(~occ)
    exterior = lab == lab[0, 0, 0]

    def outside(q):
        ii = np.clip(((q - lo) / h).astype(int), 0, dims - 1)
        return exterior[ii[:, 0], ii[:, 1], ii[:, 2]]

    out = np.zeros(len(c), bool)
    for dist in ((close + 1.2) * h, (close + 2.2) * h, (close + 3.5) * h):
        out |= outside(c + dist * n) | outside(c - dist * n)
    return out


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


def build(m, sx, outer, target: int):
    import pyfqmr
    from scipy.spatial import cKDTree

    P = m["xyz"]; nq = len(m["quad"])
    tris = np.concatenate([m["quad"][:, [0, 1, 2]], m["quad"][:, [0, 2, 3]], m["tri"]])
    owner = np.concatenate([np.arange(nq), np.arange(nq), nq + np.arange(len(m["tri"]))])
    keep = outer[owner]; T = tris[keep]; o = owner[keep]
    used, inv = np.unique(T.ravel(), return_inverse=True)
    V, F = P[used], inv.reshape(-1, 3)
    acc = np.zeros(len(used)); cnt = np.zeros(len(used))
    np.add.at(acc, F.ravel(), np.repeat(sx[o], 3)); np.add.at(cnt, F.ravel(), 1)
    sv = acc / np.maximum(cnt, 1)
    simp = pyfqmr.Simplify(); simp.setMesh(V, F)
    simp.simplify_mesh(target_count=target, aggressiveness=6, preserve_border=True, verbose=0)
    V2, F2, _ = simp.getMesh()
    dist, near = cKDTree(V).query(V2, k=4)
    wt = 1.0 / np.maximum(dist, 1.0); wt /= wt.sum(1, keepdims=True)
    s2 = (sv[near] * wt).sum(1)
    fn = np.cross(V2[F2[:, 1]] - V2[F2[:, 0]], V2[F2[:, 2]] - V2[F2[:, 0]])
    vn = np.zeros_like(V2)
    for k in range(3):
        np.add.at(vn, F2[:, k], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    x_lo, x_hi = P[:, 0].min(), P[:, 0].max(); u = (V2[:, 0] - x_lo) / (x_hi - x_lo)
    deck = float(np.percentile(V2[(u > 0.4) & (u < 0.6) & (vn[:, 2] > 0.85), 2], 60))
    kind = np.zeros(len(V2), np.uint8)
    kind[(np.abs(V2[:, 2] - deck) < 900) & (vn[:, 2] > 0.8)] = 2       # 상갑판
    above = V2[:, 2] > deck + 1500
    kind[above & (u > 0.25)] = 3                                       # 갑판 위 설비
    kind[above & (u <= 0.25)] = 1                                      # 거주구와 연돌
    return V2, F2, s2, kind, deck


def write(path, V, F, s, kind, deck, curve, label, source):
    lo, hi = V.min(0), V.max(0)
    q = np.round((V - lo) / (hi - lo) * 65535).astype(np.uint16)
    lim = float(np.percentile(np.abs(s), 98))
    si = np.clip(np.round(s / lim * 127), -127, 127).astype(np.int8)
    index = F.astype(np.uint16 if len(V) < 65536 else np.uint32)
    head = {"format": "hitess-hull-1", "verts": int(len(V)), "tris": int(len(F)), "index": "u16" if index.dtype == np.uint16 else "u32",
            "bbox_mm": [lo.round(1).tolist(), hi.round(1).tolist()], "axes": "x=길이(선미→선수) y=폭 z=높이, 위치 u16 정규화",
            "stress": "길이 방향 막 응력 / p98, i8", "kind": "u8 0 선체 1 거주구 2 상갑판 3 갑판 위 설비", "deck_mm": round(deck, 1),
            "deflection": [round(float(v), 4) for v in curve], "case": label, "source": source}
    hb = json.dumps(head, ensure_ascii=False).encode("utf-8"); hb += b" " * ((4 - len(hb) % 4) % 4)
    with open(path, "wb") as f:
        f.write(b"HULL"); f.write(struct.pack("<I", len(hb))); f.write(hb)
        for a in (q, index, si, kind):
            raw = a.tobytes(); f.write(raw); f.write(b"\0" * ((4 - len(raw) % 4) % 4))
    return head


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bdf"); ap.add_argument("op2"); ap.add_argument("out")
    ap.add_argument("--subcase", type=int, default=1)
    ap.add_argument("--target", type=int, default=40000, help="삼각형 수")
    ap.add_argument("--voxel", type=float, default=600.0, help="겉면 고르기 칸 크기(mm)")
    ap.add_argument("--close", type=int, default=4, help="개구부를 막는 부풀리기 칸 수")
    a = ap.parse_args()
    m = read_model(a.bdf, a.op2, a.subcase)
    sx, n, c = longitudinal_stress(m)
    outer = outer_elements(m, n, c, a.voxel, a.close)
    V, F, s, kind, deck = build(m, sx, outer, a.target)
    curve = deflection_curve(m["xyz"], m["disp"])
    head = write(a.out, V, F, s, kind, deck, curve, m["label"], os.path.splitext(os.path.basename(a.bdf))[0])
    print(f"겉면 요소 {int(outer.sum())} / {len(outer)}, 정점 {head['verts']}, 삼각형 {head['tris']}, 상갑판 {head['deck_mm']}mm, {os.path.getsize(a.out)} 바이트")


if __name__ == "__main__":
    main()
