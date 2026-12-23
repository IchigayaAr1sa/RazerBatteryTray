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

  const ui = {
    booted: false, busy: false, history: [], historyKey: "", range: "24h", usageMode: "day",
    latest: null, photo: null, sheetOpen: false, sheetSeen: false, refreshing: false, lastError: ""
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
    $("gauge").setAttribute("aria-label", b.level == null ? "当前电量未知" : ("当前电量 " + b.level + "%" + (b.charging ? "，正在充电" : "")));

    const pill = $("connPill");
    pill.dataset.tone = b.conn_tone || "idle";
    $("connLabel").textContent = b.conn_label || "无数据";

    const live = $("liveState");
    live.dataset.tone = b.state_tone || "dim";
    $("liveText").textContent = b.state || "等待数据";
    $("updatedText").textContent = b.when || "";
  }

  function applyEstimate(e) {
    $("estLabel").textContent = e.label || "预计可用";
    $("estApprox").textContent = e.approx || "";
    $("estApprox").style.display = e.approx ? "" : "none";
    $("estDur").textContent = e.rest || "—";
    $("estimate").classList.toggle("is-muted", !!e.muted);
    $("estHint").textContent = e.hint || "\u00a0";
    $("estimate").setAttribute("aria-label", (e.label || "预计可用") + " " + (e.text || "—"));
  }

  function applyDevice(device, state) {
    $("deviceName").textContent = device.name || "Razer 鼠标";
    $("deviceSub").textContent = device.subtitle || "Razer 设备";
    $("footVer").textContent = "RazerBatteryTray " + (state.version || "");
    $("footSource").textContent = state.footer || "数据源 Synapse 日志 · 每 1.5 秒刷新";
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
      track.innerHTML = '<div class="dpi-empty">未读取到 DPI 档位（在 Synapse 里改过设置后点「刷新」）</div>';
      track.setAttribute("aria-label", "未读取到 DPI 档位");
      $("dpiNote").textContent = "";
      $("dpiUpdated").textContent = "";
      return;
    }
    track.innerHTML = dpi.stages.map(function (st) {
      const cls = "dpi-key" + (st.active ? " is-active" : "") + (st.hidden && !st.active ? " is-hidden" : "");
      const tip = st.hidden ? "当前配置里未启用的档位" : "Synapse 当前配置的 DPI 档位";
      return '<div class="' + cls + '" title="' + tip + '">' + esc(st.value) + "</div>";
    }).join("");
    $("dpiNote").textContent = dpi.note || "";
    $("dpiUpdated").textContent = dpi.updated || "";
    track.setAttribute("aria-label", (dpi.note || "DPI 档位") + "：" + dpi.stages.map(function (st) { return st.value; }).join("、"));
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
    wrap.setAttribute("aria-label", isDay ? "最近 7 天每日掉电量柱状图" : "最近各充电轮掉电量柱状图");
    const bars = data.bars || [];
    if (!bars.length) {
      wrap.innerHTML = '<div class="bars-empty">' + (isDay ? "最近 7 天没有有效放电记录" : "还没有完整的充电轮") + "</div>";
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
    "24h": { hours: 24, floor: 57.5, ceil: 80.5, ticks: [60, 65, 70, 75, 80] },
    "7d":  { hours: 168, floor: 10, ceil: 105, ticks: [20, 40, 60, 80, 100] },
    "all": { hours: null, floor: 0, ceil: 105, ticks: [0, 25, 50, 75, 100] }
  };
  const chart = { rows: [], meta: null };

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

  function renderChart(key) {
    key = RANGES[key] ? key : "24h";
    ui.range = key;
    const cfg = RANGES[key];
    const all = ui.history || [];
    const wrap = $("chartWrap");
    const meta = $("chartMeta");
    $$("[data-range]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.range === key ? "true" : "false"); });
    hideTip();

    if (!all.length) {
      $("gridLayer").innerHTML = "";
      chart.rows = [];
      chart.meta = null;
      wrap.classList.add("is-empty");
      $("chartEmpty").textContent = "正在等待电量记录…";
      meta.textContent = "0 个记录点";
      $("chartSvg").setAttribute("aria-label", "电量历史折线图：暂无数据");
      return;
    }
    const endT = all[all.length - 1][0];
    const raw = cfg.hours == null ? all.slice() : all.filter(function (row) { return row[0] >= endT - cfg.hours * 3600000; });
    const t0 = raw.length ? raw[0][0] : endT, t1 = endT;
    const xs = (t) => VIEW.x0 + (t - t0) / Math.max(1, t1 - t0) * (VIEW.x1 - VIEW.x0);
    const ys = (v) => VIEW.yBase - (v - cfg.floor) / (cfg.ceil - cfg.floor) * (VIEW.yBase - VIEW.yTop);

    let grid = "";
    cfg.ticks.forEach(function (tick, i) {
      const y = ys(tick);
      grid += '<line class="grid-line' + (i === 0 ? " base" : "") + '" x1="' + VIEW.x0 + '" x2="' + VIEW.x1 + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '"/>';
      grid += '<text class="axis-label-y" x="' + (VIEW.x0 - 10) + '" y="' + y.toFixed(2) + '" dy="0.34em">' + tick + "</text>";
    });

    if (raw.length < 2) {
      $("gridLayer").innerHTML = grid;
      ["areaPath", "lineGlow", "lineMain"].forEach(function (id) { $(id).setAttribute("d", ""); });
      chart.rows = [];
      chart.meta = null;
      wrap.classList.add("is-empty");
      $("chartEmpty").textContent = all.length < 2 ? "电量变化后会自动记录，逐渐形成曲线" : "这个时间范围内还没有足够的记录点";
      meta.textContent = raw.length + " 个记录点";
      $("chartSvg").setAttribute("aria-label", "电量历史折线图：" + $("chartEmpty").textContent);
      return;
    }

    wrap.classList.remove("is-empty");
    const pts = raw.map(function (row) { return { x: xs(row[0]), y: ys(row[1]), t: row[0], v: row[1] }; });
    const line = smoothPath(pts);
    const area = line + " L" + VIEW.x1 + " " + VIEW.yBase + " L" + VIEW.x0 + " " + VIEW.yBase + " Z";
    grid += '<text class="axis-label-x" x="' + VIEW.x0 + '" y="' + (VIEW.h - 6) + '">' + fmtClock(t0) + "</text>";
    grid += '<text class="axis-label-x" x="' + VIEW.x1 + '" y="' + (VIEW.h - 6) + '" text-anchor="end">' + fmtClock(t1) + "</text>";
    $("gridLayer").innerHTML = grid;
    $("areaPath").setAttribute("d", area);
    $("lineGlow").setAttribute("d", line);
    $("lineMain").setAttribute("d", line);
    const last = pts[pts.length - 1];
    ["endHalo", "endDot"].forEach(function (id) {
      const c = $(id);
      c.setAttribute("cx", last.x.toFixed(2));
      c.setAttribute("cy", last.y.toFixed(2));
    });
    const vals = raw.map(function (row) { return row[1]; });
    const mx = Math.max.apply(null, vals), mn = Math.min.apply(null, vals);
    meta.textContent = "最高 " + mx + "% · 最低 " + mn + "% · " + raw.length + " 个记录点";
    $("chartSvg").setAttribute("aria-label", "电量历史折线图：" + fmtClock(t0) + " 至 " + fmtClock(t1) + "，从 " + raw[0][1] + "% 到 " + last.v + "%，最高 " + mx + "%，最低 " + mn + "%，共 " + raw.length + " 个记录点");
    chart.rows = pts;
    chart.meta = { t0: t0, t1: t1 };
  }

  function onChartMove(ev) {
    const rows = chart.rows;
    if (!rows.length || !chart.meta) return;
    const svg = $("chartSvg");
    const rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const sx = rect.width / VIEW.w;
    const sy = rect.height / VIEW.h;
    const px = (ev.clientX - rect.left) / sx;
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
    const cssX = nearest.x * sx;
    const cssY = nearest.y * sy;
    const half = tip.offsetWidth / 2;
    const left = Math.min(Math.max(cssX, half + 2), rect.width - half - 2);
    tip.style.left = left + "px";
    if (cssY < 58) {
      tip.style.top = (cssY + 16) + "px";
      tip.style.transform = "translate(-50%, 0)";
    } else {
      tip.style.top = (cssY - 14) + "px";
      tip.style.transform = "translate(-50%, -100%)";
    }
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
    if (shown >= 9) html += '<p class="sheet-more">……完整内容见安装目录下的 更新日志.txt</p>';
    $("sheetTitle").textContent = "本次更新 · " + data.version;
    $("sheetKicker").textContent = "这一版改了什么，写在下面；下次升级才会再弹。";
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
    if (s.whats_new && !ui.sheetSeen) {
      ui.sheetSeen = true;
      showSheet(s.whats_new);
    }
  }

  async function poll() {
    const a = api();
    if (ui.busy || !a) return;
    ui.busy = true;
    try {
      const s = await a.get_state();
      if (s && s.ok) applyState(s);
      else if (s && !s.ok) {
        reportError("后端生成状态失败: " + s.error);
        $("app").classList.remove("loading");
      }
    } catch (err) {
      reportError(err);
      $("app").classList.remove("loading");
    } finally {
      ui.busy = false;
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
    btn.title = max ? "还原" : "最大化";
    btn.setAttribute("aria-label", max ? "还原" : "最大化");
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
    $("titlebar").addEventListener("mousedown", function (ev) {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      const a = api();
      if (a) { try { a.begin_drag(); } catch (err) { reportError(err); } }
    });
    $("titlebar").addEventListener("dblclick", function (ev) {
      if (ev.target.closest("button")) return;
      toggleMax();
    });
    $("btnSettings").addEventListener("click", function () { const a = api(); if (a) a.open_settings().catch(reportError); });
    $("btnRefresh").addEventListener("click", refreshNow);
    $("btnSynapse").addEventListener("click", function () { const a = api(); if (a) a.open_synapse().catch(reportError); });
    $("sheetOk").addEventListener("click", dismissSheet);
    $("sheetBackdrop").addEventListener("mousedown", function (ev) { if (ev.target === this) dismissSheet(); });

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
    svg.addEventListener("pointermove", onChartMove);
    svg.addEventListener("pointerdown", onChartMove);
    svg.addEventListener("pointerleave", hideTip);

    $("productImg").addEventListener("error", function () { $("deviceStage").classList.add("no-photo"); });

    window.addEventListener("keydown", function (ev) {
      if (ev.key === "F5") { ev.preventDefault(); refreshNow(); }
      else if (ev.key === "Escape") {
        if (ui.sheetOpen) { ev.preventDefault(); dismissSheet(); }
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
    bindOnce();
    await poll();
    window.setInterval(poll, 1500);
  }

  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();
