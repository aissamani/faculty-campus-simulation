/**
 * Architectural layout definitions for the 3D Faculty Campus.
 * World coordinates are in meters; central hallway runs East-West along Z in [-3.5, +3.5].
 * Every room ID matches sim/model.py exactly.
 */

export const HALLWAY_BOUNDS = {
  minX: -88,
  maxX: 91,
  minZ: -3.5,
  maxZ: 3.5,
  height: 5.2,
};

/**
 * Room bounding boxes, types, door coordinates (facing hallway), and seat layout specs.
 */
export const ROOM_LAYOUTS = {
  // North Wing: Amphitheaters + Classrooms 01..06 + Library (doors at front-left)
  AMPHI_1: {
    id: "AMPHI_1", label: "Amphitheater 1", type: "amphi", capacity: 200,
    x: -74, z: -14.5, w: 20, d: 22, h: 7.5, doorX: -82.2, doorZ: -3.5, side: "north",
  },
  AMPHI_2: {
    id: "AMPHI_2", label: "Amphitheater 2", type: "amphi", capacity: 200,
    x: -52, z: -14.5, w: 20, d: 22, h: 7.5, doorX: -60.2, doorZ: -3.5, side: "north",
  },
  CLASS_01: {
    id: "CLASS_01", label: "Classroom 01", type: "classroom", capacity: 40,
    x: -35, z: -11, w: 9.2, d: 15, h: 4.8, doorX: -38.3, doorZ: -3.5, side: "north",
  },
  CLASS_02: {
    id: "CLASS_02", label: "Classroom 02", type: "classroom", capacity: 40,
    x: -25, z: -11, w: 9.2, d: 15, h: 4.8, doorX: -28.3, doorZ: -3.5, side: "north",
  },
  CLASS_03: {
    id: "CLASS_03", label: "Classroom 03", type: "classroom", capacity: 40,
    x: -15, z: -11, w: 9.2, d: 15, h: 4.8, doorX: -18.3, doorZ: -3.5, side: "north",
  },
  CLASS_04: {
    id: "CLASS_04", label: "Classroom 04", type: "classroom", capacity: 40,
    x: -5, z: -11, w: 9.2, d: 15, h: 4.8, doorX: -8.3, doorZ: -3.5, side: "north",
  },
  LIBRARY: {
    id: "LIBRARY", label: "Central Library", type: "library", capacity: 80,
    x: 13, z: -14, w: 24, d: 21, h: 6.2, doorX: 13, doorZ: -3.5, side: "north",
  },
  CLASS_05: {
    id: "CLASS_05", label: "Classroom 05", type: "classroom", capacity: 40,
    x: 31, z: -11, w: 9.2, d: 15, h: 4.8, doorX: 27.7, doorZ: -3.5, side: "north",
  },
  CLASS_06: {
    id: "CLASS_06", label: "Classroom 06", type: "classroom", capacity: 40,
    x: 41, z: -11, w: 9.2, d: 15, h: 4.8, doorX: 37.7, doorZ: -3.5, side: "north",
  },
  AMPHI_3: {
    id: "AMPHI_3", label: "Amphitheater 3", type: "amphi", capacity: 200,
    x: 57, z: -14.5, w: 20, d: 22, h: 7.5, doorX: 48.8, doorZ: -3.5, side: "north",
  },
  AMPHI_4: {
    id: "AMPHI_4", label: "Amphitheater 4", type: "amphi", capacity: 200,
    x: 79, z: -14.5, w: 20, d: 22, h: 7.5, doorX: 70.8, doorZ: -3.5, side: "north",
  },

  // South Wing (West of Main Foyer): Printer + Classrooms 07..12 (doors at front-left)
  PRINTER: {
    id: "PRINTER", label: "Printing Service", type: "printer", capacity: 10,
    x: -74, z: 9.5, w: 10, d: 12, h: 4.6, doorX: -77.3, doorZ: 3.5, side: "south",
  },
  CLASS_07: {
    id: "CLASS_07", label: "Classroom 07", type: "classroom", capacity: 40,
    x: -62, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -65.3, doorZ: 3.5, side: "south",
  },
  CLASS_08: {
    id: "CLASS_08", label: "Classroom 08", type: "classroom", capacity: 40,
    x: -52, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -55.3, doorZ: 3.5, side: "south",
  },
  CLASS_09: {
    id: "CLASS_09", label: "Classroom 09", type: "classroom", capacity: 40,
    x: -42, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -45.3, doorZ: 3.5, side: "south",
  },
  CLASS_10: {
    id: "CLASS_10", label: "Classroom 10", type: "classroom", capacity: 40,
    x: -32, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -35.3, doorZ: 3.5, side: "south",
  },
  CLASS_11: {
    id: "CLASS_11", label: "Classroom 11", type: "classroom", capacity: 40,
    x: -22, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -25.3, doorZ: 3.5, side: "south",
  },
  CLASS_12: {
    id: "CLASS_12", label: "Classroom 12", type: "classroom", capacity: 40,
    x: -12, z: 11, w: 9.2, d: 15, h: 4.8, doorX: -15.3, doorZ: 3.5, side: "south",
  },

  // South Wing (East of Main Foyer): Cafeteria + Labs 1..3
  CAFETERIA: {
    id: "CAFETERIA", label: "Cafeteria", type: "cafeteria", capacity: 160,
    x: 23, z: 12.5, w: 30, d: 18, h: 5.5, doorX: 18, doorZ: 3.5, side: "south",
  },
  LAB_1: {
    id: "LAB_1", label: "Computer Lab 1", type: "lab", capacity: 30,
    x: 47.5, z: 11.5, w: 13, d: 16, h: 4.8, doorX: 43.0, doorZ: 3.5, side: "south",
  },
  LAB_2: {
    id: "LAB_2", label: "Computer Lab 2", type: "lab", capacity: 30,
    x: 62.5, z: 11.5, w: 13, d: 16, h: 4.8, doorX: 58.0, doorZ: 3.5, side: "south",
  },
  LAB_3: {
    id: "LAB_3", label: "Computer Lab 3", type: "lab", capacity: 30,
    x: 77.5, z: 11.5, w: 13, d: 16, h: 4.8, doorX: 73.0, doorZ: 3.5, side: "south",
  },

  // Outdoor Garden & Campus Entrance
  OUTDOOR: {
    id: "OUTDOOR", label: "Outdoor Garden", type: "outdoor", capacity: 0,
    x: 0, z: 42, w: 150, d: 46, h: 0, doorX: 0, doorZ: 3.5, side: "outdoor",
  },
};

