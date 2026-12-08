/**
 * Instanced articulated Student & White-Coated Teacher Walkers driven by real trace keyframes.
 * Students (up to 1440) and Teachers (80) feature multi-part human silhouettes
 * (head/neck, torso, backpack or white coat, swinging arms, striding/seated legs).
 */

import * as THREE from "three";
import { campusPathfinder } from "./pathfinding.js";
import { getRoomSeatPosition, getTeacherPosition, GARDEN_BENCH_SPOTS } from "./layout.js";

const WALK_SPEED_M_PER_MIN = 82.0; // ~1.37 m/s realistic indoor walking speed

function computePolylineLengths(pts) {
  const cum = [0];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const dx = pts[i].x - pts[i - 1].x;
    const dy = pts[i].y - pts[i - 1].y;
    const dz = pts[i].z - pts[i - 1].z;
    total += Math.hypot(dx, dy, dz);
    cum.push(total);
  }
  return { pts, cum, total };
}

function samplePolyline(poly, dist) {
  const { pts, cum, total } = poly;
  if (pts.length === 0) return { x: 0, y: 0, z: 0, yaw: 0, moving: false };
  if (dist >= total || total < 1e-4) {
    const last = pts[pts.length - 1];
    const prev = pts.length > 1 ? pts[pts.length - 2] : last;
    return {
      x: last.x,
      y: last.y,
      z: last.z,
      yaw: Math.atan2(last.x - prev.x, last.z - prev.z),
      moving: false,
    };
  }
  for (let i = 1; i < pts.length; i++) {
    if (dist <= cum[i]) {
      const segLen = Math.max(1e-5, cum[i] - cum[i - 1]);
      const alpha = (dist - cum[i - 1]) / segLen;
      const p0 = pts[i - 1];
      const p1 = pts[i];
      return {
        x: p0.x + (p1.x - p0.x) * alpha,
        y: p0.y + (p1.y - p0.y) * alpha,
        z: p0.z + (p1.z - p0.z) * alpha,
        yaw: Math.atan2(p1.x - p0.x, p1.z - p0.z),
        moving: true,
      };
    }
  }
  const last = pts[pts.length - 1];
  return { x: last.x, y: last.y, z: last.z, yaw: 0, moving: false };
}

function createRigSet(scene, count, isTeacher) {
  // Pivot-translated limb geometries so rotation.x swings around hip/shoulder cleanly
  const legGeo = new THREE.BoxGeometry(0.115, 0.54, 0.13);
  legGeo.translate(0, -0.27, 0);

  const armGeo = new THREE.BoxGeometry(0.085, 0.44, 0.095);
  armGeo.translate(0, -0.20, 0);

  const torsoGeo = new THREE.BoxGeometry(0.32, 0.48, 0.19);
  const neckGeo = new THREE.CylinderGeometry(0.055, 0.065, 0.10, 8);
  const headGeo = new THREE.SphereGeometry(0.145, 9, 9);
  const extraGeo = isTeacher
    ? new THREE.BoxGeometry(0.36, 0.34, 0.22)  // White coat lower skirt
    : new THREE.BoxGeometry(0.24, 0.32, 0.12); // Student backpack

  const skinMat = new THREE.MeshStandardMaterial({
    color: isTeacher ? 0xfef3c7 : 0xfde68a,
    roughness: 0.55,
  });
  const pantsMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.72 });
  const torsoMat = isTeacher
    ? new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35, metalness: 0.04 })
    : new THREE.MeshStandardMaterial({ roughness: 0.55 });
  const armMat = isTeacher
    ? torsoMat
    : new THREE.MeshStandardMaterial({ roughness: 0.55 });
  const extraMat = isTeacher
    ? torsoMat
    : new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.68 });

  const rig = {
    torso: new THREE.InstancedMesh(torsoGeo, torsoMat, count),
    neck: new THREE.InstancedMesh(neckGeo, skinMat, count),
    head: new THREE.InstancedMesh(headGeo, skinMat, count),
    armL: new THREE.InstancedMesh(armGeo, armMat, count),
    armR: new THREE.InstancedMesh(armGeo, armMat, count),
    legL: new THREE.InstancedMesh(legGeo, pantsMat, count),
    legR: new THREE.InstancedMesh(legGeo, pantsMat, count),
    extra: new THREE.InstancedMesh(extraGeo, extraMat, count),
  };

  for (const im of Object.values(rig)) {
    im.castShadow = true;
    im.frustumCulled = false;
    scene.add(im);
  }
  return rig;
}

