/**
 * Interactive Dashboard Drawer (SPEC.md Section 5):
 *   1. Room occupation rates over the working day by room type
 *   2. Queue lengths over time at the cafeteria and printing service
 *   3. 95% confidence intervals compared across experimental scenarios
 */

export class CampusDashboard {
  constructor(app) {
    this.app = app;
    this.occCanvas = document.getElementById("chart-occupancy");
    this.queueCanvas = document.getElementById("chart-queues");
    this.ciCanvas = document.getElementById("chart-ci");
    this.ciMetricSel = document.getElementById("ci-metric-select");

    this._seriesCache = null;

    if (this.ciMetricSel) {
      this.ciMetricSel.addEventListener("change", () => this.renderCIChart());
    }
  }

  onTraceLoaded(trace) {
    if (!trace || !trace.snapshots) return;
    const snaps = trace.snapshots;
    const n = snaps.length;
    const types = ["amphi", "classroom", "lab", "library", "cafeteria"];
    const caps = { amphi: 800, classroom: 480, lab: 0, library: 80, cafeteria: 160 };

    // Compute dynamic lab total capacity from snapshot 0
    for (const [rid, info] of Object.entries(snaps[0].rooms)) {
      if (rid.startsWith("LAB")) caps.lab += info.capacity || 0;
    }

    const occByType = {};
    for (const tp of types) occByType[tp] = new Float32Array(n);
    const cafQ = new Float32Array(n);
    const prtQ = new Float32Array(n);

    for (let i = 0; i < n; i++) {
      const s = snaps[i];
      const sums = { amphi: 0, classroom: 0, lab: 0, library: 0, cafeteria: 0 };
      for (const [rid, info] of Object.entries(s.rooms)) {
        if (rid.startsWith("AMPHI")) sums.amphi += info.count;
        else if (rid.startsWith("CLASS")) sums.classroom += info.count;
        else if (rid.startsWith("LAB")) sums.lab += info.count;
        else if (rid === "LIBRARY") sums.library += info.count;
        else if (rid === "CAFETERIA") sums.cafeteria += info.count;
      }
      for (const tp of types) {
        occByType[tp][i] = caps[tp] > 0 ? Math.min(100, (sums[tp] / caps[tp]) * 100) : 0;
      }
      cafQ[i] = s.queues?.cafeteria_len ?? 0;
      prtQ[i] = s.queues?.printer_len ?? 0;
    }

    this._seriesCache = { n, occByType, cafQ, prtQ };
    this.renderAll();
  }

  renderAll() {
    this.renderOccupancyChart();
    this.renderQueueChart();
    this.renderCIChart();
  }

