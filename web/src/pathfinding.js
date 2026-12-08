/**
 * Hallway & Campus Waypoint Pathfinding for moving agents.
 * Builds a connected graph of central hallway spine nodes, room doors,
 * main entrance foyer, and outdoor garden promenade nodes.
 */

import { ROOM_LAYOUTS, getRoomSeatPosition } from "./layout.js";

const SPINE_XS = Array.from(
  new Set([0, ...Object.values(ROOM_LAYOUTS).map((r) => r.doorX)])
).sort((a, b) => a - b);

class WaypointGraph {
  constructor() {
    this.nodes = new Map(); // id -> { id, x, y, z, neighbors: [{id, dist}] }
    this._buildGraph();
    this._pathCache = new Map();
  }

  _addNode(id, x, y, z) {
    if (!this.nodes.has(id)) {
      this.nodes.set(id, { id, x, y, z, neighbors: [] });
    }
  }

  _connect(a, b) {
    const na = this.nodes.get(a);
    const nb = this.nodes.get(b);
    if (!na || !nb) return;
    const d = Math.hypot(na.x - nb.x, na.z - nb.z);
    na.neighbors.push({ id: b, dist: d });
    nb.neighbors.push({ id: a, dist: d });
  }

  _buildGraph() {
    // 1. Hallway spine nodes at Z = 0
    for (let i = 0; i < SPINE_XS.length; i++) {
      const id = `SPINE_${i}`;
      this._addNode(id, SPINE_XS[i], 0, 0);
      if (i > 0) this._connect(`SPINE_${i - 1}`, id);
    }

    // 2. Main Entrance Foyer & Outdoor Garden Plaza
    this._addNode("FOYER_IN", 0, 0, 3.5);
    this._addNode("FOYER_OUT", 0, 0, 19.5);
    this._addNode("GARDEN_PLAZA", 0, 0, 29);
    this._addNode("GARDEN_OFF", 0, 0, 74);

    // Connect SPINE node closest to x=0
    const spineZeroIdx = SPINE_XS.indexOf(0);
    this._connect(`SPINE_${spineZeroIdx}`, "FOYER_IN");
    this._connect("FOYER_IN", "FOYER_OUT");
    this._connect("FOYER_OUT", "GARDEN_PLAZA");
    this._connect("GARDEN_PLAZA", "GARDEN_OFF");

    // 3. Connect every room door to its closest spine node and interior center
    for (const rm of Object.values(ROOM_LAYOUTS)) {
      if (rm.id === "OUTDOOR") continue;
      const doorId = `DOOR_${rm.id}`;
      this._addNode(doorId, rm.doorX, 0, rm.doorZ);

      // Find nearest spine node
      let bestIdx = 0;
      let bestDist = Infinity;
      for (let i = 0; i < SPINE_XS.length; i++) {
        const d = Math.abs(SPINE_XS[i] - rm.doorX);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      this._connect(doorId, `SPINE_${bestIdx}`);
    }
  }

  _roomAnchorNode(roomId) {
    if (roomId === "OFF_CAMPUS") return "GARDEN_OFF";
    if (roomId === "OUTDOOR") return "GARDEN_PLAZA";
    if (ROOM_LAYOUTS[roomId]) return `DOOR_${roomId}`;
    return "FOYER_IN";
  }

  /**
   * Compute shortest waypoint polyline [{x, y, z}] from (fromRoom, fromSeat) to (toRoom, toSeat).
   */
  findPath(fromRoom, fromSeat, toRoom, toSeat, agentSlot = 0) {
    const startPt = fromRoom
      ? getRoomSeatPosition(fromRoom, fromSeat, agentSlot)
      : { x: 0, y: 0, z: 74 };
    const endPt = getRoomSeatPosition(toRoom, toSeat, agentSlot);

    if (fromRoom === toRoom) {
      return [startPt, endPt];
    }

    const nStart = this._roomAnchorNode(fromRoom || "OFF_CAMPUS");
    const nEnd = this._roomAnchorNode(toRoom);
    const cacheKey = `${nStart}->${nEnd}`;

    let midNodes = this._pathCache.get(cacheKey);
    if (!midNodes) {
      midNodes = this._dijkstra(nStart, nEnd);
      this._pathCache.set(cacheKey, midNodes);
    }

    const path = [startPt];
    for (const nodeId of midNodes) {
      const nd = this.nodes.get(nodeId);
      if (nd) path.push({ x: nd.x, y: nd.y, z: nd.z });
    }
    path.push(endPt);
    return path;
  }

  _dijkstra(startId, goalId) {
    if (startId === goalId) return [startId];
    const dist = new Map();
    const prev = new Map();
    const visited = new Set();
    const pq = [{ id: startId, d: 0 }];
    dist.set(startId, 0);

    while (pq.length > 0) {
      pq.sort((a, b) => a.d - b.d);
      const cur = pq.shift();
      if (visited.has(cur.id)) continue;
      visited.add(cur.id);
      if (cur.id === goalId) break;

      const node = this.nodes.get(cur.id);
      if (!node) continue;
      for (const edge of node.neighbors) {
        const alt = cur.d + edge.dist;
        if (alt < (dist.get(edge.id) ?? Infinity)) {
          dist.set(edge.id, alt);
          prev.set(edge.id, cur.id);
          pq.push({ id: edge.id, d: alt });
        }
      }
    }

    const rev = [];
    let u = goalId;
    while (u !== undefined) {
      rev.push(u);
      if (u === startId) break;
      u = prev.get(u);
    }
    return rev.reverse();
  }
}

export const campusPathfinder = new WaypointGraph();