export class AgentManager {
  constructor(scene, maxStudents = 1440, maxTeachers = 80) {
    this.scene = scene;
    this.maxStudents = maxStudents;
    this.maxTeachers = maxTeachers;

    // Group keyframes by reusable slot
    this.studentTracks = Array.from({ length: maxStudents }, () => []);
    this.teacherTracks = Array.from({ length: maxTeachers }, () => []);
    this._pathCache = new Map();

    this.studRig = createRigSet(scene, maxStudents, false);
    this.teachRig = createRigSet(scene, maxTeachers, true);

    // Distinct cool student palette so crisp white teachers (#ffffff) stand out clearly
    const palette = [0x0284c7, 0x0ea5e9, 0x2563eb, 0x0d9488, 0x0369a1];
    const col = new THREE.Color();
    for (let i = 0; i < maxStudents; i++) {
      col.setHex(palette[i % palette.length]);
      this.studRig.torso.setColorAt(i, col);
      this.studRig.armL.setColorAt(i, col);
      this.studRig.armR.setColorAt(i, col);
    }
    for (const im of [this.studRig.torso, this.studRig.armL, this.studRig.armR]) {
      if (im.instanceColor) im.instanceColor.needsUpdate = true;
    }

    this._rootObj = new THREE.Object3D();
    this._partObj = new THREE.Object3D();
    this._partMat = new THREE.Matrix4();
    this.activeDots = []; // [{x, z, role}] for minimap
    this.hideAll();
  }

  _hideRigSlot(rig, idx, zeroMat) {
    for (const im of Object.values(rig)) {
      im.setMatrixAt(idx, zeroMat);
    }
  }

  hideAll() {
    this._rootObj.scale.set(0, 0, 0);
    this._rootObj.position.set(0, -20, 0);
    this._rootObj.updateMatrix();
    const zero = this._rootObj.matrix;
    for (let i = 0; i < this.maxStudents; i++) this._hideRigSlot(this.studRig, i, zero);
    for (let i = 0; i < this.maxTeachers; i++) this._hideRigSlot(this.teachRig, i, zero);
    this._commitMatrices();
  }

  _commitMatrices() {
    for (const im of Object.values(this.studRig)) im.instanceMatrix.needsUpdate = true;
    for (const im of Object.values(this.teachRig)) im.instanceMatrix.needsUpdate = true;
  }

  loadTrace(trace) {
    this.studentTracks = Array.from({ length: this.maxStudents }, () => []);
    this.teacherTracks = Array.from({ length: this.maxTeachers }, () => []);
    this._pathCache.clear();

    for (const ag of trace.agents || []) {
      const targetArr = ag.role === "teacher" ? this.teacherTracks : this.studentTracks;
      const slot = ag.slot;
      if (slot >= 0 && slot < targetArr.length) {
        for (const kf of ag.kf) {
          targetArr[slot].push(kf);
        }
      }
    }

    for (const track of this.studentTracks) track.sort((a, b) => a.t - b.t);
    for (const track of this.teacherTracks) track.sort((a, b) => a.t - b.t);
  }

  _getTransitionPoly(prevKf, curKf, slot, isTeacher = false) {
    const fromRoom = prevKf ? prevKf.room : "OFF_CAMPUS";
    const fromSeat = prevKf ? prevKf.seat : null;
    const key = `${isTeacher ? "T" : "S"}:${fromRoom}:${fromSeat}->${curKf.room}:${curKf.seat}:${slot % 19}`;
    let poly = this._pathCache.get(key);
    if (!poly) {
      const pts = campusPathfinder.findPath(fromRoom, fromSeat, curKf.room, curKf.seat, slot);
      if (isTeacher && pts.length > 0 && curKf.room !== "OFF_CAMPUS") {
        const tp = getTeacherPosition(curKf.room, curKf.seat, slot);
        pts[pts.length - 1] = { x: tp.x, y: tp.y, z: tp.z };
      }
      if (isTeacher && prevKf && prevKf.room !== "OFF_CAMPUS" && pts.length > 0) {
        const fp = getTeacherPosition(prevKf.room, prevKf.seat, slot);
        pts[0] = { x: fp.x, y: fp.y, z: fp.z };
      }
      poly = computePolylineLengths(pts);
      this._pathCache.set(key, poly);
    }
    return poly;
  }

  _isSeatedRoom(roomId, seat, slot) {
    if (seat === null || seat === undefined || seat < 0) return false;
    if (roomId === "OUTDOOR") {
      return (slot % (GARDEN_BENCH_SPOTS.length + 60)) < GARDEN_BENCH_SPOTS.length;
    }
    return roomId !== "PRINTER" && roomId !== "OFF_CAMPUS";
  }

  _evalTrack(track, t, slot, isTeacher = false) {
    if (!track || track.length === 0 || t < track[0].t) return null;

    let lo = 0;
    let hi = track.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (track[mid].t <= t) lo = mid;
      else hi = mid - 1;
    }
    const cur = track[lo];
    const prev = lo > 0 ? track[lo - 1] : null;
    const dt = t - cur.t;

