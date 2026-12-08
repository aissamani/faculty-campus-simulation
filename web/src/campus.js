/**
 * Procedural 3D Faculty Campus Builder (Three.js).
 * Constructs hallway, 4 amphitheaters, 12 classrooms, 3 computer labs (90 PCs),
 * library (80 seats), cafeteria (3+1 counters), printing service, and outdoor garden.
 */

import * as THREE from "three";
import { HALLWAY_BOUNDS, ROOM_LAYOUTS, getRoomSeatPosition } from "./layout.js";

function makeCanvasTexture(width, height, drawFn) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  drawFn(ctx, width, height);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeFloorTileTexture() {
  return makeCanvasTexture(512, 512, (ctx, w, h) => {
    ctx.fillStyle = "#d8dee9";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#bcc5d3";
    ctx.lineWidth = 3;
    const step = 64;
    for (let i = 0; i <= w; i += step) {
      ctx.beginPath();
      ctx.moveTo(i, 0);
      ctx.lineTo(i, h);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, i);
      ctx.lineTo(w, i);
      ctx.stroke();
    }
    // Subtle speckle
    ctx.fillStyle = "rgba(100,116,139,0.08)";
    for (let i = 0; i < 400; i++) {
      ctx.fillRect((i * 73) % w, (i * 137) % h, 2, 2);
    }
  });
}

function makeSignTexture(title, subtitle, bg = "#1e293b", accent = "#38bdf8") {
  return makeCanvasTexture(512, 160, (ctx, w, h) => {
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = accent;
    ctx.fillRect(0, 0, 14, h);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 44px Inter, Segoe UI, sans-serif";
    ctx.fillText(title, 32, 72);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "28px Inter, Segoe UI, sans-serif";
    ctx.fillText(subtitle, 32, 122);
  });
}

function makeBoardTexture(label) {
  return makeCanvasTexture(512, 256, (ctx, w, h) => {
    ctx.fillStyle = "#164e3f";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#8b5a2b";
    ctx.lineWidth = 14;
    ctx.strokeRect(0, 0, w, h);
    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.font = "bold 28px monospace";
    ctx.fillText(label, 28, 52);
    ctx.font = "22px monospace";
    ctx.fillText("dC/dt = nG*10^6/V - (Q/V)(C - Cout)", 28, 108);
    ctx.fillText("L = lambda * W   |   U = X * S", 28, 152);
    ctx.fillText("pi * P = pi      |   y^T * C = 0", 28, 196);
  });
}

function makeSlideTexture(amphiName) {
  return makeCanvasTexture(512, 256, (ctx, w, h) => {
    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, "#0f172a");
    grad.addColorStop(1, "#1e3a8a");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(24, 24, w - 48, 8);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 34px Inter, sans-serif";
    ctx.fillText(`${amphiName} — Lecture Hall`, 30, 86);
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "22px Inter, sans-serif";
    ctx.fillText("Discrete-Event Simulation & Stochastic Modeling", 30, 134);
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(40, 210);
    ctx.lineTo(130, 175);
    ctx.lineTo(240, 195);
    ctx.lineTo(360, 155);
    ctx.lineTo(460, 185);
    ctx.stroke();
  });
}

function makeLabProjectionTexture(labName) {
  return makeCanvasTexture(512, 256, (ctx, w, h) => {
    ctx.fillStyle = "#0b1120";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 6;
    ctx.strokeRect(8, 8, w - 16, h - 16);
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(16, 16, w - 32, 42);
    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 24px monospace";
    ctx.fillText(`${labName} // Data Show Live`, 28, 44);
    ctx.fillStyle = "#4ade80";
    ctx.font = "20px monospace";
    ctx.fillText("> sim.run(seed=42, duration=630)", 28, 96);
    ctx.fillStyle = "#e2e8f0";
    ctx.fillText("  M/M/3 Cafeteria | M/M/1/10 Printer", 28, 134);
    ctx.fillText("  Lab Workstations: 30 PCs Active", 28, 172);
    ctx.fillStyle = "#fbbf24";
    ctx.fillText("  Status: SimPy + CO2 ODE Coupled", 28, 212);
  });
}

function makeSensorPlaqueTexture(roomId) {
  return makeCanvasTexture(256, 128, (ctx, w, h) => {
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(0, 0, w, 10);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 28px Inter, sans-serif";
    ctx.fillText(roomId, 16, 52);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "20px Inter, sans-serif";
    ctx.fillText("OCCUPANCY / CO2", 16, 94);
  });
}

function makeMenuBoardTexture() {
  return makeCanvasTexture(512, 192, (ctx, w, h) => {
    ctx.fillStyle = "#1c1917";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#f59e0b";
    ctx.lineWidth = 6;
    ctx.strokeRect(8, 8, w - 16, h - 16);
    ctx.fillStyle = "#fbbf24";
    ctx.font = "bold 30px Inter, sans-serif";
    ctx.fillText("CAMPUS BISTRO & CAFE", 28, 48);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "20px Inter, sans-serif";
    ctx.fillText("Hot Meals   |   Sandwiches   |   Salad Bar", 28, 98);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText("Espresso & Tea   |   Pastries   |   Fresh Juice", 28, 140);
  });
}

export class CampusBuilder {
  constructor(scene) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.scene.add(this.root);

    this.roomOverlays = new Map();     // roomId -> { occOverlay, co2Overlay, fillBar, co2Dot, hitbox }
    this.labScreens = new Map();       // labId -> Array<Mesh> (30 screens each)
    this.lampLights = [];              // Emissive garden lamp globes
    this.gardenWarmLights = [];        // Warm PointLights for garden pergolas/plaza at dusk
    this.hallwayLightMats = [];
    this.fountainWater = null;
    this.fountainJet = null;
    this.cafQueueMeshes = [];          // 3D waiting figures at cafeteria
    this.printerQueueMeshes = [];      // 3D waiting figures at printer
    this.extraCafCounter = null;       // 4th cafeteria counter for Scenario #3
    this.pickables = [];               // Meshes with userData.roomId for raycasting

