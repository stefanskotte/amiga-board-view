import * as THREE from 'three'
import type { Prim } from './packages'

/** Unit pieces the parts are built from (packages.ts), 1 across and 1 high, centred on the origin, z up:
 *  a box, a standing and a lying (along x) cylinder, and a standing half-cylinder whose round side faces +y. */
export function unit(s: Prim['s']): THREE.BufferGeometry {
  if (s === 'box') return new THREE.BoxGeometry(1, 1, 1)
  if (s === 'cyl') return new THREE.CylinderGeometry(0.5, 0.5, 1, 24).rotateX(Math.PI / 2)
  if (s === 'rod') return new THREE.CylinderGeometry(0.5, 0.5, 1, 16).rotateZ(Math.PI / 2)
  return new THREE.CylinderGeometry(0.5, 0.5, 1, 16, 1, false, 0, Math.PI).rotateX(Math.PI / 2).rotateZ(Math.PI / 2)   // the half lies on +x until turned
}