/**
 * Outdoor garden bench/chair seat positions for seated students.
 */
export const GARDEN_BENCH_SPOTS = (() => {
  const spots = [];
  const benchConfigs = [
    { x: -24, z: 30, rot: 0 }, { x: -24, z: 40, rot: 0 }, { x: -24, z: 50, rot: 0 },
    { x: 24, z: 30, rot: Math.PI }, { x: 24, z: 40, rot: Math.PI }, { x: 24, z: 50, rot: Math.PI },
    { x: -12, z: 38, rot: Math.PI / 2 }, { x: 12, z: 38, rot: -Math.PI / 2 },
    { x: -42, z: 36, rot: 0 }, { x: -42, z: 48, rot: 0 },
    { x: 42, z: 36, rot: Math.PI }, { x: 42, z: 48, rot: Math.PI },
    { x: -8, z: 55, rot: 0 }, { x: 8, z: 55, rot: 0 },
  ];
  for (const b of benchConfigs) {
    for (let s = -1; s <= 1; s++) {
      spots.push({
        x: b.x + Math.cos(b.rot) * (s * 0.9),
        y: 0.45,
        z: b.z + Math.sin(b.rot) * (s * 0.9),
      });
    }
  }
  return spots;
})();

/**
 * Deterministic seat coordinate lookup inside any room for seatIdx (0..capacity-1).
 */