    // Accumulators for instanced furniture
    this._deskMatrices = [];
    this._chairMatrices = [];
    this._amphiSeatMatrices = [];
    this._bookShelfPlanks = [];
    this._bookItems = []; // { matrix, color }
  }

  build() {
    this._buildGroundAndPaths();
    this._buildHallway();
    this._buildRooms();
    this._commitInstancedFurniture();
    this._buildOutdoorGarden();
    this._buildDynamicQueuePools();
    return this;
  }

  _buildGroundAndPaths() {
    // Base campus terrain
    const groundGeo = new THREE.PlaneGeometry(280, 200);
    const groundMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.95 });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.04;
    ground.receiveShadow = true;
    this.root.add(ground);

    // Building concrete plinth
    const plinthGeo = new THREE.BoxGeometry(184, 0.2, 54);
    const plinthMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.85 });
    const plinth = new THREE.Mesh(plinthGeo, plinthMat);
    plinth.position.set(1.5, -0.05, -2);
    plinth.receiveShadow = true;
    this.root.add(plinth);
  }

  _buildHallway() {
    const len = HALLWAY_BOUNDS.maxX - HALLWAY_BOUNDS.minX; // 179
    const wid = HALLWAY_BOUNDS.maxZ - HALLWAY_BOUNDS.minZ; // 7
    const cx = (HALLWAY_BOUNDS.maxX + HALLWAY_BOUNDS.minX) / 2;

    // Reflective hallway tile floor
    const tileTex = makeFloorTileTexture();
    tileTex.wrapS = THREE.RepeatWrapping;
    tileTex.wrapT = THREE.RepeatWrapping;
    tileTex.repeat.set(36, 2);

    const floorGeo = new THREE.PlaneGeometry(len, wid);
    const floorMat = new THREE.MeshPhysicalMaterial({
      map: tileTex,
      roughness: 0.16,
      metalness: 0.18,
      clearcoat: 0.85,
      clearcoatRoughness: 0.12,
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(cx, 0.02, 0);
    floor.receiveShadow = true;
    this.root.add(floor);

    // Overhead skylight beams & recessed ceiling light strips
    const beamGeo = new THREE.BoxGeometry(0.45, 0.35, wid);
    const beamMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.6 });
    const lightBarGeo = new THREE.BoxGeometry(3.8, 0.12, 0.6);
    const lightBarMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      emissive: 0xe2e8f0,
      emissiveIntensity: 0.9,
    });
    this.hallwayLightMats.push(lightBarMat);

    for (let x = -82; x <= 86; x += 12) {
      const beam = new THREE.Mesh(beamGeo, beamMat);
      beam.position.set(x, HALLWAY_BOUNDS.height, 0);
      this.root.add(beam);

      const strip = new THREE.Mesh(lightBarGeo, lightBarMat);
      strip.position.set(x + 6, HALLWAY_BOUNDS.height - 0.15, 0);
      this.root.add(strip);
    }

    // Hallway benches and student lockers
    const benchMat = new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.7 });
    const legMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.6, roughness: 0.4 });
    const lockerMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, metalness: 0.45, roughness: 0.45 });

    for (const bx of [-68, -46, -20, 6, 36, 68]) {
      const seat = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.12, 0.65), benchMat);
      seat.position.set(bx, 0.45, -2.6);
      seat.castShadow = true;
      this.root.add(seat);
      for (const lx of [-1.0, 1.0]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.45, 0.55), legMat);
        leg.position.set(bx + lx, 0.22, -2.6);
        this.root.add(leg);
      }
    }

    for (const lx of [-80, -40, -18, 25, 44, 70]) {
      const lockerBank = new THREE.Mesh(new THREE.BoxGeometry(4.2, 1.85, 0.55), lockerMat);
      lockerBank.position.set(lx, 0.92, 3.15);
      lockerBank.castShadow = true;
      this.root.add(lockerBank);
    }

    // Wayfinding hanging signs
    const signs = [
      { x: -62, text: "AMPHI 1-2  |  PRINTER", sub: "<- West Wing" },
      { x: -24, text: "CLASSROOMS 01-12", sub: "North & South" },
      { x: 0, text: "MAIN FOYER  |  GARDEN", sub: "Library North / Exit South" },
      { x: 24, text: "CAFETERIA  |  LIBRARY", sub: "Dining & Study" },
      { x: 64, text: "COMPUTER LABS 1-3  |  AMPHI 3-4", sub: "East Wing ->" },
    ];
    for (const sg of signs) {
      const tex = makeSignTexture(sg.text, sg.sub);
      const signMesh = new THREE.Mesh(
        new THREE.BoxGeometry(5.5, 1.3, 0.14),
        new THREE.MeshStandardMaterial({ map: tex, roughness: 0.4 })
      );
      signMesh.position.set(sg.x, 4.1, 0);
      this.root.add(signMesh);
    }
  }

  _buildRooms() {
    const wallMat = new THREE.MeshStandardMaterial({
      color: 0xe2e8f0,
      roughness: 0.75,
      transparent: true,
      opacity: 0.92,
    });
    const glassMat = new THREE.MeshPhysicalMaterial({
      color: 0xbae6fd,
      transparent: true,
      opacity: 0.32,
      roughness: 0.08,
      metalness: 0.1,
    });
    const doorFrameMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5 });
    const doorLeafMat = new THREE.MeshStandardMaterial({ color: 0x92400e, roughness: 0.65 });

    for (const rm of Object.values(ROOM_LAYOUTS)) {
      if (rm.type === "outdoor") {
        // Outdoor clickable hitbox + occupancy indicator
        const hit = new THREE.Mesh(
          new THREE.PlaneGeometry(rm.w, rm.d),
          new THREE.MeshBasicMaterial({ visible: false })
        );
        hit.rotation.x = -Math.PI / 2;
        hit.position.set(rm.x, 0.03, rm.z);
        hit.userData.roomId = rm.id;
        this.root.add(hit);
        this.pickables.push(hit);
        this.roomOverlays.set(rm.id, { hitbox: hit });
        continue;
      }

      const group = new THREE.Group();
      this.root.add(group);

      // Room floor
      const floorColor =
        rm.type === "library" ? 0xd9b99b :
        rm.type === "cafeteria" ? 0xfef3c7 :
        rm.type === "lab" ? 0xcbd5e1 : 0xe2e8f0;
      const rFloor = new THREE.Mesh(
        new THREE.BoxGeometry(rm.w, 0.1, rm.d),
        new THREE.MeshStandardMaterial({ color: floorColor, roughness: 0.7 })
      );
      rFloor.position.set(rm.x, 0.0, rm.z);
      rFloor.receiveShadow = true;
      group.add(rFloor);

      // Cutaway architectural walls (2.8m solid base + glass upper band on hallway wall)
      const wallH = Math.min(3.2, rm.h);
      const halfW = rm.w / 2;
      const halfD = rm.d / 2;

      // Side walls (East & West)
      for (const sx of [-1, 1]) {
        const sWall = new THREE.Mesh(new THREE.BoxGeometry(0.22, wallH, rm.d), wallMat);
        sWall.position.set(rm.x + sx * halfW, wallH / 2, rm.z);
        sWall.castShadow = true;
        sWall.receiveShadow = true;
        group.add(sWall);
      }

      // Back wall (with windows for classrooms & labs)
      const backZ = rm.side === "north" ? rm.z - halfD : rm.z + halfD;
      const backWallLow = new THREE.Mesh(new THREE.BoxGeometry(rm.w, 1.2, 0.22), wallMat);
      backWallLow.position.set(rm.x, 0.6, backZ);
      backWallLow.castShadow = true;
      group.add(backWallLow);
      const backWindow = new THREE.Mesh(new THREE.BoxGeometry(rm.w - 0.6, wallH - 1.2, 0.1), glassMat);
      backWindow.position.set(rm.x, 1.2 + (wallH - 1.2) / 2, backZ);
      group.add(backWindow);

      // Front hallway wall split around door opening (2.2m wide at rm.doorX)
      const frontZ = rm.doorZ;
      const leftW = Math.max(0.0, (rm.doorX - 1.1) - (rm.x - halfW));
      const rightW = Math.max(0.0, (rm.x + halfW) - (rm.doorX + 1.1));
      if (leftW > 0.05) {
        const lw = new THREE.Mesh(new THREE.BoxGeometry(leftW, wallH, 0.22), wallMat);
        lw.position.set(rm.x - halfW + leftW / 2, wallH / 2, frontZ);
        group.add(lw);
      }
      if (rightW > 0.05) {
        const rw = new THREE.Mesh(new THREE.BoxGeometry(rightW, wallH, 0.22), wallMat);
        rw.position.set(rm.x + halfW - rightW / 2, wallH / 2, frontZ);
        group.add(rw);
      }

      // Door frame & open/ajar door leaf + room plaque at front-left doorX
      const frameTop = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.25, 0.3), doorFrameMat);
      frameTop.position.set(rm.doorX, 2.5, frontZ);
      group.add(frameTop);

      const leaf = new THREE.Mesh(new THREE.BoxGeometry(1.05, 2.35, 0.08), doorLeafMat);
      leaf.position.set(rm.doorX - 0.62, 1.18, frontZ + (rm.side === "north" ? -0.45 : 0.45));
      leaf.rotation.y = rm.side === "north" ? 0.95 : -0.95;
      group.add(leaf);

      const plaqueTex = makeSignTexture(rm.id, rm.label, "#0f172a", "#22d3ee");
      const plaque = new THREE.Mesh(
        new THREE.PlaneGeometry(2.1, 0.56),
        new THREE.MeshBasicMaterial({ map: plaqueTex })
      );
      plaque.position.set(rm.doorX, 3.05, frontZ + (rm.side === "north" ? 0.14 : -0.14));
      if (rm.side === "south") plaque.rotation.y = Math.PI;
      group.add(plaque);

      // Occupancy color tint overlay & CO2 air-quality overlay & 3D fill indicator bar
      const occOverlay = new THREE.Mesh(
        new THREE.PlaneGeometry(rm.w - 0.6, rm.d - 0.6),
        new THREE.MeshBasicMaterial({
          color: 0x22c55e,
          transparent: true,
          opacity: 0.0,
          depthWrite: false,
        })
      );
      occOverlay.rotation.x = -Math.PI / 2;
      occOverlay.position.set(rm.x, 0.07, rm.z);
      occOverlay.userData.roomId = rm.id;
      group.add(occOverlay);
      this.pickables.push(occOverlay);

      let co2Overlay = null;
      if (rm.type === "classroom") {
        co2Overlay = new THREE.Mesh(
          new THREE.BoxGeometry(rm.w - 0.8, 2.4, rm.d - 0.8),
          new THREE.MeshBasicMaterial({
            color: 0x22c55e,
            transparent: true,
            opacity: 0.0,
            depthWrite: false,
            side: THREE.DoubleSide,
          })
        );
        co2Overlay.position.set(rm.x, 1.3, rm.z);
        co2Overlay.visible = false;
        group.add(co2Overlay);
      }

      // Sleek wall-mounted digital Room-Status & Air-Quality Sensor Display at front-right corner
      const dirOut = rm.side === "north" ? 1 : -1;
      const kioskX = rm.x + halfW - 0.9;
      const kioskZ = frontZ + dirOut * 0.16;

      const kioskFrame = new THREE.Mesh(
        new THREE.BoxGeometry(0.76, 1.32, 0.10),
        new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.5, roughness: 0.35 })
      );
      kioskFrame.position.set(kioskX, 1.56, kioskZ);
      group.add(kioskFrame);

      const sensorFace = new THREE.Mesh(
        new THREE.PlaneGeometry(0.66, 0.34),
        new THREE.MeshBasicMaterial({ map: makeSensorPlaqueTexture(rm.id) })
      );
      sensorFace.position.set(kioskX, 1.98, kioskZ + dirOut * 0.056);
      if (rm.side === "south") sensorFace.rotation.y = Math.PI;
      group.add(sensorFace);

      // Gauge backing slot + live glowing fillBar inside bezel
      const gaugeBack = new THREE.Mesh(
        new THREE.BoxGeometry(0.42, 0.68, 0.02),
        new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 })
      );
      gaugeBack.position.set(kioskX - 0.09, 1.38, kioskZ + dirOut * 0.052);
      group.add(gaugeBack);

      const fillBar = new THREE.Mesh(
        new THREE.BoxGeometry(0.32, 1.0, 0.03),
        new THREE.MeshStandardMaterial({ color: 0x22c55e, emissive: 0x15803d, emissiveIntensity: 0.65 })
      );
      fillBar.position.set(kioskX - 0.09, 1.08, kioskZ + dirOut * 0.064);
      fillBar.scale.y = 0.08;
      fillBar.userData.baseY = 1.05;
      group.add(fillBar);

      // CO2 / Air-quality sensor LED indicator beside the gauge
      const co2Dot = new THREE.Mesh(
        new THREE.CylinderGeometry(0.065, 0.065, 0.04, 12),
        new THREE.MeshStandardMaterial({ color: 0x22c55e, emissive: 0x22c55e, emissiveIntensity: 0.8 })
      );
      co2Dot.rotation.x = Math.PI / 2;
      co2Dot.position.set(kioskX + 0.21, 1.56, kioskZ + dirOut * 0.06);
      group.add(co2Dot);

      this.roomOverlays.set(rm.id, {
        occOverlay,
        co2Overlay,
        fillBar,
        co2Dot,
        hitbox: occOverlay,
      });

      // Detailed interior furniture per room type
      if (rm.type === "amphi") this._populateAmphi(rm, group);
      else if (rm.type === "classroom") this._populateClassroom(rm, group);
      else if (rm.type === "lab") this._populateLab(rm, group);
      else if (rm.type === "library") this._populateLibrary(rm, group);
      else if (rm.type === "cafeteria") this._populateCafeteria(rm, group);
      else if (rm.type === "printer") this._populatePrinter(rm, group);
    }
  }

  _populateAmphi(rm, group) {
    // 10 stepped concrete tiers
    const tierMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 });
    for (let row = 0; row < 10; row++) {
      const tier = new THREE.Mesh(new THREE.BoxGeometry(18.2, 0.28, 1.15), tierMat);
      const y = 0.14 + (9 - row) * 0.28;
      const z = rm.z - 6.0 + row * 1.15;
      tier.position.set(rm.x, y, z);
      tier.receiveShadow = true;
      group.add(tier);
    }

    // 200 instanced amphi seats
    const dummy = new THREE.Object3D();
    for (let s = 0; s < 200; s++) {
      const p = getRoomSeatPosition(rm.id, s, s);
      dummy.position.set(p.x, p.y + 0.25, p.z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      this._amphiSeatMatrices.push(dummy.matrix.clone());
    }

    // Front wooden stage & lectern + centered projection screen on front wall
    const stage = new THREE.Mesh(
      new THREE.BoxGeometry(12.0, 0.35, 3.4),
      new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.7 })
    );
    stage.position.set(rm.x, 0.18, rm.z + 8.2);
    group.add(stage);

    const podium = new THREE.Mesh(
      new THREE.BoxGeometry(1.0, 1.1, 0.7),
      new THREE.MeshStandardMaterial({ color: 0x451a03, roughness: 0.6 })
    );
    podium.position.set(rm.x, 0.9, rm.z + 7.2);
    group.add(podium);

    const screen = new THREE.Mesh(
      new THREE.PlaneGeometry(9.6, 4.2),
      new THREE.MeshStandardMaterial({
        map: makeSlideTexture(rm.label),
        emissive: 0x1e3a8a,
        emissiveIntensity: 0.35,
      })
    );
    screen.position.set(rm.x, 3.6, rm.doorZ - 0.22);
    screen.rotation.y = Math.PI;
    group.add(screen);
  }

  _populateClassroom(rm, group) {
    const dummy = new THREE.Object3D();
    for (let s = 0; s < 40; s++) {
      const p = getRoomSeatPosition(rm.id, s, s);
      dummy.position.set(p.x, 0.38, p.z + (rm.side === "north" ? 0.25 : -0.25));
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(0.75, 1, 0.48);
      dummy.updateMatrix();
      this._deskMatrices.push(dummy.matrix.clone());

      dummy.position.set(p.x, 0.25, p.z);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      this._chairMatrices.push(dummy.matrix.clone());
    }

    // Teacher desk + centered chalkboard on front wall (clear of left door & right indicator)
    const dirIn = rm.side === "north" ? -1 : 1;
    const tDesk = new THREE.Mesh(
      new THREE.BoxGeometry(2.0, 0.75, 0.85),
      new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.65 })
    );
    tDesk.position.set(rm.x, 0.38, rm.doorZ + dirIn * 1.65);
    group.add(tDesk);

    const board = new THREE.Mesh(
      new THREE.PlaneGeometry(3.6, 1.7),
      new THREE.MeshStandardMaterial({ map: makeBoardTexture(rm.id), roughness: 0.7 })
    );
    board.position.set(rm.x, 1.95, rm.doorZ + dirIn * 0.18);
    if (rm.side === "north") board.rotation.y = Math.PI;
    group.add(board);
  }

  _populateLab(rm, group) {
    const dummy = new THREE.Object3D();
    const screens = [];
    const caseMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.45 });
    const bezelMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4 });

    for (let s = 0; s < 30; s++) {
      const p = getRoomSeatPosition(rm.id, s, s);
      dummy.position.set(p.x, 0.38, p.z - 0.3);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(1.2, 1, 0.65);
      dummy.updateMatrix();
      this._deskMatrices.push(dummy.matrix.clone());

      dummy.position.set(p.x, 0.25, p.z + 0.25);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      this._chairMatrices.push(dummy.matrix.clone());

      // Monitor stand + glowing screen
      const monitor = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.4, 0.06), bezelMat);
      monitor.position.set(p.x, 1.0, p.z - 0.35);
      group.add(monitor);

      const pcTower = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.38, 0.4), caseMat);
      pcTower.position.set(p.x + 0.48, 0.94, p.z - 0.32);
      group.add(pcTower);

      const scrMat = new THREE.MeshStandardMaterial({
        color: 0x0f172a,
        emissive: 0x0ea5e9,
        emissiveIntensity: 0.05,
        roughness: 0.2,
      });
      const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.56, 0.34), scrMat);
      scr.position.set(p.x, 1.0, p.z - 0.315);
      group.add(scr);
      screens.push(scr);
    }
    this.labScreens.set(rm.id, screens);

    // Instructor station at front center facing workstations
    const instDesk = new THREE.Mesh(
      new THREE.BoxGeometry(2.1, 0.76, 0.85),
      new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.55 })
    );
    instDesk.position.set(rm.x, 0.38, rm.doorZ + 1.95);
    group.add(instDesk);

    // Large front projection screen + rolled casing centered on front wall (clear of left door & right sensor)
    const projHousing = new THREE.Mesh(
      new THREE.BoxGeometry(4.6, 0.16, 0.18),
      new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.45, roughness: 0.4 })
    );
    projHousing.position.set(rm.x, 3.05, rm.doorZ + 0.18);
    group.add(projHousing);

    const projScreen = new THREE.Mesh(
      new THREE.PlaneGeometry(4.4, 1.95),
      new THREE.MeshStandardMaterial({
        map: makeLabProjectionTexture(rm.label),
        emissive: 0x0284c7,
        emissiveIntensity: 0.22,
        roughness: 0.4,
      })
    );
    projScreen.position.set(rm.x, 2.02, rm.doorZ + 0.20);
    group.add(projScreen);

    // Ceiling-mounted projector ("data show") on overhead structural cross-beam pointing toward front screen
    const beamMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.5, roughness: 0.45 });
    const crossBeam = new THREE.Mesh(new THREE.BoxGeometry(rm.w - 0.4, 0.12, 0.16), beamMat);
    crossBeam.position.set(rm.x, 3.95, rm.z - 2.6);
    group.add(crossBeam);

    const dropPole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.55, 10), beamMat);
    dropPole.position.set(rm.x, 3.68, rm.z - 2.6);
    group.add(dropPole);

    const projectorBody = new THREE.Mesh(
      new THREE.BoxGeometry(0.62, 0.22, 0.48),
      new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3, metalness: 0.15 })
    );
    projectorBody.position.set(rm.x, 3.38, rm.z - 2.6);
    projectorBody.castShadow = true;
    group.add(projectorBody);

    const projLens = new THREE.Mesh(
      new THREE.CylinderGeometry(0.09, 0.11, 0.14, 16),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, emissive: 0x38bdf8, emissiveIntensity: 1.1 })
    );
    projLens.rotation.x = Math.PI / 2;
    projLens.position.set(rm.x, 3.37, rm.z - 2.86);
    group.add(projLens);

    const beamCone = new THREE.Mesh(
      new THREE.ConeGeometry(1.15, 4.6, 16, 1, true),
      new THREE.MeshBasicMaterial({
        color: 0x7dd3fc,
        transparent: true,
        opacity: 0.06,
        side: THREE.DoubleSide,
        depthWrite: false,
      })
    );
    beamCone.rotation.x = -Math.PI / 2 - 0.24;
    beamCone.position.set(rm.x, 2.78, rm.z - 5.1);
    group.add(beamCone);
  }

  _addOpenBookcase(bx, bz, rotY) {
    const dummy = new THREE.Object3D();
    const width = 2.6;
    const height = 2.5;
    const depth = 0.64;

    const pushPart = (lx, ly, lz, sx, sy, sz) => {
      const cos = Math.cos(rotY);
      const sin = Math.sin(rotY);
      dummy.position.set(
        bx + lx * cos + lz * sin,
        ly,
        bz - lx * sin + lz * cos
      );
      dummy.rotation.set(0, rotY, 0);
      dummy.scale.set(sx, sy, sz);
      dummy.updateMatrix();
      this._bookShelfPlanks.push(dummy.matrix.clone());
    };

    // Vertical left & right side panels + thin back spine
    pushPart(-width / 2 + 0.04, height / 2, 0, 0.08, height, depth);
    pushPart(width / 2 - 0.04, height / 2, 0, 0.08, height, depth);
    pushPart(0, height / 2, -depth / 2 + 0.02, width - 0.08, height - 0.04, 0.04);

    // 5 horizontal shelf levels + top cap
    const shelfYs = [0.22, 0.75, 1.28, 1.81, 2.34, 2.52];
    for (const sy of shelfYs) {
      pushPart(0, sy, 0, width - 0.06, 0.05, depth);
    }

    // Colorful instanced books sitting on the 4 interior shelf rows
    const bookColors = [0xdc2626, 0x2563eb, 0x16a34a, 0xd97706, 0x7c3aed, 0x0d9488, 0xe11d48];
    const cos = Math.cos(rotY);
    const sin = Math.sin(rotY);
    for (let row = 0; row < 4; row++) {
      const baseY = shelfYs[row] + 0.025;
      for (let b = 0; b < 11; b++) {
        const lx = -1.05 + b * 0.21;
        const bh = 0.28 + ((b * 7 + row * 3) % 4) * 0.04;
        const bw = 0.14 + ((b + row) % 2) * 0.03;
        const lz = 0.06;
        dummy.position.set(
          bx + lx * cos + lz * sin,
          baseY + bh / 2,
          bz - lx * sin + lz * cos
        );
        dummy.rotation.set(0, rotY, 0);
        dummy.scale.set(bw, bh, 0.34);
        dummy.updateMatrix();
        this._bookItems.push({
          matrix: dummy.matrix.clone(),
          color: bookColors[(b * 3 + row * 5) % bookColors.length],
        });
      }
    }
  }

  _populateLibrary(rm, group) {
    // Detailed open-frame bookcase units along north & side walls
    const dummy = new THREE.Object3D();
    for (let i = 0; i < 6; i++) {
      this._addOpenBookcase(rm.x - 8.5 + i * 3.4, rm.z - 8.6, 0);
    }
    this._addOpenBookcase(rm.x - 10.8, rm.z - 4.2, Math.PI / 2);
    this._addOpenBookcase(rm.x + 10.8, rm.z - 4.2, -Math.PI / 2);

    // 10 reading tables + 80 seats
    const tableMat = new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.65 });
    for (let tbl = 0; tbl < 10; tbl++) {
      const tRow = Math.floor(tbl / 5);
      const tCol = tbl % 5;
      const tx = rm.x - 8.0 + tCol * 4.0;
      const tz = rm.z - 2.0 + tRow * 6.0;
      const table = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.76, 1.2), tableMat);
      table.position.set(tx, 0.38, tz);
      table.castShadow = true;
      group.add(table);
    }
    for (let s = 0; s < 80; s++) {
      const p = getRoomSeatPosition(rm.id, s, s);
      dummy.position.set(p.x, 0.25, p.z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      this._chairMatrices.push(dummy.matrix.clone());
    }

    // Front check-in desk + warm reading light
    const frontDesk = new THREE.Mesh(
      new THREE.BoxGeometry(4.5, 1.05, 1.2),
      new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.55 })
    );
    frontDesk.position.set(rm.x, 0.52, rm.z + 7.8);
    group.add(frontDesk);

    const warmLight = new THREE.PointLight(0xfef08a, 1.2, 26);
    warmLight.position.set(rm.x, 4.5, rm.z);
    group.add(warmLight);
  }

  _populateCafeteria(rm, group) {
    // 3 main service counters + 4th conditional counter neatly positioned along South back wall (z=19.8)
    const counterBaseMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.45 });
    const counterTrimMat = new THREE.MeshStandardMaterial({ color: 0xe11d48, roughness: 0.4 });
    const stoneTopMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.25 });
    const glassMat = new THREE.MeshPhysicalMaterial({
      color: 0xe0f2fe,
      transparent: true,
      opacity: 0.38,
      roughness: 0.08,
    });
    const trayMat = new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.5 });
    const steelMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.75, roughness: 0.25 });

    const ctrZ = rm.z + 7.3; // 19.8, well clear of queue lane [15.7..18.4] & dining tables [6.4..14.05]
    for (let c = 0; c < 3; c++) {
      const cx = rm.x - 7.0 + c * 5.2;
      const base = new THREE.Mesh(new THREE.BoxGeometry(4.3, 0.98, 1.35), counterBaseMat);
      base.position.set(cx, 0.49, ctrZ);
      base.castShadow = true;
      group.add(base);

      const stripe = new THREE.Mesh(new THREE.BoxGeometry(4.32, 0.16, 1.37), counterTrimMat);
      stripe.position.set(cx, 0.88, ctrZ);
      group.add(stripe);

      const top = new THREE.Mesh(new THREE.BoxGeometry(4.42, 0.08, 1.48), stoneTopMat);
      top.position.set(cx, 1.02, ctrZ);
      group.add(top);

      // Glass sneeze guard + stainless display trays + drink tower
      const sneeze = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.45, 0.04), glassMat);
      sneeze.position.set(cx + 0.2, 1.3, ctrZ - 0.56);
      group.add(sneeze);

      const foodPan = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.12, 0.6), steelMat);
      foodPan.position.set(cx + 0.3, 1.12, ctrZ);
      group.add(foodPan);

      const trayStack = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.28, 0.42), trayMat);
      trayStack.position.set(cx - 1.45, 1.2, ctrZ);
      group.add(trayStack);
    }

    // Backlit Menu Boards behind counters
    const menuTex = makeMenuBoardTexture();
    for (const mx of [rm.x - 5.2, rm.x + 3.2]) {
      const mb = new THREE.Mesh(
        new THREE.BoxGeometry(6.8, 1.7, 0.12),
        new THREE.MeshStandardMaterial({ map: menuTex, emissive: 0x451a03, emissiveIntensity: 0.22 })
      );
      mb.position.set(mx, 2.35, rm.z + 8.8);
      mb.rotation.y = Math.PI;
      group.add(mb);
    }

    // 4th noon counter (visible/glowing when Scenario #3 active)
    this.extraCafCounter = new THREE.Group();
    const exBase = new THREE.Mesh(
      new THREE.BoxGeometry(4.3, 1.02, 1.35),
      new THREE.MeshStandardMaterial({ color: 0x059669, emissive: 0x047857, emissiveIntensity: 0.3 })
    );
    exBase.position.set(rm.x + 8.6, 0.51, ctrZ);
    const exTop = new THREE.Mesh(new THREE.BoxGeometry(4.42, 0.08, 1.48), stoneTopMat);
    exTop.position.set(rm.x + 8.6, 1.05, ctrZ);
    this.extraCafCounter.add(exBase, exTop);
    this.extraCafCounter.visible = false;
    group.add(this.extraCafCounter);

    // Queue stanchion dividers cleanly separating dining zone from counter queue lane
    const postMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.7, roughness: 0.25 });
    const beltMat = new THREE.MeshStandardMaterial({ color: 0xe11d48, roughness: 0.55 });
    for (let px = rm.x - 10.5; px <= rm.x + 10.5; px += 5.25) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.05, 0.92, 10), postMat);
      post.position.set(px, 0.46, rm.z + 3.0);
      group.add(post);
    }
    const barrierBelt = new THREE.Mesh(new THREE.BoxGeometry(21.0, 0.07, 0.03), beltMat);
    barrierBelt.position.set(rm.x, 0.85, rm.z + 3.0);
    group.add(barrierBelt);

    // Tray Return Station on West side
    const returnUnit = new THREE.Mesh(
      new THREE.BoxGeometry(1.1, 1.3, 2.2),
      new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5 })
    );
    returnUnit.position.set(rm.x - 13.6, 0.65, rm.z + 3.4);
    group.add(returnUnit);

    // 20 stylish café pedestal tables (4 North rows x 5 cols) & 160 distinct seats
    const topMat = new THREE.MeshStandardMaterial({ color: 0xf5deb3, roughness: 0.35 });
    const rimMat = new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.55 });
    const pedMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.65, roughness: 0.35 });
    const dummy = new THREE.Object3D();

    for (let tbl = 0; tbl < 20; tbl++) {
      const tRow = Math.floor(tbl / 5);
      const tCol = tbl % 5;
      const tx = rm.x - 10.2 + tCol * 5.1;
      const tz = rm.z - 6.1 + tRow * 2.55;

      // Pedestal bases + sleek thin cafe tabletop
      for (const pxOff of [-0.95, 0.95]) {
        const foot = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 0.04, 14), pedMat);
        foot.position.set(tx + pxOff, 0.07, tz);
        group.add(foot);

        const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.66, 10), pedMat);
        stem.position.set(tx + pxOff, 0.4, tz);
        group.add(stem);
      }

      const tabletop = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.06, 1.05), topMat);
      tabletop.position.set(tx, 0.74, tz);
      tabletop.castShadow = true;
      tabletop.receiveShadow = true;
      group.add(tabletop);

      const trim = new THREE.Mesh(new THREE.BoxGeometry(3.24, 0.045, 1.09), rimMat);
      trim.position.set(tx, 0.71, tz);
      group.add(trim);

      // Center napkin & condiment caddy
      const caddy = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.16, 0.14), steelMat);
      caddy.position.set(tx, 0.84, tz);
      group.add(caddy);
    }

    for (let s = 0; s < 160; s++) {
      const p = getRoomSeatPosition(rm.id, s, s);
      const faceYaw = (s % 8) < 4 ? 0 : Math.PI;
      dummy.position.set(p.x, 0.25, p.z);
      dummy.rotation.set(0, faceYaw, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      this._chairMatrices.push(dummy.matrix.clone());
    }
  }

  _addLaserPrinterUnit(group, x, y, z) {
    const bodyMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.32 });
    const darkMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45 });
    const drawerMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.4 });
    const screenMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x38bdf8, emissiveIntensity: 0.9 });

    // Lower chassis & 3 stacked paper feed trays
    const mainChassis = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.92, 0.86), bodyMat);
    mainChassis.position.set(x, y + 0.46, z);
    mainChassis.castShadow = true;
    group.add(mainChassis);

    for (let d = 0; d < 3; d++) {
      const drawer = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.18, 0.06), drawerMat);
      drawer.position.set(x, y + 0.18 + d * 0.22, z - 0.44);
      group.add(drawer);
      const handle = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.03, 0.03), darkMat);
      handle.position.set(x, y + 0.19 + d * 0.22, z - 0.475);
      group.add(handle);
    }

    // Recessed output catch bay + printed stack + scanner ADF top lid
    const outputBay = new THREE.Mesh(new THREE.BoxGeometry(0.86, 0.2, 0.72), darkMat);
    outputBay.position.set(x, y + 1.0, z);
    group.add(outputBay);

    const printedPages = new THREE.Mesh(
      new THREE.BoxGeometry(0.36, 0.06, 0.28),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.8 })
    );
    printedPages.position.set(x - 0.1, y + 0.94, z - 0.12);
    group.add(printedPages);

    const scannerLid = new THREE.Mesh(new THREE.BoxGeometry(1.12, 0.14, 0.82), bodyMat);
    scannerLid.position.set(x, y + 1.18, z);
    group.add(scannerLid);

    const adfFeeder = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.11, 0.54), darkMat);
    adfFeeder.position.set(x - 0.1, y + 1.3, z);
    group.add(adfFeeder);

    // Tilted backlit touchscreen control panel
    const ctrlPanel = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.18, 0.06), darkMat);
    ctrlPanel.position.set(x + 0.34, y + 1.16, z - 0.46);
    ctrlPanel.rotation.x = -0.55;
    group.add(ctrlPanel);

    const lcd = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 0.12), screenMat);
    lcd.position.set(x + 0.34, y + 1.18, z - 0.495);
    lcd.rotation.x = -0.55;
    lcd.rotation.y = Math.PI;
    group.add(lcd);
  }

  _populatePrinter(rm, group) {
    // Service counter + paper supply cabinet
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(4.6, 0.95, 1.3),
      new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45 })
    );
    desk.position.set(rm.x - 1.4, 0.48, rm.z + 3.2);
    desk.castShadow = true;
    group.add(desk);

    // Stacks of white A4 paper reams on counter
    const paperMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.75 });
    const wrapperMat = new THREE.MeshStandardMaterial({ color: 0x0ea5e9, roughness: 0.5 });
    for (let k = 0; k < 3; k++) {
      const ream = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.14, 0.24), k === 1 ? wrapperMat : paperMat);
      ream.position.set(rm.x - 2.6 + k * 0.42, 1.02 + (k === 2 ? 0.08 : 0), rm.z + 3.1);
      group.add(ream);
    }

    // 3 detailed multi-function laser printers/copiers along the back/right print station
    this._addLaserPrinterUnit(group, rm.x + 2.1, 0, rm.z + 3.1);
    this._addLaserPrinterUnit(group, rm.x + 3.6, 0, rm.z + 3.1);
    this._addLaserPrinterUnit(group, rm.x + 3.6, 0, rm.z + 1.1);
  }

  _commitInstancedFurniture() {
    const deskGeo = new THREE.BoxGeometry(1.0, 0.72, 0.7);
    const deskMat = new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.7 });
    if (this._deskMatrices.length) {
      const im = new THREE.InstancedMesh(deskGeo, deskMat, this._deskMatrices.length);
      this._deskMatrices.forEach((m, i) => im.setMatrixAt(i, m));
      im.castShadow = true;
      im.receiveShadow = true;
      this.root.add(im);
    }

    // Distinct multi-part instanced chairs (pedestal leg + seat pan + backrest)
    if (this._chairMatrices.length) {
      const seatGeo = new THREE.BoxGeometry(0.46, 0.07, 0.44);
      const backGeo = new THREE.BoxGeometry(0.44, 0.42, 0.07);
      const legGeo = new THREE.CylinderGeometry(0.04, 0.18, 0.42, 8);
      const seatMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.65 });
      const legMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.6, roughness: 0.35 });

      const count = this._chairMatrices.length;
      const imSeat = new THREE.InstancedMesh(seatGeo, seatMat, count);
      const imBack = new THREE.InstancedMesh(backGeo, seatMat, count);
      const imLeg = new THREE.InstancedMesh(legGeo, legMat, count);

      const pos = new THREE.Vector3();
      const quat = new THREE.Quaternion();
      const scl = new THREE.Vector3();
      const offMat = new THREE.Matrix4();
      const tmpMat = new THREE.Matrix4();

      for (let i = 0; i < count; i++) {
        this._chairMatrices[i].decompose(pos, quat, scl);
        // Seat pan at y+0.18 (0.43m off floor)
        offMat.makeTranslation(0, 0.18, 0);
        tmpMat.copy(this._chairMatrices[i]).multiply(offMat);
        imSeat.setMatrixAt(i, tmpMat);

        // Backrest offset slightly behind seat
        offMat.makeTranslation(0, 0.40, 0.19);
        tmpMat.copy(this._chairMatrices[i]).multiply(offMat);
        imBack.setMatrixAt(i, tmpMat);

        // Pedestal leg down to floor
        offMat.makeTranslation(0, -0.02, 0);
        tmpMat.copy(this._chairMatrices[i]).multiply(offMat);
        imLeg.setMatrixAt(i, tmpMat);
      }
      imSeat.castShadow = true;
      imBack.castShadow = true;
      this.root.add(imLeg, imSeat, imBack);
    }

    const amphiSeatGeo = new THREE.BoxGeometry(0.56, 0.5, 0.52);
    const amphiSeatMat = new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.65 });
    if (this._amphiSeatMatrices.length) {
      const im = new THREE.InstancedMesh(amphiSeatGeo, amphiSeatMat, this._amphiSeatMatrices.length);
      this._amphiSeatMatrices.forEach((m, i) => im.setMatrixAt(i, m));
      this.root.add(im);
    }

    const woodGeo = new THREE.BoxGeometry(1, 1, 1);
    const woodMat = new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.68 });
    if (this._bookShelfPlanks.length) {
      const im = new THREE.InstancedMesh(woodGeo, woodMat, this._bookShelfPlanks.length);
      this._bookShelfPlanks.forEach((m, i) => im.setMatrixAt(i, m));
      im.castShadow = true;
      im.receiveShadow = true;
      this.root.add(im);
    }

    const bookGeo = new THREE.BoxGeometry(1, 1, 1);
    const bookMat = new THREE.MeshStandardMaterial({ roughness: 0.6 });
    if (this._bookItems.length) {
      const im = new THREE.InstancedMesh(bookGeo, bookMat, this._bookItems.length);
      const c = new THREE.Color();
      this._bookItems.forEach((item, i) => {
        im.setMatrixAt(i, item.matrix);
        c.setHex(item.color);
        im.setColorAt(i, c);
      });
      if (im.instanceColor) im.instanceColor.needsUpdate = true;
      im.castShadow = true;
      this.root.add(im);
    }
  }

  _addPergola(garden, px, pz, w = 6.4, d = 6.2) {
    const woodMat = new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.72 });
    const trimMat = new THREE.MeshStandardMaterial({ color: 0x92400e, roughness: 0.68 });
    const h = 2.85;
    const hw = w / 2 - 0.25;
    const hd = d / 2 - 0.25;

    for (const sx of [-hw, hw]) {
      for (const sz of [-hd, hd]) {
        const post = new THREE.Mesh(new THREE.BoxGeometry(0.18, h, 0.18), woodMat);
        post.position.set(px + sx, h / 2, pz + sz);
        post.castShadow = true;
        garden.add(post);
      }
      const sideBeam = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.22, d + 0.5), woodMat);
      sideBeam.position.set(px + sx, h + 0.08, pz);
      sideBeam.castShadow = true;
      garden.add(sideBeam);
    }
    // Overhead lattice rafters casting real slatted shadows
    for (let rz = -d / 2; rz <= d / 2 + 0.01; rz += 0.78) {
      const rafter = new THREE.Mesh(new THREE.BoxGeometry(w + 0.6, 0.14, 0.12), trimMat);
      rafter.position.set(px, h + 0.22, pz + rz);
      rafter.castShadow = true;
      garden.add(rafter);
    }
  }

  _addPatioUmbrella(garden, ux, uz, colorHex) {
    const poleMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.6, roughness: 0.35 });
    const tableMat = new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.45 });
    const canopyMat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.65, side: THREE.DoubleSide });

    // Round cafe patio table under umbrella
    const tblTop = new THREE.Mesh(new THREE.CylinderGeometry(0.75, 0.75, 0.06, 16), tableMat);
    tblTop.position.set(ux, 0.74, uz);
    tblTop.castShadow = true;
    tblTop.receiveShadow = true;
    garden.add(tblTop);

    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.055, 2.55, 10), poleMat);
    pole.position.set(ux, 1.28, uz);
    pole.castShadow = true;
    garden.add(pole);

    const canopy = new THREE.Mesh(new THREE.ConeGeometry(1.75, 0.62, 8), canopyMat);
    canopy.position.set(ux, 2.65, uz);
    canopy.castShadow = true;
    garden.add(canopy);
  }

  _addSlattedBench(garden, bx, bz, rotY = 0) {
    const grp = new THREE.Group();
    const slatMat = new THREE.MeshStandardMaterial({ color: 0x92400e, roughness: 0.65 });
    const ironMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.65, roughness: 0.35 });

    const seat = new THREE.Mesh(new THREE.BoxGeometry(2.5, 0.08, 0.56), slatMat);
    seat.position.y = 0.44;
    seat.castShadow = true;
    grp.add(seat);

    const back = new THREE.Mesh(new THREE.BoxGeometry(2.5, 0.44, 0.07), slatMat);
    back.position.set(0, 0.74, -0.25);
    back.rotation.x = -0.15;
    back.castShadow = true;
    grp.add(back);

    for (const lx of [-1.05, 1.05]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.44, 0.54), ironMat);
      leg.position.set(lx, 0.22, 0);
      grp.add(leg);
    }
    grp.position.set(bx, 0, bz);
    grp.rotation.y = rotY;
    garden.add(grp);
  }

  _buildOutdoorGarden() {
    const garden = new THREE.Group();
    this.root.add(garden);

    // Grass lawn
    const grass = new THREE.Mesh(
      new THREE.PlaneGeometry(165, 52),
      new THREE.MeshStandardMaterial({ color: 0x2f855a, roughness: 0.92 })
    );
    grass.rotation.x = -Math.PI / 2;
    grass.position.set(0, 0.0, 46);
    grass.receiveShadow = true;
    garden.add(grass);

    // Paved stone paths & central fountain plaza + stepping-stone pathways to seating alcoves
    const pathMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 });
    const stoneMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.85 });
    const mainPromenade = new THREE.Mesh(new THREE.BoxGeometry(10, 0.06, 54), pathMat);
    mainPromenade.position.set(0, 0.03, 45);
    mainPromenade.receiveShadow = true;
    garden.add(mainPromenade);

    const crossPath = new THREE.Mesh(new THREE.BoxGeometry(130, 0.06, 5), pathMat);
    crossPath.position.set(0, 0.03, 42);
    crossPath.receiveShadow = true;
    garden.add(crossPath);

    // Stone stepping paths toward North & South seating clusters
    for (const sx of [-24, 24, -42, 42]) {
      for (const sz of [27, 30, 33, 36, 48, 51, 54]) {
        const paver = new THREE.Mesh(new THREE.CylinderGeometry(0.58, 0.62, 0.05, 8), stoneMat);
        paver.position.set(sx + ((sz % 2) * 0.15 - 0.08), 0.03, sz);
        paver.receiveShadow = true;
        garden.add(paver);
      }
    }

    // Central circular fountain
    const plaza = new THREE.Mesh(new THREE.CylinderGeometry(8.5, 8.5, 0.08, 32), pathMat);
    plaza.position.set(0, 0.04, 42);
    plaza.receiveShadow = true;
    garden.add(plaza);

    const rim = new THREE.Mesh(
      new THREE.TorusGeometry(4.2, 0.35, 10, 32),
      new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.6 })
    );
    rim.rotation.x = Math.PI / 2;
    rim.position.set(0, 0.35, 42);
    garden.add(rim);

    this.fountainWater = new THREE.Mesh(
      new THREE.CylinderGeometry(4.0, 4.0, 0.28, 32),
      new THREE.MeshPhysicalMaterial({
        color: 0x38bdf8,
        roughness: 0.1,
        metalness: 0.1,
        transmission: 0.35,
        transparent: true,
        opacity: 0.85,
      })
    );
    this.fountainWater.position.set(0, 0.2, 42);
    garden.add(this.fountainWater);

    this.fountainJet = new THREE.Mesh(
      new THREE.ConeGeometry(0.45, 2.2, 12),
      new THREE.MeshBasicMaterial({ color: 0xe0f2fe, transparent: true, opacity: 0.72 })
    );
    this.fountainJet.position.set(0, 1.3, 42);
    garden.add(this.fountainJet);

    // Flower beds + trimmed boxwood hedges
    const flowerColors = [0xf43f5e, 0xfbbf24, 0xc084fc, 0xfb7185];
    const hedgeMat = new THREE.MeshStandardMaterial({ color: 0x166534, roughness: 0.88 });
    for (let i = 0; i < 8; i++) {
      const fx = (i < 4 ? -1 : 1) * (15 + (i % 4) * 14);
      const fz = i % 2 === 0 ? 31 : 53;
      const bed = new THREE.Mesh(
        new THREE.BoxGeometry(6.5, 0.25, 2.4),
        new THREE.MeshStandardMaterial({ color: 0x5b3a29, roughness: 0.9 })
      );
      bed.position.set(fx, 0.12, fz);
      garden.add(bed);

      const bloom = new THREE.Mesh(
        new THREE.BoxGeometry(6.1, 0.3, 2.0),
        new THREE.MeshStandardMaterial({ color: flowerColors[i % flowerColors.length], roughness: 0.8 })
      );
      bloom.position.set(fx, 0.32, fz);
      garden.add(bloom);
    }

    // Lush bushes along fountain plaza border and promenade
    for (const [bx, bz] of [
      [-9, 34], [9, 34], [-9, 50], [9, 50],
      [-32, 39], [32, 39], [-32, 45], [32, 45],
      [-52, 39], [52, 39], [-52, 45], [52, 45],
    ]) {
      const bush = new THREE.Mesh(new THREE.DodecahedronGeometry(0.75, 1), hedgeMat);
      bush.position.set(bx, 0.55, bz);
      bush.scale.set(1.3, 0.8, 1.1);
      bush.castShadow = true;
      garden.add(bush);
    }

    // Multi-tiered realistic trees (tapered trunks + branches + 3 overlapping varied foliage crowns)
    const treeCoords = [
      [-68, 28], [-55, 32], [-34, 28], [-18, 28], [18, 28], [34, 28], [55, 32], [68, 28],
      [-70, 56], [-50, 58], [-28, 58], [-14, 58], [14, 58], [28, 58], [50, 58], [70, 56],
      [-62, 44], [62, 44],
    ];
    const trunkGeo = new THREE.CylinderGeometry(0.18, 0.42, 3.3, 9);
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x5c3a21, roughness: 0.92 });
    const branchGeo = new THREE.CylinderGeometry(0.08, 0.16, 1.6, 7);
    const crownGeo = new THREE.DodecahedronGeometry(1.75, 1);
    const crownMat = new THREE.MeshStandardMaterial({ roughness: 0.86 });

    const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, treeCoords.length);
    const branches = new THREE.InstancedMesh(branchGeo, trunkMat, treeCoords.length * 2);
    const crowns = new THREE.InstancedMesh(crownGeo, crownMat, treeCoords.length * 3);
    const foliagePalette = [0x15803d, 0x166534, 0x1e7e45, 0x228b22, 0x2f855a];
    const dummy = new THREE.Object3D();
    const fCol = new THREE.Color();

    treeCoords.forEach(([tx, tz], i) => {
      const s = 0.86 + (i % 3) * 0.18;
      dummy.position.set(tx, 1.65 * s, tz);
      dummy.rotation.set(0, i * 0.7, 0);
      dummy.scale.set(s, s, s);
      dummy.updateMatrix();
      trunks.setMatrixAt(i, dummy.matrix);

      // Two angled primary branches
      for (let b = 0; b < 2; b++) {
        const ang = (b === 0 ? 0.55 : -0.62) + (i % 2) * 0.15;
        dummy.position.set(tx + (b === 0 ? 0.55 : -0.55) * s, 3.0 * s, tz + (b === 0 ? 0.25 : -0.25) * s);
        dummy.rotation.set(0, i * 0.9, ang);
        dummy.scale.set(s, s, s);
        dummy.updateMatrix();
        branches.setMatrixAt(i * 2 + b, dummy.matrix);
      }

      // Three varied overlapping foliage clusters per tree
      const offsets = [
        [0, 4.75, 0, 1.25],
        [-0.95, 3.9, 0.55, 0.92],
        [0.95, 4.0, -0.55, 0.88],
      ];
      offsets.forEach(([ox, oy, oz, cs], k) => {
        dummy.position.set(tx + ox * s, oy * s, tz + oz * s);
        dummy.rotation.set(k * 0.5, i * 0.8 + k, 0);
        dummy.scale.set(s * cs, s * cs * 0.9, s * cs);
        dummy.updateMatrix();
        const cIdx = i * 3 + k;
        crowns.setMatrixAt(cIdx, dummy.matrix);
        fCol.setHex(foliagePalette[(i + k) % foliagePalette.length]);
        crowns.setColorAt(cIdx, fCol);
      });
    });
    if (crowns.instanceColor) crowns.instanceColor.needsUpdate = true;
    trunks.castShadow = true;
    branches.castShadow = true;
    crowns.castShadow = true;
    garden.add(trunks, branches, crowns);

    // 4 wooden pergolas casting slatted shadows over shaded outdoor seating clusters
    for (const [px, pz] of [[-24, 35], [-24, 50], [24, 35], [24, 50]]) {
      this._addPergola(garden, px, pz, 6.2, 5.8);
    }

    // Slatted wooden garden benches matching GARDEN_BENCH_SPOTS
    const benchConfigs = [
      [-24, 30, 0], [-24, 40, 0], [-24, 50, 0],
      [24, 30, Math.PI], [24, 40, Math.PI], [24, 50, Math.PI],
      [-12, 38, Math.PI / 2], [12, 38, -Math.PI / 2],
      [-42, 36, 0], [-42, 48, 0], [42, 36, Math.PI], [42, 48, Math.PI],
      [-8, 55, 0], [8, 55, 0],
    ];
    for (const [bx, bz, rot] of benchConfigs) {
      this._addSlattedBench(garden, bx, bz, rot);
    }

    // Colorful patio umbrellas + cafe tables beside outdoor seating alcoves
    const umbrellaSpecs = [
      [-42, 38.2, 0xe11d48], [-42, 50.2, 0x0284c7],
      [42, 38.2, 0xf59e0b], [42, 50.2, 0x10b981],
      [-12, 35.6, 0x0ea5e9], [12, 35.6, 0xf97316],
      [-8, 57.2, 0x14b8a6], [8, 57.2, 0xeab308],
    ];
    for (const [ux, uz, uCol] of umbrellaSpecs) {
      this._addPatioUmbrella(garden, ux, uz, uCol);
    }

    // Lampposts + warm dusk plaza/pergola lighting
    const postMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.6, roughness: 0.4 });
    const lampCoords = [[-7, 26], [7, 26], [-7, 54], [7, 54], [-35, 42], [35, 42]];
    for (const [lx, lz] of lampCoords) {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.12, 4.2, 8), postMat);
      pole.position.set(lx, 2.1, lz);
      pole.castShadow = true;
      garden.add(pole);

      const globeMat = new THREE.MeshStandardMaterial({
        color: 0xfef9c3,
        emissive: 0xfbbf24,
        emissiveIntensity: 0.25,
      });
      const globe = new THREE.Mesh(new THREE.SphereGeometry(0.28, 12, 12), globeMat);
      globe.position.set(lx, 4.3, lz);
      garden.add(globe);
      this.lampLights.push(globeMat);
    }

    // Warm golden ambient PointLights over fountain & pergola alcoves
    for (const [wlx, wlz] of [[0, 42], [-24, 42], [24, 42]]) {
      const wLight = new THREE.PointLight(0xfde68a, 0.45, 28);
      wLight.position.set(wlx, 4.4, wlz);
      garden.add(wLight);
      this.gardenWarmLights.push(wLight);
    }
  }

  _createQueuedStudentMesh(isCafeteria = true) {
    const fig = new THREE.Group();
    const shirtMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.5 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.7 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xfde68a, roughness: 0.55 });
    const packMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.65 });

    // Legs (standing cleanly in queue)
    for (const lx of [-0.085, 0.085]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.58, 0.13), pantsMat);
      leg.position.set(lx, 0.29, 0);
      leg.castShadow = true;
      fig.add(leg);
    }
    // Student sky-blue torso + backpack
    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.52, 0.20), shirtMat);
    torso.position.y = 0.84;
    torso.castShadow = true;
    fig.add(torso);

    const pack = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.34, 0.12), packMat);
    pack.position.set(0, 0.86, -0.15);
    fig.add(pack);

    // Neck + head
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.145, 10, 10), skinMat);
    head.position.y = 1.26;
    head.castShadow = true;
    fig.add(head);

    // Forearms holding orange food tray (Cafeteria) or white print folio (Printer)
    for (const ax of [-0.19, 0.19]) {
      const arm = new THREE.Mesh(new THREE.BoxGeometry(0.085, 0.36, 0.09), shirtMat);
      arm.position.set(ax, 0.84, 0.12);
      arm.rotation.x = -0.75;
      fig.add(arm);
    }

    if (isCafeteria) {
      const tray = new THREE.Mesh(
        new THREE.BoxGeometry(0.38, 0.04, 0.26),
        new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.45 })
      );
      tray.position.set(0, 0.78, 0.30);
      fig.add(tray);
    } else {
      const paper = new THREE.Mesh(
        new THREE.BoxGeometry(0.26, 0.05, 0.20),
        new THREE.MeshStandardMaterial({ color: 0xf8fafc, emissive: 0xa855f7, emissiveIntensity: 0.25 })
      );
      paper.position.set(0, 0.78, 0.28);
      fig.add(paper);
    }
    return fig;
  }

  _buildDynamicQueuePools() {
    // 3D queue line students in dedicated Cafeteria counter queue zone (z=15.7..18.4, clear of tables!)
    for (let i = 0; i < 35; i++) {
      const fig = this._createQueuedStudentMesh(true);
      const lane = i % 5; // 5 clean counter queue lanes
      const depthIdx = Math.floor(i / 5); // 0..6
      fig.position.set(14.0 + lane * 4.4, 0, 18.4 - depthIdx * 0.43);
      fig.visible = false; // facing +Z toward counters at z=19.8
      this.root.add(fig);
      this.cafQueueMeshes.push(fig);
    }

    // Printer queue line (up to 10 students facing copier station)
    for (let i = 0; i < 10; i++) {
      const fig = this._createQueuedStudentMesh(false);
      fig.position.set(-74 + 1.1 - (i % 5) * 0.65, 0, 11.2 - Math.floor(i / 5) * 0.75);
      fig.visible = false;
      this.root.add(fig);
      this.printerQueueMeshes.push(fig);
    }
  }

  updateDynamicVisuals(snapshot, meta, options = {}) {
    if (!snapshot) return;
    const { showCo2Overlay = false, elapsedSec = 0 } = options;

    // Animated fountain shimmer
    if (this.fountainJet) {
      const s = 1.0 + 0.14 * Math.sin(elapsedSec * 5.5);
      this.fountainJet.scale.set(1, s, 1);
      this.fountainJet.position.y = 1.2 * s;
    }

    // Extra cafeteria counter visibility
    if (this.extraCafCounter && meta) {
      const noonActive = snapshot.t >= 240 && snapshot.t < 360;
      this.extraCafCounter.visible =
        (meta.cafeteria_noon_extra_counters ?? 0) > 0 && noonActive;
    }

    // Update 3D queues
    const cafLen = snapshot.queues?.cafeteria_len ?? 0;
    for (let i = 0; i < this.cafQueueMeshes.length; i++) {
      this.cafQueueMeshes[i].visible = i < cafLen;
    }
    const prtLen = snapshot.queues?.printer_len ?? 0;
    for (let i = 0; i < this.printerQueueMeshes.length; i++) {
      this.printerQueueMeshes[i].visible = i < prtLen;
    }

    // Update rooms: occupancy gradient, wall-mounted status display bar, CO2 sensor dot, lab screens
    for (const [rid, rinfo] of Object.entries(snapshot.rooms || {})) {
      const ov = this.roomOverlays.get(rid);
      if (!ov) continue;

      if (ov.occOverlay && ov.fillBar) {
        const util = Math.min(1.0, Math.max(0.0, rinfo.util ?? 0));
        const isClosed = rinfo.state === "OUT_OF_SERVICE";
        const col = new THREE.Color();
        if (isClosed) {
          col.setHex(0x64748b);
        } else if (util < 0.5) {
          col.lerpColors(new THREE.Color(0x22c55e), new THREE.Color(0xfacc15), util * 2.0);
        } else {
          col.lerpColors(new THREE.Color(0xfacc15), new THREE.Color(0xef4444), (util - 0.5) * 2.0);
        }
        ov.occOverlay.material.color.copy(col);
        ov.occOverlay.material.opacity = isClosed ? 0.25 : (rinfo.count > 0 ? 0.12 + 0.28 * util : 0.04);

        // Digital LED bar inside sleek wall-mounted room-status display (0.06m .. 0.62m)
        const gaugeH = isClosed ? 0.62 : Math.max(0.06, util * 0.62);
        const baseY = ov.fillBar.userData.baseY ?? 1.05;
        ov.fillBar.scale.y = gaugeH;
        ov.fillBar.position.y = baseY + gaugeH / 2;
        ov.fillBar.material.color.copy(col);
        ov.fillBar.material.emissive.copy(col);

        if (ov.co2Dot) {
          if (rinfo.co2 !== null && rinfo.co2 !== undefined) {
            const cCol = rinfo.co2 >= 1000 ? 0xef4444 : (rinfo.co2 >= 750 ? 0xfacc15 : 0x22c55e);
            ov.co2Dot.material.color.setHex(cCol);
            ov.co2Dot.material.emissive.setHex(cCol);
          } else {
            ov.co2Dot.material.color.copy(col);
            ov.co2Dot.material.emissive.copy(col);
          }
        }
      }

      if (ov.co2Overlay) {
        ov.co2Overlay.visible = showCo2Overlay;
        if (showCo2Overlay && rinfo.co2 !== null && rinfo.co2 !== undefined) {
          // Map 420..1200+ ppm -> green -> yellow -> red
          const ratio = Math.min(1.0, Math.max(0.0, (rinfo.co2 - 420) / (1050 - 420)));
          const cCol = new THREE.Color();
          if (ratio < 0.5) {
            cCol.lerpColors(new THREE.Color(0x22c55e), new THREE.Color(0xfacc15), ratio * 2.0);
          } else {
            cCol.lerpColors(new THREE.Color(0xfacc15), new THREE.Color(0xef4444), (ratio - 0.5) * 2.0);
          }
          ov.co2Overlay.material.color.copy(cCol);
          ov.co2Overlay.material.opacity = 0.12 + 0.32 * ratio;
        }
      }

      // Lab screens glow when occupied!
      if (this.labScreens.has(rid)) {
        const screens = this.labScreens.get(rid);
        const activeCount = rinfo.state === "OUT_OF_SERVICE" ? 0 : (rinfo.count ?? 0);
        for (let i = 0; i < screens.length; i++) {
          const mat = screens[i].material;
          if (rinfo.state === "OUT_OF_SERVICE") {
            mat.emissive.setHex(0x991b1b);
            mat.emissiveIntensity = 0.2;
          } else if (i < activeCount) {
            mat.emissive.setHex(0x38bdf8);
            mat.emissiveIntensity = 1.4;
          } else {
            mat.emissive.setHex(0x0f172a);
            mat.emissiveIntensity = 0.05;
          }
        }
      }
    }
  }

  updateTimeOfDayLighting(minuteOfDay) {
    // 0 = 07:30, 630 = 18:00; dusk starts around t >= 520 (16:10)
    const duskFactor = Math.max(0.0, Math.min(1.0, (minuteOfDay - 500) / 110));
    for (const mat of this.lampLights) {
      mat.emissiveIntensity = 0.25 + 1.8 * duskFactor;
    }
    for (const light of this.gardenWarmLights) {
      light.intensity = 0.45 + 1.2 * duskFactor;
    }
    for (const hMat of this.hallwayLightMats) {
      hMat.emissiveIntensity = 0.65 + 0.65 * duskFactor;
    }
  }
}
