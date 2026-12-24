/* RazerBatteryTray · WebView2 面板前端（2.0.0）
 * 数据由 web_panel.py 的 get_state() 每 1.5 秒提供；这里只负责显示与把原有操作转给后端。
 * 没有网络请求、没有本地存储，所有交互都在本机 WebView2 里完成。 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const pad2 = (n) => String(n).padStart(2, "0");
  const esc = (value) => String(value == null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  const api = () => (window.pywebview && window.pywebview.api) || null;
  const fmtClock = (ms) => {
    const d = new Date(ms);
    return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  };
  const I18N = window.RBTI18N;
  const t = function (key, vars) { return I18N.t(key, vars); };
  const tr = function (zhText, enText) { return I18N.tr(zhText, enText); };
  const isEn = function () { return I18N.lang === "en-US"; };

  /* ───────── Theme palette → CSS custom properties ───────── */
  function rgbOf(hex) { return hexToRgb(hex) || [68, 214, 44]; }
  function mixRgb(a, b, amount) {
    return [0, 1, 2].map(function (i) { return Math.round(a[i] + (b[i] - a[i]) * amount); });
  }
  function rgbCsv(rgb) { return rgb.join(", "); }
  function setRgbVar(style, name, rgb) { style.setProperty("--" + name, rgbCsv(rgb)); style.setProperty("--" + name + "-rgb", rgbCsv(rgb)); }
  function applyPalette(p) {
    if (!p) return;
    const root = document.documentElement.style;
    const accentHex = /^#[0-9a-fA-F]{6}$/.test(String(p.accent_hex)) ? p.accent_hex : "#44d62c";
    const softHex = /^#[0-9a-fA-F]{6}$/.test(String(p.accent_soft)) ? p.accent_soft : "#96ef7c";
    const lowHex = /^#[0-9a-fA-F]{6}$/.test(String(p.low_hex)) ? p.low_hex : "#8f9bff";
    const lowSoft = /^#[0-9a-fA-F]{6}$/.test(String(p.low_soft)) ? p.low_soft : "#c4c9ff";
    const lowDeep = /^#[0-9a-fA-F]{6}$/.test(String(p.low_deep)) ? p.low_deep : "#5965e8";
    const critHex = /^#[0-9a-fA-F]{6}$/.test(String(p.critical_hex)) ? p.critical_hex : "#ff5c9e";
    const critSoft = /^#[0-9a-fA-F]{6}$/.test(String(p.critical_soft)) ? p.critical_soft : "#ffa6c8";
    const critDeep = /^#[0-9a-fA-F]{6}$/.test(String(p.critical_deep)) ? p.critical_deep : "#d63878";
    const accent = rgbOf(accentHex), soft = rgbOf(softHex);
    const isMint = (p.accent_key || "mint") === "mint";
    // Mint keeps the original 2.0.x greens; other accents derive a restrained family from palette hex/soft.
    const bright = isMint ? [98, 242, 76] : mixRgb(accent, [255, 255, 255], 0.32);
    const deep = isMint ? [27, 182, 115] : mixRgb(accent, [8, 12, 16], 0.32);
    const ctaA = isMint ? [166, 243, 182] : soft;
    const ctaB = isMint ? [105, 222, 150] : mixRgb(accent, soft, 0.22);
    const chartA = isMint ? [43, 189, 140] : deep;
    const chartB = isMint ? [75, 220, 128] : mixRgb(accent, soft, 0.18);
    const chartC = isMint ? [178, 255, 160] : mixRgb(soft, [255, 255, 255], 0.3);
    const barA = isMint ? [102, 217, 154] : mixRgb(soft, accent, 0.48);
    const barB = isMint ? [47, 189, 123] : accent;
    const barC = isMint ? [21, 127, 100] : deep;
    const onA = isMint ? [200, 255, 214] : mixRgb(soft, [255, 255, 255], 0.44);
    const onB = isMint ? [110, 232, 156] : mixRgb(accent, [255, 255, 255], 0.24);
    const onC = isMint ? [31, 164, 105] : mixRgb(accent, [8, 12, 16], 0.22);
    root.setProperty("--accent", accentHex); root.setProperty("--accent-rgb", rgbCsv(accent));
    root.setProperty("--accent-soft", softHex); root.setProperty("--accent-soft-rgb", rgbCsv(soft));
    root.setProperty("--accent-bright", "#" + mixRgb(bright, bright, 0).map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join("")); root.setProperty("--accent-bright-rgb", rgbCsv(bright));
    root.setProperty("--accent-deep", "#" + deep.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join("")); root.setProperty("--accent-deep-rgb", rgbCsv(deep));
    root.setProperty("--accent-cta-a", "#" + ctaA.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--accent-cta-b", "#" + ctaB.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--chart-a", "#" + chartA.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--chart-b", "#" + chartB.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--chart-c", "#" + chartC.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-a", "#" + barA.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-b", "#" + barB.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-c", "#" + barC.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-on-a", "#" + onA.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-on-b", "#" + onB.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    root.setProperty("--bar-on-c", "#" + onC.map(function (c) { return ("0" + c.toString(16)).slice(-2); }).join(""));
    setRgbVar(root, "low", rgbOf(lowHex)); root.setProperty("--low", lowHex); root.setProperty("--low-soft", lowSoft); root.setProperty("--low-soft-rgb", rgbCsv(rgbOf(lowSoft))); root.setProperty("--low-deep", lowDeep); root.setProperty("--low-deep-rgb", rgbCsv(rgbOf(lowDeep)));
    setRgbVar(root, "critical", rgbOf(critHex)); root.setProperty("--critical", critHex); root.setProperty("--critical-soft", critSoft); root.setProperty("--critical-soft-rgb", rgbCsv(rgbOf(critSoft))); root.setProperty("--critical-deep", critDeep); root.setProperty("--critical-deep-rgb", rgbCsv(rgbOf(critDeep)));
    document.documentElement.dataset.accent = p.accent_key || "mint";
  }

  function paletteFromState(st) {
    const p = st.lastGood && st.lastGood.palette;
    if (!st.values) return p || null;
    const v = st.values;
    const acc = (st.accents || []).find(function (a) { return a.key === v.icon_accent; });
    const low = (st.lowOptions || []).find(function (a) { return a.key === v.status_low; });
    const crit = (st.criticalOptions || []).find(function (a) { return a.key === v.status_critical; });
    if (!acc || !low || !crit) return p || null;
    return { accent_key: acc.key, accent_hex: acc.hex, accent_soft: acc.soft, low_key: low.key, low_hex: low.hex, low_soft: low.soft, low_deep: low.deep, critical_key: crit.key, critical_hex: crit.hex, critical_soft: crit.soft, critical_deep: crit.deep };
  }
  function applyPaletteFromState(st) { const p = paletteFromState(st); if (p) applyPalette(p); }

  const ui = {
    booted: false, busy: false, history: [], historyKey: "", range: "24h", usageMode: "day",
    latest: null, photo: null, sheetOpen: false, sheetSeen: false, refreshing: false, lastError: "",
    deferredWhatsNew: null, sheetData: null, pollAgain: false, bootSettings: null,
    appearance: {
      open: false, loading: false, token: 0, version: 0, pending: 0, chain: Promise.resolve(),
      values: null, lastGood: null, previews: {}, accents: [], lowOptions: [], criticalOptions: [], widgetLabels: {}, catalogSig: "",
      returnFocus: null, resetArmed: false, resetTimer: 0, resetSeq: 0, activePage: "appearance",
      autostart: false, devices: [], languages: [], about: null, action: null
    }
  };

  function reportError(err) {
    const text = String((err && (err.stack || err.message)) || err || "unknown");
    if (text === ui.lastError) return;
    ui.lastError = text;
    try { const a = api(); if (a && a.report_client_error) a.report_client_error(text).catch(function () {}); } catch (_) { /* ignore */ }
  }

  /* ───────── Battery gauge + hero ───────── */
  let gaugeStarted = false;
  function applyBattery(b) {
    const hero = $("hero");
    hero.dataset.tone = b.tone || "dim";
    hero.dataset.charging = b.charging ? "true" : "false";
    let severity = b.severity;
    if (!severity) severity = b.tone === "red" ? "critical" : b.tone === "amber" ? "low" : b.tone === "green" ? "normal" : "unknown";
    const showWarning = !b.charging && (severity === "low" || severity === "critical");
    hero.dataset.severity = b.charging ? "charging" : severity;
    const badge = $("severityBadge");
    if (showWarning) {
      badge.hidden = false;
      badge.dataset.severity = severity;
      $("severityLabel").textContent = t(severity === "critical" ? "sev.critical" : "sev.low");
      badge.setAttribute("aria-label", t(severity === "critical" ? "sev.criticalAria" : "sev.lowAria"));
    } else {
      badge.hidden = true;
      badge.removeAttribute("aria-label");
    }

    const ring = $("gaugeProgress");
    const circ = 2 * Math.PI * 86;
    const pct = (b.level == null) ? 0 : Math.max(0, Math.min(100, Number(b.level)));
    const target = circ * (1 - pct / 100);
    ring.style.strokeDasharray = circ.toFixed(3);
    if (!gaugeStarted) {
      gaugeStarted = true;
      ring.style.transition = "none";
      ring.style.strokeDashoffset = circ.toFixed(3);
      void ring.getBoundingClientRect();
      requestAnimationFrame(function () {
        ring.style.transition = "";
        ring.style.strokeDashoffset = target.toFixed(3);
      });
    } else {
      ring.style.strokeDashoffset = target.toFixed(3);
    }
    $("pctInt").textContent = (b.level == null) ? "--" : String(b.level);
    $("gauge").setAttribute("aria-label", b.level == null ? t("status.unknownAria") : t("status.aria", { level: b.level, charging: b.charging ? t("status.chargingSuffix") : "" }));

    const pill = $("connPill");
    pill.dataset.tone = b.conn_tone || "idle";
    $("connLabel").textContent = b.conn_label || tr("无数据", "No data");

    const live = $("liveState");
    live.dataset.tone = b.state_tone || "dim";
    $("liveText").textContent = b.state || t("live.waiting");
    $("updatedText").textContent = b.when || "";
  }

  function applyEstimate(e) {
    $("estLabel").textContent = e.label || t("est.waiting");
    $("estApprox").textContent = e.approx || "";
    $("estApprox").style.display = e.approx ? "" : "none";
    $("estDur").textContent = e.rest || "—";
    $("estimate").classList.toggle("is-muted", !!e.muted);
    $("estHint").textContent = e.hint || "\u00a0";
    $("estimate").setAttribute("aria-label", (e.label || t("est.waiting")) + " " + (e.text || "—"));
  }

  function applyDevice(device, state) {
    $("deviceName").textContent = device.name || t("device.fallback");
    $("deviceSub").textContent = device.subtitle || t("device.fallback");
    $("footVer").textContent = "RazerBatteryTray " + (state.version || "");
    $("footSource").textContent = state.footer || t("foot.source");
    $("footSource").title = state.source_file || "";
  }

  function applyPhoto(uri) {
    const stage = $("deviceStage");
    const img = $("productImg");
    if (uri) {
      if (uri !== ui.photo) {
        ui.photo = uri;
        img.src = uri;
      }
      stage.classList.remove("no-photo");
    } else {
      ui.photo = null;
      img.removeAttribute("src");
      stage.classList.add("no-photo");
    }
  }

  /* ───────── Specs / DPI ───────── */
  function applySpecs(rows) {
    $("specList").innerHTML = (rows || []).map(function (row) {
      return '<li class="spec-row"><span class="k">' + esc(row.k) + '</span><span class="v" title="' + esc(row.v) + '">' + esc(row.v) + "</span></li>";
    }).join("");
  }

  function applyDpi(dpi) {
    const track = $("dpiTrack");
    if (!dpi || !dpi.available) {
      track.innerHTML = '<div class="dpi-empty">' + esc(t("dpi.empty")) + "</div>";
      track.setAttribute("aria-label", t("dpi.emptyAria"));
      $("dpiNote").textContent = "";
      $("dpiUpdated").textContent = "";
      return;
    }
    track.innerHTML = dpi.stages.map(function (st) {
      const cls = "dpi-key" + (st.active ? " is-active" : "") + (st.hidden && !st.active ? " is-hidden" : "");
      const tip = st.hidden ? t("dpi.hiddenTip") : t("dpi.stageTip");
      return '<div class="' + cls + '" title="' + tip + '">' + esc(st.value) + "</div>";
    }).join("");
    $("dpiNote").textContent = dpi.note || "";
    $("dpiUpdated").textContent = dpi.updated || "";
    track.setAttribute("aria-label", (dpi.note || t("dpi.title")) + tr("：", ": ") + dpi.stages.map(function (st) { return st.value; }).join(tr("、", ", ")));
  }

  /* ───────── Usage: by day / by charge cycle ───────── */
  function applyUsage(usage) {
    ui.usage = usage || null;
    renderUsage(ui.usageMode);
  }

  function renderUsage(mode) {
    const data = ui.usage && ui.usage[mode];
    const wrap = $("bars");
    $$("[data-usage]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.usage === mode ? "true" : "false"); });
    if (!data) {
      $("metrics").innerHTML = "";
      $("usageNote").textContent = "";
      $("weekNote").textContent = "";
      wrap.className = "bars";
      wrap.innerHTML = "";
      return;
    }
    $("metrics").innerHTML = (data.metrics || []).map(function (m) {
      return '<div class="metric' + (m.highlight ? " is-today" : "") + '">' +
        '<div class="m-label">' + esc(m.label) + "</div>" +
        '<div class="m-value"><span class="num">' + esc(m.num) + "</span>" +
        (m.unit ? '<span class="unit">' + esc(m.unit) + "</span>" : "") + "</div></div>";
    }).join("");
    $("usageNote").textContent = data.note || "";
    $("weekNote").textContent = data.week_note || "";

    const isDay = mode === "day";
    wrap.className = "bars" + (isDay ? "" : " is-cycle");
    wrap.setAttribute("aria-label", isDay ? t("usage.dayAria") : t("usage.cycleAria"));
    const bars = data.bars || [];
    if (!bars.length) {
      wrap.innerHTML = '<div class="bars-empty">' + esc(isDay ? t("usage.emptyDay") : t("usage.emptyCycle")) + "</div>";
      return;
    }
    const max = Math.max.apply(null, bars.map(function (b) { return b.drop; }).concat([1]));
    wrap.innerHTML = bars.map(function (b) {
      const zero = !(b.drop > 0);
      const h = zero ? 2 : Math.max(4, Math.round(52 * b.drop / max * 10) / 10);
      const cls = "bar-col" + (b.current ? " is-current" : "") + (zero ? " is-zero" : "");
      return '<div class="' + cls + '" title="' + esc(b.tip) + '">' +
        '<div class="bar-track"><div class="bar' + (zero ? " is-zero" : "") + '" style="height:' + h + 'px"></div></div>' +
        '<span class="bar-label">' + esc(b.label) + "</span></div>";
    }).join("");
  }

  /* ───────── Battery trend chart ───────── */
  const VIEW = { w: 544, h: 170, x0: 38, x1: 532, yTop: 10, yBase: 143 };
  const RANGES = {
    "24h": { hours: 24 },
    "7d": { hours: 168 },
    "all": { hours: null }
  };
  const MIN_ZOOM_MS = 120000;
  const chart = { rows: [], meta: null, zoom: null, pan: null, base: [], full0: 0, full1: 0 };

  function niceAxis(minV, maxV) {
    const clampPct = function (v) { return Math.max(0, Math.min(100, v)); };
    const mn = clampPct(Math.floor(minV)), mx = clampPct(Math.ceil(maxV));
    const span = Math.max(0, mx - mn);
    const pad = Math.max(1, Math.ceil(span * 0.12));
    let lo = clampPct(mn - pad), hi = clampPct(mx + pad);
    let step = 50;
    for (const cand of [1, 2, 5, 10, 20, 25, 50]) {
      const a = Math.max(0, Math.floor(lo / cand) * cand);
      const b = Math.min(100, Math.ceil(hi / cand) * cand);
      step = cand;
      if ((b - a) / cand + 1 <= 6) { lo = a; hi = b; break; }
    }
    if (hi <= lo) hi = Math.min(100, lo + step);
    if (hi <= lo) lo = Math.max(0, hi - step);
    const ticks = [];
    for (let v = lo; v <= hi + 1e-9; v += step) ticks.push(Math.round(v));
    return { lo: lo, hi: hi, ticks: ticks };
  }

  function fmtAxisTime(ms, span) {
    const d = new Date(ms);
    if (span >= 86400000 * 2) return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
    if (span >= 21600000) return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }

  function smoothPath(pts) {
    const n = pts.length;
    if (!n) return "";
    if (n === 1) return "M" + pts[0].x.toFixed(2) + " " + pts[0].y.toFixed(2);
    const dx = [], dy = [], sl = [];
    for (let i = 0; i < n - 1; i++) {
      dx[i] = pts[i + 1].x - pts[i].x;
      dy[i] = pts[i + 1].y - pts[i].y;
      sl[i] = dx[i] === 0 ? 0 : dy[i] / dx[i];
    }
    const t = new Array(n);
    t[0] = sl[0];
    t[n - 1] = sl[n - 2];
    for (let i = 1; i < n - 1; i++) {
      if (sl[i - 1] * sl[i] <= 0) {
        t[i] = 0;
      } else {
        const w1 = 2 * dx[i] + dx[i - 1];
        const w2 = dx[i] + 2 * dx[i - 1];
        t[i] = (w1 + w2) / (w1 / sl[i - 1] + w2 / sl[i]);
      }
    }
    let d = "M" + pts[0].x.toFixed(2) + " " + pts[0].y.toFixed(2);
    for (let i = 0; i < n - 1; i++) {
      const h = dx[i];
      const c1x = pts[i].x + h / 3;
      const c1y = pts[i].y + t[i] * h / 3;
      const c2x = pts[i + 1].x - h / 3;
      const c2y = pts[i + 1].y - t[i + 1] * h / 3;
      d += " C" + c1x.toFixed(2) + " " + c1y.toFixed(2) + " " + c2x.toFixed(2) + " " + c2y.toFixed(2) + " " + pts[i + 1].x.toFixed(2) + " " + pts[i + 1].y.toFixed(2);
    }
    return d;
  }

  function hideTip() {
    $("chartTip").classList.remove("is-visible");
    $("guide").style.opacity = "0";
    $("hoverDot").style.opacity = "0";
  }

  function resetChartZoom() {
    chart.zoom = null;
    chart.pan = null;
    const wrap = $("chartWrap");
    if (wrap) wrap.classList.remove("is-panning");
  }

  function chartPointer(ev) {
    const svg = $("chartSvg");
    const rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    const sx = rect.width / VIEW.w, sy = rect.height / VIEW.h;
    return { x: (ev.clientX - rect.left) / sx, y: (ev.clientY - rect.top) / sy, sx: sx, sy: sy, rect: rect };
  }

  function snapChartView(n0, n1) {
    const pts = chart.base || [];
    if (!pts.length) return [n0, n1];
    const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
    n0 = Math.max(n0, t0); n1 = Math.min(n1, t1);
    if (n1 <= n0) return [t0, t1];
    const inside = [];
    for (const p of pts) { if (p[0] >= n0 && p[0] <= n1) inside.push(p[0]); }
    if (inside.length >= 2) return [inside[0], inside[inside.length - 1]];
    if (inside.length === 1) {
      const t = inside[0], half = 900000;
      return [Math.max(t0, t - half), Math.min(t1, t + half)];
    }
    return [n0, n1];
  }

  function renderChart(key) {
    key = RANGES[key] ? key : "24h";
    if (ui.range !== key) { chart.zoom = null; chart.pan = null; }
    ui.range = key;
    const cfg = RANGES[key];
    const all = ui.history || [];
    const wrap = $("chartWrap");
    const meta = $("chartMeta");
    const svg = $("chartSvg");
    const resetBtn = $("chartReset");
    $$("[data-range]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.range === key ? "true" : "false"); });
    hideTip();
    if (!all.length) {
      chart.rows = []; chart.meta = null; chart.base = []; chart.zoom = null;
      $("gridLayer").innerHTML = "";
      wrap.classList.add("is-empty"); wrap.classList.remove("is-zoomed");
      resetBtn.hidden = true;
      $("chartEmpty").textContent = t("chart.empty.waiting");
      meta.textContent = t("chart.points", { n: 0 });
      svg.setAttribute("aria-label", t("chart.aria"));
      return;
    }
    const endT = all[all.length - 1][0];
    const base = cfg.hours == null ? all.slice() : all.filter(function (row) { return row[0] >= endT - cfg.hours * 3600000; });
    chart.base = base;
    if (!base.length) {
      chart.rows = []; chart.meta = null; chart.zoom = null;
      $("gridLayer").innerHTML = "";
      ["areaPath", "lineGlow", "lineMain"].forEach(function (id) { $(id).setAttribute("d", ""); });
      ["endHalo", "endDot"].forEach(function (id) { $(id).style.opacity = "0"; });
      wrap.classList.add("is-empty"); wrap.classList.remove("is-zoomed");
      resetBtn.hidden = true;
      $("chartEmpty").textContent = t("chart.empty.range");
      meta.textContent = t("chart.points", { n: 0 });
      svg.setAttribute("aria-label", t("chart.aria") + tr("：", ": ") + $("chartEmpty").textContent);
      return;
    }
    const full0 = base[0][0], full1 = base[base.length - 1][0];
    chart.full0 = full0; chart.full1 = full1;
    const fullSpan = full1 - full0;
    if (chart.zoom) {
      const z0 = Math.max(chart.zoom[0], full0), z1 = Math.min(chart.zoom[1], full1);
      if (fullSpan <= 0 || z1 <= z0 || (z1 - z0) >= fullSpan * 0.98) { chart.zoom = null; chart.pan = null; }
      else { chart.zoom = [z0, z1]; }
    }
    const zoom = chart.zoom;
    const raw = zoom ? base.filter(function (row) { return row[0] >= zoom[0] && row[0] <= zoom[1]; }) : base.slice();
    if (!raw.length || (raw.length < 2 && !zoom)) {
      $("gridLayer").innerHTML = "";
      ["areaPath", "lineGlow", "lineMain"].forEach(function (id) { $(id).setAttribute("d", ""); });
      ["endHalo", "endDot"].forEach(function (id) { $(id).style.opacity = "0"; });
      chart.rows = []; chart.meta = null;
      wrap.classList.add("is-empty"); wrap.classList.remove("is-zoomed");
      resetBtn.hidden = true;
      $("chartEmpty").textContent = all.length < 2 ? t("chart.empty.record") : t("chart.empty.range");
      meta.textContent = t("chart.points", { n: raw.length });
      svg.setAttribute("aria-label", t("chart.aria") + tr("：", ": ") + $("chartEmpty").textContent);
      return;
    }
    wrap.classList.remove("is-empty");
    const t0 = zoom ? zoom[0] : full0, t1 = zoom ? zoom[1] : full1;
    const xs = (t) => VIEW.x0 + (t - t0) / Math.max(1, t1 - t0) * (VIEW.x1 - VIEW.x0);
    const vals = raw.map(function (row) { return row[1]; });
    const mx = Math.max.apply(null, vals), mn = Math.min.apply(null, vals);
    // 2.0.3 起按当前可见点自动定纵轴（旧版固定下限57.5会把今天40%的曲线裁到卡片外）。
    // 缩放/平移后也只按窗口内实际点自适应，放大观察时纵轴更精细。
    const axis = niceAxis(mn, mx);
    const ys = (v) => VIEW.yBase - (v - axis.lo) / Math.max(1, axis.hi - axis.lo) * (VIEW.yBase - VIEW.yTop);
    let grid = "";
    axis.ticks.forEach(function (tick, i) {
      const y = ys(tick);
      grid += '<line class="grid-line' + (i === 0 ? " base" : "") + '" x1="' + VIEW.x0 + '" x2="' + VIEW.x1 + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '"/>';
      grid += '<text class="axis-label-y" x="' + (VIEW.x0 - 10) + '" y="' + y.toFixed(2) + '" dy="0.34em">' + tick + "</text>";
    });
    const pts = raw.map(function (row) { return { x: xs(row[0]), y: ys(row[1]), t: row[0], v: row[1] }; });
    let line = "", area = "";
    if (pts.length >= 2) {
      line = smoothPath(pts);
      area = line + " L" + pts[pts.length - 1].x.toFixed(2) + " " + VIEW.yBase + " L" + pts[0].x.toFixed(2) + " " + VIEW.yBase + " Z";
    }
    const span = Math.max(60000, t1 - t0);
    grid += '<text class="axis-label-x" x="' + VIEW.x0 + '" y="' + (VIEW.h - 6) + '">' + fmtAxisTime(t0, span) + "</text>";
    grid += '<text class="axis-label-x" x="' + VIEW.x1 + '" y="' + (VIEW.h - 6) + '" text-anchor="end">' + fmtAxisTime(t1, span) + "</text>";
    $("gridLayer").innerHTML = grid;
    $("areaPath").setAttribute("d", area);
    $("lineGlow").setAttribute("d", line);
    $("lineMain").setAttribute("d", line);
    const last = pts[pts.length - 1];
    ["endHalo", "endDot"].forEach(function (id) {
      const c = $(id);
      c.style.opacity = "";
      c.setAttribute("cx", last.x.toFixed(2));
      c.setAttribute("cy", last.y.toFixed(2));
    });
    if (zoom) {
      meta.textContent = t("chart.zoomMeta", { from: fmtAxisTime(t0, span), to: fmtAxisTime(t1, span), n: raw.length });
    } else {
      meta.textContent = t("chart.meta", { max: mx, min: mn, n: raw.length }) + " · " + t("chart.zoomHint");
    }
    wrap.classList.toggle("is-zoomed", !!zoom);
    resetBtn.hidden = !zoom;
    svg.setAttribute("aria-label", t("chart.ariaData", { from: fmtAxisTime(t0, span), to: fmtAxisTime(t1, span), first: raw[0][1], last: last.v, max: mx, min: mn, n: raw.length }));
    chart.rows = pts;
    chart.meta = { t0: t0, t1: t1 };
  }

  function onChartMove(ev) {
    const rows = chart.rows;
    if (!rows.length || !chart.meta) return;
    const pos = chartPointer(ev);
    if (!pos) return;
    const px = pos.x;
    if (px < VIEW.x0 - 8 || px > VIEW.x1 + 8) { hideTip(); return; }
    const targetT = chart.meta.t0 + (px - VIEW.x0) / (VIEW.x1 - VIEW.x0) * (chart.meta.t1 - chart.meta.t0);
    let lo = 0, hi = rows.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (rows[mid].t < targetT) lo = mid; else hi = mid;
    }
    const nearest = Math.abs(rows[lo].t - targetT) <= Math.abs(rows[hi].t - targetT) ? rows[lo] : rows[hi];
    const guide = $("guide");
    guide.setAttribute("x1", nearest.x.toFixed(2));
    guide.setAttribute("x2", nearest.x.toFixed(2));
    guide.style.opacity = "1";
    const hoverDot = $("hoverDot");
    hoverDot.setAttribute("cx", nearest.x.toFixed(2));
    hoverDot.setAttribute("cy", nearest.y.toFixed(2));
    hoverDot.style.opacity = "1";
    const tip = $("chartTip");
    tip.innerHTML = '<span class="tip-when">' + fmtClock(nearest.t) + '</span><span class="tip-sep"></span><span class="tip-val">' + nearest.v + "%</span>";
    tip.classList.add("is-visible");
    const cssX = nearest.x * pos.sx;
    const cssY = nearest.y * pos.sy;
    const half = tip.offsetWidth / 2;
    const left = Math.min(Math.max(cssX, half + 2), pos.rect.width - half - 2);
    tip.style.left = left + "px";
    if (cssY < 58) {
      tip.style.top = (cssY + 16) + "px";
      tip.style.transform = "translate(-50%, 0)";
    } else {
      tip.style.top = (cssY - 14) + "px";
      tip.style.transform = "translate(-50%, -100%)";
    }
  }

  /* 2.0.3：恢复 Tk 面板的滚轮缩放 / 拖动平移 / 双击全览。 */
  function onChartWheel(ev) {
    if (!chart.base || chart.base.length < 2) return;
    const pos = chartPointer(ev);
    if (!pos || pos.x < VIEW.x0 - 8 || pos.x > VIEW.x1 + 8 || pos.y < VIEW.yTop - 10 || pos.y > VIEW.yBase + 14) return;
    ev.preventDefault();
    const full0 = chart.full0, full1 = chart.full1;
    const fullMs = full1 - full0;
    if (fullMs <= 0) return;
    const cur = chart.zoom || [full0, full1];
    const span = Math.max(60000, cur[1] - cur[0]);
    const frac = Math.min(1, Math.max(0, (pos.x - VIEW.x0) / (VIEW.x1 - VIEW.x0)));
    const anchor = cur[0] + frac * span;
    const stepIn = ev.deltaY < 0;
    let newSpan = stepIn ? Math.max(MIN_ZOOM_MS, span * 0.75) : Math.min(fullMs, span * 1.33);
    if (!stepIn && !chart.zoom) return;
    if (newSpan >= fullMs * 0.98) { resetChartZoom(); renderChart(ui.range); return; }
    let n0 = anchor - frac * newSpan, n1 = n0 + newSpan;
    if (n0 < full0) { n0 = full0; n1 = n0 + newSpan; }
    if (n1 > full1) { n1 = full1; n0 = n1 - newSpan; }
    const snapped = snapChartView(n0, n1);
    // 缩小时若窗口两端落在稀疏空档，向内吸附会把窗口缩回去导致滚轮像卡住；
    // 放大时吸附到真实记录点，缩小时至少保证视野确实变宽，接近全范围再直接回到全览。
    const chosen = (!stepIn && (snapped[1] - snapped[0]) < newSpan * 0.8) ? [n0, n1] : snapped;
    if (chosen[1] - chosen[0] >= fullMs * 0.98) { resetChartZoom(); renderChart(ui.range); return; }
    chart.zoom = chosen;
    chart.pan = null;
    renderChart(ui.range);
  }

  function onChartPointerDown(ev) {
    if (ev.button !== 0 || !chart.zoom || !chart.meta) return;
    const pos = chartPointer(ev);
    if (!pos || pos.x < VIEW.x0 || pos.x > VIEW.x1 || pos.y < VIEW.yTop || pos.y > VIEW.yBase) return;
    chart.pan = { x: pos.x, t0: chart.zoom[0], t1: chart.zoom[1] };
    $("chartWrap").classList.add("is-panning");
    hideTip();
    try { $("chartSvg").setPointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
    ev.preventDefault();
  }

  function onChartPointerMove(ev) {
    if (!chart.pan) { onChartMove(ev); return; }
    const pos = chartPointer(ev);
    if (!pos) return;
    const pan = chart.pan, span = pan.t1 - pan.t0;
    if (span <= 0) return;
    const shift = -(pos.x - pan.x) / (VIEW.x1 - VIEW.x0) * span;
    let n0 = pan.t0 + shift, n1 = pan.t1 + shift;
    if (n0 < chart.full0) { n1 += chart.full0 - n0; n0 = chart.full0; }
    if (n1 > chart.full1) { n0 -= n1 - chart.full1; n1 = chart.full1; }
    chart.zoom = [n0, n1];
    chart.pan = { x: pos.x, t0: n0, t1: n1 };
    renderChart(ui.range);
  }

  function onChartPointerUp(ev) {
    if (!chart.pan) return;
    chart.pan = null;
    $("chartWrap").classList.remove("is-panning");
    try { $("chartSvg").releasePointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
    if (chart.zoom) {
      const snapped = snapChartView(chart.zoom[0], chart.zoom[1]);
      const fullMs = chart.full1 - chart.full0;
      if (fullMs <= 0 || snapped[1] - snapped[0] >= fullMs * 0.98) resetChartZoom(); else chart.zoom = snapped;
      renderChart(ui.range);
    }
    if (ev) onChartMove(ev);
  }

  function onChartDoubleClick(ev) {
    if (!chart.zoom) return;
    const pos = chartPointer(ev);
    if (!pos || pos.x < VIEW.x0 - 8 || pos.x > VIEW.x1 + 8 || pos.y < VIEW.yTop - 10 || pos.y > VIEW.yBase + 14) return;
    ev.preventDefault();
    resetChartZoom();
    renderChart(ui.range);
  }

  /* ───────── “What’s new” sheet ───────── */
  function showSheet(data) {
    let shown = 0;
    let html = "";
    (data.items || []).forEach(function (group) {
      if (shown >= 9) return;
      html += '<div class="sheet-group">' + esc(group.name) + '</div><ul class="sheet-list">';
      (group.bullets || []).forEach(function (bullet) {
        if (shown >= 9) return;
        shown += 1;
        html += "<li>" + esc(bullet) + "</li>";
      });
      html += "</ul>";
    });
    if (shown >= 9) html += '<p class="sheet-more">' + esc(isEn() ? t("whats.enMore") : t("whats.more")) + "</p>";
    ui.sheetData = data;
    $("sheetTitle").textContent = t("whats.title") + " · " + data.version;
    $("sheetKicker").textContent = t("whats.kicker");
    $("sheetOk").textContent = t("whats.ok");
    $("sheetBody").innerHTML = html;
    const backdrop = $("sheetBackdrop");
    backdrop.classList.add("is-open");
    backdrop.setAttribute("aria-hidden", "false");
    ui.sheetOpen = true;
    setTimeout(function () { try { $("sheetOk").focus(); } catch (_) { /* ignore */ } }, 40);
  }

  async function dismissSheet() {
    if (!ui.sheetOpen) return;
    ui.sheetOpen = false;
    const backdrop = $("sheetBackdrop");
    backdrop.classList.remove("is-open");
    backdrop.setAttribute("aria-hidden", "true");
    try { const a = api(); if (a) await a.dismiss_whats_new(); } catch (err) { reportError(err); }
  }

  /* ───────── Settings Center (Appearance · General · Language · About) ───────── */
  const AS_CHECK = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m2.4 6.2 2.4 2.4 4.8-5.1"/></svg>';
  const STATUS_ICONS = {
    idle: '<span class="idle-dot"></span>',
    saving: '<span class="as-spinner"></span>',
    saved: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6.25" opacity=".4"/><path d="m5.1 8.15 1.95 1.95 3.85-4.1"/></svg>',
    error: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6.25" opacity=".45"/><path d="M8 4.65v4.1"/><circle cx="8" cy="11.25" r=".82" fill="currentColor" stroke="none"/></svg>'
  };
  const LOCATION_OPTIONS = [
    { key: "widget", zh: "任务栏小组件", en: "Taskbar widget", icon: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.4" y="3.4" width="15.2" height="13.2" rx="3"/><path d="M2.8 12.5h14.4"/><path d="M4.8 15h4.6" stroke-width="1.9"/></svg>' },
    { key: "tray", zh: "托盘图标", en: "Tray icon", icon: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="10" cy="10" r="6.2" opacity=".32"/><circle cx="10" cy="10" r="2.3" fill="currentColor" stroke="none"/></svg>' }
  ];
  const WIDGET_ICONS = {
    signature: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.5" y="7" width="19" height="10" rx="5" opacity=".42"/><rect x="6" y="9.4" width="8.1" height="5.2" rx="2.1" fill="currentColor" fill-opacity=".22"/><path d="M17.15 10.2v3.6"/></svg>',
    auto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h8.6M17.4 8H20M4 16h2.6M11.4 16H20"/><circle cx="15" cy="8" r="2.4" fill="currentColor" fill-opacity=".22"/><circle cx="9" cy="16" r="2.4" fill="currentColor" fill-opacity=".22"/></svg>',
    ring: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="7.6" opacity=".28"/><path d="M12 4.4a7.6 7.6 0 0 1 7.15 10.18"/><circle cx="12" cy="12" r="1.65" fill="currentColor" stroke="none" opacity=".9"/></svg>',
    fallback: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2.4c.5 4.9 2.7 7.1 7.6 7.6-4.9.5-7.1 2.7-7.6 7.6-.5-4.9-2.7-7.1-7.6-7.6 4.9-.5 7.1-2.7 7.6-7.6Zm6.5 11.3c.25 2.35 1.3 3.4 3.65 3.65-2.35.25-3.4 1.3-3.65 3.65-.25-2.35-1.3-3.4-3.65-3.65 2.35-.25 3.4-1.3 3.65-3.65Z"/></svg>'
  };
  const WIDGET_LABELS_EN = { signature: "Obsidian Gauge", auto: "Follow Battery Icon", ring: "Classic Ring" };
  const STYLE_LABELS_EN = { ring: "Ring Gauge", tile: "Soft Square", pill: "Wide Pill", battery: "Classic Battery", digits: "Light Digits", compact: "Multi-battery Mini" };
  const EFFECT_ALL = { icon_style: true, icon_accent: true, icon_hide_bg: true };
  const EFFECT_NONE = { icon_style: false, icon_accent: false, icon_hide_bg: false };
  const BRAND_ACCENT = { hex: "#44d62c", rgb: [68, 214, 44] };
  const GENERAL_OPTIONS = [
    { id: "toggleAutoUpdate", key: "auto_update" }, { id: "toggleAutoApply", key: "update_auto_apply" },
    { id: "toggleNotify", key: "notify" }, { id: "toggleNotifyFull", key: "notify_on_full" },
    { id: "toggleQuietFullscreen", key: "quiet_in_fullscreen" }, { id: "toggleSuppressSynapse", key: "suppress_synapse_wake" }
  ];
  const GENERAL_LABEL_KEYS = { auto_update: "gen.autoUpdate", update_auto_apply: "gen.autoApply", notify: "gen.notify", notify_on_full: "gen.notifyFull", quiet_in_fullscreen: "gen.quiet", suppress_synapse_wake: "gen.suppress" };

  function hexToRgb(hex) {
    const m = /^#?([0-9a-fA-F]{6})$/.exec(String(hex || ""));
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function asEffects(src) {
    return { icon_style: !!(src && src.icon_style), icon_accent: !!(src && src.icon_accent), icon_hide_bg: !!(src && src.icon_hide_bg) };
  }
  function effectsForWidget(data, key) {
    const map = data && (data.widget_effects || data.effects);
    if (!map || typeof map !== "object") return asEffects(EFFECT_ALL);
    if (!Object.prototype.hasOwnProperty.call(map, key)) return asEffects(EFFECT_NONE);
    return asEffects(map[key]);
  }
  function effectsFor(st) {
    const data = st.lastGood, v = st.values;
    if (!data || !v) return asEffects(EFFECT_ALL);
    if (!v.taskbar_widget) return data.tray_effects && typeof data.tray_effects === "object" ? asEffects(data.tray_effects) : asEffects(EFFECT_ALL);
    return effectsForWidget(data, v.widget_icon_style);
  }
  function widgetLabel(key, fallback) {
    if (isEn()) return WIDGET_LABELS_EN[key] || fallback || key;
    return fallback || key;
  }
  function styleLabel(key, fallback) { return isEn() ? (STYLE_LABELS_EN[key] || fallback || key) : (fallback || key); }
  function localizedOption(list, item, fallback) { return isEn() ? (item.label_en || item.label || fallback) : (item.label || fallback); }
  function widgetStyleSummary(key, data) {
    const eff = effectsForWidget(data, key);
    if (isEn()) {
      if (key === "signature") return "Fixed capsule, adjustable accent";
      if (key === "auto") return "Renders icon, colors and background";
      if (key === "ring") return "Classic ring, fixed status colors";
      if (eff.icon_style && eff.icon_accent && eff.icon_hide_bg) return "Applies the selected icon look";
      if (eff.icon_accent && !eff.icon_style && !eff.icon_hide_bg) return "Fixed shape, accent adjustable";
      if (!eff.icon_style && !eff.icon_accent && !eff.icon_hide_bg) return "Fixed shape and colors";
      const p = []; if (eff.icon_style) p.push("icon style"); if (eff.icon_accent) p.push("accent"); if (eff.icon_hide_bg) p.push("background");
      return "Adjusts " + p.join(" & ");
    }
    if (key === "signature") return "固定曜石胶囊，强调色可调";
    if (key === "auto") return "直接应用图标、配色与透明底";
    if (key === "ring") return "经典圆环，固定状态配色";
    if (eff.icon_style && eff.icon_accent && eff.icon_hide_bg) return "直接应用所选图标外观";
    if (eff.icon_accent && !eff.icon_style && !eff.icon_hide_bg) return "固定造型，仅强调色可调";
    if (!eff.icon_style && !eff.icon_accent && !eff.icon_hide_bg) return "固定造型与配色";
    const parts = []; if (eff.icon_style) parts.push("图标样式"); if (eff.icon_accent) parts.push("强调色"); if (eff.icon_hide_bg) parts.push("透明底");
    return "可调 " + parts.join("、");
  }
  function scopeCopy(key, label, eff) {
    const s = eff.icon_style, a = eff.icon_accent, b = eff.icon_hide_bg;
    if (!isEn()) {
      if (key === "signature") return { scope: "accent", title: label + " · 强调色可调", text: "任务栏胶囊会跟随下方选择的强调色；图标样式与透明底不作用于它，所以不会显示。" };
      if (key === "auto") return { scope: "accent", title: label + " · 所见即所得", text: "下方选择的图标样式、强调色与透明底会直接呈现在任务栏小组件上；托盘图标仍收起。" };
      if (key === "ring") return { scope: "fixed", title: label + " · 固定状态配色", text: "经典圆环使用固定的状态配色，不受图标样式、强调色与透明底影响；想换外观可切换上方样式。" };
      if (!s && !a && !b) return { scope: "fixed", title: label + " · 固定外观", text: "此样式使用固定的造型与配色，不读取图标样式、强调色或透明底；下方只保留仍会生效的显示位置。" };
      if (a && !s && !b) return { scope: "accent", title: label + " · 强调色可调", text: "任务栏上的强调色会跟随下方选择；图标样式与透明底不作用于它，所以不会显示。" };
      if (s && a && b) return { scope: "accent", title: label + " · 所见即所得", text: "下方选择的图标样式、强调色与透明底会直接呈现在任务栏小组件上。" };
      const parts = []; if (s) parts.push("图标样式"); if (a) parts.push("强调色"); if (b) parts.push("透明底");
      return { scope: parts.length ? "accent" : "fixed", title: label + " · 按需显示", text: "此样式只读取" + parts.join("、") + "，下方只显示会真正作用于它的选项。" };
    }
    if (key === "signature") return { scope: "accent", title: label + " · Adjustable accent", text: "The taskbar capsule follows the accent selected below. Icon style and transparent background don't apply to it, so they are hidden." };
    if (key === "auto") return { scope: "accent", title: label + " · What you see is what you get", text: "The icon style, accent and transparent background selected below render directly on the taskbar widget. The tray icon stays hidden." };
    if (key === "ring") return { scope: "fixed", title: label + " · Fixed status colors", text: "The classic ring keeps its fixed status palette and ignores icon style, accent and transparent background. Switch styles above to change its look." };
    if (!s && !a && !b) return { scope: "fixed", title: label + " · Fixed appearance", text: "This style uses a fixed shape and palette and ignores icon style, accent and transparent background. Only display location remains below." };
    if (a && !s && !b) return { scope: "accent", title: label + " · Adjustable accent", text: "Its accent follows the selection below. Icon style and transparent background don't apply to it and are hidden." };
    if (s && a && b) return { scope: "accent", title: label + " · What you see is what you get", text: "The icon style, accent and transparent background below render directly on the taskbar widget." };
    const parts = []; if (s) parts.push("icon style"); if (a) parts.push("accent"); if (b) parts.push("transparent background");
    return { scope: parts.length ? "accent" : "fixed", title: label + " · Only what applies", text: "This style only reads " + parts.join(", ") + ". Options are shown only when they truly affect it." };
  }

  function activeTargetName() {
    const v = ui.appearance.values;
    if (v && v.taskbar_widget === false) return t("target.tray");
    if (v && v.taskbar_widget === true) return t("target.widget");
    return t("target.current");
  }
  function activeActionLabel() {
    const a = ui.appearance.action;
    if (a && a.kind === "label") return isEn() ? a.en : a.zh;
    if (a && a.kind === "language") { const lang = ui.appearance.values && ui.appearance.values.language; return lang === "en-US" ? "English" : "简体中文"; }
    return activeTargetName();
  }
  function idleStatusText() {
    const st = ui.appearance;
    if (st.activePage === "appearance" || !st.activePage) return st.values ? t("idle.on", { label: activeTargetName() }) : t("trial.source");
    return t("trial.source");
  }
  function savingStatusText(action) {
    if (action && action.kind === "label") return t("saving.generic", { label: activeActionLabel() });
    if (action && action.kind === "autostart") return t("saving.generic", { label: t("gen.autostart") });
    if (action && action.kind === "language") return t("saving.language");
    return t("saving.on", { label: activeTargetName() });
  }
  function savedStatusText(isReset) {
    const st = ui.appearance, a = st.action;
    if (isReset) return t("reset.on", { label: activeTargetName() });
    if (a && a.kind === "label") return t("saved.generic", { label: activeActionLabel() });
    if (a && a.kind === "autostart") return t("saved.generic", { label: t("gen.autostart") });
    if (a && a.kind === "language") return t("saved.language", { label: a.langLabel || activeActionLabel() });
    return t("saved.on", { label: activeTargetName() });
  }
  function setIdleStatus() { setAsStatus("idle", idleStatusText()); }

  function validSettingsPayload(res) {
    return !!(res && res.ok === true && res.values && typeof res.values === "object" &&
      Array.isArray(res.styles) && Array.isArray(res.accents) && Array.isArray(res.widget_styles));
  }
  function localizeServerError(message) {
    const msg = String(message || "");
    if (!isEn()) return msg;
    if (!msg || /[\u4e00-\u9fff]/.test(msg) === false) return msg || t("err.unknown");
    if (msg.indexOf("读取外观设置失败") >= 0 || msg.indexOf("读取设置失败") >= 0) return t("err.load") + " — make sure the data folder is readable, then retry.";
    if (msg.indexOf("配置未能写入") >= 0) return "Couldn't save — the data folder may not be writable. Your previous settings are still active.";
    if (msg.indexOf("恢复默认") >= 0) return t("err.reset");
    if (msg.indexOf("保存失败") >= 0) return t("err.save");
    if (msg.indexOf("开机自动启动") >= 0) return "Couldn't change Launch at sign-in. Windows may have blocked the change.";
    if (msg.indexOf("设备当前不可用") >= 0) return "That device is no longer available. Choose another one.";
    if (msg.indexOf("不支持") >= 0) return "That option isn't available.";
    if (msg.indexOf("只能是开或关") >= 0) return "This setting must be on or off.";
    return t("err.save");
  }
  function settingsErrorText(err) {
    if (!err) return t("err.unknown");
    let text = typeof err === "string" ? err : (err.message ? String(err.message) : String(err));
    if (/[\u4e00-\u9fff]/.test(text)) return localizeServerError(text);
    return text || t("err.unknown");
  }

  function collectPreviews(data) {
    const out = {};
    ((data && data.styles) || []).forEach(function (row) { if (row && row.key) out[row.key] = typeof row.preview === "string" ? row.preview : ""; });
    return out;
  }
  function setAsStatus(tone, text, detail) {
    const box = $("appearanceStatus");
    box.dataset.tone = tone;
    $("appearanceStatusIcon").innerHTML = STATUS_ICONS[tone] || STATUS_ICONS.idle;
    $("appearanceStatusText").textContent = text || "";
    if (detail) box.title = String(detail); else box.removeAttribute("title");
  }
  function setAppearanceView(view, errorText) {
    $("appearanceLoading").hidden = view !== "loading";
    $("appearanceError").hidden = view !== "error";
    $("appearanceContent").hidden = view !== "content";
    if (view === "error") $("appearanceErrorText").textContent = errorText || t("loading.unknown");
    ["appearanceRetry"].forEach(function (id) { if ($(id)) $(id).disabled = false; });
    $$("#settingsTabs .as-tab").forEach(function (b) { b.disabled = view !== "content"; });
  }
  function setUnderlyingInert(on) {
    [$("titlebar"), document.querySelector(".content")].forEach(function (el) { if (!el) return; if (on) el.setAttribute("inert", ""); else el.removeAttribute("inert"); });
  }
  function disarmReset(resetIdle) {
    const st = ui.appearance;
    if (st.resetTimer) { window.clearTimeout(st.resetTimer); st.resetTimer = 0; }
    if (!st.resetArmed) return;
    st.resetArmed = false;
    const btn = $("appearanceReset");
    btn.classList.remove("is-armed");
    btn.textContent = t("reset.label");
    if (resetIdle && st.open) setIdleStatus();
  }

  /* ───────── Catalog rendering (localized, still 100% API-driven) ───────── */
  function ensureCatalog(data) {
    const st = ui.appearance;
    const sig = JSON.stringify([
      I18N.lang,
      (data.styles || []).map(function (s) { return [String(s.key), String(s.label)]; }),
      (data.accents || []).map(function (a) { return [String(a.key), String(a.zh || a.label), String(a.en || a.label_en), String(a.hex), String(a.soft)]; }),
      (data.status_low_options || []).map(function (a) { return [String(a.key), String(a.label), String(a.label_en), a.hex, a.soft, a.deep]; }),
      (data.status_critical_options || []).map(function (a) { return [String(a.key), String(a.label), String(a.label_en), a.hex, a.soft, a.deep]; }),
      (data.widget_styles || []).map(function (w) { return [String(w.key), String(w.label), effectsForWidget(data, String(w.key))]; }),
      data.widget_effects || null, data.effects || null, data.tray_effects || null
    ]);
    if (sig === st.catalogSig) return;
    st.catalogSig = sig;

    $("styleGrid").innerHTML = (data.styles || []).map(function (s) {
      const label = styleLabel(String(s.key), String(s.label == null ? s.key : s.label));
      return '<button class="style-tile no-preview" type="button" role="radio" aria-checked="false" tabindex="-1" data-style="' + esc(s.key) + '" aria-label="' + esc(label) + '">' +
        '<span class="style-visual" aria-hidden="true"><img class="style-img" alt="" draggable="false"><span class="style-fallback">' + esc(label.slice(0, 1)) + '</span></span>' +
        '<span class="style-name">' + esc(label) + '</span><span class="style-check" aria-hidden="true">' + AS_CHECK + '</span></button>';
    }).join("");

    st.accents = (data.accents || []).map(function (a) {
      const hex = /^#[0-9a-fA-F]{6}$/.test(String(a.hex)) ? String(a.hex) : "#44d62c";
      return { key: String(a.key), label: String(a.zh || a.label || a.key), label_en: String(a.en || a.label_en || a.key), hex: hex, soft: /^#[0-9a-fA-F]{6}$/.test(String(a.soft)) ? String(a.soft) : hex, rgb: hexToRgb(hex) || [68, 214, 44], swatch: /^#[0-9a-fA-F]{6}$/.test(String(a.soft)) ? String(a.soft) : hex };
    });
    $("accentGrid").innerHTML = st.accents.map(function (a) {
      return '<button class="accent-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-accent="' + esc(a.key) + '" style="--sw:' + a.hex + ';--sw-rgb:' + a.rgb.join(", ") + '">' +
        '<span class="accent-dot" aria-hidden="true">' + AS_CHECK + '</span><span class="accent-name">' + esc(isEn() ? a.label_en : a.label) + '</span>' +
        '<span class="accent-hex" aria-hidden="true">' + esc(a.hex.toUpperCase()) + '</span></button>';
    }).join("");

    function colorOptions(rows, group) {
      return (rows || []).map(function (a) {
        const hex = /^#[0-9a-fA-F]{6}$/.test(String(a.hex)) ? String(a.hex) : "#8f9bff";
        const soft = /^#[0-9a-fA-F]{6}$/.test(String(a.soft)) ? String(a.soft) : hex;
        const deep = /^#[0-9a-fA-F]{6}$/.test(String(a.deep)) ? String(a.deep) : hex;
        const label = isEn() ? String(a.label_en || a.label || a.key) : String(a.label || a.key);
        return { key: String(a.key), label: String(a.label || a.key), label_en: String(a.label_en || a.label || a.key), hex: hex, soft: soft, deep: deep };
      });
    }
    st.lowOptions = colorOptions(data.status_low_options || [], "low");
    st.criticalOptions = colorOptions(data.status_critical_options || [], "critical");
    function colorMarkup(rows) {
      return rows.map(function (a) {
        return '<button class="status-color-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-status-color="' + esc(a.key) + '" style="--c:' + a.hex + ';--c-rgb:' + rgbCsv(rgbOf(a.hex)) + ';--c-soft:' + a.soft + ';--c-deep:' + a.deep + '" title="' + esc(a.hex.toUpperCase()) + '">' +
          '<span class="status-dot" aria-hidden="true">' + AS_CHECK + '</span><span class="status-color-name">' + esc(isEn() ? a.label_en : a.label) + '</span></button>';
      }).join("");
    }
    $("lowColorGrid").innerHTML = colorMarkup(st.lowOptions);
    $("criticalColorGrid").innerHTML = colorMarkup(st.criticalOptions);

    $("locationGroup").innerHTML = LOCATION_OPTIONS.map(function (o) {
      return '<button class="choice-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-location="' + o.key + '">' + o.icon + '<span>' + esc(isEn() ? o.en : o.zh) + '</span></button>';
    }).join("");

    st.widgetLabels = {};
    $("widgetStyleGroup").innerHTML = (data.widget_styles || []).map(function (w) {
      const key = String(w.key);
      const label = widgetLabel(key, String(w.label == null ? key : w.label));
      st.widgetLabels[key] = label;
      return '<button class="widget-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-widget-style="' + esc(key) + '">' +
        '<span class="ws-icon" aria-hidden="true">' + (WIDGET_ICONS[key] || WIDGET_ICONS.fallback) + '</span>' +
        '<span class="ws-copy"><span class="ws-name">' + esc(label) + '</span><span class="ws-desc">' + esc(widgetStyleSummary(key, data)) + '</span></span>' +
        '<span class="ws-check" aria-hidden="true">' + AS_CHECK + '</span></button>';
    }).join("");
  }

  function paintChrome(st) {
    const v = st.values;
    const page = st.activePage || "appearance";
    const isWidget = !!(v && v.taskbar_widget);
    const chip = $("appearanceTargetChip");
    if (page === "appearance") {
      chip.hidden = false;
      $("appearanceTargetPrefix").textContent = tr("作用于", "Affects");
      $("appearanceTargetText").textContent = isWidget ? t("target.widget") : t("target.tray");
      $("appearanceDesc").textContent = isWidget
        ? tr("当前调整的是任务栏电量小组件；下方只显示会真正作用于它的选项。", "You're styling the taskbar battery widget. Only options that truly affect it are shown.")
        : tr("当前调整的是通知区域的托盘图标；下方图标样式、强调色与透明底都会直接作用于它。", "You're styling the notification-area tray icon. Icon style, accent and transparent background apply directly to it.");
    } else {
      chip.hidden = true;
      $("appearanceDesc").textContent = page === "general"
        ? tr("这些偏好会立即保存；通知、更新和开机启动由托盘在后台自动接管。", "These preferences save immediately. Notifications, updates and startup are handled by the background tray process.")
        : page === "language" ? tr("选择界面语言，主面板、设置中心与提示文案会立即切换。", "Choose your interface language. The dashboard, Settings Center and messages switch immediately.")
          : tr("版本、作者与开源信息。", "Version, author and open-source information.");
    }
    const onAppearance = page === "appearance";
    if (!st.resetArmed) $("appearanceReset").textContent = t("reset.label");
    $("appearanceReset").hidden = !onAppearance || !(st.lastGood && st.values);
    $("appearanceResetSep").hidden = !onAppearance || !(st.lastGood && st.values);
    if (!onAppearance) disarmReset(false);
    if ($("appearanceStatus").dataset.tone === "idle") setIdleStatus();
  }

  /* ───────── Appearance page ───────── */
  function paintContext(st, v, eff, isWidget, showSurface) {
    const key = v.widget_icon_style;
    const widgetLabelText = widgetLabel(key, st.widgetLabels[key] || key);
    const scope = scopeCopy(key, widgetLabelText, eff);
    $("appearanceSheet").dataset.target = isWidget ? "widget" : "tray";
    $("appearanceSheet").dataset.scope = isWidget ? scope.scope : "full";

    $("widgetStyleSection").hidden = !isWidget;
    $("styleSection").hidden = !eff.icon_style;
    // 2.0.2: the accent always recolors the main UI and the low/critical palettes always apply there,
    // so these two sections stay visible even when the selected widget style ignores them.
    $("accentSection").hidden = false;
    $("statusSection").hidden = false;
    $("surfaceRow").hidden = !showSurface;
    $("appearanceOptionsPanel").classList.toggle("is-location-only", !showSurface);

    let step = 0;
    $$(".as-step", $("page-appearance")).forEach(function (badge) {
      const sec = badge.closest(".as-section");
      if (sec && !sec.hidden) { step += 1; badge.textContent = (step < 10 ? "0" : "") + step; }
    });
    $("appearanceSheet").dataset.density = step >= 4 ? "dense" : "regular";

    $("widgetScopeTitle").textContent = scope.title;
    $("widgetScopeText").textContent = scope.text;
    $("widgetScopeNote").dataset.scope = scope.scope;
    $("widgetScopeIcon").innerHTML = WIDGET_ICONS[key] || WIDGET_ICONS.fallback;

    $("asStyleTitleText").textContent = isEn() ? (isWidget ? "Battery icon style" : "Tray icon style") : (isWidget ? "电量图标样式" : "托盘图标样式");
    $("asStyleHint").textContent = isEn()
      ? (isWidget ? "Renders directly on the taskbar widget" : "Replaces the tray icon in the notification area")
      : (isWidget ? "所选造型会直接显示在任务栏小组件上" : "所选造型会直接替换通知区域的托盘图标");
    const accentTitle = $("asAccentTitleText");
    accentTitle.textContent = tr("主题强调色", "Theme accent");
    $("asAccentHint").textContent = isEn()
      ? (key === "ring" && isWidget ? "Recolors the panel & tray icons; the classic ring keeps its fixed palette" : "Recolors the dashboard, tray icon and styles that use an accent")
      : (key === "ring" && isWidget ? "主界面与托盘图标跟随换色；经典圆环保持固定状态色" : "同时为主界面、托盘图标与支持强调色的样式换色");
    $("asAccentTitle").setAttribute("aria-label", accentTitle.textContent);
    $("asOptionsTitleText").textContent = showSurface ? tr("底色与位置", "Background & location") : tr("显示位置", "Display location");
    $("asOptionsHint").textContent = showSurface ? tr("这里的更改会立即生效", "Changes here apply immediately") : tr("切换显示位置后，选项会随可见目标变化", "Options adapt to the visible target when you switch location");
    $("widgetStyleHint").textContent = tr("先选样式，下方只显示会作用于它的选项", "Pick a style first — only options that affect it are shown below");
    $("widgetStyleLabel").textContent = tr("任务栏电量样式", "Taskbar battery style");
    paintChrome(st);
  }

  function paintSettings() {
    const st = ui.appearance, v = st.values;
    if (!v) return;
    const sheet = $("appearanceSheet");
    const eff = effectsFor(st);
    const isWidget = !!v.taskbar_widget;
    const showSurface = !!eff.icon_hide_bg;
    // The settings sheet itself always follows the global accent; fixed-palette ring explains its own scope below.
    const chosen = st.accents.find(function (a) { return a.key === v.icon_accent; });
    const themeAccent = chosen || BRAND_ACCENT;
    sheet.style.setProperty("--accent", themeAccent.hex);
    sheet.style.setProperty("--accent-rgb", (chosen ? chosen.rgb : themeAccent.rgb).join(", "));

    $$(".style-tile", $("styleGrid")).forEach(function (btn) {
      const key = btn.dataset.style, on = v.icon_style === key;
      btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1;
      btn.classList.toggle("is-opaque", !v.icon_hide_bg);
      const uri = st.previews[key] || "", img = btn.querySelector(".style-img");
      if (/^data:image\/png;base64,/.test(uri)) { if (img.getAttribute("src") !== uri) img.src = uri; btn.classList.remove("no-preview"); }
      else { img.removeAttribute("src"); btn.classList.add("no-preview"); }
    });
    $$(".accent-option", $("accentGrid")).forEach(function (btn) {
      const on = v.icon_accent === btn.dataset.accent; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1;
    });
    $$(".status-color-option", $("lowColorGrid")).forEach(function (btn) { const on = v.status_low === btn.dataset.statusColor; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1; });
    $$(".status-color-option", $("criticalColorGrid")).forEach(function (btn) { const on = v.status_critical === btn.dataset.statusColor; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1; });
    $("toggleHideBg").setAttribute("aria-checked", v.icon_hide_bg ? "true" : "false");
    const locKey = v.taskbar_widget ? "widget" : "tray";
    $$(".choice-option", $("locationGroup")).forEach(function (btn) { const on = btn.dataset.location === locKey; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1; });
    $("locationNote").textContent = v.taskbar_widget
      ? tr("两者选其一：小组件会把托盘图标收起来", "One or the other: the widget hides the tray icon")
      : tr("两者选其一：关闭小组件，仅显示托盘图标", "One or the other: the widget is off, only the tray icon is shown");
    $$(".widget-option", $("widgetStyleGroup")).forEach(function (btn) { const on = v.widget_icon_style === btn.dataset.widgetStyle; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1; });
    $("appearanceReset").disabled = !(st.lastGood && st.values);
    paintContext(st, v, eff, isWidget, showSurface);
  }

  /* ───────── General / Language / About pages ───────── */
  function paintGeneral(st) {
    const v = st.values;
    if (!v) return;
    GENERAL_OPTIONS.forEach(function (opt) { const b = $(opt.id); if (b) b.setAttribute("aria-checked", v[opt.key] ? "true" : "false"); });
    $("toggleAutostart").setAttribute("aria-checked", st.autostart ? "true" : "false");
    const sel = $("deviceSelect");
    if (sel) {
      const rawDevices = Array.isArray(st.devices) ? st.devices.slice() : [];
      const autoOption = { key: "auto", label: "自动选择（最近使用的设备）", label_en: "Automatic (most recently used)" };
      const options = rawDevices.some(function (d) { return d.key === "auto"; }) ? rawDevices : [autoOption].concat(rawDevices);
      // Always keep the currently saved device selectable even if its log just rotated away.
      if (v.device && v.device !== "auto" && !options.some(function (d) { return d.key === v.device; })) options.push({ key: v.device, label: v.device, label_en: v.device });
      const sig = I18N.lang + "|" + options.map(function (d) { return d.key + ":" + (isEn() ? (d.label_en || d.label) : d.label); }).join("|");
      if (sel.dataset.sig !== sig) {
        sel.dataset.sig = sig;
        sel.innerHTML = options.map(function (d) { return '<option value="' + esc(d.key) + '">' + esc(isEn() ? (d.label_en || d.label || d.key) : (d.label || d.key)) + "</option>"; }).join("");
      }
      sel.value = v.device || "auto";
    }
  }
  function paintLanguage(st) {
    const lang = st.values ? st.values.language : I18N.lang;
    $$("#languageGroup .lang-option").forEach(function (btn) { const on = btn.dataset.language === lang; btn.setAttribute("aria-checked", on ? "true" : "false"); btn.tabIndex = on ? 0 : -1; });
  }
  function paintAbout(st) {
    const a = st.about || {};
    $("aboutName").textContent = a.name || "RazerBatteryTray";
    $("aboutVersion").textContent = a.version || "";
    $("aboutAuthor").textContent = a.author || "IchigayaAr1sa";
    $("aboutLicense").textContent = a.license || "MIT";
    $("btnGithub").setAttribute("aria-label", (isEn() ? "View RazerBatteryTray by " : "在 GitHub 查看 RazerBatteryTray，作者 ") + (a.author || "IchigayaAr1sa"));
  }
  function paintAll(st) {
    paintSettings(); paintGeneral(st); paintLanguage(st); paintAbout(st); paintChrome(st);
  }

  function applyServerData(st, res) {
    st.lastGood = res;
    st.previews = collectPreviews(res);
    st.autostart = !!(res.system && res.system.autostart);
    st.devices = Array.isArray(res.devices) ? res.devices.slice() : [];
    st.languages = Array.isArray(res.languages) ? res.languages.slice() : [];
    st.about = res.about || null;
  }
  function setActivePage(page, focusTab) {
    const st = ui.appearance;
    const allowed = ["appearance", "general", "language", "about"];
    if (allowed.indexOf(page) < 0) page = "appearance";
    if (st.activePage === page && !focusTab) return;
    disarmReset(false);
    st.activePage = page;
    if (st.pending === 0) st.action = null;
    $$("#settingsTabs .as-tab").forEach(function (tab) {
      const on = tab.dataset.page === page;
      tab.setAttribute("aria-selected", on ? "true" : "false"); tab.tabIndex = on ? 0 : -1;
      if (on && focusTab) { try { tab.focus({ preventScroll: true }); } catch (_) { tab.focus(); } }
    });
    ["appearance", "general", "language", "about"].forEach(function (name) { $("page-" + name).hidden = name !== page; });
    $("appearanceBody").scrollTop = 0;
    paintChrome(st);
    if (st.values) {
      if (page === "appearance") paintSettings(); else if (page === "general") paintGeneral(st); else if (page === "language") paintLanguage(st); else paintAbout(st);
    }
    if (st.pending === 0) setIdleStatus();
  }

  async function loadAppearance() {
    const st = ui.appearance, token = ++st.token;
    st.loading = true;
    if (!st.lastGood) {
      setAppearanceView("loading");
      $("appearanceReset").disabled = true;
      setAsStatus("saving", t("loading.settings"));
    }
    try {
      const a = api();
      if (!a || typeof a.get_settings !== "function") throw new Error("unsupported");
      const res = await a.get_settings();
      if (!st.open || token !== st.token) return;
      if (!validSettingsPayload(res)) throw new Error((res && res.error) || "invalid payload");
      st.loading = false;
      applyServerData(st, res);
      st.values = Object.assign({}, res.values);
      ensureCatalog(res);
      applyPaletteFromState(st);
      setAppearanceView("content");
      paintAll(st);
      setIdleStatus();
    } catch (err) {
      if (!st.open || token !== st.token) return;
      st.loading = false;
      const raw = err && err.message === "unsupported" ? t("err.unsupported") : (err && err.message === "invalid payload" ? t("err.generic") : settingsErrorText(err));
      setAppearanceView("error", raw);
      $("appearanceReset").disabled = true;
      setAsStatus("error", tr("设置暂时不可用", "Settings are temporarily unavailable"), raw);
    }
  }

  function openAppearance() {
    const st = ui.appearance;
    if (st.open) return;
    st.open = true; st.loading = true; st.token += 1; st.version += 1;
    st.returnFocus = document.activeElement && document.activeElement !== document.body ? document.activeElement : $("btnSettings");
    disarmReset(false);
    const overlay = $("appearanceOverlay");
    setUnderlyingInert(true);
    $("btnSettings").setAttribute("aria-expanded", "true");
    overlay.hidden = false; void overlay.offsetWidth; overlay.classList.add("is-open");
    setActivePage("appearance");
    $$("#settingsTabs .as-tab").forEach(function (tab) { tab.disabled = true; });
    if (st.lastGood && st.values) {
      setAppearanceView("content");
      paintAll(st);
      setIdleStatus();
    } else {
      setAppearanceView("loading");
      $("appearanceReset").disabled = true;
      setIdleStatus();
    }
    const sheet = $("appearanceSheet");
    try { sheet.focus({ preventScroll: true }); } catch (_) { try { sheet.focus(); } catch (__) { /* ignore */ } }
    loadAppearance();
  }

  function closeAppearance() {
    const st = ui.appearance;
    if (!st.open) return;
    st.open = false; st.loading = false; st.token += 1; st.version += 1;
    disarmReset(false);
    const overlay = $("appearanceOverlay");
    overlay.classList.remove("is-open"); overlay.hidden = true;
    setUnderlyingInert(false);
    $("btnSettings").setAttribute("aria-expanded", "false");
    const target = st.returnFocus && st.returnFocus !== document.body && document.contains(st.returnFocus) ? st.returnFocus : $("btnSettings");
    try { target.focus({ preventScroll: true }); } catch (_) { try { target.focus(); } catch (__) { /* ignore */ } }
    if (ui.deferredWhatsNew) {
      const pending = ui.deferredWhatsNew; ui.deferredWhatsNew = null;
      window.setTimeout(function () {
        if (ui.appearance.open) { ui.deferredWhatsNew = pending; return; }
        if (ui.sheetOpen) return;
        ui.sheetSeen = true; showSheet(pending);
      }, 180);
    }
  }

  function rollbackToGood(st, failedKey) {
    if (!st.lastGood) return;
    st.values = Object.assign({}, st.lastGood.values);
    st.previews = collectPreviews(st.lastGood);
    st.autostart = !!(st.lastGood.system && st.lastGood.system.autostart);
    st.devices = Array.isArray(st.lastGood.devices) ? st.lastGood.devices.slice() : [];
    st.about = st.lastGood.about || st.about;
    st.catalogSig = "";
    ensureCatalog(st.lastGood);
    applyPalette(st.lastGood.palette || paletteFromState(st));
    if (failedKey === "language") applyLanguage(st.lastGood.values.language, true);
    paintAll(st);
  }

  function requestSetting(key, value, opts) {
    const st = ui.appearance;
    opts = opts || {};
    if (!st.values || st.values[key] === value) return st.chain;
    const action = opts.action || ((opts.labelZh || opts.labelEn) ? { kind: "label", zh: opts.labelZh || "", en: opts.labelEn || "" } : { kind: "target" });
    st.action = action;
    st.values = Object.assign({}, st.values, { [key]: value });
    if (key === "language") applyLanguage(value, true);
    else { applyPaletteFromState(st); paintSettings(); paintGeneral(st); }
    const version = ++st.version;
    st.pending += 1;
    setAsStatus("saving", savingStatusText(action));
    st.chain = st.chain.then(async function () {
      try {
        const a = api();
        if (!a || typeof a.set_setting !== "function") throw new Error(t("err.unsupported"));
        const res = await a.set_setting(key, value);
        if (!validSettingsPayload(res)) throw new Error((res && res.error) || t("err.save"));
        applyServerData(st, res);
        if (version === st.version) {
          st.values = Object.assign({}, res.values);
          ensureCatalog(res);
          applyPalette(res.palette || paletteFromState(st));
          if (key === "language") applyLanguage(st.values.language, true);
          paintAll(st);
          setAsStatus("saved", savedStatusText(false));
          if (key === "language") window.setTimeout(function () { poll(); }, 45);
        }
      } catch (err) {
        if (version === st.version) {
          rollbackToGood(st, key);
          const msg = settingsErrorText(err) || t("err.save");
          setAsStatus("error", msg, msg);
        }
      } finally { st.pending = Math.max(0, st.pending - 1); }
    });
    return st.chain;
  }

  function requestAutostart(value) {
    const st = ui.appearance;
    if (!st.values || st.autostart === value) return st.chain;
    st.action = { kind: "autostart" };
    st.autostart = value; paintGeneral(st);
    const version = ++st.version; st.pending += 1;
    setAsStatus("saving", savingStatusText(st.action));
    st.chain = st.chain.then(async function () {
      try {
        const a = api();
        if (!a || typeof a.set_autostart !== "function") throw new Error(t("err.unsupported"));
        const res = await a.set_autostart(value);
        if (!res || !res.ok) throw new Error((res && res.error) || t("err.generic"));
        st.autostart = !!res.autostart;
        if (st.lastGood) st.lastGood.system = Object.assign({}, st.lastGood.system || {}, { autostart: st.autostart });
        if (version === st.version) { paintGeneral(st); setAsStatus("saved", savedStatusText(false)); }
      } catch (err) {
        if (version === st.version) {
          st.autostart = !!(st.lastGood && st.lastGood.system && st.lastGood.system.autostart);
          paintGeneral(st);
          const msg = settingsErrorText(err) || t("err.generic");
          setAsStatus("error", msg, msg);
        }
      } finally { st.pending = Math.max(0, st.pending - 1); }
    });
    return st.chain;
  }

  function armReset() {
    const st = ui.appearance;
    if (!st.values || !st.lastGood || st.activePage !== "appearance") return;
    if (st.resetArmed) { executeReset(); return; }
    st.resetArmed = true;
    const btn = $("appearanceReset");
    btn.classList.add("is-armed"); btn.textContent = t("reset.arm");
    setAsStatus("idle", t("reset.idle"));
    if (st.resetTimer) window.clearTimeout(st.resetTimer);
    st.resetTimer = window.setTimeout(function () { disarmReset(true); }, 3600);
  }

  function executeReset() {
    const st = ui.appearance;
    disarmReset(false);
    st.action = { kind: "target" };
    const version = ++st.version; st.pending += 1;
    setAsStatus("saving", t("saving.reset"));
    st.chain = st.chain.then(async function () {
      try {
        const a = api();
        if (!a || typeof a.reset_settings !== "function") throw new Error(t("err.unsupported"));
        const res = await a.reset_settings();
        if (!validSettingsPayload(res)) throw new Error((res && res.error) || t("err.reset"));
        applyServerData(st, res);
        if (version === st.version) {
          st.values = Object.assign({}, res.values);
          ensureCatalog(res);
          applyPalette(res.palette || paletteFromState(st));
          paintAll(st);
          setAsStatus("saved", savedStatusText(true));
        }
      } catch (err) {
        if (version === st.version) {
          rollbackToGood(st, null);
          const msg = settingsErrorText(err) || t("err.reset");
          setAsStatus("error", msg, msg);
        }
      } finally { st.pending = Math.max(0, st.pending - 1); }
    });
  }

  function trapAppearanceFocus(ev) {
    const sheet = $("appearanceSheet");
    const nodes = $$('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', sheet)
      .filter(function (el) { return el.tabIndex >= 0 && !el.hidden && el.getClientRects().length > 0 && !el.closest("[hidden]"); });
    if (!nodes.length) { ev.preventDefault(); sheet.focus(); return; }
    const first = nodes[0], last = nodes[nodes.length - 1], active = document.activeElement;
    if (ev.shiftKey) { if (active === first || active === sheet || !sheet.contains(active)) { ev.preventDefault(); last.focus(); } }
    else if (active === last || !sheet.contains(active)) { ev.preventDefault(); first.focus(); }
  }

  function bindRadioGroup(container, onPick) {
    container.addEventListener("click", function (ev) {
      const btn = ev.target && ev.target.closest ? ev.target.closest('[role="radio"]') : null;
      if (!btn || !container.contains(btn) || btn.disabled) return;
      onPick(btn);
    });
    container.addEventListener("keydown", function (ev) {
      const keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
      if (keys.indexOf(ev.key) < 0) return;
      const items = $$('[role="radio"]', container).filter(function (b) { return !b.disabled && b.getClientRects().length > 0; });
      if (!items.length) return;
      ev.preventDefault();
      const cur = items.indexOf(document.activeElement);
      let next;
      if (ev.key === "Home") next = 0;
      else if (ev.key === "End") next = items.length - 1;
      else { const dir = (ev.key === "ArrowRight" || ev.key === "ArrowDown") ? 1 : -1; next = ((cur < 0 ? 0 : cur) + dir + items.length) % items.length; }
      items[next].focus(); items[next].click();
    });
  }

  /* ───────── Interface language (zh-CN / en-US) ───────── */
  function rerenderDashboardForLanguage() {
    const s = ui.latest;
    if (!s) return;
    applyBattery(s.battery || {});
    applyEstimate(s.estimate || {});
    applyDpi(s.dpi || {});
    applyUsage(s.usage || null);
    renderChart(ui.range);
    if (ui.sheetOpen && ui.sheetData) {
      const restoreFocus = document.activeElement && document.activeElement.id === "sheetOk";
      showSheet(ui.sheetData);
      if (!restoreFocus) { try { $("sheetOk").blur(); } catch (_) { /* ignore */ } }
    }
  }
  function applyLanguage(code, rerender) {
    I18N.setLang(code);
    I18N.apply(document);
    const st = ui.appearance;
    if (st.lastGood && st.open) {
      st.catalogSig = "";
      ensureCatalog(st.lastGood);
      applyPaletteFromState(st);
      paintAll(st);
    }
    const btnMin = $("btnMax");
    if (btnMin && btnMin.classList.contains("is-maximized")) setMaximized(true);
    if (rerender !== false) rerenderDashboardForLanguage();
  }
  async function initTheme() {
    try {
      const a = api();
      if (!a || typeof a.get_settings !== "function") return;
      const res = await a.get_settings();
      if (!validSettingsPayload(res)) return;
      ui.bootSettings = res;
      if (res.values && res.values.language) applyLanguage(res.values.language, false);
      if (res.palette) applyPalette(res.palette);
    } catch (_) { /* theme is non-fatal: the dashboard keeps the default mint palette */ }
  }

  /* ───────── State apply / polling ───────── */
  function applyState(s) {
    ui.latest = s;
    $("app").classList.remove("loading");
    applyDevice(s.device || {}, s);
    applyBattery(s.battery || {});
    applyEstimate(s.estimate || {});
    applyPhoto(s.product_image || null);
    applySpecs(s.specs || []);
    applyDpi(s.dpi || {});
    applyUsage(s.usage || null);

    const hist = Array.isArray(s.history) ? s.history : [];
    const last = hist.length ? hist[hist.length - 1] : null;
    const sig = hist.length ? (hist.length + ":" + hist[0][0] + ":" + last[0] + ":" + last[1]) : "0";
    if (sig !== ui.historyKey) {
      ui.historyKey = sig;
      ui.history = hist;
      renderChart(ui.range);
    }
    if (s.open_appearance && !ui.appearance.open) {
      // 托盘「外观设置」拉起：先开外观浮层；「本次更新」等它关掉再弹，避免两层模态叠在一起。
      if (s.whats_new && !ui.sheetSeen) ui.deferredWhatsNew = s.whats_new;
      openAppearance();
    } else if (s.whats_new && !ui.sheetSeen && !ui.appearance.open && !ui.sheetOpen) {
      ui.sheetSeen = true;
      showSheet(s.whats_new);
    }
  }

  async function poll() {
    const a = api();
    if (!a) return;
    if (ui.busy) { ui.pollAgain = true; return; }
    ui.busy = true;
    try {
      const s = await a.get_state();
      if (s && s.ok) applyState(s);
      else if (s && !s.ok) {
        reportError("backend get_state failed: " + s.error);
        $("app").classList.remove("loading");
      }
    } catch (err) {
      reportError(err);
      $("app").classList.remove("loading");
    } finally {
      ui.busy = false;
      if (ui.pollAgain) { ui.pollAgain = false; window.setTimeout(poll, 0); }
    }
  }

  /* ───────── Actions (existing behaviour, now via WebView) ───────── */
  async function refreshNow() {
    const a = api();
    if (!a || ui.refreshing) return;
    ui.refreshing = true;
    const btn = $("btnRefresh");
    btn.classList.remove("is-busy");
    void btn.offsetWidth;
    btn.classList.add("is-busy");
    window.setTimeout(function () { btn.classList.remove("is-busy"); }, 680);
    try {
      await a.refresh();
      window.setTimeout(poll, 280);
    } catch (err) { reportError(err); }
    window.setTimeout(function () { ui.refreshing = false; }, 500);
  }

  const ICON_MAX = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.05"><rect x="3.6" y="3.6" width="8.8" height="8.8" rx=".6"/></svg>';
  const ICON_RESTORE = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.05"><rect x="3.2" y="5.2" width="7.6" height="7.6" rx=".6"/><path d="M5.4 5.2V3.6a.6.6 0 0 1 .6-.6h6.4a.6.6 0 0 1 .6.6v6.4a.6.6 0 0 1-.6.6h-1.6"/></svg>';
  function setMaximized(max) {
    const btn = $("btnMax");
    btn.innerHTML = max ? ICON_RESTORE : ICON_MAX;
    btn.classList.toggle("is-maximized", !!max);
    btn.title = max ? t("win.restore") : t("win.maximize");
    btn.setAttribute("aria-label", max ? t("win.restore") : t("win.maximize"));
  }
  async function toggleMax() {
    const a = api();
    if (!a) return;
    try {
      const res = await a.toggle_maximize();
      if (res && typeof res.maximized === "boolean") setMaximized(res.maximized);
    } catch (err) { reportError(err); }
  }

  function bindOnce() {
    $("btnMin").addEventListener("click", function () { const a = api(); if (a) a.minimize_window().catch(reportError); });
    $("btnMax").addEventListener("click", toggleMax);
    $("btnClose").addEventListener("click", function () { const a = api(); if (a) a.close_window().catch(reportError); });

    // 2.0.3：旧的 Win32 ReleaseCapture + WM_NCLBUTTONDOWN 在 WebView2 里拖不动，
    // 改为 JS 跟踪按下后的屏幕位移，逐帧通过 pywebview window.move() 移动窗口。
    // 标题栏、主内容卡片、文字、空白、图表都可拖；按钮/链接/设置/更新卡片不抢事件。
    let dragSession = null;
    let dragFrame = 0;
    let dragPending = null;
    function flushWindowDrag() {
      dragFrame = 0;
      if (!dragSession || !dragPending) return;
      const pos = dragPending;
      dragPending = null;
      const a = api();
      if (!a || typeof a.move_window !== "function") return;
      try {
        const pending = a.move_window(pos.x, pos.y);
        if (pending && typeof pending.catch === "function") pending.catch(reportError);
      } catch (err) { reportError(err); }
    }
    function onWindowDragMove(ev) {
      if (!dragSession) return;
      if (!(ev.buttons & 1)) { endWindowDrag(); return; }
      dragPending = {
        x: dragSession.originX + (ev.screenX - dragSession.startX),
        y: dragSession.originY + (ev.screenY - dragSession.startY)
      };
      if (!dragFrame) dragFrame = window.requestAnimationFrame(flushWindowDrag);
    }
    function endWindowDrag() {
      dragSession = null;
      dragPending = null;
      if (dragFrame) { window.cancelAnimationFrame(dragFrame); dragFrame = 0; }
      window.removeEventListener("mousemove", onWindowDragMove);
      window.removeEventListener("mouseup", endWindowDrag);
      window.removeEventListener("blur", endWindowDrag);
    }
    function requestWindowDrag(ev) {
      if (ev.button !== 0 || dragSession || !api()) return;
      endWindowDrag();
      // screenX - clientX 是窗口客户区原点（pywebview 内置 easy_drag 同一坐标口径）。
      dragSession = {
        startX: ev.screenX, startY: ev.screenY,
        originX: ev.screenX - ev.clientX, originY: ev.screenY - ev.clientY
      };
      window.addEventListener("mousemove", onWindowDragMove);
      window.addEventListener("mouseup", endWindowDrag);
      window.addEventListener("blur", endWindowDrag);
    }
    $("titlebar").addEventListener("mousedown", function (ev) {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      requestWindowDrag(ev);
    });
    // 图表区保留自己的滚轮缩放/拖动平移手势，不启动窗口拖动。
    const NO_DRAG = "button, a, input, select, textarea, label, .chart-wrap, [role='button'], [role='tab'], [contenteditable='true']";
    const mainContent = document.querySelector(".content");
    if (mainContent) {
      mainContent.addEventListener("mousedown", function (ev) {
        if (ev.button !== 0 || ui.appearance.open || ui.sheetOpen) return;
        if (ev.target.closest(NO_DRAG)) return;
        requestWindowDrag(ev);
      });
    }
    $("titlebar").addEventListener("dblclick", function (ev) {
      if (ev.target.closest("button")) return;
      toggleMax();
    });
    $("btnSettings").addEventListener("click", openAppearance);
    $("btnRefresh").addEventListener("click", refreshNow);
    $("btnSynapse").addEventListener("click", function () { const a = api(); if (a) a.open_synapse().catch(reportError); });
    $("sheetOk").addEventListener("click", dismissSheet);
    $("sheetBackdrop").addEventListener("mousedown", function (ev) { if (ev.target === this) dismissSheet(); });

    // Appearance sheet: close paths, retry, reset, toggle, live choices.
    $("appearanceClose").addEventListener("click", closeAppearance);
    $("appearanceDone").addEventListener("click", closeAppearance);
    $("appearanceOverlay").addEventListener("mousedown", function (ev) {
      if (ev.target !== this) return;
      ev.preventDefault(); // 别让按下背景的默认聚焦把焦点从“完成/外观”按钮上夺走
      closeAppearance();
    });
    $("appearanceRetry").addEventListener("click", function () {
      if (ui.appearance.open && !ui.appearance.loading) loadAppearance();
    });
    $("appearanceReset").addEventListener("click", armReset);
    $("toggleHideBg").addEventListener("click", function () {
      const st = ui.appearance;
      disarmReset(true);
      if (!st.values) return;
      requestSetting("icon_hide_bg", !st.values.icon_hide_bg);
    });
    bindRadioGroup($("styleGrid"), function (btn) {
      disarmReset(true);
      if (!ui.appearance.values || ui.appearance.values.icon_style === btn.dataset.style) return;
      requestSetting("icon_style", btn.dataset.style);
    });
    bindRadioGroup($("accentGrid"), function (btn) {
      disarmReset(true);
      if (!ui.appearance.values || ui.appearance.values.icon_accent === btn.dataset.accent) return;
      requestSetting("icon_accent", btn.dataset.accent);
    });
    bindRadioGroup($("locationGroup"), function (btn) {
      disarmReset(true);
      const wantWidget = btn.dataset.location === "widget";
      if (!ui.appearance.values || ui.appearance.values.taskbar_widget === wantWidget) return;
      requestSetting("taskbar_widget", wantWidget);
    });
    bindRadioGroup($("widgetStyleGroup"), function (btn) {
      disarmReset(true);
      if (!ui.appearance.values || ui.appearance.values.widget_icon_style === btn.dataset.widgetStyle) return;
      requestSetting("widget_icon_style", btn.dataset.widgetStyle);
    });
    bindRadioGroup($("lowColorGrid"), function (btn) {
      disarmReset(true);
      if (!ui.appearance.values || ui.appearance.values.status_low === btn.dataset.statusColor) return;
      requestSetting("status_low", btn.dataset.statusColor);
    });
    bindRadioGroup($("criticalColorGrid"), function (btn) {
      disarmReset(true);
      if (!ui.appearance.values || ui.appearance.values.status_critical === btn.dataset.statusColor) return;
      requestSetting("status_critical", btn.dataset.statusColor);
    });

    // Settings Center tabs: click or arrow-key roving, automatic activation, ARIA selected.
    $$("#settingsTabs .as-tab").forEach(function (tab) {
      tab.addEventListener("click", function () { if (!tab.disabled) setActivePage(tab.dataset.page, false); });
      tab.addEventListener("keydown", function (ev) {
        const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
        if (keys.indexOf(ev.key) < 0 || tab.disabled) return;
        ev.preventDefault();
        const tabs = $$("#settingsTabs .as-tab").filter(function (x) { return !x.disabled; });
        let idx = tabs.indexOf(tab);
        if (ev.key === "Home") idx = 0; else if (ev.key === "End") idx = tabs.length - 1; else idx = (idx + (ev.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
        setActivePage(tabs[idx].dataset.page, true);
      });
    });

    // General: contextual boolean settings, startup API, preferred device.
    GENERAL_OPTIONS.forEach(function (opt) {
      const btn = $(opt.id);
      if (!btn) return;
      btn.addEventListener("click", function () {
        const st = ui.appearance;
        if (!st.values) return;
        const label = t(GENERAL_LABEL_KEYS[opt.key]);
        requestSetting(opt.key, !st.values[opt.key], { labelZh: label, labelEn: label });
      });
    });
    $("toggleAutostart").addEventListener("click", function () {
      const st = ui.appearance;
      if (!st.values) return;
      requestAutostart(!st.autostart);
    });
    $("deviceSelect").addEventListener("change", function () {
      const st = ui.appearance;
      if (!st.values || st.values.device === this.value) return;
      const label = tr("首选设备", "Preferred device");
      requestSetting("device", this.value, { labelZh: label, labelEn: label });
    });

    bindRadioGroup($("languageGroup"), function (btn) {
      const st = ui.appearance;
      if (!st.values || st.values.language === btn.dataset.language) return;
      const native = btn.dataset.language === "en-US" ? "English" : "简体中文";
      requestSetting("language", btn.dataset.language, { action: { kind: "language", langLabel: native } });
    });
    $("btnGithub").addEventListener("click", async function () {
      try {
        const a = api();
        if (!a || typeof a.open_github !== "function") throw new Error(t("err.unsupported"));
        const ok = await a.open_github();
        if (ok === false) throw new Error(tr("无法打开默认浏览器，请手动访问项目主页。", "Couldn't open your browser. Please visit the project page manually."));
        setAsStatus("saved", tr("已在浏览器中打开 GitHub 项目主页", "Opening the GitHub project page in your browser"));
      } catch (err) {
        const msg = settingsErrorText(err);
        setAsStatus("error", msg, msg);
      }
    });

    $$("[data-range]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.dataset.range === ui.range) return;
        renderChart(btn.dataset.range);
      });
    });
    $$("[data-usage]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.dataset.usage === ui.usageMode) return;
        ui.usageMode = btn.dataset.usage;
        renderUsage(ui.usageMode);
      });
    });

    const svg = $("chartSvg");
    svg.addEventListener("pointermove", onChartPointerMove);
    svg.addEventListener("pointerdown", onChartPointerDown);
    svg.addEventListener("pointerup", onChartPointerUp);
    svg.addEventListener("pointercancel", onChartPointerUp);
    svg.addEventListener("pointerleave", function () { if (!chart.pan) hideTip(); });
    svg.addEventListener("wheel", onChartWheel, { passive: false });
    svg.addEventListener("dblclick", onChartDoubleClick);
    $("chartReset").addEventListener("click", function () { resetChartZoom(); renderChart(ui.range); });

    $("productImg").addEventListener("error", function () { $("deviceStage").classList.add("no-photo"); });

    window.addEventListener("keydown", function (ev) {
      if (ev.key === "Tab" && ui.appearance.open) { trapAppearanceFocus(ev); return; }
      if (ev.key === "F5") { ev.preventDefault(); refreshNow(); return; }
      if (ev.key === "Escape") {
        if (ui.appearance.open) { ev.preventDefault(); ev.stopPropagation(); closeAppearance(); }
        else if (ui.sheetOpen) { ev.preventDefault(); dismissSheet(); }
        else { const a = api(); if (a) a.close_window().catch(reportError); }
      }
    });
    document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });
  }

  async function boot() {
    if (ui.booted) return;
    const a = api();
    if (!a) return;
    ui.booted = true;
    I18N.setLang("zh-CN");
    I18N.apply(document);
    bindOnce();
    await initTheme();
    await poll();
    window.setInterval(poll, 1500);
  }

  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();
