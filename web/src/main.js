/**
 * Main entry point for the 3D Faculty Campus WebGL application.
 * Loads real simulator traces from web/data/traces/ and drives CampusScene,
 * CampusUI, and CampusDashboard.
 */

import { CampusScene } from "./scene.js";
import { CampusUI } from "./ui.js";
import { CampusDashboard } from "./dashboard.js";

export function formatSimClock(minuteFloat) {
  const totalMinutes = 7 * 60 + 30 + Math.floor(minuteFloat);
  const hh = Math.floor(totalMinutes / 60) % 24;
  const mm = totalMinutes % 60;
  return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
}

export class FacultyApp {
  constructor() {
    const canvas = document.getElementById("campus-canvas");
    const minimap = document.getElementById("minimap-canvas");
    this.sceneCtrl = new CampusScene(canvas, minimap);

    this.trace = null;
    this.results = null;
    this.simTime = 0; // 0..630 minutes (07:30 to 18:00)
    this.playing = true;
    this.speedMinPerSec = 6.0;
    this.showCo2Overlay = false;
    this.elapsedSec = 0;
    this._lastTs = performance.now();
    this._lastDashSync = 0;

    this.clockEl = document.getElementById("clock-display");
    this.kpiPresentEl = document.getElementById("kpi-present");
    this.kpiQueuesEl = document.getElementById("kpi-queues");
    this.statusEl = document.getElementById("status-banner");
    this.playBtn = document.getElementById("btn-play-pause");

    if (this.playBtn) {
      this.playBtn.addEventListener("click", () => {
        this.playing = !this.playing;
        this.playBtn.textContent = this.playing ? "Pause" : "Play";
      });
    }

    this.ui = new CampusUI(this);
    this.dashboard = new CampusDashboard(this);
  }

  async init() {
    try {
      const resResp = await fetch("./data/results.json");
      if (resResp.ok) {
        this.results = await resResp.json();
      }
    } catch (err) {
      console.warn("Optional results.json preload skipped:", err);
    }

    await this.loadScenario("baseline");
    this._loop(performance.now());
  }

  async loadScenario(scenarioKey) {
    if (this.statusEl) {
      this.statusEl.classList.remove("hidden");
      this.statusEl.textContent = `Loading trace: ${scenarioKey}...`;
    }
    const resp = await fetch(`./data/traces/${scenarioKey}.json`);
    if (!resp.ok) {
      throw new Error(`Failed to load trace ${scenarioKey}: HTTP ${resp.status}`);
    }
    this.trace = await resp.json();
    this.sceneCtrl.loadTrace(this.trace);
    this.simTime = 0;
    this.dashboard.onTraceLoaded(this.trace);
    if (this.statusEl) {
      this.statusEl.classList.add("hidden");
    }
  }

  _getSnapshotAt(minuteFloat) {
    if (!this.trace || !this.trace.snapshots?.length) return null;
    const idx = Math.min(
      this.trace.snapshots.length - 1,
      Math.max(0, Math.floor(minuteFloat))
    );
    return this.trace.snapshots[idx];
  }

  _updateHud(snap) {
    if (this.clockEl) this.clockEl.textContent = formatSimClock(this.simTime);
    if (!snap) return;
    if (this.kpiPresentEl) {
      this.kpiPresentEl.textContent =
        `Students: ${snap.totals.students_present} | Teachers: ${snap.totals.teachers_present}`;
    }
    if (this.kpiQueuesEl) {
      this.kpiQueuesEl.textContent =
        `Caf Q: ${snap.queues.cafeteria_len} | Print Q: ${snap.queues.printer_len}`;
    }
  }

  _loop(now) {
    requestAnimationFrame((t) => this._loop(t));
    const dtSec = Math.min(0.1, (now - this._lastTs) / 1000);
    this._lastTs = now;
    this.elapsedSec += dtSec;

    if (this.playing && this.trace) {
      this.simTime += dtSec * this.speedMinPerSec;
      const maxT = this.trace.meta?.duration_min ?? 630;
      if (this.simTime > maxT) this.simTime = 0;
    }

    const snap = this._getSnapshotAt(this.simTime);
    this._updateHud(snap);
    this.ui.syncFrame(this.simTime, snap);
    this.sceneCtrl.tick(dtSec, this.simTime, snap, this.trace?.meta, {
      showCo2Overlay: this.showCo2Overlay,
      elapsedSec: this.elapsedSec,
    });

    // Refresh dashboard playhead at ~10 Hz when drawer is open
    const drawer = document.getElementById("dashboard-drawer");
    if (drawer && !drawer.classList.contains("collapsed") && now - this._lastDashSync > 100) {
      this._lastDashSync = now;
      this.dashboard.renderOccupancyChart();
      this.dashboard.renderQueueChart();
    }
  }
}

const app = new FacultyApp();
window.__FACULTY_APP__ = app;
app.init().catch((err) => {
  console.error(err);
  const el = document.getElementById("status-banner");
  if (el) {
    el.classList.remove("hidden");
    el.textContent = `Error: ${err.message}. Serve web/ via HTTP (e.g. python -m http.server).`;
  }
});
