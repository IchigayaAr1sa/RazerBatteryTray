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
    latest: null, photo: null, sheetOpen: false, sheetSeen: false, refreshing: false, lastError: "",
    deferredWhatsNew: null,
    appearance: {
      open: false, loading: false, token: 0, version: 0, pending: 0, chain: Promise.resolve(),
      values: null, lastGood: null, previews: {}, accents: [], widgetLabels: {}, catalogSig: "",
      returnFocus: null, resetArmed: false, resetTimer: 0, resetSeq: 0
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

  /* ───────── Appearance settings (in-window sheet) ───────── */
  const AS_CHECK = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m2.4 6.2 2.4 2.4 4.8-5.1"/></svg>';
  const STATUS_ICONS = {
    idle: '<span class="idle-dot"></span>',
    saving: '<span class="as-spinner"></span>',
    saved: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6.25" opacity=".4"/><path d="m5.1 8.15 1.95 1.95 3.85-4.1"/></svg>',
    error: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6.25" opacity=".45"/><path d="M8 4.65v4.1"/><circle cx="8" cy="11.25" r=".82" fill="currentColor" stroke="none"/></svg>'
  };
  const LOCATION_OPTIONS = [
    { key: "widget", label: "任务栏小组件", icon: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.4" y="3.4" width="15.2" height="13.2" rx="3"/><path d="M2.8 12.5h14.4"/><path d="M4.8 15h4.6" stroke-width="1.9"/></svg>' },
    { key: "tray", label: "托盘图标", icon: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="10" cy="10" r="6.2" opacity=".32"/><circle cx="10" cy="10" r="2.3" fill="currentColor" stroke="none"/></svg>' }
  ];
  // 任务栏样式的图标只是帮助识别；新增的后端样式没有专属图标时会落到通用仪表图标。
  const WIDGET_ICONS = {
    signature: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.5" y="7" width="19" height="10" rx="5" opacity=".42"/><rect x="6" y="9.4" width="8.1" height="5.2" rx="2.1" fill="currentColor" fill-opacity=".22"/><path d="M17.15 10.2v3.6"/></svg>',
    auto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h8.6M17.4 8H20M4 16h2.6M11.4 16H20"/><circle cx="15" cy="8" r="2.4" fill="currentColor" fill-opacity=".22"/><circle cx="9" cy="16" r="2.4" fill="currentColor" fill-opacity=".22"/></svg>',
    ring: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="7.6" opacity=".28"/><path d="M12 4.4a7.6 7.6 0 0 1 7.15 10.18"/><circle cx="12" cy="12" r="1.65" fill="currentColor" stroke="none" opacity=".9"/></svg>',
    fallback: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2.4c.5 4.9 2.7 7.1 7.6 7.6-4.9.5-7.1 2.7-7.6 7.6-.5-4.9-2.7-7.1-7.6-7.6 4.9-.5 7.1-2.7 7.6-7.6Zm6.5 11.3c.25 2.35 1.3 3.4 3.65 3.65-2.35.25-3.4 1.3-3.65 3.65-.25-2.35-1.3-3.4-3.65-3.65 2.35-.25 3.4-1.3 3.65-3.65Z"/></svg>'
  };
  const EFFECT_ALL = { icon_style: true, icon_accent: true, icon_hide_bg: true };
  const EFFECT_NONE = { icon_style: false, icon_accent: false, icon_hide_bg: false };
  const BRAND_ACCENT = { hex: "#a6f5bf", rgb: [166, 245, 191] };

  function asEffects(src) {
    return { icon_style: !!(src && src.icon_style), icon_accent: !!(src && src.icon_accent), icon_hide_bg: !!(src && src.icon_hide_bg) };
  }

  // 后端 get_settings 的 widget_effects / effects 是唯一能力来源：这里不按样式名硬编码显示规则。
  function effectsForWidget(data, key) {
    const map = data && (data.widget_effects || data.effects);
    if (!map || typeof map !== "object") return asEffects(EFFECT_ALL); // 兼容 2.0.1 后端（没有能力表时保持旧行为）
    if (!Object.prototype.hasOwnProperty.call(map, key)) return asEffects(EFFECT_NONE); // 未知新样式：不能确认的选项不显示
    return asEffects(map[key]);
  }

  function effectsFor(st) {
    const data = st.lastGood;
    const v = st.values;
    if (!data || !v) return asEffects(EFFECT_ALL);
    if (!v.taskbar_widget) {
      return data.tray_effects && typeof data.tray_effects === "object" ? asEffects(data.tray_effects) : asEffects(EFFECT_ALL);
    }
    return effectsForWidget(data, v.widget_icon_style);
  }

  function widgetStyleSummary(key, data) {
    const eff = effectsForWidget(data, key);
    if (key === "signature") return "固定曜石胶囊，强调色可调";
    if (key === "auto") return "直接应用图标、配色与透明底";
    if (key === "ring") return "经典圆环，固定状态配色";
    if (eff.icon_style && eff.icon_accent && eff.icon_hide_bg) return "直接应用所选图标外观";
    if (eff.icon_accent && !eff.icon_style && !eff.icon_hide_bg) return "固定造型，仅强调色可调";
    if (!eff.icon_style && !eff.icon_accent && !eff.icon_hide_bg) return "固定造型与配色";
    const parts = [];
    if (eff.icon_style) parts.push("图标样式");
    if (eff.icon_accent) parts.push("强调色");
    if (eff.icon_hide_bg) parts.push("透明底");
    return "可调 " + parts.join("、");
  }

  function scopeCopy(key, label, eff) {
    const s = eff.icon_style, a = eff.icon_accent, b = eff.icon_hide_bg;
    if (key === "signature") {
      return { scope: "accent", title: label + " · 强调色可调",
        text: "任务栏胶囊会跟随下方选择的强调色；图标样式与透明底不作用于它，所以不会显示。" };
    }
    if (key === "auto") {
      return { scope: "accent", title: label + " · 所见即所得",
        text: "下方选择的图标样式、强调色与透明底会直接呈现在任务栏小组件上；托盘图标仍收起。" };
    }
    if (key === "ring") {
      return { scope: "fixed", title: label + " · 固定状态配色",
        text: "经典圆环使用固定的状态配色，不受图标样式、强调色与透明底影响；想换外观可切换上方样式。" };
    }
    if (!s && !a && !b) {
      return { scope: "fixed", title: label + " · 固定外观",
        text: "此样式使用固定的造型与配色，不读取图标样式、强调色或透明底；下方只保留仍会生效的显示位置。" };
    }
    if (a && !s && !b) {
      return { scope: "accent", title: label + " · 强调色可调",
        text: "任务栏上的强调色会跟随下方选择；图标样式与透明底不作用于它，所以不会显示。" };
    }
    if (s && a && b) {
      return { scope: "accent", title: label + " · 所见即所得",
        text: "下方选择的图标样式、强调色与透明底会直接呈现在任务栏小组件上。" };
    }
    const parts = [];
    if (s) parts.push("图标样式");
    if (a) parts.push("强调色");
    if (b) parts.push("透明底");
    return { scope: parts.length ? "accent" : "fixed", title: label + " · 按需显示",
      text: "此样式只读取" + parts.join("、") + "，下方只显示会真正作用于它的选项。" };
  }

  function activeTargetName() {
    const v = ui.appearance.values;
    if (v && v.taskbar_widget === false) return "托盘图标";
    if (v && v.taskbar_widget === true) return "任务栏小组件";
    return "当前显示位置";
  }
  function idleStatusText() { return "更改会立即应用到" + activeTargetName(); }
  function savingStatusText() { return "正在应用到" + activeTargetName() + "…"; }
  function savedStatusText(isReset) { return (isReset ? "已恢复默认" : "已保存") + " · 立即生效 · " + activeTargetName(); }
  function setIdleStatus() { setAsStatus("idle", idleStatusText()); }

  function validSettingsPayload(res) {
    return !!(res && res.ok === true && res.values && typeof res.values === "object" &&
      Array.isArray(res.styles) && Array.isArray(res.accents) && Array.isArray(res.widget_styles));
  }

  function settingsErrorText(err) {
    if (!err) return "未知错误";
    if (typeof err === "string") return err;
    return err.message ? String(err.message) : String(err);
  }

  function hexToRgb(hex) {
    const m = /^#([0-9a-fA-F]{6})$/.exec(String(hex || ""));
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function collectPreviews(data) {
    const out = {};
    ((data && data.styles) || []).forEach(function (row) {
      if (row && row.key) out[row.key] = typeof row.preview === "string" ? row.preview : "";
    });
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
    if (view === "error") $("appearanceErrorText").textContent = errorText || "请稍后重试。";
  }

  function setUnderlyingInert(on) {
    const nodes = [$("titlebar"), document.querySelector(".content")];
    nodes.forEach(function (el) {
      if (!el) return;
      if (on) el.setAttribute("inert", ""); else el.removeAttribute("inert");
    });
  }

  function disarmReset(resetIdle) {
    const st = ui.appearance;
    if (st.resetTimer) { window.clearTimeout(st.resetTimer); st.resetTimer = 0; }
    if (!st.resetArmed) return;
    st.resetArmed = false;
    const btn = $("appearanceReset");
    btn.classList.remove("is-armed");
    btn.textContent = "恢复默认";
    if (resetIdle && st.open) setIdleStatus();
  }

  function ensureCatalog(data) {
    const st = ui.appearance;
    const sig = JSON.stringify([
      (data.styles || []).map(function (s) { return [String(s.key), String(s.label)]; }),
      (data.accents || []).map(function (a) { return [String(a.key), String(a.label), String(a.hex)]; }),
      (data.widget_styles || []).map(function (w) {
        return [String(w.key), String(w.label), effectsForWidget(data, String(w.key))];
      }),
      data.widget_effects || null, data.effects || null, data.tray_effects || null
    ]);
    if (sig === st.catalogSig) return;
    st.catalogSig = sig;

    $("styleGrid").innerHTML = (data.styles || []).map(function (s) {
      const label = String(s.label == null ? s.key : s.label);
      return '<button class="style-tile no-preview" type="button" role="radio" aria-checked="false" tabindex="-1" data-style="' + esc(s.key) + '" aria-label="' + esc(label) + '">' +
        '<span class="style-visual" aria-hidden="true"><img class="style-img" alt="" draggable="false"><span class="style-fallback">' + esc(label.slice(0, 1)) + '</span></span>' +
        '<span class="style-name">' + esc(label) + '</span>' +
        '<span class="style-check" aria-hidden="true">' + AS_CHECK + '</span></button>';
    }).join("");

    st.accents = (data.accents || []).map(function (a) {
      const hex = /^#[0-9a-fA-F]{6}$/.test(String(a.hex)) ? String(a.hex) : "#a6f5bf";
      return { key: String(a.key), label: String(a.label == null ? a.key : a.label), hex: hex, rgb: hexToRgb(hex) };
    });
    $("accentGrid").innerHTML = st.accents.map(function (a) {
      return '<button class="accent-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-accent="' + esc(a.key) + '" style="--sw:' + a.hex + ';--sw-rgb:' + a.rgb.join(", ") + '">' +
        '<span class="accent-dot" aria-hidden="true">' + AS_CHECK + '</span>' +
        '<span class="accent-name">' + esc(a.label) + '</span>' +
        '<span class="accent-hex" aria-hidden="true">' + esc(a.hex.toUpperCase()) + '</span></button>';
    }).join("");

    $("locationGroup").innerHTML = LOCATION_OPTIONS.map(function (o) {
      return '<button class="choice-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-location="' + o.key + '">' + o.icon + '<span>' + esc(o.label) + '</span></button>';
    }).join("");

    st.widgetLabels = {};
    $("widgetStyleGroup").innerHTML = (data.widget_styles || []).map(function (w) {
      const key = String(w.key);
      const label = String(w.label == null ? key : w.label);
      st.widgetLabels[key] = label;
      return '<button class="widget-option" type="button" role="radio" aria-checked="false" tabindex="-1" data-widget-style="' + esc(key) + '">' +
        '<span class="ws-icon" aria-hidden="true">' + (WIDGET_ICONS[key] || WIDGET_ICONS.fallback) + '</span>' +
        '<span class="ws-copy"><span class="ws-name">' + esc(label) + '</span><span class="ws-desc">' + esc(widgetStyleSummary(key, data)) + '</span></span>' +
        '<span class="ws-check" aria-hidden="true">' + AS_CHECK + '</span></button>';
    }).join("");
  }

  // 根据当前可见目标与后端能力表，只显示真正会生效的控件并重排章节编号 / 文案。
  function paintContext(st, v, eff, isWidget, showSurface) {
    const key = v.widget_icon_style;
    const widgetLabel = st.widgetLabels[key] || key;
    const scope = scopeCopy(key, widgetLabel, eff);

    $("appearanceSheet").dataset.target = isWidget ? "widget" : "tray";
    $("appearanceSheet").dataset.scope = isWidget ? scope.scope : "full";
    $("appearanceTargetText").textContent = isWidget ? "任务栏小组件" : "托盘图标";
    $("appearanceDesc").textContent = isWidget
      ? "当前调整的是任务栏电量小组件；下方只显示会真正作用于它的选项。"
      : "当前调整的是通知区域的托盘图标；下方图标样式、强调色与透明底都会直接作用于它。";

    $("widgetStyleSection").hidden = !isWidget;
    $("styleSection").hidden = !eff.icon_style;
    $("accentSection").hidden = !eff.icon_accent;
    $("surfaceRow").hidden = !showSurface;
    $("appearanceOptionsPanel").classList.toggle("is-location-only", !showSurface);

    let step = 0;
    $$(".as-step", $("appearanceContent")).forEach(function (badge) {
      const sec = badge.closest(".as-section");
      if (sec && !sec.hidden) { step += 1; badge.textContent = (step < 10 ? "0" : "") + step; }
    });
    $("appearanceSheet").dataset.density = step >= 4 ? "dense" : "regular";

    $("widgetScopeTitle").textContent = scope.title;
    $("widgetScopeText").textContent = scope.text;
    $("widgetScopeNote").dataset.scope = scope.scope;
    $("widgetScopeIcon").innerHTML = WIDGET_ICONS[key] || WIDGET_ICONS.fallback;

    $("asStyleTitleText").textContent = isWidget ? "电量图标样式" : "托盘图标样式";
    $("asStyleHint").textContent = isWidget
      ? "所选造型会直接显示在任务栏小组件上"
      : "所选造型会直接替换通知区域的托盘图标";
    $("asAccentHint").textContent = isWidget
      ? (key === "signature" ? "任务栏胶囊的强调色跟随这里的选择"
        : key === "auto" ? "图标与胶囊会一起换上所选强调色"
          : "所选强调色会应用到当前任务栏样式")
      : "直接改变托盘图标的主色";
    $("asOptionsTitleText").textContent = showSurface ? "底色与位置" : "显示位置";
    $("asOptionsHint").textContent = showSurface ? "这里的更改会立即生效" : "切换显示位置后，选项会随可见目标变化";

    if ($("appearanceStatus").dataset.tone === "idle") setIdleStatus();
  }

  function paintSettings() {
    const st = ui.appearance;
    const v = st.values;
    if (!v) return;
    const sheet = $("appearanceSheet");
    const eff = effectsFor(st);
    const isWidget = !!v.taskbar_widget;
    const showSurface = !!eff.icon_hide_bg;
    // 只有强调色真的会作用到当前可见目标时才用所选颜色给整张卡片染色；
    // 例如经典圆环不读取 icon_accent，界面就回到品牌薄荷色，不制造“已生效”的错觉。
    const chosen = eff.icon_accent ? st.accents.find(function (a) { return a.key === v.icon_accent; }) : null;
    const themeAccent = chosen || BRAND_ACCENT;
    sheet.style.setProperty("--accent", themeAccent.hex);
    sheet.style.setProperty("--accent-rgb", themeAccent.rgb.join(", "));

    $$(".style-tile", $("styleGrid")).forEach(function (btn) {
      const key = btn.dataset.style;
      const on = v.icon_style === key;
      btn.setAttribute("aria-checked", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
      // 关闭透明底时 icon_styles 输出整块不透明深绿画布；预览里把画布边角收圆，和卡片语言一致。
      btn.classList.toggle("is-opaque", !v.icon_hide_bg);
      const uri = st.previews[key] || "";
      const img = btn.querySelector(".style-img");
      if (/^data:image\/png;base64,/.test(uri)) {
        if (img.getAttribute("src") !== uri) img.src = uri;
        btn.classList.remove("no-preview");
      } else {
        img.removeAttribute("src");
        btn.classList.add("no-preview");
      }
    });

    $$(".accent-option", $("accentGrid")).forEach(function (btn) {
      const on = v.icon_accent === btn.dataset.accent;
      btn.setAttribute("aria-checked", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
    });

    $("toggleHideBg").setAttribute("aria-checked", v.icon_hide_bg ? "true" : "false");

    const locKey = v.taskbar_widget ? "widget" : "tray";
    $$(".choice-option", $("locationGroup")).forEach(function (btn) {
      const on = btn.dataset.location === locKey;
      btn.setAttribute("aria-checked", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
    });
    $("locationNote").textContent = v.taskbar_widget
      ? "两者选其一：小组件会把托盘图标收起来"
      : "两者选其一：关闭小组件，仅显示托盘图标";

    $$(".widget-option", $("widgetStyleGroup")).forEach(function (btn) {
      const on = v.widget_icon_style === btn.dataset.widgetStyle;
      btn.setAttribute("aria-checked", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
    });

    $("appearanceReset").disabled = !(st.lastGood && st.values);
    paintContext(st, v, eff, isWidget, showSurface);
  }

  async function loadAppearance() {
    const st = ui.appearance;
    const token = ++st.token;
    st.loading = true;
    if (!st.lastGood) {
      setAppearanceView("loading");
      $("appearanceReset").disabled = true;
      setAsStatus("saving", "正在读取当前外观…");
    }
    let message = "";
    try {
      const a = api();
      if (!a || typeof a.get_settings !== "function") throw new Error("当前界面不支持外观设置");
      const res = await a.get_settings();
      if (!st.open || token !== st.token) return;
      if (!validSettingsPayload(res)) throw new Error((res && res.error) || "后端返回了无法识别的设置数据");
      st.loading = false;
      st.lastGood = res;
      st.previews = collectPreviews(res);
      st.values = Object.assign({}, res.values);
      ensureCatalog(res);
      paintSettings();
      setAppearanceView("content");
      setIdleStatus();
    } catch (err) {
      if (!st.open || token !== st.token) return;
      st.loading = false;
      message = settingsErrorText(err);
      setAppearanceView("error", message);
      $("appearanceReset").disabled = true;
      setAsStatus("error", "外观设置暂时不可用", message);
    }
  }

  function openAppearance() {
    const st = ui.appearance;
    if (st.open) return;
    st.open = true;
    st.loading = true;
    st.token += 1;
    st.version += 1;
    st.returnFocus = document.activeElement && document.activeElement !== document.body ? document.activeElement : $("btnSettings");
    disarmReset(false);
    const overlay = $("appearanceOverlay");
    setUnderlyingInert(true);
    $("btnSettings").setAttribute("aria-expanded", "true");
    overlay.hidden = false;
    void overlay.offsetWidth;
    overlay.classList.add("is-open");
    if (st.lastGood && st.values) {
      st.previews = collectPreviews(st.lastGood);
      ensureCatalog(st.lastGood);
      paintSettings();
      setAppearanceView("content");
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
    st.open = false;
    st.loading = false;
    st.token += 1;
    st.version += 1;
    disarmReset(false);
    const overlay = $("appearanceOverlay");
    overlay.classList.remove("is-open");
    overlay.hidden = true;
    setUnderlyingInert(false);
    $("btnSettings").setAttribute("aria-expanded", "false");
    const target = st.returnFocus && st.returnFocus !== document.body && document.contains(st.returnFocus)
      ? st.returnFocus : $("btnSettings");
    try { target.focus({ preventScroll: true }); } catch (_) { try { target.focus(); } catch (__) { /* ignore */ } }
    if (ui.deferredWhatsNew) {
      const pending = ui.deferredWhatsNew;
      ui.deferredWhatsNew = null;
      window.setTimeout(function () {
        if (ui.appearance.open) { ui.deferredWhatsNew = pending; return; }
        if (ui.sheetOpen) return;
        ui.sheetSeen = true;
        showSheet(pending);
      }, 180);
    }
  }

  function requestSetting(key, value) {
    const st = ui.appearance;
    if (!st.values || st.values[key] === value) return st.chain;
    st.values = Object.assign({}, st.values, { [key]: value });
    paintSettings();
    const version = ++st.version;
    st.pending += 1;
    setAsStatus("saving", savingStatusText());
    st.chain = st.chain.then(async function () {
      try {
        const a = api();
        if (!a || typeof a.set_setting !== "function") throw new Error("当前界面不支持修改外观");
        const res = await a.set_setting(key, value);
        if (!validSettingsPayload(res)) throw new Error((res && res.error) || "保存失败，请重试");
        st.lastGood = res;
        st.previews = collectPreviews(res);
        if (version === st.version) {
          st.values = Object.assign({}, res.values);
          ensureCatalog(res);
          paintSettings();
          setAsStatus("saved", savedStatusText(false));
        }
      } catch (err) {
        if (version === st.version) {
          if (st.lastGood) {
            st.values = Object.assign({}, st.lastGood.values);
            st.previews = collectPreviews(st.lastGood);
            ensureCatalog(st.lastGood);
            paintSettings();
          }
          const msg = settingsErrorText(err) || "保存失败，请重试";
          setAsStatus("error", msg, msg);
        }
      } finally {
        st.pending = Math.max(0, st.pending - 1);
      }
    });
    return st.chain;
  }

  function armReset() {
    const st = ui.appearance;
    if (!st.values || !st.lastGood) return;
    if (st.resetArmed) { executeReset(); return; }
    st.resetArmed = true;
    const btn = $("appearanceReset");
    btn.classList.add("is-armed");
    btn.textContent = "再点一次确认";
    setAsStatus("idle", "再次点击即可恢复默认外观");
    if (st.resetTimer) window.clearTimeout(st.resetTimer);
    st.resetTimer = window.setTimeout(function () { disarmReset(true); }, 3600);
  }

  function executeReset() {
    const st = ui.appearance;
    disarmReset(false);
    const version = ++st.version;
    st.pending += 1;
    setAsStatus("saving", "正在恢复默认…");
    st.chain = st.chain.then(async function () {
      try {
        const a = api();
        if (!a || typeof a.reset_settings !== "function") throw new Error("当前界面不支持恢复默认");
        const res = await a.reset_settings();
        if (!validSettingsPayload(res)) throw new Error((res && res.error) || "恢复默认失败，请重试");
        st.lastGood = res;
        st.previews = collectPreviews(res);
        if (version === st.version) {
          st.values = Object.assign({}, res.values);
          ensureCatalog(res);
          paintSettings();
          setAsStatus("saved", savedStatusText(true));
        }
      } catch (err) {
        if (version === st.version) {
          if (st.lastGood) {
            st.values = Object.assign({}, st.lastGood.values);
            st.previews = collectPreviews(st.lastGood);
            ensureCatalog(st.lastGood);
            paintSettings();
          }
          const msg = settingsErrorText(err) || "恢复默认失败，请重试";
          setAsStatus("error", msg, msg);
        }
      } finally {
        st.pending = Math.max(0, st.pending - 1);
      }
    });
  }

  function trapAppearanceFocus(ev) {
    const sheet = $("appearanceSheet");
    const nodes = $$('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', sheet)
      .filter(function (el) { return el.tabIndex >= 0 && !el.hidden && el.getClientRects().length > 0 && !el.closest("[hidden]"); });
    if (!nodes.length) { ev.preventDefault(); sheet.focus(); return; }
    const first = nodes[0], last = nodes[nodes.length - 1], active = document.activeElement;
    if (ev.shiftKey) {
      if (active === first || active === sheet || !sheet.contains(active)) { ev.preventDefault(); last.focus(); }
    } else if (active === last || !sheet.contains(active)) {
      ev.preventDefault(); first.focus();
    }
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
      const items = $$('[role="radio"]', container).filter(function (b) { return !b.disabled; });
      if (!items.length) return;
      ev.preventDefault();
      const cur = items.indexOf(document.activeElement);
      let next;
      if (ev.key === "Home") next = 0;
      else if (ev.key === "End") next = items.length - 1;
      else {
        const dir = (ev.key === "ArrowRight" || ev.key === "ArrowDown") ? 1 : -1;
        next = ((cur < 0 ? 0 : cur) + dir + items.length) % items.length;
      }
      items[next].focus();
      items[next].click();
    });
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
    bindOnce();
    await poll();
    window.setInterval(poll, 1500);
  }

  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();