    if (cur.room === "OFF_CAMPUS") {
      if (!prev || dt > 1.2) return null;
      const poly = this._getTransitionPoly(prev, cur, slot, isTeacher);
      const pos = samplePolyline(poly, dt * WALK_SPEED_M_PER_MIN);
      return pos.moving ? { ...pos, seated: false } : null;
    }

    if (!prev || prev.room === "OFF_CAMPUS" || prev.room !== cur.room) {
      const poly = this._getTransitionPoly(prev, cur, slot, isTeacher);
      const pos = samplePolyline(poly, dt * WALK_SPEED_M_PER_MIN);
      if (pos.moving) return { ...pos, seated: false };
    }

    if (isTeacher) {
      const tp = getTeacherPosition(cur.room, cur.seat, slot);
      const seated = cur.seat !== -1 && this._isSeatedRoom(cur.room, cur.seat, slot);
      return { x: tp.x, y: tp.y, z: tp.z, yaw: tp.yaw ?? 0, moving: false, seated };
    }

    const pt = getRoomSeatPosition(cur.room, cur.seat, slot);
    const seated = this._isSeatedRoom(cur.room, cur.seat, slot);
    return { x: pt.x, y: pt.y, z: pt.z, yaw: 0, moving: false, seated };
  }

  _writeRigPose(rig, idx, pose, phase, scaleXZ, scaleY, isTeacher) {
    const root = this._rootObj;
    const part = this._partObj;
    const bob = pose.moving ? Math.abs(Math.sin(phase)) * 0.055 : 0;
    const seatDrop = pose.seated ? -0.18 : 0;

    root.position.set(pose.x, pose.y + bob + seatDrop, pose.z);
    root.rotation.set(0, pose.yaw, 0);
    root.scale.set(scaleXZ, scaleY, scaleXZ);
    root.updateMatrix();
    const baseMat = root.matrix;

    const place = (im, x, y, z, rx = 0, ry = 0, rz = 0) => {
      part.position.set(x, y, z);
      part.rotation.set(rx, ry, rz);
      part.scale.set(1, 1, 1);
      part.updateMatrix();
      this._partMat.multiplyMatrices(baseMat, part.matrix);
      im.setMatrixAt(idx, this._partMat);
    };

    const legSwing = pose.moving ? Math.sin(phase) * 0.58 : (pose.seated ? -1.32 : 0);
    const legSwingR = pose.moving ? -legSwing : legSwing;
    const armSwing = pose.moving ? -Math.sin(phase) * 0.48 : (pose.seated ? -0.35 : 0);
    const armSwingR = pose.moving ? -armSwing : armSwing;

    // Legs (hip pivot at y=0.54)
    place(rig.legL, -0.085, 0.54, 0, legSwing, 0, 0);
    place(rig.legR, 0.085, 0.54, 0, legSwingR, 0, 0);

    // Torso, Neck & Head
    place(rig.torso, 0, 0.80, 0);
    place(rig.neck, 0, 1.09, 0);
    place(rig.head, 0, 1.24, 0);

    // Shoulders / Arms
    place(rig.armL, -0.205, 1.01, 0, armSwing, 0, 0.06);
    place(rig.armR, 0.205, 1.01, 0, armSwingR, 0, -0.06);

    // Teacher lower white coat skirt vs Student backpack
    if (isTeacher) {
      place(rig.extra, 0, 0.52, 0);
    } else {
      place(rig.extra, 0, 0.82, -0.145);
    }
  }

  update(simTimeMin, elapsedSec = 0) {
    this.activeDots.length = 0;
    this._rootObj.scale.set(0, 0, 0);
    this._rootObj.position.set(0, -20, 0);
    this._rootObj.updateMatrix();
    const zero = this._rootObj.matrix.clone();

    for (let s = 0; s < this.maxStudents; s++) {
      const pose = this._evalTrack(this.studentTracks[s], simTimeMin, s, false);
      if (!pose) {
        this._hideRigSlot(this.studRig, s, zero);
        continue;
      }
      this._writeRigPose(this.studRig, s, pose, elapsedSec * 9.5 + s * 0.7, 1.0, 1.0, false);
      this.activeDots.push({ x: pose.x, z: pose.z, role: "student" });
    }

    for (let tIdx = 0; tIdx < this.maxTeachers; tIdx++) {
      const pose = this._evalTrack(this.teacherTracks[tIdx], simTimeMin, tIdx + 2000, true);
      if (!pose) {
        this._hideRigSlot(this.teachRig, tIdx, zero);
        continue;
      }
      this._writeRigPose(this.teachRig, tIdx, pose, elapsedSec * 8.5 + tIdx * 0.9, 1.06, 1.05, true);
      this.activeDots.push({ x: pose.x, z: pose.z, role: "teacher" });
    }

    this._commitMatrices();
  }
}
