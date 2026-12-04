import * as THREE from 'three';
import { afterEach, expect, test, vi } from 'vitest';
import { makeSharedBounds, sharedIndexedGeometry } from './viewerEngine.js';

/**
 * 2026-12-04 — PID 7,825개 모델(E000354)의 첫 화면이 13초 걸린 원인: PID 마다 만든 형상 1만여 개가 모델 전체 절점 버퍼를
 * 같이 쓰는데, three.js 가 첫 그리기 때 형상마다 경계 구를 그 버퍼 전체로 다시 쟀다. 경계는 버퍼마다 한 번만 잰다.
 */
afterEach(() => vi.restoreAllMocks());

function positions(n) {
  const a = new Float32Array(n * 3);
  for (let i = 0; i < n; i += 1) { a[i * 3] = i; a[i * 3 + 1] = -i; a[i * 3 + 2] = 2 * i; }
  return new THREE.BufferAttribute(a, 3);
}

test('같은 절점 버퍼를 쓰는 형상은 경계를 한 번만 재고 모두 같은 경계를 쓴다', () => {
  const spy = vi.spyOn(THREE.BufferGeometry.prototype, 'computeBoundingSphere');
  const pos = positions(100);
  const grp = new THREE.BufferAttribute(new Float32Array(100), 1);
  const bounds = makeSharedBounds();
  const geos = [0, 1, 2].map((k) => sharedIndexedGeometry(pos, grp, new Uint32Array([k, k + 1]), bounds));
  expect(spy).toHaveBeenCalledTimes(1);
  for (const g of geos) {
    expect(g.boundingSphere).toBe(geos[0].boundingSphere);
    expect(g.boundingBox.max.x).toBe(99);   // 인덱스가 가리키는 절점만이 아니라 버퍼 전체(보수적) — 잘못 잘려 나가지 않는다
  }
  expect(geos[0].getAttribute('position')).toBe(pos);
  expect(geos[0].getAttribute('lbGroup')).toBe(grp);
});

test('절점 버퍼가 바뀌면(다른 모델) 경계를 다시 잰다', () => {
  const bounds = makeSharedBounds();
  const grp = new THREE.BufferAttribute(new Float32Array(200), 1);
  const a = sharedIndexedGeometry(positions(10), grp, new Uint32Array([0, 1]), bounds);
  const b = sharedIndexedGeometry(positions(200), grp, new Uint32Array([0, 1]), bounds);
  expect(a.boundingBox.max.x).toBe(9);
  expect(b.boundingBox.max.x).toBe(199);
});
