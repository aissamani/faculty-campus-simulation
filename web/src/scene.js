/**
 * Three.js Scene Controller: WebGLRenderer, OrbitControls, Sun/Sky cycle (07:30-18:00),
 * soft shadows, camera presets, raycasting, and overhead Minimap renderer.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CampusBuilder } from "./campus.js";
import { AgentManager } from "./agents.js";
import { CAMERA_PRESETS, ROOM_LAYOUTS } from "./layout.js";

export class CampusScene {
  constructor(canvas, minimapCanvas) {
    this.canvas = canvas;
    this.minimapCanvas = minimapCanvas;
    this.minimapCtx = minimapCanvas ? minimapCanvas.getContext("2d") : null;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x93c5fd);
    this.scene.fog = new THREE.FogExp2(0x93c5fd, 0.0022);

    this.camera = new THREE.PerspectiveCamera(
      48,
      window.innerWidth / window.innerHeight,
      0.5,
      600
    );
    this.camera.position.set(...CAMERA_PRESETS.overview.pos);

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.maxPolarAngle = Math.PI / 2 - 0.04;
    this.controls.minDistance = 8;
    this.controls.maxDistance = 240;
    this.controls.target.set(...CAMERA_PRESETS.overview.target);

    // Lighting: Hemisphere + Directional Sun with soft shadows
    this.hemiLight = new THREE.HemisphereLight(0xe0f2fe, 0x334155, 0.65);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xfffbeb, 1.8);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.set(2048, 2048);
    this.sunLight.shadow.camera.near = 10;
    this.sunLight.shadow.camera.far = 300;
    const d = 115;
    this.sunLight.shadow.camera.left = -d;
    this.sunLight.shadow.camera.right = d;
    this.sunLight.shadow.camera.top = d;
    this.sunLight.shadow.camera.bottom = -d;
    this.sunLight.shadow.bias = -0.0005;
    this.scene.add(this.sunLight);

    this.campus = new CampusBuilder(this.scene).build();
    this.agents = new AgentManager(this.scene, 1440, 80);

    // Smooth camera preset transition
    this._camAnim = null;

    // "Walk as Student" free-roam avatar state
    this.walkMode = false;
    this.walkFirstPerson = false;
    this.walkPos = new THREE.Vector3(0, 0, 8);
    this.walkYaw = 0; // 0 faces -Z (North into Main Foyer & Central Hallway)
    this.walkPitch = -0.06;
    this.walkWalkPhase = 0;
    this._keys = new Set();
    this._isDraggingLook = false;
    this._lastLookX = 0;
    this._lastLookY = 0;
    this.onWalkModeChange = null;
    this._initPlayerAvatar();
    this._bindWalkInputs();

    window.addEventListener("resize", () => this.onResize());
  }

  _initPlayerAvatar() {
    this.playerAvatar = new THREE.Group();
    const shirtMat = new THREE.MeshStandardMaterial({ color: 0x06b6d4, roughness: 0.45 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.7 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xfde68a, roughness: 0.5 });

    const legGeo = new THREE.BoxGeometry(0.12, 0.54, 0.13);
    legGeo.translate(0, -0.27, 0);
    this._pLegL = new THREE.Mesh(legGeo, pantsMat);
    this._pLegL.position.set(-0.09, 0.54, 0);
    this._pLegR = new THREE.Mesh(legGeo, pantsMat);
    this._pLegR.position.set(0.09, 0.54, 0);

    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.50, 0.20), shirtMat);
    torso.position.y = 0.81;
    torso.castShadow = true;

    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.07, 0.1, 8), skinMat);
    neck.position.y = 1.11;

    const head = new THREE.Mesh(new THREE.SphereGeometry(0.16, 10, 10), skinMat);
    head.position.y = 1.28;
    head.castShadow = true;

    const armGeo = new THREE.BoxGeometry(0.09, 0.44, 0.10);
    armGeo.translate(0, -0.20, 0);
    this._pArmL = new THREE.Mesh(armGeo, shirtMat);
    this._pArmL.position.set(-0.22, 1.02, 0);
    this._pArmR = new THREE.Mesh(armGeo, shirtMat);
    this._pArmR.position.set(0.22, 1.02, 0);

    const pack = new THREE.Mesh(
      new THREE.BoxGeometry(0.26, 0.36, 0.14),
      new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.55 })
    );
    pack.position.set(0, 0.84, 0.16);

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.34, 0.44, 24),
      new THREE.MeshBasicMaterial({ color: 0x22d3ee, side: THREE.DoubleSide })
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.04;

    this.playerAvatar.add(
      this._pLegL,
      this._pLegR,
      torso,
      neck,
      head,
      this._pArmL,
      this._pArmR,
      pack,
      ring
    );
    this.playerAvatar.visible = false;
    this.scene.add(this.playerAvatar);
  }

  _bindWalkInputs() {
    window.addEventListener("keydown", (e) => {
      if (!this.walkMode) return;
      if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.code)) {
        e.preventDefault();
      }
      if (e.code === "Escape") {
        this.setWalkMode(false);
        return;
      }
      if (e.code === "KeyV") {
        this.setWalkFirstPerson(!this.walkFirstPerson);
        return;
      }
      this._keys.add(e.code);
    });

    window.addEventListener("keyup", (e) => {
      this._keys.delete(e.code);
    });

    this.canvas.addEventListener("pointerdown", (e) => {
      if (!this.walkMode) return;
      this._isDraggingLook = true;
      this._lastLookX = e.clientX;
      this._lastLookY = e.clientY;
    });

    window.addEventListener("pointermove", (e) => {
      if (!this.walkMode || !this._isDraggingLook) return;
      const dx = e.clientX - this._lastLookX;
      const dy = e.clientY - this._lastLookY;
      this._lastLookX = e.clientX;
      this._lastLookY = e.clientY;
      this.walkYaw -= dx * 0.005;
      this.walkPitch = Math.max(-0.55, Math.min(0.55, this.walkPitch - dy * 0.004));
    });

    window.addEventListener("pointerup", () => {
      this._isDraggingLook = false;
    });
  }

  setWalkMode(enabled) {
    this.walkMode = Boolean(enabled);
    this._keys.clear();
    this._isDraggingLook = false;
    this.controls.enabled = !this.walkMode;
    this.playerAvatar.visible = this.walkMode && !this.walkFirstPerson;
    if (this.walkMode) {
      this._camAnim = null;
      if (!this._isWalkable(this.walkPos.x, this.walkPos.z)) {
        this.walkPos.set(0, 0, 8);
        this.walkYaw = 0;
      }
    }
    if (typeof this.onWalkModeChange === "function") {
      this.onWalkModeChange(this.walkMode, this.walkFirstPerson);
    }
  }

  setWalkFirstPerson(fp) {
    this.walkFirstPerson = Boolean(fp);
    this.playerAvatar.visible = this.walkMode && !this.walkFirstPerson;
    if (typeof this.onWalkModeChange === "function") {
      this.onWalkModeChange(this.walkMode, this.walkFirstPerson);
    }
  }

  _isWalkable(x, z) {
    // Outer bounds
    if (x < -87.4 || x > 90.4 || z < -25.6 || z > 66.0) return false;
    // Central hallway spine
    if (x >= -87.4 && x <= 90.4 && z >= -3.1 && z <= 3.1) return true;
    // Grand entrance foyer
    if (x >= -5.4 && x <= 5.4 && z >= 2.8 && z <= 22.0) return true;
    // Outdoor garden (avoid fountain basin center)
    if (x >= -78 && x <= 78 && z >= 21.0 && z <= 66.0) {
      return Math.hypot(x, z - 42) >= 4.55;
    }
    // Inside any room or through its doorway
    for (const rm of Object.values(ROOM_LAYOUTS)) {
      if (rm.type === "outdoor") continue;
      if (Math.abs(x - rm.doorX) <= 0.88 && Math.abs(z - rm.doorZ) <= 0.85) {
        return true;
      }
      if (
        x >= rm.x - rm.w / 2 + 0.45 &&
        x <= rm.x + rm.w / 2 - 0.45 &&
        z >= rm.z - rm.d / 2 + 0.45 &&
        z <= rm.z + rm.d / 2 - 0.45
      ) {
        return true;
      }
    }
    return false;
  }

  _getWalkFloorY(x, z) {
    for (const rm of Object.values(ROOM_LAYOUTS)) {
      if (rm.type !== "amphi") continue;
      if (
        x >= rm.x - rm.w / 2 &&
        x <= rm.x + rm.w / 2 &&
        z >= rm.z - rm.d / 2 &&
        z <= rm.z + rm.d / 2
      ) {
        if (z <= rm.z + 5.0) {
          const row = Math.max(0, Math.min(9, (z - (rm.z - 6.0)) / 1.15));
          return 0.25 + (9 - row) * 0.28;
        }
        return z >= rm.z + 6.4 ? 0.35 : 0.05;
      }
    }
    return 0.0;
  }

  _updateWalkController(dtSec) {
    const turnSpeed = 2.1;
    const sprint = this._keys.has("ShiftLeft") || this._keys.has("ShiftRight");
    const moveSpeed = sprint ? 16.0 : 8.5;

    if (this._keys.has("ArrowLeft") || this._keys.has("KeyA")) this.walkYaw += turnSpeed * dtSec;
    if (this._keys.has("ArrowRight") || this._keys.has("KeyD")) this.walkYaw -= turnSpeed * dtSec;

    let fwd = 0;
    if (this._keys.has("ArrowUp") || this._keys.has("KeyW")) fwd += 1;
    if (this._keys.has("ArrowDown") || this._keys.has("KeyS")) fwd -= 1;

    if (fwd !== 0) {
      const dx = -Math.sin(this.walkYaw) * fwd * moveSpeed * dtSec;
      const dz = -Math.cos(this.walkYaw) * fwd * moveSpeed * dtSec;
      if (this._isWalkable(this.walkPos.x + dx, this.walkPos.z)) {
        this.walkPos.x += dx;
      }
      if (this._isWalkable(this.walkPos.x, this.walkPos.z + dz)) {
        this.walkPos.z += dz;
      }
      this.walkWalkPhase += dtSec * (sprint ? 14 : 9);
    }

    this.walkPos.y = this._getWalkFloorY(this.walkPos.x, this.walkPos.z);

    const bob = fwd !== 0 ? Math.abs(Math.sin(this.walkWalkPhase)) * 0.06 : 0;
    const stride = fwd !== 0 ? Math.sin(this.walkWalkPhase) * 0.55 : 0;
    this._pLegL.rotation.x = stride;
    this._pLegR.rotation.x = -stride;
    this._pArmL.rotation.x = -stride * 0.8;
    this._pArmR.rotation.x = stride * 0.8;
    this.playerAvatar.position.set(this.walkPos.x, this.walkPos.y + bob, this.walkPos.z);
    this.playerAvatar.rotation.y = this.walkYaw;
    this.playerAvatar.visible = !this.walkFirstPerson;

    const lookDirX = -Math.sin(this.walkYaw) * Math.cos(this.walkPitch);
    const lookDirY = Math.sin(this.walkPitch);
    const lookDirZ = -Math.cos(this.walkYaw) * Math.cos(this.walkPitch);

    if (this.walkFirstPerson) {
      this.camera.position.set(this.walkPos.x, this.walkPos.y + 1.62 + bob, this.walkPos.z);
      this.camera.lookAt(
        this.camera.position.x + lookDirX * 10,
        this.camera.position.y + lookDirY * 10,
        this.camera.position.z + lookDirZ * 10
      );
    } else {
      const camBack = 3.4;
      const camUp = 2.25;
      this.camera.position.set(
        this.walkPos.x + Math.sin(this.walkYaw) * camBack,
        this.walkPos.y + camUp,
        this.walkPos.z + Math.cos(this.walkYaw) * camBack
      );
      this.camera.lookAt(
        this.walkPos.x + lookDirX * 6,
        this.walkPos.y + 1.35 + lookDirY * 6,
        this.walkPos.z + lookDirZ * 6
      );
    }
  }

  onResize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  }

  setCameraPreset(key) {
    const preset = CAMERA_PRESETS[key];
    if (!preset) return;
    if (this.walkMode) {
      this.setWalkMode(false);
    }
    this._camAnim = {
      startPos: this.camera.position.clone(),
      startTarget: this.controls.target.clone(),
      endPos: new THREE.Vector3(...preset.pos),
      endTarget: new THREE.Vector3(...preset.target),
      progress: 0,
    };
  }

  loadTrace(trace) {
    this.agents.loadTrace(trace);
  }

  updateSunAndSky(minuteOfDay) {
    // 0 = 07:30, 300 = 12:30 (solar noon), 630 = 18:00
    const frac = Math.max(0, Math.min(1, minuteOfDay / 630));
    const elevationAngle = Math.sin(frac * Math.PI * 0.85 + 0.15) * (Math.PI * 0.42);
    const azimuthAngle = (frac - 0.5) * Math.PI * 0.85; // East -> South -> West

    const dist = 140;
    const y = Math.max(18, Math.sin(elevationAngle) * dist);
    const horiz = Math.cos(elevationAngle) * dist;
    this.sunLight.position.set(
      Math.sin(azimuthAngle) * horiz,
      y,
      Math.cos(azimuthAngle) * horiz * 0.65
    );

    // Sky & sun warmth curve
    const morningCol = new THREE.Color(0xfdba74); // warm 07:30 sunrise
    const noonCol = new THREE.Color(0x7dd3fc);    // crisp daytime sky
    const duskCol = new THREE.Color(0xfb923c);    // 18:00 golden-hour dusk

    const sky = new THREE.Color();
    if (frac < 0.35) {
      sky.lerpColors(morningCol, noonCol, frac / 0.35);
    } else if (frac < 0.78) {
      sky.copy(noonCol);
    } else {
      sky.lerpColors(noonCol, duskCol, (frac - 0.78) / 0.22);
    }
    this.scene.background.copy(sky);
    this.scene.fog.color.copy(sky);

    const sunColor = new THREE.Color();
    if (frac < 0.25 || frac > 0.8) {
      sunColor.setHex(0xffedd5);
      this.sunLight.intensity = 1.35;
    } else {
      sunColor.setHex(0xfffbeb);
      this.sunLight.intensity = 1.9;
    }
    this.sunLight.color.copy(sunColor);
    this.campus.updateTimeOfDayLighting(minuteOfDay);
  }

  renderMinimap(snapshot) {
    if (!this.minimapCtx || !this.minimapCanvas) return;
    const ctx = this.minimapCtx;
    const w = this.minimapCanvas.width;
    const h = this.minimapCanvas.height;

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, w, h);

    // Map world X in [-92, +95] -> [6, w-6], Z in [-28, +66] -> [6, h-6]
    const toPx = (x, z) => [
      6 + ((x + 92) / 187) * (w - 12),
      6 + ((z + 28) / 94) * (h - 12),
    ];

    // Hallway
    const [hx0, hz0] = toPx(-88, -3.5);
    const [hx1, hz1] = toPx(91, 3.5);
    ctx.fillStyle = "#334155";
    ctx.fillRect(hx0, hz0, hx1 - hx0, hz1 - hz0);

    // Rooms
    for (const rm of Object.values(ROOM_LAYOUTS)) {
      const [x0, z0] = toPx(rm.x - rm.w / 2, rm.z - rm.d / 2);
      const [x1, z1] = toPx(rm.x + rm.w / 2, rm.z + rm.d / 2);
      const snapRoom = snapshot?.rooms?.[rm.id];
      const util = snapRoom?.util ?? 0;

      if (rm.type === "outdoor") {
        ctx.fillStyle = "rgba(21, 128, 61, 0.35)";
      } else if (snapRoom?.state === "OUT_OF_SERVICE") {
        ctx.fillStyle = "#475569";
      } else if (util > 0.75) {
        ctx.fillStyle = "rgba(239, 68, 68, 0.65)";
      } else if (util > 0.35) {
        ctx.fillStyle = "rgba(250, 204, 21, 0.55)";
      } else {
        ctx.fillStyle = "rgba(56, 189, 248, 0.25)";
      }
      ctx.fillRect(x0, z0, x1 - x0, z1 - z0);
      ctx.strokeStyle = "#475569";
      ctx.lineWidth = 1;
      ctx.strokeRect(x0, z0, x1 - x0, z1 - z0);
    }

    // Active agents
    for (const dot of this.agents.activeDots) {
      const [px, pz] = toPx(dot.x, dot.z);
      ctx.fillStyle = dot.role === "teacher" ? "#ffffff" : "#38bdf8";
      ctx.fillRect(px - 1, pz - 1, 2, 2);
    }

    // Player or camera target marker
    const [cx, cz] = this.walkMode
      ? toPx(this.walkPos.x, this.walkPos.z)
      : toPx(this.controls.target.x, this.controls.target.z);
    ctx.strokeStyle = this.walkMode ? "#22d3ee" : "#facc15";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.arc(cx, cz, 4, 0, Math.PI * 2);
    ctx.stroke();
  }

  tick(dtSec, simTimeMin, snapshot, meta, options) {
    if (this.walkMode) {
      this._updateWalkController(dtSec);
    } else {
      if (this._camAnim) {
        this._camAnim.progress = Math.min(1, this._camAnim.progress + dtSec * 2.4);
        const e = 1 - Math.pow(1 - this._camAnim.progress, 3);
        this.camera.position.lerpVectors(this._camAnim.startPos, this._camAnim.endPos, e);
        this.controls.target.lerpVectors(this._camAnim.startTarget, this._camAnim.endTarget, e);
        if (this._camAnim.progress >= 1) this._camAnim = null;
      }
      this.controls.update();
    }
    this.updateSunAndSky(simTimeMin);
    this.campus.updateDynamicVisuals(snapshot, meta, options);
    this.agents.update(simTimeMin, options.elapsedSec ?? 0);
    this.renderMinimap(snapshot);
    this.renderer.render(this.scene, this.camera);
  }
}