  _prepCanvas(canvas) {
    if (!canvas) return null;
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return null;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w: rect.width, h: rect.height };
  }

  renderOccupancyChart() {
    const setup = this._prepCanvas(this.occCanvas);
    if (!setup || !this._seriesCache) return;
    const { ctx, w, h } = setup;
    const { n, occByType } = this._seriesCache;

    ctx.clearRect(0, 0, w, h);
    const pad = { l: 34, r: 12, t: 18, b: 22 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    // Grid & axes
    ctx.strokeStyle = "rgba(148,163,184,0.2)";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "10px Inter, sans-serif";
    for (let pct = 0; pct <= 100; pct += 25) {
      const y = pad.t + ph - (pct / 100) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.stroke();
      ctx.fillText(`${pct}%`, 4, y + 3);
    }

    const styles = [
      { key: "amphi", label: "Amphi", color: "#38bdf8" },
      { key: "classroom", label: "Class", color: "#4ade80" },
      { key: "lab", label: "Labs", color: "#c084fc" },
      { key: "library", label: "Library", color: "#fbbf24" },
      { key: "cafeteria", label: "Cafeteria", color: "#fb7185" },
    ];

    for (const st of styles) {
      const arr = occByType[st.key];
      ctx.strokeStyle = st.color;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      for (let i = 0; i < n; i += 2) {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph - (arr[i] / 100) * ph;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }

    // Playhead line
    const px = pad.l + Math.min(1, this.app.simTime / 630) * pw;
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(px, pad.t);
    ctx.lineTo(px, pad.t + ph);
    ctx.stroke();

    // Compact legend
    let lx = pad.l + 4;
    for (const st of styles) {
      ctx.fillStyle = st.color;
      ctx.fillRect(lx, 5, 8, 8);
      ctx.fillStyle = "#cbd5e1";
      ctx.fillText(st.label, lx + 11, 12);
      lx += 54;
    }
  }

  renderQueueChart() {
    const setup = this._prepCanvas(this.queueCanvas);
    if (!setup || !this._seriesCache) return;
    const { ctx, w, h } = setup;
    const { n, cafQ, prtQ } = this._seriesCache;

    ctx.clearRect(0, 0, w, h);
    const pad = { l: 30, r: 12, t: 18, b: 22 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    let maxQ = 10;
    for (let i = 0; i < n; i++) {
      if (cafQ[i] > maxQ) maxQ = cafQ[i];
      if (prtQ[i] > maxQ) maxQ = prtQ[i];
    }
    maxQ = Math.ceil(maxQ / 5) * 5;

    ctx.strokeStyle = "rgba(148,163,184,0.2)";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "10px Inter, sans-serif";
    for (let step = 0; step <= 4; step++) {
      const val = (maxQ * step) / 4;
      const y = pad.t + ph - (step / 4) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.stroke();
      ctx.fillText(String(Math.round(val)), 4, y + 3);
    }

    const drawLine = (arr, color) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.7;
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph - (arr[i] / maxQ) * ph;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    };
    drawLine(cafQ, "#f97316");
    drawLine(prtQ, "#a855f7");

    // Playhead
    const px = pad.l + Math.min(1, this.app.simTime / 630) * pw;
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(px, pad.t);
    ctx.lineTo(px, pad.t + ph);
    ctx.stroke();

    ctx.fillStyle = "#f97316";
    ctx.fillRect(pad.l + 4, 5, 8, 8);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText("Cafeteria Q", pad.l + 15, 12);
    ctx.fillStyle = "#a855f7";
    ctx.fillRect(pad.l + 85, 5, 8, 8);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText("Printer Q", pad.l + 96, 12);
  }

  renderCIChart() {
    const setup = this._prepCanvas(this.ciCanvas);
    if (!setup || !this.app.results) return;
    const { ctx, w, h } = setup;
    const results = this.app.results;
    const metricKey = this.ciMetricSel ? this.ciMetricSel.value : "cafeteria_noon_wait_mean";

    const keys = Object.keys(results.scenarios || {});
    if (!keys.length) return;

    const shortNames = {
      baseline: "Base",
      plus_20_students: "+20%",
      one_lab_closed: "LabOff",
      cafeteria_plus_one_noon: "+1Caf",
      shifted_timetable: "Shift",
      smart_ventilation: "Vent",
    };

    const items = keys.map((k) => {
      const m = results.scenarios[k].metrics[metricKey];
      const mult = metricKey.endsWith("_rate") ? 100 : 1;
      return {
        key: k,
        label: shortNames[k] || k,
        mean: m.mean * mult,
        hw: m.half_width * mult,
        active: k === (this.app.trace?.meta?.scenario || "baseline"),
      };
    });

    let maxVal = 1;
    for (const it of items) {
      if (it.mean + it.hw > maxVal) maxVal = it.mean + it.hw;
    }
    maxVal *= 1.15;

    ctx.clearRect(0, 0, w, h);
    const pad = { l: 38, r: 10, t: 14, b: 24 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    ctx.strokeStyle = "rgba(148,163,184,0.2)";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "10px Inter, sans-serif";
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + ph - (i / 4) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.stroke();
      const val = (maxVal * i) / 4;
      ctx.fillText(val >= 100 ? Math.round(val) : val.toFixed(1), 4, y + 3);
    }

    const barSpace = pw / items.length;
    const barW = Math.min(28, barSpace * 0.56);

    items.forEach((it, idx) => {
      const cx = pad.l + (idx + 0.5) * barSpace;
      const barH = (it.mean / maxVal) * ph;
      const topY = pad.t + ph - barH;

      ctx.fillStyle = it.active ? "#38bdf8" : "#64748b";
      ctx.fillRect(cx - barW / 2, topY, barW, barH);

      // 95% CI whisker
      const yHi = pad.t + ph - ((it.mean + it.hw) / maxVal) * ph;
      const yLo = pad.t + ph - (Math.max(0, it.mean - it.hw) / maxVal) * ph;
      ctx.strokeStyle = "#f8fafc";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(cx, yHi);
      ctx.lineTo(cx, yLo);
      ctx.moveTo(cx - 4, yHi);
      ctx.lineTo(cx + 4, yHi);
      ctx.moveTo(cx - 4, yLo);
      ctx.lineTo(cx + 4, yLo);
      ctx.stroke();

      ctx.fillStyle = it.active ? "#fde047" : "#cbd5e1";
      ctx.textAlign = "center";
      ctx.fillText(it.label, cx, h - 7);
    });
    ctx.textAlign = "left";
  }
}