export function getRoomSeatPosition(roomId, seatIdx, agentSlot = 0) {
  if (roomId === "OFF_CAMPUS") {
    return { x: 0, y: 0, z: 76 };
  }
  const rm = ROOM_LAYOUTS[roomId];
  if (!rm) return { x: 0, y: 0, z: 0 };

  if (rm.type === "outdoor") {
    const idx = agentSlot % (GARDEN_BENCH_SPOTS.length + 60);
    if (idx < GARDEN_BENCH_SPOTS.length && seatIdx !== null) {
      return GARDEN_BENCH_SPOTS[idx];
    }
    // Distribute standing/strolling students along garden paths & lawn edges
    const angle = ((agentSlot * 137.5) % 360) * (Math.PI / 180);
    const radius = 10 + (agentSlot % 28);
    return {
      x: Math.max(-68, Math.min(68, Math.cos(angle) * radius * 1.4)),
      y: 0,
      z: Math.max(24, Math.min(62, 42 + Math.sin(angle) * radius * 0.65)),
    };
  }

  const s = seatIdx !== null && seatIdx !== undefined ? seatIdx : (agentSlot % Math.max(1, rm.capacity));

  if (rm.type === "amphi") {
    // 10 tiers x 20 seats per tier
    const cols = 20;
    const row = Math.floor(s / cols) % 10;
    const col = s % cols;
    const localX = -8.2 + col * 0.86;
    const localZ = -6.0 + row * 1.15;
    const elev = 0.25 + (9 - row) * 0.28; // stepped tiers rising away from stage
    return { x: rm.x + localX, y: elev, z: rm.z + localZ };
  }

  if (rm.type === "classroom") {
    // 5 rows x 8 seats
    const cols = 8;
    const row = Math.floor(s / cols) % 5;
    const col = s % cols;
    const localX = -3.3 + col * 0.94;
    const dir = rm.side === "north" ? 1 : -1;
    const localZ = dir * (-3.2 + row * 1.6);
    return { x: rm.x + localX, y: 0.05, z: rm.z + localZ };
  }

  if (rm.type === "lab") {
    // 5 rows x 6 computers
    const cols = 6;
    const row = Math.floor(s / cols) % 5;
    const col = s % cols;
    const localX = -4.5 + col * 1.8;
    const localZ = -4.8 + row * 2.3;
    return { x: rm.x + localX, y: 0.05, z: rm.z + localZ };
  }

  if (rm.type === "library") {
    // 10 reading tables x 8 seats around each
    const tbl = Math.floor(s / 8) % 10;
    const pos = s % 8;
    const tRow = Math.floor(tbl / 5);
    const tCol = tbl % 5;
    const tx = rm.x - 8.0 + tCol * 4.0;
    const tz = rm.z - 2.0 + tRow * 6.0;
    const sideZ = pos < 4 ? -0.9 : 0.9;
    const offX = -1.2 + (pos % 4) * 0.8;
    return { x: tx + offX, y: 0.05, z: tz + sideZ };
  }

  if (rm.type === "cafeteria") {
    // 20 café pedestal tables in 4 clean North rows (z=6.4..14.05), well clear of South queue & counters
    const tbl = Math.floor(s / 8) % 20;
    const pos = s % 8;
    const tRow = Math.floor(tbl / 5);
    const tCol = tbl % 5;
    const tx = rm.x - 10.2 + tCol * 5.1;
    const tz = rm.z - 6.1 + tRow * 2.55;
    const sideZ = pos < 4 ? -0.78 : 0.78;
    const offX = -1.2 + (pos % 4) * 0.8;
    return { x: tx + offX, y: 0.05, z: tz + sideZ };
  }

  if (rm.type === "printer") {
    const col = s % 3;
    const row = Math.floor(s / 3);
    return { x: rm.x - 2.0 + col * 1.4, y: 0.05, z: rm.z - 2.2 + row * 1.3 };
  }

  return { x: rm.x, y: 0, z: rm.z };
}

/**
 * Dedicated teacher position at the front teacher desk or lecture podium.
 * Teachers never sit at student desks during active classes.
 */
export function getTeacherPosition(roomId, seatIdx = null, slot = 0) {
  const rm = ROOM_LAYOUTS[roomId];
  if (!rm) return { x: 0, y: 0, z: 0, yaw: 0 };

  if (rm.type === "amphi") {
    // On front stage behind lectern facing tiered seating (-Z)
    return { x: rm.x, y: 0.35, z: rm.z + 8.1, yaw: Math.PI };
  }
  if (rm.type === "classroom") {
    // Behind front teacher desk facing student rows
    if (rm.side === "north") {
      return { x: rm.x, y: 0.05, z: rm.doorZ - 0.95, yaw: Math.PI };
    }
    return { x: rm.x, y: 0.05, z: rm.doorZ + 0.95, yaw: 0 };
  }
  if (rm.type === "lab") {
    // Front instructor station facing lab computers
    return { x: rm.x, y: 0.05, z: rm.doorZ + 1.35, yaw: 0 };
  }
  return getRoomSeatPosition(roomId, seatIdx, slot);
}

/**
 * Camera preset viewpoints for Phase 5 & Phase 6.
 */
export const CAMERA_PRESETS = {
  overview: { label: "Overview", pos: [0, 68, 92], target: [0, 0, 8] },
  hallway: { label: "Hallway", pos: [-68, 4.2, 0.2], target: [40, 2.0, 0.0] },
  cafeteria: { label: "Cafeteria", pos: [23, 18, 32], target: [23, 1, 12.5] },
  labs: { label: "Labs", pos: [62, 22, 34], target: [62, 1, 11.5] },
  classrooms: { label: "Classrooms", pos: [-32, 24, 30], target: [-32, 1, 11] },
  library: { label: "Library", pos: [13, 18, 6], target: [13, 1.5, -14] },
  garden: { label: "Garden", pos: [0, 18, 76], target: [0, 1, 36] },
};
