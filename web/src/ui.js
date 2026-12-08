/**
 * Interactive HUD Controls, Camera Presets, Timeline Scrubber,
 * Scenario Switcher, CO2 Toggle, and Raycast Hover/Click Room Tooltips.
 */

import * as THREE from "three";
import { CAMERA_PRESETS, ROOM_LAYOUTS } from "./layout.js";
import { formatSimClock } from "./main.js";

export class CampusUI {
  constructor(app) {
    this.app = app;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2(-99, -99);
    this.hoveredRoomId = null;
    this.pinnedRoomId = null;

    this.tooltipEl = document.getElementById("room-tooltip");
    this.inspectorEl = document.getElementById("room-inspector");
    this.inspClockEl = document.getElementById("insp-clock");
    this.inspBodyEl = document.getElementById("insp-body");
    this.closeInspBtn = document.getElementById("btn-close-insp");
    this.sliderEl = document.getElementById("timeline-slider");
    this.speedEl = document.getElementById("speed-select");
    this.scenarioEl = document.getElementById("scenario-select");
    this.co2BtnEl = document.getElementById("btn-co2-toggle");
    this.co2ScaleEl = document.getElementById("co2-legend-bar");
    this.dashToggleBtn = document.getElementById("btn-dashboard-toggle");
    this.dashPanelEl = document.getElementById("dashboard-drawer");
    this.walkModeBtn = document.getElementById("btn-walk-mode");
    this.walkPovBtn = document.getElementById("btn-walk-pov");
    this.walkHintEl = document.getElementById("walk-hint");
    this.hideHudBtn = document.getElementById("btn-hide-hud");
    this.showHudBtn = document.getElementById("btn-show-hud");

    this._bindControls();
    this._bindPointer();
  }

