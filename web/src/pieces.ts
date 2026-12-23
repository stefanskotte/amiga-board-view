import * as THREE from 'three'
import type { Prim } from './packages'

/** Unit pieces the parts are built from (packages.ts), 1 across and 1 high, centred on the origin, z up:
 *  a box, a standing and a lying (along x) cylinder, a standing half-cylinder whose round side faces +y, a square base
 *  with the two corners at +x cut off, and the slice of a standing cylinder that lies beyond x = -0.25. */
export function unit(s: Prim['s']): THREE.BufferGeometry {
  if (s === 'box') return new THREE.BoxGeometry(1, 1, 1)
  if (s === 'cyl') return new THREE.CylinderGeometry(0.5, 0.5, 1, 24).rotateX(Math.PI / 2)
  if (s === 'rod') return new THREE.CylinderGeometry(0.5, 0.5, 1, 16).rotateZ(Math.PI / 2)
  if (s === 'base' || s === 'slice') {
    const f = new THREE.Shape(), k = 0.3, a = Math.acos(0.5)   // the slice's chord meets the circle at 180 degrees -+ a
    if (s === 'base') f.moveTo(-0.5, -0.5).lineTo(0.5 - k, -0.5).lineTo(0.5, -0.5 + k).lineTo(0.5, 0.5 - k).lineTo(0.5 - k, 0.5).lineTo(-0.5, 0.5)
    else f.absarc(0, 0, 0.5, Math.PI - a, Math.PI + a, false)
    return new THREE.ExtrudeGeometry(f, { depth: 1, bevelEnabled: false, curveSegments: 12 }).translate(0, 0, -0.5)
  }
  return new THREE.CylinderGeometry(0.5, 0.5, 1, 16, 1, false, 0, Math.PI).rotateX(Math.PI / 2).rotateZ(Math.PI / 2)   // the half lies on +x until turned
}