  _bindControls() {
    // Camera preset buttons
    const presetContainer = document.getElementById("camera-presets");
    if (presetContainer) {
      presetContainer.innerHTML = "";
      for (const [key, cfg] of Object.entries(CAMERA_PRESETS)) {
        const btn = document.createElement("button");
        btn.className = "btn btn-sm";
        btn.textContent = cfg.label;
        btn.dataset.preset = key;
        btn.addEventListener("click", () => {
          presetContainer.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          this.app.sceneCtrl.setCameraPreset(key);
        });
        if (key === "overview") btn.classList.add("active");
        presetContainer.appendChild(btn);
      }
    }

    // Walk as Student mode toggle & 1st/3rd person toggle
    const syncWalkUi = (active, firstPerson) => {
      if (this.walkModeBtn) {
        this.walkModeBtn.classList.toggle("active", active);
        this.walkModeBtn.textContent = active ? "Exit Walk Mode" : "Walk as Student";
      }
      if (this.walkPovBtn) {
        this.walkPovBtn.classList.toggle("hidden", !active);
        this.walkPovBtn.textContent = firstPerson ? "POV: 1st Person" : "POV: 3rd Person";
      }
      if (this.walkHintEl) {
        this.walkHintEl.classList.toggle("hidden", !active);
      }
      if (active && presetContainer) {
        presetContainer.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
      }
    };
    this.app.sceneCtrl.onWalkModeChange = syncWalkUi;

    if (this.walkModeBtn) {
      this.walkModeBtn.addEventListener("click", () => {
        const sc = this.app.sceneCtrl;
        sc.setWalkMode(!sc.walkMode);
      });
    }
    if (this.walkPovBtn) {
      this.walkPovBtn.addEventListener("click", () => {
        const sc = this.app.sceneCtrl;
        sc.setWalkFirstPerson(!sc.walkFirstPerson);
      });
    }

    // Timeline scrubber (0..630 min)
    if (this.sliderEl) {
      this.sliderEl.addEventListener("input", (e) => {
        this.app.simTime = parseFloat(e.target.value);
      });
    }

    // Speed multiplier
    if (this.speedEl) {
      this.speedEl.addEventListener("change", (e) => {
        this.app.speedMinPerSec = parseFloat(e.target.value);
      });
    }

    // Scenario dropdown
    if (this.scenarioEl) {
      this.scenarioEl.addEventListener("change", async (e) => {
        const key = e.target.value;
        await this.app.loadScenario(key);
      });
    }

    // CO2 overlay toggle
    if (this.co2BtnEl) {
      this.co2BtnEl.addEventListener("click", () => {
        this.app.showCo2Overlay = !this.app.showCo2Overlay;
        this.co2BtnEl.classList.toggle("active", this.app.showCo2Overlay);
        this.co2BtnEl.textContent = this.app.showCo2Overlay ? "CO2 Overlay: ON" : "CO2 Overlay: OFF";
        if (this.co2ScaleEl) {
          this.co2ScaleEl.classList.toggle("hidden", !this.app.showCo2Overlay);
        }
      });
    }

    // Dashboard drawer toggle
    if (this.dashToggleBtn && this.dashPanelEl) {
      this.dashToggleBtn.addEventListener("click", () => {
        const isOpen = !this.dashPanelEl.classList.contains("collapsed");
        this.dashPanelEl.classList.toggle("collapsed", isOpen);
        this.dashToggleBtn.classList.toggle("active", !isOpen);
        this.dashToggleBtn.textContent = isOpen ? "Open Dashboard" : "Hide Dashboard";
        if (!isOpen && this.app.dashboard) {
          this.app.dashboard.renderAll();
        }
      });
    }

    if (this.closeInspBtn && this.inspectorEl) {
      this.closeInspBtn.addEventListener("click", () => {
        this.pinnedRoomId = null;
        this.inspectorEl.classList.add("hidden");
      });
    }

    // Full-screen / Hide HUD presentation toggle (+ F / H keyboard shortcut)
    const toggleHud = (forceHidden = null) => {
      const hidden =
        forceHidden !== null
          ? Boolean(forceHidden)
          : !document.body.classList.contains("hud-hidden");
      document.body.classList.toggle("hud-hidden", hidden);
      if (this.showHudBtn) {
        this.showHudBtn.classList.toggle("hidden", !hidden);
      }
      if (this.hideHudBtn) {
        this.hideHudBtn.classList.toggle("active", hidden);
      }
    };

    if (this.hideHudBtn) {
      this.hideHudBtn.addEventListener("click", () => toggleHud(true));
    }
    if (this.showHudBtn) {
      this.showHudBtn.addEventListener("click", () => toggleHud(false));
    }
    window.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (!e.ctrlKey && !e.metaKey && !e.altKey && (e.code === "KeyF" || e.code === "KeyH")) {
        e.preventDefault();
        toggleHud();
      }
    });
  }

  _bindPointer() {
    const canvas = this.app.sceneCtrl.canvas;
    canvas.addEventListener("pointermove", (e) => {
      const rect = canvas.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      this._lastClientX = e.clientX;
      this._lastClientY = e.clientY;
      this._pickRoom();
    });

    canvas.addEventListener("pointerleave", () => {
      this.hoveredRoomId = null;
      if (this.tooltipEl) this.tooltipEl.classList.add("hidden");
    });

    canvas.addEventListener("click", () => {
      if (this.hoveredRoomId) {
        this.pinnedRoomId = this.hoveredRoomId;
        this._updateInspector();
      }
    });
  }

  _pickRoom() {
    const sc = this.app.sceneCtrl;
    this.raycaster.setFromCamera(this.pointer, sc.camera);
    const hits = this.raycaster.intersectObjects(sc.campus.pickables, false);
    if (hits.length > 0) {
      const rid = hits[0].object.userData.roomId;
      this.hoveredRoomId = rid;
      this._renderTooltip(rid, this._lastClientX, this._lastClientY);
    } else {
      this.hoveredRoomId = null;
      if (this.tooltipEl) this.tooltipEl.classList.add("hidden");
    }
  }

  _formatRoomHtml(roomId, snap) {
    const meta = ROOM_LAYOUTS[roomId];
    const rinfo = snap?.rooms?.[roomId];
    if (!meta || !rinfo) return `<strong>${roomId}</strong>`;

    const capStr = rinfo.capacity > 0 ? `${rinfo.count} / ${rinfo.capacity}` : `${rinfo.count} (unbounded)`;
    const utilPct = rinfo.capacity > 0 ? `${(rinfo.util * 100).toFixed(1)}%` : "—";
    let extra = "";
    if (rinfo.teachers !== undefined && rinfo.students !== undefined) {
      extra += `<div>Students: <b>${rinfo.students}</b> | Teachers: <b>${rinfo.teachers}</b></div>`;
    }

    if (rinfo.co2 !== null && rinfo.co2 !== undefined) {
      const badgeCls = rinfo.co2 >= 1000 ? "co2-warn" : "co2-ok";
      extra += `<div>CO2: <span class="${badgeCls}">${rinfo.co2.toFixed(1)} ppm</span></div>`;
    }
    if (roomId === "CAFETERIA") {
      const qLen = snap.queues?.cafeteria_len ?? 0;
      const avgWait = this.app.trace?.summary?.avg_cafeteria_noon_wait_min ?? 0;
      extra += `<div>Queue: <b>${qLen}</b> waiting | Noon avg wait: <b>${avgWait.toFixed(2)} min</b></div>`;
    }
    if (roomId === "PRINTER") {
      const qLen = snap.queues?.printer_len ?? 0;
      const avgWait = this.app.trace?.summary?.avg_printer_wait_min ?? 0;
      extra += `<div>Queue: <b>${qLen}</b> jobs | Avg wait: <b>${avgWait.toFixed(2)} min</b></div>`;
    }

    return `
      <div class="tt-title">${meta.label} <span class="tt-state">${rinfo.state}</span></div>
      <div>Headcount: <b>${capStr}</b> | Util: <b>${utilPct}</b></div>
      ${extra}
    `;
  }

  _renderTooltip(roomId, cx, cy) {
    if (!this.tooltipEl) return;
    const snap = this.app._getSnapshotAt(this.app.simTime);
    this.tooltipEl.innerHTML = this._formatRoomHtml(roomId, snap);
    this.tooltipEl.style.left = `${Math.min(window.innerWidth - 260, cx + 14)}px`;
    this.tooltipEl.style.top = `${Math.min(window.innerHeight - 130, cy + 14)}px`;
    this.tooltipEl.classList.remove("hidden");
  }

  _updateInspector() {
    if (!this.inspectorEl || !this.pinnedRoomId) return;
    const snap = this.app._getSnapshotAt(this.app.simTime);
    this.inspectorEl.classList.remove("hidden");
    if (this.inspClockEl) {
      this.inspClockEl.textContent = `Pinned Inspector @ ${formatSimClock(this.app.simTime)}`;
    }
    if (this.inspBodyEl) {
      this.inspBodyEl.innerHTML = this._formatRoomHtml(this.pinnedRoomId, snap);
    }
  }

  syncFrame(simTime, snap) {
    if (this.sliderEl && document.activeElement !== this.sliderEl) {
      this.sliderEl.value = String(Math.floor(simTime));
    }
    if (this.hoveredRoomId && this.tooltipEl && !this.tooltipEl.classList.contains("hidden")) {
      this.tooltipEl.innerHTML = this._formatRoomHtml(this.hoveredRoomId, snap);
    }
    if (this.pinnedRoomId) {
      this._updateInspector();
    }
  }
}
