"use strict";

(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const SVG_NS = "http://www.w3.org/2000/svg";

  const S = {
    tg: window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null,
    config: null,
    boot: null,
    devUserId: null,
    view: "cases",
    gameTab: "mines",
    minesCount: 3,
    mines: null,
    minesSeen: { id: null, safe: [], popIdx: null, popAt: 0 },
    diceDir: "under",
    diceChance: 50,
    diceRolls: [],
    wheelMode: "calm",
    wheelAngle: 0,
    board: "wins",
    payoutMethod: "ton",
    maxWagerSeen: 0,
    bootWallMs: Date.now(),
    busy: new Set(),
    lastFocusedSeed: false,
    admin: {
      sub: "payouts",
      pstatus: "pending",
      overview: null,
      bot: { enabled: false, username: "" },
      operatorId: null,
      payouts: [],
      promos: [],
      audit: [],
      auditTarget: "",
      card: null,
      keys: {},
    },
  };

  class ApiError extends Error {
    constructor(status, code, message, details) {
      super(message || code || `HTTP ${status}`);
      this.status = status;
      this.code = code || "UNKNOWN";
      this.details = details || {};
    }
  }

  // DOM builder: every dynamic string goes through textContent, never HTML parsing.
  function h(tag, opts = {}, ...children) {
    const node = document.createElement(tag);
    if (typeof opts === "string") {
      node.className = opts;
    } else if (opts) {
      for (const [k, v] of Object.entries(opts)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = String(v);
        else if (k === "dataset") Object.assign(node.dataset, v);
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else if (k === "value") node.value = v;
        else if (k === "disabled") node.disabled = Boolean(v);
        else if (k === "type") node.type = v;
        else node.setAttribute(k, String(v));
      }
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  function uuid() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    const buf = new Uint8Array(16);
    window.crypto.getRandomValues(buf);
    buf[6] = (buf[6] & 0x0f) | 0x40;
    buf[8] = (buf[8] & 0x3f) | 0x80;
    const hex = Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }

  function haptic(kind = "light") {
    const hf = S.tg && S.tg.HapticFeedback;
    if (!hf) return;
    try {
      if (kind === "success" || kind === "error" || kind === "warning") hf.notificationOccurred(kind);
      else hf.impactOccurred(kind);
    } catch (_err) {
      // Haptics are best-effort across Telegram clients.
    }
  }

  function toast(message, kind = "info", ms = 3200) {
    const stack = $("#toasts");
    const item = h("div", { class: `toast ${kind === "err" ? "err" : kind === "ok" ? "ok" : ""}`, text: message });
    stack.append(item);
    while (stack.children.length > 3) stack.firstChild.remove();
    window.setTimeout(() => item.remove(), ms);
  }

  function fmtInt(n) {
    return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(Math.trunc(Number(n) || 0));
  }

  function fmtSparks(sparks, { sign = false, fixed = false } = {}) {
    const value = Number(sparks) || 0;
    const abs = Math.abs(value);
    const whole = Math.floor(abs / 100);
    const frac = abs % 100;
    const prefix = value < 0 ? "−" : sign && value > 0 ? "+" : "";
    const body = frac === 0 && !fixed ? fmtInt(whole) : `${fmtInt(whole)}.${String(frac).padStart(2, "0")}`;
    return `${prefix}${body} ⭐`;
  }

  function fmtX(bps) {
    if (bps === null || bps === undefined) return "—";
    return `×${(Number(bps) / 10000).toFixed(2)}`;
  }

  function shortId(id) {
    return typeof id === "string" ? id.slice(0, 8) : "—";
  }

  function shortHash(hash) {
    return typeof hash === "string" && hash.length >= 16 ? `${hash.slice(0, 8)}…${hash.slice(-6)}` : "…";
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "—";
    return d.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function fmtHMS(totalSec) {
    const sec = Math.max(0, Math.floor(totalSec));
    const hh = String(Math.floor(sec / 3600)).padStart(2, "0");
    const mm = String(Math.floor((sec % 3600) / 60)).padStart(2, "0");
    const ss = String(sec % 60).padStart(2, "0");
    return `${hh}:${mm}:${ss}`;
  }

  function parseStarsToSparks(raw, limits) {
    const normalized = String(raw ?? "").trim().replace(/\s/g, "").replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
    const [whole, frac = ""] = normalized.split(".");
    const sparks = Number(whole) * 100 + Number((frac + "00").slice(0, 2));
    if (!Number.isSafeInteger(sparks)) return null;
    if (limits && (sparks < limits.min_bet_sparks || sparks > limits.max_bet_sparks)) return null;
    return sparks;
  }

  function serverNowMs() {
    if (!S.boot || !S.boot.server_time) return Date.now();
    const serverMs = new Date(S.boot.server_time).getTime();
    return serverMs + (Date.now() - S.bootWallMs);
  }

  function authHeaders() {
    const initData = S.tg && S.tg.initData ? S.tg.initData.trim() : "";
    if (initData) return { "X-Telegram-Init-Data": initData };
    if (S.config && S.config.dev_auth && S.devUserId) {
      return {
        "X-Dev-User-Id": S.devUserId,
        "X-Dev-Name": `Pilot ${S.devUserId.slice(-4)}`,
        "X-Dev-Start-Param": new URLSearchParams(location.search).get("start") || "",
      };
    }
    return {};
  }

  async function api(path, { method = "GET", body, idem = false, idemKey = "", timeoutMs = 12000 } = {}) {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => ctrl.abort(), timeoutMs);
    const headers = { Accept: "application/json", ...authHeaders() };
    const init = { method, headers, signal: ctrl.signal, credentials: "same-origin" };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    if (idem) headers["Idempotency-Key"] = idemKey || uuid();
    let resp;
    try {
      resp = await fetch(path, init);
    } catch (err) {
      if (err.name === "AbortError") throw new ApiError(0, "TIMEOUT", "Сервер не ответил вовремя — проверь соединение.");
      throw new ApiError(0, "NETWORK", "Нет связи с сервером NOVADROP.");
    } finally {
      window.clearTimeout(timer);
    }
    let payload = null;
    try {
      payload = await resp.json();
    } catch (_err) {
      throw new ApiError(resp.status, "BAD_RESPONSE", `Сервер вернул не-JSON (HTTP ${resp.status}).`);
    }
    if (!resp.ok || !payload.ok) {
      const e = payload && payload.error ? payload.error : {};
      if (resp.status === 401 && !(S.tg && S.tg.initData) && !(S.config && S.config.dev_auth)) {
        throw new ApiError(401, "OPEN_FROM_BOT", "Открой NOVADROP кнопкой внутри Telegram-бота.", e.details);
      }
      throw new ApiError(resp.status, e.code, e.message || `HTTP ${resp.status}`, e.details);
    }
    return payload.data;
  }

  async function locked(key, fn, { silentError = false } = {}) {
    if (S.busy.has(key)) return null;
    S.busy.add(key);
    syncBusyUI();
    try {
      return await fn();
    } catch (err) {
      if (!silentError) {
        const msg = err instanceof ApiError ? err.message : "Неожиданная ошибка интерфейса.";
        toast(msg, "err", err instanceof ApiError && err.code === "RATE_LIMITED" ? 2400 : 3800);
        haptic("error");
      }
      return null;
    } finally {
      S.busy.delete(key);
      syncBusyUI();
    }
  }

  function syncBusyUI() {
    $("#daily-open-btn").disabled = S.busy.has("daily") || !S.boot || !S.boot.daily.can_claim || S.boot.user.is_blocked;
    $("#craft-btn").disabled = S.busy.has("craft") || !canCraft();
    $("#dice-play-btn").disabled = S.busy.has("dice");
    $("#wheel-play-btn").disabled = S.busy.has("wheel");
    $("#mines-start-btn").disabled = S.busy.has("mines");
    if (S.boot) {
      $("#promo-btn").disabled = S.busy.has("promo");
      renderMines();
      renderCases();
      renderTasks();
      renderPacks();
      renderPayouts();
      syncAdminBusy();
    }
  }

  // --- Modal ---
  function openModal(title, ...nodes) {
    $("#modal-title").textContent = title;
    const body = clear($("#modal-body"));
    body.append(...nodes);
    $("#modal").classList.remove("hidden");
    if (S.tg && S.tg.BackButton) S.tg.BackButton.show();
    haptic("light");
  }

  function closeModal() {
    $("#modal").classList.add("hidden");
    if (S.tg && S.tg.BackButton) S.tg.BackButton.hide();
  }

  // --- Copy / share ---
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = h("textarea", { value: text });
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.append(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      toast("Скопировано", "ok", 1600);
      haptic("light");
    } catch (_err) {
      toast("Не вышло скопировать — выдели текст вручную", "err");
    }
  }

  // --- Bootstrap & render root ---
  async function boot() {
    $("#boot-error").classList.add("hidden");
    if (S.tg) {
      try {
        S.tg.ready();
        S.tg.expand();
        if (typeof S.tg.setHeaderColor === "function") S.tg.setHeaderColor("#0b0d12");
        if (typeof S.tg.setBackgroundColor === "function") S.tg.setBackgroundColor("#0b0d12");
        if (S.tg.BackButton) S.tg.BackButton.onClick(closeModal);
        if (typeof S.tg.disableVerticalSwipes === "function") S.tg.disableVerticalSwipes();
      } catch (_err) {
        // Older WebView builds lack some 6.x+ helpers.
      }
    }
    try {
      S.config = await api("/api/config");
      const params = new URLSearchParams(location.search);
      const storedUid = params.get("dev_user") || localStorage.getItem("novadrop_dev_uid") || "900001";
      S.devUserId = /^\d{1,19}$/.test(storedUid) ? storedUid : "900001";
      localStorage.setItem("novadrop_dev_uid", S.devUserId);

      if (S.config.dev_auth && !(S.tg && S.tg.initData)) {
        const banner = $("#dev-banner");
        banner.classList.remove("hidden");
        clear(banner).append(
          `DEV-режим: браузерный вход как user ${S.devUserId}. `,
          h("button", {
            class: "btn btn-ghost btn-sm",
            type: "button",
            text: "Сменить тест-ID",
            onclick: () => {
              const next = window.prompt("Telegram user id для dev-входа:", S.devUserId);
              if (next && /^\d{1,19}$/.test(next.trim())) {
                localStorage.setItem("novadrop_dev_uid", next.trim());
                location.reload();
              }
            },
          }),
        );
      }
      await refreshBoot();
      startTimers();
    } catch (err) {
      $("#boot-error").classList.remove("hidden");
      $("#boot-error-text").textContent = err instanceof ApiError ? err.message : "Ошибка запуска мини-приложения.";
    }
  }

  async function refreshBoot({ quiet = false } = {}) {
    try {
      const data = await api("/api/bootstrap", { method: "POST", body: {} });
      S.boot = data;
      S.bootWallMs = Date.now();
      if (data.active_mines) {
        S.mines = data.active_mines;
      } else if (S.mines && S.mines.status === "active") {
        // Settled elsewhere (TTL sweep / other tab): load its final reveal by id instead of wiping the board.
        try {
          const m = await api(`/api/games/mines/state?round_id=${encodeURIComponent(S.mines.id)}`);
          S.mines = m.round;
          if (m.wallet) S.boot.wallet = m.wallet;
        } catch (_err) {
          S.mines = null;
        }
      }
      // Keep a locally finished Mines round on screen (revealed mines + result) until «Новый раунд».
      if (data.limits) {
        $$(".quick-bets").forEach((box) => {
          // Keep bet inputs inside server min/max hints.
          const input = document.getElementById(box.dataset.betFor);
          if (input) {
            input.min = String(data.limits.min_bet_sparks / 100);
            input.max = String(data.limits.max_bet_sparks / 100);
          }
        });
      }
      renderAll();
      return data;
    } catch (err) {
      if (!quiet) throw err;
      return null;
    }
  }

  function applyWallet(wallet) {
    if (!wallet || !S.boot) return;
    S.boot.wallet = wallet;
    $("#header-balance").textContent = (wallet.balance_sparks / 100).toLocaleString("ru-RU", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    renderUnlock();
    renderPayouts();
  }

  function renderAll() {
    const b = S.boot;
    if (!b) return;
    const op = isOperator();
    $("#admin-nav-btn").classList.toggle("hidden", !op);
    $("#bottom-nav").classList.toggle("has-admin", op);
    if (!op && S.view === "admin") {
      S.view = "cases";
      $$(".view").forEach((v) => v.classList.toggle("hidden", v.dataset.view !== "cases"));
      $$(".nav-btn").forEach((btn) => btn.classList.toggle("active", btn.dataset.nav === "cases"));
    }
    if (op) renderAdminShell();
    $("#brand-name").textContent = b.app_name || "NOVADROP";
    applyWallet(b.wallet);
    const block = $("#block-banner");
    if (b.user.is_blocked) {
      block.classList.remove("hidden");
      block.textContent = `Аккаунт ограничен оператором${b.user.block_reason ? `: ${b.user.block_reason}` : "."}`;
    } else {
      block.classList.add("hidden");
    }
    if (b.start_promo && !$("#promo-input").value) $("#promo-input").value = b.start_promo;

    const fair = b.fairness;
    $("#seed-chip-text").textContent = `seed #${fair.active.seed_id} · ${shortHash(fair.active.public_hash)}`;
    renderLiveDrops(b.live_drops || []);
    renderDaily();
    renderCases();
    renderInventory();
    renderRecentCases();
    renderMines();
    renderDiceControls();
    renderWheel();
    renderRecentRounds();
    renderUnlock();
    renderTasks();
    renderReferral();
    renderProfile();
    renderPacks();
    renderPayouts();
    renderFairness();
    renderLedger();
    syncBusyUI();
  }

  function renderLiveDrops(items) {
    const box = clear($("#live-drops"));
    if (!items.length) {
      box.append(h("span", { class: "muted small", text: "Первые заметные дропы появятся здесь (≥1.5× или epic+)" }));
      return;
    }
    for (const item of items) {
      box.append(
        h(
          "span",
          { class: `drop-chip ${item.rarity || ""}` },
          h("span", { class: "muted", text: item.player }),
          h("b", { text: item.label }),
          item.sparks ? h("span", { text: fmtSparks(item.sparks) }) : null,
        ),
      );
    }
  }

  // --- Daily case ---
  function renderDaily() {
    const d = S.boot.daily;
    $("#daily-streak").textContent = String(d.streak);
    const tier = d.tiers.find((t) => t.day === d.active_day) || d.tiers[0];
    $("#daily-title").textContent = `День ${d.active_day} · ${fmtSparks(tier.min_bonus_sparks)} – ${fmtSparks(tier.max_bonus_sparks)}`;
    const row = clear($("#streak-row"));
    for (const t of d.tiers) {
      const done = d.can_claim ? t.day < d.active_day : t.day <= d.active_day;
      const cls = `streak-day${done ? " done" : ""}${t.day === d.active_day ? " current" : ""}`;
      const label = t.day === 7 ? "7★" : `Д${t.day}`;
      row.append(
        h("div", { class: cls }, h("b", { text: label }), h("span", { text: `${(t.max_bonus_sparks / 100).toLocaleString("ru-RU")} ⭐` })),
      );
    }
    const hint = [];
    const itemPct = ((tier.item_chance_bps || 0) / 100).toLocaleString("ru-RU", { maximumFractionDigits: 2 });
    if (tier.item_id === "streak_shield") hint.push(`${itemPct}% на Щит серии`);
    if (tier.item_id === "nova_shard") hint.push(`${itemPct}% на Осколок Новы`);
    if (tier.cash_sparks > 0) {
      hint.push(
        d.cash_unlocked
          ? `+${fmtSparks(tier.cash_sparks)} без оборота`
          : `денежные ${fmtSparks(tier.cash_sparks)} открываются после ${fmtSparks(d.cash_unlock_wager_sparks)} оборота (иначе в бонус)`,
      );
    }
    $("#daily-hint").textContent = `Награда дня: ${fmtSparks(tier.min_bonus_sparks)}–${fmtSparks(tier.max_bonus_sparks)} (оборот 3×)${hint.length ? ` · ${hint.join(" · ")}` : ""}.`;

    const shieldNote = $("#daily-shield-note");
    if (d.shield_will_save) {
      shieldNote.classList.remove("hidden");
      shieldNote.textContent = "Щит серии спасёт пропущенный день: спишется 1 щит, серия продолжится.";
    } else if (d.shields > 0) {
      shieldNote.classList.remove("hidden");
      shieldNote.textContent = `Щитов серии: ${d.shields}. Срабатывает автоматически при пропуске ровно одного дня.`;
    } else {
      shieldNote.classList.add("hidden");
    }
    tickDailyButton();
  }

  function tickDailyButton() {
    if (!S.boot) return;
    const d = S.boot.daily;
    const btn = $("#daily-open-btn");
    if (d.can_claim) {
      const left = Math.max(0, Math.ceil((new Date(d.next_at).getTime() - serverNowMs()) / 1000));
      btn.textContent = `Открыть бесплатно · день ${d.active_day}`;
      if (left <= 0) {
        // Local midnight crossed while open: re-sync once so can_claim flips server-side.
        if (!S.busy.has("midnight")) locked("midnight", () => refreshBoot({ quiet: true }), { silentError: true });
      }
    } else {
      const left = Math.max(0, Math.ceil((new Date(d.next_at).getTime() - serverNowMs()) / 1000));
      btn.textContent = `Следующий через ${fmtHMS(left)}`;
    }
    btn.disabled = S.busy.has("daily") || !d.can_claim || S.boot.user.is_blocked;
  }

  async function openDaily() {
    await locked("daily", async () => {
      const data = await api("/api/cases/daily", { method: "POST", body: {}, idem: true });
      S.boot.daily = data.daily;
      S.boot.inventory = data.inventory;
      applyWallet(data.wallet);
      renderDaily();
      renderInventory();
      haptic("success");
      const rb = data.reward_breakdown || {};
      showDropModal("Ежедневный кейс", data.opening, [
        h("p", { class: "muted small", text: `Серия: ${data.daily.streak} дн. · бонус ${fmtSparks(rb.bonus_sparks || 0)}${rb.cash_sparks ? ` + ${fmtSparks(rb.cash_sparks)} на баланс` : ""}.` }),
        data.opening.shield_used ? h("p", { class: "small gold-text", text: "Сработал Щит серии — пропущенный день засчитан." }) : null,
      ]);
      await refreshBoot({ quiet: true });
    });
  }

  // --- Paid cases & inventory ---
  function svgEl(tag, attrs = {}, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== null && v !== undefined) node.setAttribute(k, String(v));
    }
    for (const child of children) if (child) node.append(child);
    return node;
  }

  function linearGrad(id, stops, vertical = false) {
    return svgEl(
      "linearGradient",
      vertical ? { id, x1: "0", y1: "0", x2: "0", y2: "1" } : { id, x1: "0", y1: "0", x2: "1", y2: "1" },
      ...stops.map(([offset, color, opacity]) =>
        svgEl("stop", { offset, "stop-color": color, "stop-opacity": opacity ?? null }),
      ),
    );
  }

  // Original NOVADROP capsule art (pure SVG DOM, no external assets).
  function caseArt(accent, variant) {
    const p = `ca-${variant}`;
    const svg = svgEl("svg", { viewBox: "0 0 160 132", "aria-hidden": "true" });
    svg.append(
      svgEl(
        "defs",
        {},
        linearGrad(`${p}-body`, [
          ["0%", "#f8fafc", 0.92],
          ["22%", accent, 1],
          ["100%", "#120f24", 1],
        ]),
        linearGrad(
          `${p}-lid`,
          [
            ["0%", "#ffffff", 0.95],
            ["45%", accent, 1],
            ["100%", "#1e1b4b", 1],
          ],
          true,
        ),
        linearGrad(
          `${p}-beam`,
          [
            ["0%", accent, 0],
            ["55%", accent, 0.32],
            ["100%", "#ffffff", 0.05],
          ],
          true,
        ),
        svgEl(
          "radialGradient",
          { id: `${p}-core`, cx: "40%", cy: "35%", r: "65%" },
          svgEl("stop", { offset: "0%", "stop-color": "#ffffff" }),
          svgEl("stop", { offset: "45%", "stop-color": accent }),
          svgEl("stop", { offset: "100%", "stop-color": accent, "stop-opacity": "0.1" }),
        ),
      ),
    );
    svg.append(
      svgEl("ellipse", { cx: "80", cy: "117", rx: "42", ry: "8", fill: "#000000", opacity: "0.42" }),
      svgEl("path", { d: "M80 4 L97 56 L80 114 L63 56 Z", fill: `url(#${p}-beam)` }),
      svgEl("circle", { cx: "38", cy: "30", r: "2", fill: accent, opacity: "0.8" }),
      svgEl("circle", { cx: "126", cy: "22", r: "2.4", fill: "#ffffff", opacity: "0.75" }),
      svgEl("circle", { cx: "132", cy: "78", r: "1.7", fill: accent }),
    );

    const g = svgEl("g", { class: "case-float" });
    if (variant === "spark") {
      g.append(
        svgEl("polygon", { points: "80,22 112,52 104,102 56,102 48,52", fill: `url(#${p}-body)`, stroke: accent, "stroke-width": "1.4" }),
        svgEl("polygon", { points: "80,22 112,52 48,52", fill: `url(#${p}-lid)`, stroke: "#e0f2fe", "stroke-opacity": "0.55" }),
        svgEl("polygon", { points: "48,52 80,62 112,52 104,102 56,102", fill: "#0b1220", opacity: "0.28" }),
        svgEl("polygon", { points: "80,56 91,74 80,94 69,74", fill: `url(#${p}-core)` }),
        svgEl("path", { d: "M58 55 L62 96", stroke: "#ffffff", "stroke-opacity": "0.35", "stroke-width": "2", "stroke-linecap": "round" }),
      );
    } else if (variant === "pulsar") {
      g.append(
        svgEl("ellipse", { cx: "80", cy: "70", rx: "44", ry: "15", fill: "none", stroke: accent, "stroke-opacity": "0.55", "stroke-width": "2", transform: "rotate(-18 80 70)" }),
        svgEl("polygon", { points: "52,42 80,28 108,42 108,92 80,108 52,92", fill: `url(#${p}-body)`, stroke: accent, "stroke-width": "1.5" }),
        svgEl("polygon", { points: "52,42 80,56 108,42 80,28", fill: `url(#${p}-lid)`, stroke: "#ede9fe", "stroke-opacity": "0.5" }),
        svgEl("polygon", { points: "52,42 80,56 80,108 52,92", fill: "#090d1a", opacity: "0.32" }),
        svgEl("rect", { x: "73", y: "52", width: "14", height: "50", rx: "3", fill: accent, opacity: "0.85" }),
        svgEl("circle", { cx: "80", cy: "74", r: "11", fill: `url(#${p}-core)`, stroke: "#ffffff", "stroke-opacity": "0.7" }),
      );
    } else {
      g.append(
        svgEl("path", { d: "M46 54 Q80 22 114 54 L110 64 L50 64 Z", fill: `url(#${p}-lid)`, stroke: "#fde68a", "stroke-opacity": "0.7", "stroke-width": "1.4" }),
        svgEl("rect", { x: "48", y: "62", width: "64", height: "44", rx: "10", fill: `url(#${p}-body)`, stroke: accent, "stroke-width": "1.5" }),
        svgEl("rect", { x: "72", y: "56", width: "16", height: "50", rx: "4", fill: "#facc15", opacity: "0.9" }),
        svgEl("path", { d: "M80 58 L84.5 72 L99 72 L87 81 L91 95 L80 86.5 L69 95 L73 81 L61 72 L75.5 72 Z", fill: `url(#${p}-core)`, stroke: "#fff7ed", "stroke-width": "1" }),
        svgEl("path", { d: "M55 68 H68 M92 68 H105", stroke: "#ffffff", "stroke-opacity": "0.4", "stroke-width": "2", "stroke-linecap": "round" }),
      );
    }
    svg.append(g);
    return svg;
  }

  function renderCases() {
    const grid = clear($("#case-grid"));
    for (const c of S.boot.cases) {
      const hasToken = c.tokens_available > 0;
      const affordable = hasToken || S.boot.wallet.balance_sparks >= c.price_sparks;
      const parts = String(c.subtitle || "").split("·").map((s) => s.trim()).filter(Boolean);
      const cap = parts.length > 1 ? parts[parts.length - 1] : "";
      const lead = parts.length > 1 ? parts.slice(0, -1).join(" · ") : c.subtitle;
      const card = h(
        "article",
        { class: `case-card case-${c.id}` },
        h(
          "div",
          { class: "case-top" },
          cap ? h("span", { class: "case-cap", text: cap }) : h("span"),
          hasToken ? h("span", { class: "case-key", text: `⚿ ${c.tokens_available}` }) : null,
        ),
        h("div", { class: "case-art" }, caseArt(c.accent, c.id)),
        h("div", { class: "case-title", text: c.title }),
        h("div", { class: "case-sub", text: lead }),
        h(
          "div",
          { class: "case-actions" },
          h(
            "button",
            {
              class: `btn case-open ${hasToken ? "btn-gold" : "btn-primary"}`,
              type: "button",
              disabled: S.busy.has(`case:${c.id}`) || S.boot.user.is_blocked || !affordable,
              title: !affordable ? "Недостаточно искр — пополни баланс в Профиле" : "",
              onclick: () => openCase(c),
            },
            hasToken ? "За ключ" : fmtSparks(c.price_sparks),
          ),
          h("button", {
            class: "btn btn-ghost case-odds",
            type: "button",
            text: "%",
            title: `Шансы дропа «${c.title}»`,
            "aria-label": `Шансы дропа ${c.title}`,
            onclick: () => showCaseOdds(c),
          }),
        ),
      );
      card.style.setProperty("--case-accent", c.accent);
      card.style.setProperty("--case-glow", `${c.accent}40`);
      grid.append(card);
    }
  }

  function showCaseOdds(c) {
    const nodes = [
      h("p", { class: "muted small", text: `${c.subtitle}. Цена: ${fmtSparks(c.price_sparks)}. Сумма весов — ровно 10 000.` }),
    ];
    for (const d of [...c.drops].sort((a, b) => b.sparks - a.sparks || b.weight - a.weight)) {
      nodes.push(
        h(
          "div",
          { class: "odds-row" },
          h("span", { text: d.title }),
          h("span", { class: "mono", text: `${(d.chance_bps / 100).toFixed(2)}%` }),
        ),
      );
    }
    openModal(`Кейс «${c.title}» — таблица дропа`, ...nodes);
  }

  async function openCase(c) {
    await locked(`case:${c.id}`, async () => {
      const data = await api("/api/cases/open", { method: "POST", body: { case_id: c.id }, idem: true });
      applyWallet(data.wallet);
      S.boot.inventory = data.inventory;
      const idx = S.boot.cases.findIndex((x) => x.id === c.id);
      if (idx >= 0) S.boot.cases[idx] = data.case;
      haptic(data.opening.drop.rarity === "legendary" ? "success" : "medium");
      showDropModal(`Кейс «${c.title}»`, data.opening, [
        data.used_token ? h("p", { class: "small gold-text", text: "Использован ключ «Супернова» — баланс не списан." }) : null,
      ]);
      await refreshBoot({ quiet: true });
    });
  }

  function showDropModal(title, opening, extra = []) {
    const drop = opening.drop;
    const amount = drop.sparks > 0 ? fmtSparks(drop.sparks) : drop.title;
    const fairLine = `seed #${opening.server_seed_id} · nonce ${opening.nonce} · ${shortHash(opening.public_hash)}`;
    openModal(
      title,
      h(
        "div",
        { class: `reveal-box ${drop.rarity || "common"}` },
        dropOrb(drop.rarity),
        h("div", { class: "eyebrow", text: (drop.rarity || "drop").toUpperCase() }),
        h("div", { class: "reveal-amount", text: amount }),
        drop.sparks > 0 && drop.title !== amount ? h("div", { class: "reveal-title", text: drop.title }) : null,
        drop.item_id ? h("div", { class: "small", text: `В инвентарь: ${drop.title} ×${drop.item_qty}` }) : null,
        opening.price_sparks > 0 && drop.sparks > 0
          ? h("div", {
              class: `reveal-net ${drop.sparks >= opening.price_sparks ? "pos" : "neg"}`,
              text: `${fmtSparks(drop.sparks - opening.price_sparks, { sign: true })} к цене открытия`,
            })
          : null,
      ),
      ...extra,
      h("div", { class: "list-sub", text: `ID: ${opening.id}` }),
      h("div", { class: "list-sub", text: fairLine }),
      h(
        "div",
        { class: "row-gap" },
        h("button", {
          class: "btn btn-secondary grow",
          type: "button",
          text: "Проверить после ротации",
          onclick: () => runVerify("case", opening.id),
        }),
        h("button", { class: "btn btn-primary grow", type: "button", text: "Готово", onclick: closeModal }),
      ),
    );
  }

  function canCraft() {
    if (!S.boot || S.boot.user.is_blocked) return false;
    const shards = S.boot.inventory.find((i) => i.item_id === "nova_shard");
    const need = S.boot.limits ? S.boot.limits.shards_per_token : 5;
    return Boolean(shards && shards.qty >= need);
  }

  function renderInventory() {
    const list = clear($("#inventory-list"));
    const need = S.boot.limits ? S.boot.limits.shards_per_token : 5;
    for (const item of S.boot.inventory) {
      list.append(
        h(
          "div",
          { class: "inv-row" },
          h("div", {}, h("div", { text: item.title }), h("small", { text: item.description })),
          h("span", { class: "inv-qty", text: item.craft_target ? `${item.qty} / ${need}` : `×${item.qty}` }),
        ),
      );
    }
    $("#craft-btn").textContent = `Ключ за ${need} осколков`;
    $("#craft-btn").disabled = S.busy.has("craft") || !canCraft();
  }

  async function craftKey() {
    await locked("craft", async () => {
      const data = await api("/api/inventory/craft", { method: "POST", body: {}, idem: true });
      S.boot.inventory = data.inventory;
      S.boot.cases = data.cases;
      S.boot.daily = data.daily;
      applyWallet(data.wallet);
      renderCases();
      renderInventory();
      renderDaily();
      toast("Ключ «Супернова» собран — кейс откроется без списания", "ok");
      haptic("success");
    });
  }

  function renderRecentCases() {
    const box = clear($("#recent-cases"));
    const items = S.boot.recent.cases || [];
    if (!items.length) {
      box.append(h("div", { class: "empty-note", text: "Открытий пока нет — начни с бесплатного ежедневного кейса." }));
      return;
    }
    for (const op of items) {
      box.append(
        h(
          "button",
          { class: "list-row", type: "button", onclick: () => showDropModal(`Открытие ${shortId(op.id)}`, op) },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${op.case_id === "daily" ? "Ежедневный" : op.case_id} → ${op.drop.title}` }),
            h("div", { class: "list-sub", text: `${fmtTime(op.created_at)} · ${op.source} · #${shortId(op.id)}` }),
          ),
          h("div", { class: `list-right ${op.drop.sparks > op.price_sparks ? "pos" : ""}`, text: op.drop.sparks ? fmtSparks(op.drop.sparks, { sign: true }) : "предмет" }),
        ),
      );
    }
  }

  function dropOrb(rarity) {
    const palette = {
      common: ["#e2e8f0", "#64748b"],
      rare: ["#bae6fd", "#0284c7"],
      epic: ["#e9d5ff", "#7c3aed"],
      legendary: ["#fef08a", "#f59e0b"],
      item: ["#a7f3d0", "#10b981"],
    };
    const [light, deep] = palette[rarity] || palette.common;
    const id = `orb-${rarity || "common"}`;
    return svgEl(
      "svg",
      { class: "drop-orb", viewBox: "0 0 120 96", "aria-hidden": "true" },
      svgEl(
        "defs",
        {},
        svgEl(
          "radialGradient",
          { id, cx: "38%", cy: "32%", r: "68%" },
          svgEl("stop", { offset: "0%", "stop-color": "#ffffff" }),
          svgEl("stop", { offset: "38%", "stop-color": light }),
          svgEl("stop", { offset: "100%", "stop-color": deep }),
        ),
      ),
      svgEl("ellipse", { cx: "60", cy: "86", rx: "26", ry: "5", fill: deep, opacity: "0.35" }),
      svgEl("path", { d: "M60 4 L66 30 L60 76 L54 30 Z", fill: light, opacity: "0.35" }),
      svgEl("path", { d: "M18 48 L44 43 L102 53 L76 53 Z", fill: light, opacity: "0.3" }),
      svgEl("polygon", { points: "60,18 84,46 60,78 36,46", fill: `url(#${id})`, stroke: light, "stroke-width": "1.5" }),
      svgEl("polyline", { points: "36,46 84,46 60,78 60,18", fill: "none", stroke: "#ffffff", "stroke-opacity": "0.5" }),
    );
  }

  // --- Mines ---
  function mineIcon(kind) {
    if (kind === "gem") {
      return svgEl(
        "svg",
        { class: "tile-ico", viewBox: "0 0 40 40", "aria-hidden": "true" },
        svgEl(
          "defs",
          {},
          linearGrad("mine-gem-g", [
            ["0%", "#d1fae5"],
            ["45%", "#34d399"],
            ["100%", "#059669"],
          ]),
        ),
        svgEl("polygon", { points: "20,4 34,17 20,36 6,17", fill: "url(#mine-gem-g)", stroke: "#ecfdf5", "stroke-width": "1.2" }),
        svgEl("polyline", { points: "6,17 34,17 20,36 20,4", fill: "none", stroke: "#ffffff", "stroke-opacity": "0.55", "stroke-width": "1" }),
        svgEl("polygon", { points: "20,4 27,17 13,17", fill: "#ffffff", opacity: "0.35" }),
      );
    }
    return svgEl(
      "svg",
      { class: "tile-ico", viewBox: "0 0 40 40", "aria-hidden": "true" },
      svgEl(
        "defs",
        {},
        svgEl(
          "radialGradient",
          { id: "mine-bomb-g", cx: "36%", cy: "32%", r: "68%" },
          svgEl("stop", { offset: "0%", "stop-color": "#fecdd3" }),
          svgEl("stop", { offset: "42%", "stop-color": "#f43f5e" }),
          svgEl("stop", { offset: "100%", "stop-color": "#881337" }),
        ),
      ),
      svgEl("path", {
        d: "M20 2 L23 11 L31 6 L29 15 L38 18 L30 22 L35 31 L25 29 L20 38 L15 29 L5 31 L10 22 L2 18 L11 15 L9 6 L17 11 Z",
        fill: "#fb7185",
        opacity: "0.85",
      }),
      svgEl("circle", { cx: "20", cy: "20", r: "9.5", fill: "url(#mine-bomb-g)", stroke: "#ffe4e6", "stroke-width": "1" }),
      svgEl("circle", { cx: "17", cy: "17", r: "2.4", fill: "#ffffff", opacity: "0.7" }),
    );
  }

  function initMinesGrid() {
    const grid = clear($("#mines-grid"));
    for (let i = 0; i < 25; i += 1) {
      grid.append(
        h("button", {
          class: "tile",
          type: "button",
          dataset: { tile: String(i) },
          "aria-label": `Клетка ${i + 1}`,
          onclick: () => revealTile(i),
        }),
      );
    }
  }

  function renderMines() {
    if (!S.boot) return;
    const rnd = S.mines;
    const active = Boolean(rnd && rnd.status === "active");
    if (active && rnd.mines && Number.isInteger(rnd.mines.mines_count)) S.minesCount = rnd.mines.mines_count;
    $("#mines-bet").disabled = active;
    $$("#mines-count-seg .seg-btn").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.minesCount) === S.minesCount);
      b.disabled = active;
    });

    const startBtn = $("#mines-start-btn");
    const cashBtn = $("#mines-cashout-btn");
    startBtn.classList.toggle("hidden", active);
    cashBtn.classList.toggle("hidden", !active);
    startBtn.disabled = S.busy.has("mines") || S.boot.user.is_blocked;
    startBtn.textContent = rnd && !active && rnd.status !== undefined ? "Новый раунд" : "Начать раунд";

    const m = rnd ? rnd.mines : null;
    $("#mines-cur-mult").textContent = m && m.safe_picks ? fmtX(m.current_mult_bps) : "—";
    $("#mines-next-mult").textContent = active && m ? fmtX(m.next_mult_bps) : "—";
    $("#mines-cur-pay").textContent = m && m.safe_picks ? fmtSparks(m.current_payout_sparks) : "—";
    if (active && m) {
      cashBtn.textContent = m.can_cashout ? `Забрать ${fmtSparks(m.current_payout_sparks)}` : "Открой клетку";
      cashBtn.disabled = !m.can_cashout || S.busy.has("mines");
    }

    const safeList = m ? m.revealed_safe || [] : [];
    const safeSet = new Set(safeList);
    const seen = S.minesSeen;
    const sameRound = Boolean(rnd && seen.id === rnd.id);
    const prevSafe = new Set(sameRound ? seen.safe : safeList);
    const freshPick = sameRound ? safeList.find((idx) => !prevSafe.has(idx)) : null;
    const keepPop = sameRound && Date.now() - (seen.popAt || 0) < 520 ? seen.popIdx : null;
    const popIdx = freshPick !== null && freshPick !== undefined ? freshPick : keepPop;
    S.minesSeen = {
      id: rnd ? rnd.id : null,
      safe: [...safeList],
      popIdx,
      popAt: freshPick !== null && freshPick !== undefined ? Date.now() : seen.popAt || 0,
    };

    const minesSet = new Set(m && Array.isArray(m.mines) ? m.mines : []);
    const finished = Boolean(rnd && !active);
    const boardEl = $("#mines-grid");
    boardEl.classList.toggle("is-active", active);
    boardEl.classList.toggle("is-busted", Boolean(finished && rnd.status === "busted"));
    $$("#mines-grid .tile").forEach((tile) => {
      const idx = Number(tile.dataset.tile);
      const isSafe = safeSet.has(idx);
      const isMine = finished && minesSet.has(idx);
      const isBusted = Boolean(finished && m && m.busted_tile === idx);
      tile.className = "tile";
      clear(tile);
      if (isSafe) {
        tile.classList.add("safe");
        if (popIdx === idx) tile.classList.add("pop");
        tile.append(mineIcon("gem"));
      } else if (isMine) {
        tile.classList.add(isBusted ? "bomb" : "mine-shown");
        tile.append(mineIcon("mine"));
      } else if (finished) {
        tile.classList.add("dim");
      }
      tile.disabled = !active || isSafe || S.busy.has("mines") || S.boot.user.is_blocked;
    });

    const status = $("#mines-status");
    if (!rnd) {
      status.textContent = "Ставка от 1 ⭐ · TTL партии задаёт сервер · простой с ≥1 кристаллом кэшаутится автоматически.";
    } else if (active) {
      const left = Math.max(0, Math.ceil((new Date(m.expires_at).getTime() - serverNowMs()) / 1000));
      status.textContent = `Раунд #${shortId(rnd.id)} · кристаллов ${m.safe_picks}/${m.max_safe_picks} · мин ${m.mines_count} · авто-кэшаут через ${fmtHMS(left)} · nonce ${rnd.nonce}`;
      if (left <= 0 && !S.busy.has("mines") && !S.busy.has("mines-sync")) {
        locked("mines-sync", syncMinesState, { silentError: true });
      }
    } else {
      const map = {
        cashed: `Забрано ${fmtSparks(rnd.payout_sparks)} (${fmtX(rnd.mult_bps)})`,
        expired_cashout: `Авто-кэшаут по таймеру: ${fmtSparks(rnd.payout_sparks)} (${fmtX(rnd.mult_bps)})`,
        busted: `Мина на клетке ${m.busted_tile + 1} · ставка ${fmtSparks(rnd.bet_sparks)} сгорела`,
        expired_bust: "Время вышло без открытых кристаллов — ставка сгорела",
      };
      status.textContent = `${map[rnd.status] || rnd.status} · #${shortId(rnd.id)} · нажми раунд в истории для проверки`;
    }
  }

  async function syncMinesState() {
    const data = await api("/api/games/mines/state");
    S.mines = data.round;
    if (S.boot) S.boot.active_mines = data.round;
    applyWallet(data.wallet);
    renderMines();
    if (S.mines && S.mines.status !== "active") await refreshBoot({ quiet: true });
  }

  async function startMines() {
    const limits = S.boot.limits;
    const bet = parseStarsToSparks($("#mines-bet").value, limits);
    if (bet === null) {
      toast(`Ставка: ${fmtSparks(limits.min_bet_sparks)} – ${fmtSparks(limits.max_bet_sparks)}, шаг 0.01 ⭐`, "err");
      return;
    }
    await locked("mines", async () => {
      try {
        const data = await api("/api/games/mines/start", {
          method: "POST",
          body: { bet_sparks: bet, mines_count: S.minesCount },
          idem: true,
        });
        S.mines = data.round;
        applyWallet(data.wallet);
        haptic("medium");
        renderMines();
      } catch (err) {
        if (err instanceof ApiError && err.code === "MINES_ALREADY_ACTIVE") {
          await syncMinesState();
          toast("Продолжаем активную партию Mines", "info");
          return;
        }
        throw err;
      }
    });
  }

  async function revealTile(tile) {
    if (!S.mines || S.mines.status !== "active") return;
    await locked("mines", async () => {
      const data = await api("/api/games/mines/reveal", {
        method: "POST",
        body: { round_id: S.mines.id, tile },
      });
      S.mines = data.round;
      applyWallet(data.wallet);
      renderMines();
      if (data.round.status === "active") haptic("light");
      else if (data.round.status === "busted") {
        haptic("error");
        toast("Мина. Расклад вскрыт — раунд можно проверить после ротации seed.", "err", 2400);
      } else {
        haptic("success");
        toast(`Выплата: ${fmtSparks(data.round.payout_sparks)}`, "ok");
      }
      if (data.round.status !== "active") await refreshBoot({ quiet: true });
    });
  }

  async function cashoutMines() {
    if (!S.mines) return;
    await locked("mines", async () => {
      const data = await api("/api/games/mines/cashout", {
        method: "POST",
        body: { round_id: S.mines.id },
        idem: true,
      });
      S.mines = data.round;
      applyWallet(data.wallet);
      renderMines();
      haptic("success");
      toast(`Кэшаут: ${fmtSparks(data.round.payout_sparks)} (${fmtX(data.round.mult_bps)})`, "ok");
      await refreshBoot({ quiet: true });
    });
  }

  // --- Dice (Comet) ---
  function diceQuote(chance) {
    const edge = S.boot ? S.boot.limits.house_edge_bps : 300;
    return Math.floor((100 * (10000 - edge)) / chance);
  }

  function renderDiceControls() {
    if (!S.boot) return;
    const limits = S.boot.limits.dice;
    const chance = Math.max(limits.min_chance, Math.min(limits.max_chance, S.diceChance));
    S.diceChance = chance;
    if (document.activeElement !== $("#dice-chance-num")) $("#dice-chance-num").value = String(chance);
    $("#dice-chance-range").value = String(chance);
    $$("#dice-dir-seg .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.diceDir === S.diceDir));
    const mult = diceQuote(chance);
    const bet = parseStarsToSparks($("#dice-bet").value, S.boot.limits);
    $("#dice-cond").textContent = S.diceDir === "under" ? `roll < ${chance}` : `roll ≥ ${100 - chance}`;
    $("#dice-mult").textContent = fmtX(mult);
    $("#dice-pay").textContent = bet !== null ? fmtSparks(Math.floor((bet * mult) / 10000)) : "—";

    const lose = $("#dice-zone-lose");
    const win = $("#dice-zone-win");
    if (S.diceDir === "under") {
      win.style.left = "0%";
      win.style.right = "auto";
      win.style.width = `${chance}%`;
      win.style.borderRadius = "999px 0 0 999px";
      lose.style.left = `${chance}%`;
      lose.style.right = "auto";
      lose.style.width = `${100 - chance}%`;
      lose.style.borderRadius = "0 999px 999px 0";
    } else {
      lose.style.left = "0%";
      lose.style.right = "auto";
      lose.style.width = `${100 - chance}%`;
      lose.style.borderRadius = "999px 0 0 999px";
      win.style.left = `${100 - chance}%`;
      win.style.right = "auto";
      win.style.width = `${chance}%`;
      win.style.borderRadius = "0 999px 999px 0";
    }
    const chips = clear($("#dice-history"));
    for (const r of S.diceRolls.slice(0, 12)) {
      chips.append(h("span", { class: `roll-chip ${r.won ? "win" : "lose"}`, text: String(r.roll) }));
    }
  }

  async function playDice() {
    const limits = S.boot.limits;
    const bet = parseStarsToSparks($("#dice-bet").value, limits);
    if (bet === null) {
      toast(`Ставка: ${fmtSparks(limits.min_bet_sparks)} – ${fmtSparks(limits.max_bet_sparks)}`, "err");
      return;
    }
    await locked("dice", async () => {
      const data = await api("/api/games/dice", {
        method: "POST",
        body: { bet_sparks: bet, chance: S.diceChance, direction: S.diceDir },
        idem: true,
      });
      const res = data.round.result;
      applyWallet(data.wallet);
      animateDiceRoll(res.roll, res.won, data.round);
      S.diceRolls.unshift({ roll: res.roll, won: res.won });
      S.diceRolls = S.diceRolls.slice(0, 14);
      renderDiceControls();
      haptic(res.won ? "success" : "light");
      await refreshBoot({ quiet: true });
    });
  }

  function animateDiceRoll(target, won, round) {
    const out = $("#dice-roll");
    const label = $("#dice-outcome");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    out.className = `dice-roll ${won ? "pos" : "neg"}`;
    if (reduced) {
      out.textContent = String(target);
    } else {
      const start = performance.now();
      const step = (now) => {
        const t = Math.min(1, (now - start) / 320);
        out.textContent = t >= 1 ? String(target) : String(Math.floor(Math.random() * 100));
        if (t < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
    $("#dice-marker").style.left = `${target}%`;
    const net = round.payout_sparks - round.bet_sparks;
    label.textContent = won
      ? `Выигрыш ${fmtSparks(round.payout_sparks)} (${fmtSparks(net, { sign: true })}) · ${fmtX(round.mult_bps)} · #${shortId(round.id)}`
      : `Мимо условия · −${fmtSparks(round.bet_sparks)} · #${shortId(round.id)}`;
  }

  // --- Wheel (Orbit) ---
  function polar(cx, cy, r, angleDeg) {
    const rad = ((angleDeg - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
  }

  function annularSector(cx, cy, rOuter, rInner, startDeg, endDeg) {
    const [x1, y1] = polar(cx, cy, rOuter, startDeg);
    const [x2, y2] = polar(cx, cy, rOuter, endDeg);
    const [x3, y3] = polar(cx, cy, rInner, endDeg);
    const [x4, y4] = polar(cx, cy, rInner, startDeg);
    const large = endDeg - startDeg > 180 ? 1 : 0;
    return [
      `M ${x1.toFixed(3)} ${y1.toFixed(3)}`,
      `A ${rOuter} ${rOuter} 0 ${large} 1 ${x2.toFixed(3)} ${y2.toFixed(3)}`,
      `L ${x3.toFixed(3)} ${y3.toFixed(3)}`,
      `A ${rInner} ${rInner} 0 ${large} 0 ${x4.toFixed(3)} ${y4.toFixed(3)}`,
      "Z",
    ].join(" ");
  }

  const WHEEL_COLORS = ["#232b3d", "#0ea5e9", "#8b5cf6", "#f59e0b"];

  function renderWheel() {
    if (!S.boot) return;
    const modes = S.boot.limits.wheel;
    const mode = modes[S.wheelMode];
    $$("#wheel-mode-seg .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.wheelMode === S.wheelMode));
    $("#wheel-rtp").textContent = `RTP ${(mode.rtp_bps / 100).toFixed(2)}%`;

    const svg = clear($("#wheel-svg"));
    let acc = 0;
    mode.segments.forEach((seg, idx) => {
      const start = (acc / 10000) * 360;
      acc += seg.weight;
      const end = (acc / 10000) * 360;
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("d", annularSector(100, 100, 96, 38, start + 0.35, end - 0.35));
      path.setAttribute("fill", WHEEL_COLORS[idx % WHEEL_COLORS.length]);
      path.setAttribute("stroke", "#0b1120");
      path.setAttribute("stroke-width", "0.8");
      svg.append(path);
      const mid = (start + end) / 2;
      const [tx, ty] = polar(100, 100, 68, mid);
      const text = document.createElementNS(SVG_NS, "text");
      text.setAttribute("x", tx.toFixed(2));
      text.setAttribute("y", (ty + 3.5).toFixed(2));
      text.setAttribute("text-anchor", "middle");
      text.setAttribute("font-size", seg.weight < 500 ? "8.5" : "10.5");
      text.setAttribute("font-weight", "800");
      text.setAttribute("fill", seg.mult_bps === 0 ? "#cbd5e1" : "#f8fafc");
      text.textContent = seg.mult_bps === 0 ? "0×" : `×${(seg.mult_bps / 10000).toFixed(seg.mult_bps % 1000 === 0 ? 1 : 2)}`;
      svg.append(text);
    });

    const summary = clear($("#wheel-seg-summary"));
    for (const seg of mode.segments) {
      summary.append(
        h(
          "div",
          {},
          h("small", { text: `${(seg.weight / 100).toFixed(seg.weight % 100 === 0 ? 0 : 1)}% исходов` }),
          h("strong", { text: seg.mult_bps === 0 ? "0×" : fmtX(seg.mult_bps) }),
        ),
      );
    }
  }

  async function playWheel() {
    const limits = S.boot.limits;
    const bet = parseStarsToSparks($("#wheel-bet").value, limits);
    if (bet === null) {
      toast(`Ставка: ${fmtSparks(limits.min_bet_sparks)} – ${fmtSparks(limits.max_bet_sparks)}`, "err");
      return;
    }
    await locked("wheel", async () => {
      const data = await api("/api/games/wheel", {
        method: "POST",
        body: { bet_sparks: bet, mode: S.wheelMode },
        idem: true,
      });
      const res = data.round.result;
      applyWallet(data.wallet);
      haptic("medium");
      $("#wheel-result").textContent = "Орбита разгоняется…";
      $("#wheel-hub").textContent = "…";
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      // Land at the midpoint of the winning weight bucket (pointer sits at 0deg / top),
      // not on a sector boundary: roll is in [bucketStart, bucketEnd) out of 10000.
      const segs = S.boot.limits.wheel[S.wheelMode].segments;
      let cum = 0;
      let midWeight = res.roll;
      for (const seg of segs) {
        if (res.roll < cum + seg.weight) {
          midWeight = cum + seg.weight / 2;
          break;
        }
        cum += seg.weight;
      }
      const outcomeDeg = (midWeight / 10000) * 360;
      const targetMod = (360 - (outcomeDeg % 360)) % 360;
      const minTarget = S.wheelAngle + (reduced ? 0 : 360 * 4);
      const turns = Math.max(0, Math.ceil((minTarget - targetMod) / 360));
      S.wheelAngle = turns * 360 + targetMod;
      const disc = $("#wheel-disc");
      disc.style.transform = `rotate(${S.wheelAngle}deg)`;
      await new Promise((resolve) => window.setTimeout(resolve, reduced ? 40 : 2280));
      const net = data.round.payout_sparks - data.round.bet_sparks;
      $("#wheel-hub").textContent = res.mult_bps ? fmtX(res.mult_bps) : "0×";
      $("#wheel-result").textContent =
        data.round.payout_sparks > 0
          ? `Выплата ${fmtSparks(data.round.payout_sparks)} (${fmtSparks(net, { sign: true })}) · roll ${res.roll}`
          : `Пустой сектор · roll ${res.roll}`;
      $("#wheel-result").className = `wheel-result ${net > 0 ? "pos" : net < 0 ? "neg" : ""}`;
      haptic(net > 0 ? "success" : "light");
      await refreshBoot({ quiet: true });
    });
  }

  // --- Recent rounds & details ---
  const GAME_NAMES = { dice: "Комета", wheel: "Орбита", mines: "Mines" };

  function renderRecentRounds() {
    const box = clear($("#recent-rounds"));
    const items = S.boot.recent.rounds || [];
    if (!items.length) {
      box.append(h("div", { class: "empty-note", text: "Завершённых раундов пока нет." }));
      return;
    }
    for (const rnd of items) {
      const net = rnd.payout_sparks - rnd.bet_sparks;
      const sub =
        rnd.game === "dice"
          ? `roll ${rnd.result.roll} · шанс ${rnd.params.chance}%`
          : rnd.game === "wheel"
            ? `${rnd.params.mode} · roll ${rnd.result.roll}`
            : `мин ${rnd.params.mines_count} · кристаллов ${rnd.mines ? rnd.mines.safe_picks : 0}`;
      box.append(
        h(
          "button",
          { class: "list-row", type: "button", onclick: () => showRoundDetails(rnd) },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${GAME_NAMES[rnd.game] || rnd.game} · ставка ${fmtSparks(rnd.bet_sparks)}` }),
            h("div", { class: "list-sub", text: `${sub} · ${fmtTime(rnd.created_at)} · #${shortId(rnd.id)}` }),
          ),
          h(
            "div",
            { class: `list-right ${net > 0 ? "pos" : net < 0 ? "neg" : ""}` },
            h("div", { text: fmtSparks(net, { sign: true }) }),
            h("div", { class: "list-sub", text: fmtX(rnd.mult_bps) }),
          ),
        ),
      );
    }
  }

  function showRoundDetails(rnd) {
    const net = rnd.payout_sparks - rnd.bet_sparks;
    const lines = [
      `Игра: ${GAME_NAMES[rnd.game] || rnd.game} · статус: ${rnd.status}`,
      `Ставка: ${fmtSparks(rnd.bet_sparks)} · выплата: ${fmtSparks(rnd.payout_sparks)} (${fmtSparks(net, { sign: true })})`,
      `Seed #${rnd.server_seed_id} · client: ${rnd.client_seed} · nonce: ${rnd.nonce}`,
    ];
    if (rnd.public_hash) lines.push(`Commitment: ${rnd.public_hash}`);
    openModal(
      `Раунд #${shortId(rnd.id)}`,
      ...lines.map((line) => h("p", { class: "small", text: line })),
      h("pre", { class: "verify-out", text: JSON.stringify({ params: rnd.params, result: rnd.result, mines: rnd.mines }, null, 2) }),
      h(
        "div",
        { class: "row-gap" },
        h("button", {
          class: "btn btn-secondary grow",
          type: "button",
          text: "Проверить HMAC",
          onclick: () => runVerify("round", rnd.id),
        }),
        h("button", { class: "btn btn-ghost grow", type: "button", text: "Закрыть", onclick: closeModal }),
      ),
    );
  }

  // --- Bonus: unlock, tasks, promo, referral ---
  function renderUnlock() {
    if (!S.boot) return;
    const w = S.boot.wallet;
    if (w.wager_remaining_sparks === 0) S.maxWagerSeen = 0;
    else S.maxWagerSeen = Math.max(S.maxWagerSeen, w.wager_remaining_sparks);
    const tag = $("#unlock-tag");
    const fill = $("#unlock-fill");
    if (w.debt_sparks > 0) {
      tag.className = "tag bad";
      tag.textContent = `удержание ${fmtSparks(w.debt_sparks)}`;
      fill.style.width = "100%";
    } else if (w.wager_remaining_sparks > 0) {
      const pct = S.maxWagerSeen > 0 ? Math.max(6, Math.min(96, 100 * (1 - w.wager_remaining_sparks / S.maxWagerSeen))) : 10;
      tag.className = "tag warn";
      tag.textContent = `осталось ${fmtSparks(w.wager_remaining_sparks)}`;
      fill.style.width = `${pct}%`;
    } else {
      tag.className = "tag ok";
      tag.textContent = "выплаты открыты";
      fill.style.width = "100%";
    }
  }

  function renderTasks() {
    const box = clear($("#task-list"));
    for (const t of S.boot.tasks) {
      const pct = Math.min(100, Math.round((t.progress / Math.max(1, t.target)) * 100));
      const actions = h("div", { class: "task-actions" });
      if (t.needs_channel && t.channel_url && !t.claimed) {
        actions.append(
          h("button", {
            class: "btn btn-ghost btn-sm",
            type: "button",
            text: "Канал",
            onclick: () => openExternal(t.channel_url, true),
          }),
        );
      }
      actions.append(
        h("button", {
          class: `btn btn-sm ${t.can_claim ? "btn-primary" : "btn-ghost"}`,
          type: "button",
          text: t.claimed ? "Получено" : S.busy.has(`task:${t.id}`) ? "Проверка…" : `+${fmtSparks(t.reward_sparks)}`,
          disabled: t.claimed || !t.can_claim || S.busy.has(`task:${t.id}`) || S.boot.user.is_blocked,
          onclick: () => claimTask(t),
        }),
      );
      box.append(
        h(
          "article",
          { class: "task-card" },
          h(
            "div",
            { class: "task-top" },
            h(
              "div",
              { class: "grow" },
              h("div", { class: "list-title", text: t.title }),
              h("div", { class: "list-sub", text: `${t.description} ${t.period === "daily" ? "· обновляется ежедневно" : "· одноразовое"}` }),
            ),
            actions,
          ),
          h("div", { class: "progress-bar" }, (() => {
            const fill = h("div", { class: "progress-fill" });
            fill.style.width = `${t.claimed ? 100 : t.needs_channel ? (t.claimed ? 100 : 0) : pct}%`;
            return fill;
          })()),
          h("div", { class: "muted small", text: t.needs_channel ? (t.progress >= 1 ? "Подписка подтверждена" : "Проверка через Bot API getChatMember") : `Прогресс: ${t.progress} / ${t.target}` }),
        ),
      );
    }
    if (!S.boot.tasks.length) box.append(h("div", { class: "empty-note", text: "Активных заданий нет." }));
  }

  async function claimTask(t) {
    await locked(`task:${t.id}`, async () => {
      const data = await api("/api/tasks/claim", { method: "POST", body: { task_id: t.id }, idem: true });
      S.boot.tasks = data.tasks;
      applyWallet(data.wallet);
      renderTasks();
      toast(`Задание выполнено: +${fmtSparks(data.reward_sparks)}`, "ok");
      haptic("success");
      await refreshBoot({ quiet: true });
    });
  }

  function openExternal(url, telegramOnly = false) {
    if (S.tg) {
      if (telegramOnly && url.startsWith("https://t.me/") && typeof S.tg.openTelegramLink === "function") {
        S.tg.openTelegramLink(url);
        return;
      }
      if (typeof S.tg.openLink === "function") {
        S.tg.openLink(url);
        return;
      }
    }
    window.open(url, "_blank", "noopener,noreferrer");
  }

  function renderReferral() {
    const r = S.boot.user.referral;
    $("#ref-count").textContent = fmtInt(r.count);
    $("#ref-active").textContent = fmtInt(r.activated);
    $("#ref-earned").textContent = fmtSparks(r.earned_sparks);
    $("#ref-link").textContent = r.link || `Код: /start ${r.code} (ссылка появится после подключения BOT_TOKEN / getMe)`;
  }

  async function redeemPromo(evt) {
    evt.preventDefault();
    const code = $("#promo-input").value.trim().toUpperCase();
    if (!/^[A-Z0-9]{4,24}$/.test(code)) {
      toast("Промокод: 4–24 латинских символа или цифры", "err");
      return;
    }
    await locked("promo", async () => {
      const data = await api("/api/promo/redeem", { method: "POST", body: { code }, idem: true });
      applyWallet(data.wallet);
      $("#promo-input").value = "";
      toast(`Промокод ${data.code}: +${fmtSparks(data.reward_sparks)}`, "ok");
      haptic("success");
      await refreshBoot({ quiet: true });
    });
  }

  // --- Leaderboard ---
  async function loadLeaderboard() {
    const box = $("#lb-list");
    clear(box).append(h("div", { class: "empty-note", text: "Считаем рейтинг…" }));
    const data = await locked("lb", () => api(`/api/leaderboard?board=${encodeURIComponent(S.board)}`));
    if (!data) {
      clear(box).append(h("div", { class: "empty-note", text: "Рейтинг временно недоступен." }));
      return;
    }
    clear(box);
    if (!data.entries.length) box.append(h("div", { class: "empty-note", text: "Пока пусто — первый результат станет #1." }));
    for (const e of data.entries) {
      const val = data.metric === "sparks" ? fmtSparks(e.value) : `${fmtInt(e.value)} акт.`;
      box.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "lb-row grow" },
            h("span", { class: `rank-badge rank-${e.rank}`, text: String(e.rank) }),
            h("span", { class: "list-title", text: e.is_me ? `${e.player} (ты)` : e.player }),
          ),
          h("span", { class: "list-right", text: val }),
        ),
      );
    }
    const meVal = data.metric === "sparks" ? fmtSparks(data.me.value) : `${fmtInt(data.me.value)} акт.`;
    $("#lb-me").textContent = data.me.rank
      ? `Твоя позиция: #${data.me.rank} · ${meVal}`
      : `У тебя пока 0 в этой таблице · ${meVal}`;
  }

  // --- Profile: stats, top-up, payouts ---
  function renderProfile() {
    const u = S.boot.user;
    const st = u.stats;
    $("#profile-name").textContent = u.display_name;
    $("#profile-id").textContent = `TG ID: ${u.tg_id}${u.is_premium ? " · Premium" : ""}${u.is_admin ? " · admin" : ""} · с ${fmtTime(u.created_at)}`;
    const netGame = st.total_won_sparks - st.total_wagered_sparks;
    const cells = [
      ["Оборот", fmtSparks(st.total_wagered_sparks)],
      ["Выплачено в игры", fmtSparks(st.total_won_sparks)],
      ["Итог игр (net)", fmtSparks(netGame, { sign: true })],
      ["Завершено игр/кейсов", fmtInt(st.rounds_settled)],
      ["Лучший чистый выигрыш", fmtSparks(st.best_win_sparks)],
      ["Макс. множитель", st.best_mult_bps ? fmtX(st.best_mult_bps) : "—"],
      ["Пополнено Stars", fmtSparks(st.total_deposited_sparks)],
      ["Выведено (hold списан)", fmtSparks(st.total_withdrawn_sparks)],
    ];
    const grid = clear($("#profile-stats"));
    for (const [label, value] of cells) {
      grid.append(h("div", { class: "stat-cell" }, h("small", { text: label }), h("strong", { text: value })));
    }
  }

  function renderPacks() {
    const grid = clear($("#pack-grid"));
    const botReady = Boolean(S.boot.bot && S.boot.bot.enabled);
    for (const p of S.boot.packs) {
      grid.append(
        h(
          "button",
          {
            class: "pack-btn",
            type: "button",
            disabled: S.busy.has(`pack:${p.id}`) || S.boot.user.is_blocked || !botReady,
            title: !botReady ? "Укажи BOT_TOKEN на сервере для счетов Stars" : "",
            onclick: () => buyPack(p),
          },
          h("strong", { text: `${fmtInt(p.stars)} ⭐ Stars` }),
          h("span", { text: `→ ${fmtSparks(p.base_sparks)} на баланс` }),
          p.bonus_sparks ? h("span", { class: "pack-bonus", text: `+${fmtSparks(p.bonus_sparks)} бонус` }) : h("small", { text: p.title }),
        ),
      );
    }
    if (!botReady) {
      grid.append(h("div", { class: "muted small", text: "Счета XTR включатся после настройки BOT_TOKEN и доступности Bot API." }));
    }
  }

  async function buyPack(p) {
    await locked(`pack:${p.id}`, async () => {
      const data = await api("/api/wallet/invoice", { method: "POST", body: { pack_id: p.id }, idem: true });
      if (S.tg && typeof S.tg.openInvoice === "function") {
        S.tg.openInvoice(data.invoice_link, (status) => {
          if (status === "paid" || status === "pending") {
            toast("Оплата отправлена — ждём подтверждение сервера", "ok");
            window.setTimeout(() => refreshBoot({ quiet: true }), 1200);
            window.setTimeout(() => refreshBoot({ quiet: true }), 3500);
          } else if (status === "failed") {
            toast("Оплата не завершилась — попробуй новый счёт", "err");
          }
        });
      } else {
        openExternal(data.invoice_link, true);
        toast("Счёт открыт в Telegram; после оплаты обнови профиль", "info", 4200);
      }
    });
  }

  const PAYOUT_STATUS = {
    pending: ["На проверке", "warn"],
    approved: ["Выплачено", "ok"],
    rejected: ["Отклонено", "bad"],
    cancelled: ["Отменено", ""],
  };

  function payoutQuoteLocal(amountSparks, rules) {
    if (!Number.isInteger(amountSparks) || amountSparks <= 0) return null;
    const fee = Math.max(rules.min_fee_sparks, Math.floor((amountSparks * rules.fee_bps) / 10000));
    return { fee, net: Math.max(0, amountSparks - fee) };
  }

  function renderPayouts() {
    if (!S.boot) return;
    const { rules, items } = S.boot.payouts;
    const w = S.boot.wallet;
    const pending = items.find((p) => p.status === "pending");
    const amountInput = $("#payout-amount");
    amountInput.min = String(rules.min_sparks / 100);
    amountInput.max = String(rules.max_sparks / 100);
    $$("#payout-method-seg .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.payoutMethod === S.payoutMethod);
      b.disabled = Boolean(pending);
    });
    const isTon = S.payoutMethod === "ton";
    $("#payout-dest-label").textContent = isTon ? "TON-адрес (UQ… / EQ… / 0:… — проверка CRC16)" : "Telegram @username получателя";
    $("#payout-dest").placeholder = isTon ? "UQ…" : "@username";
    amountInput.disabled = Boolean(pending);
    $("#payout-dest").disabled = Boolean(pending);

    const rawAmount = parseStarsToSparks(amountInput.value, null);
    const q = payoutQuoteLocal(rawAmount, rules);
    const cap = Math.min(rules.max_sparks, rules.daily_remaining_sparks, w.balance_sparks);
    if (q && rawAmount >= rules.min_sparks && rawAmount <= rules.max_sparks) {
      $("#payout-quote").textContent = `Комиссия ${fmtSparks(q.fee)} · к отправке: ${fmtSparks(q.net)} · доступно с учётом лимитов: ${fmtSparks(Math.max(0, cap))}`;
    } else {
      $("#payout-quote").textContent = `От ${fmtSparks(rules.min_sparks)} до ${fmtSparks(rules.max_sparks)} · комиссия ${(rules.fee_bps / 100).toFixed(0)}% (мин. ${fmtSparks(rules.min_fee_sparks)})`;
    }

    const note = $("#payout-note");
    note.className = "inline-note";
    const tag = $("#payout-tag");
    if (pending) {
      note.classList.add("warn");
      note.textContent = `Заявка #${shortId(pending.id)} на проверке: ${fmtSparks(pending.amount_sparks)} в hold → ${fmtSparks(pending.net_sparks)} к отправке.`;
      tag.className = "tag warn";
      tag.textContent = "на проверке";
    } else if (w.debt_sparks > 0) {
      note.classList.add("bad");
      note.textContent = `Удержание после возврата Stars: ${fmtSparks(w.debt_sparks)}. Гасится первым при пополнении.`;
      tag.className = "tag bad";
      tag.textContent = "удержание";
    } else if (w.wager_remaining_sparks > 0) {
      note.classList.add("warn");
      note.textContent = `До разблокировки выплат осталось ${fmtSparks(w.wager_remaining_sparks)} оборота в играх/кейсах.`;
      tag.className = "tag warn";
      tag.textContent = "нужен оборот";
    } else if (rules.cooldown_sec > 0) {
      note.classList.add("warn");
      note.textContent = `Пауза между заявками: ${rules.cooldown_sec} с.`;
      tag.className = "tag warn";
      tag.textContent = "пауза";
    } else {
      note.textContent = `Остаток дневного лимита: ${fmtSparks(rules.daily_remaining_sparks)}. Средства уходят в hold до решения оператора; отмена возвращает hold на баланс.`;
      tag.className = "tag ok";
      tag.textContent = "доступно";
    }

    $("#payout-submit").disabled =
      Boolean(pending) ||
      S.busy.has("payout") ||
      S.boot.user.is_blocked ||
      w.debt_sparks > 0 ||
      w.wager_remaining_sparks > 0 ||
      rules.cooldown_sec > 0 ||
      cap < rules.min_sparks;

    const pbox = clear($("#pending-payout-box"));
    if (pending) {
      pbox.append(
        h(
          "div",
          { class: "row-gap" },
          h("div", { class: "grow small", text: `${pending.method.toUpperCase()} → ${pending.destination}` }),
          h("button", {
            class: "btn btn-ghost btn-sm",
            type: "button",
            text: S.busy.has("payout-cancel") ? "Отмена…" : "Отменить заявку",
            disabled: S.busy.has("payout-cancel"),
            onclick: () => cancelPayout(pending.id),
          }),
        ),
      );
    }

    const hist = clear($("#payout-history"));
    for (const p of items.filter((x) => x.status !== "pending")) {
      const [label, tone] = PAYOUT_STATUS[p.status] || [p.status, ""];
      hist.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${fmtSparks(p.amount_sparks)} → ${fmtSparks(p.net_sparks)} (${p.method})` }),
            h("div", { class: "list-sub", text: `${fmtTime(p.created_at)} · ${p.destination}${p.tx_ref ? ` · tx ${p.tx_ref}` : ""}${p.review_note && p.status === "rejected" ? ` · ${p.review_note}` : ""}` }),
          ),
          h("span", { class: `tag ${tone}`, text: label }),
        ),
      );
    }
  }

  async function submitPayout(evt) {
    evt.preventDefault();
    const { rules } = S.boot.payouts;
    const amount = parseStarsToSparks($("#payout-amount").value, null);
    if (amount === null || amount < rules.min_sparks || amount > rules.max_sparks) {
      toast(`Сумма выплаты: ${fmtSparks(rules.min_sparks)} – ${fmtSparks(rules.max_sparks)}`, "err");
      return;
    }
    const destination = $("#payout-dest").value.trim();
    if (!destination) {
      toast("Укажи адрес или @username получателя", "err");
      return;
    }
    await locked("payout", async () => {
      const data = await api("/api/payouts/request", {
        method: "POST",
        body: { amount_sparks: amount, method: S.payoutMethod, destination },
        idem: true,
      });
      S.boot.payouts.rules = data.rules;
      applyWallet(data.wallet);
      toast(`Заявка #${shortId(data.payout.id)} создана: ${fmtSparks(data.payout.net_sparks)} к отправке`, "ok", 4200);
      haptic("success");
      await refreshBoot({ quiet: true });
    });
  }

  async function cancelPayout(id) {
    await locked("payout-cancel", async () => {
      const data = await api("/api/payouts/cancel", { method: "POST", body: { payout_id: id }, idem: true });
      applyWallet(data.wallet);
      toast("Заявка отменена, hold возвращён на баланс", "ok");
      await refreshBoot({ quiet: true });
    });
  }

  // --- Fairness ---
  function renderFairness() {
    const f = S.boot.fairness;
    $("#fair-active-hash").textContent = `#${f.active.seed_id} · ${f.active.public_hash}`;
    const input = $("#client-seed-input");
    if (document.activeElement !== input) input.value = f.player.client_seed;
    $("#fair-nonce").textContent = `nonce: ${f.player.nonce} · смена client seed сбрасывает nonce в 0 (запрещена при активном Mines)`;
    $("#revealed-count").textContent = String(f.revealed_seeds.length);
    const rev = clear($("#revealed-seeds"));
    if (!f.revealed_seeds.length) {
      rev.append(h("p", { class: "muted small", text: "Ротаций ещё не было. Админ запускает /seed_rotate после завершения активных Mines." }));
    }
    for (const s of f.revealed_seeds) {
      rev.append(
        h(
          "div",
          { class: "seed-entry" },
          h("div", { text: `Seed #${s.seed_id} · раскрыт ${fmtTime(s.rotated_at)}` }),
          h("code", { class: "hash-box", text: `sha256: ${s.public_hash}` }),
          h("code", { class: "hash-box", text: `seed:   ${s.server_seed_hex}` }),
        ),
      );
    }
    const algo = clear($("#algo-box"));
    for (const [k, v] of Object.entries(f.algorithm)) {
      if (k === "caps") continue;
      algo.append(h("div", {}, h("b", { text: `${k}: ` }), h("code", { text: String(v) })));
    }
    algo.append(h("div", { class: "muted", text: "Офлайн-проверка: python scripts/verify_fairness.py --help (те же формулы без установки зависимостей)." }));
  }

  async function saveClientSeed(evt) {
    evt.preventDefault();
    const seed = $("#client-seed-input").value.trim();
    await locked("seed", async () => {
      const data = await api("/api/fairness/client-seed", {
        method: "POST",
        body: { client_seed: seed },
        idem: true,
      });
      S.boot.fairness = data.fairness;
      renderFairness();
      toast("Client seed обновлён, nonce = 0", "ok");
      haptic("success");
    });
  }

  async function runVerify(kind, id) {
    $("#verify-kind").value = kind;
    $("#verify-id").value = id;
    const out = $("#verify-out");
    out.classList.remove("hidden");
    out.textContent = "Сверяем HMAC-SHA256 с раскрытым seed…";
    if (S.busy.has("verify")) return;
    S.busy.add("verify");
    let text;
    let okFlag = null;
    try {
      const data = await api(`/api/fairness/verify?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`);
      text = JSON.stringify(data, null, 2);
      okFlag = Boolean(data.verified);
    } catch (err) {
      if (err instanceof ApiError && err.code === "SEED_NOT_REVEALED") {
        text = `Seed #${err.details.seed_id} ещё активен — раскрытие после /seed_rotate.\nCommitment: ${err.details.public_hash}\n\nРаунд записан под этот hash ДО результата; после ротации проверка вернёт verified: true.`;
      } else {
        text = err instanceof ApiError ? `${err.code}: ${err.message}` : "Ошибка проверки.";
      }
    } finally {
      S.busy.delete("verify");
    }
    out.textContent = text;
    if (!$("#modal").classList.contains("hidden")) {
      const title = okFlag === true ? "Проверка пройдена" : okFlag === false ? "Несовпадение при проверке" : "Проверка честности";
      openModal(
        title,
        h("pre", { class: "verify-out", text }),
        h("button", { class: "btn btn-primary btn-block", type: "button", text: "Закрыть", onclick: closeModal }),
      );
    } else if (okFlag !== null) {
      toast(okFlag ? "HMAC сошёлся: verified = true" : "Проверь JSON: verified = false", okFlag ? "ok" : "err");
    } else {
      toast("Детали проверки выведены в блоке «Честность»", "info", 3000);
    }
    if (okFlag !== null) haptic(okFlag ? "success" : "error");
  }

  // --- Ledger ---
  const TXN_LABELS = {
    bet_debit: "Ставка",
    round_payout: "Выплата раунда",
    case_debit: "Открытие кейса",
    case_drop: "Дроп из кейса",
    daily_bonus: "Ежедневный кейс · бонус",
    daily_cash: "Ежедневный кейс · баланс",
    topup: "Пополнение Stars",
    topup_bonus: "Бонус к пополнению",
    ref_activation: "Реферал · активация",
    ref_deposit: "Реферал · 5% пополнения",
    task_reward: "Награда за задание",
    promo: "Промокод",
    payout_hold: "Hold под выплату",
    payout_release: "Возврат hold",
    payout_paid: "Выплата подтверждена",
    refund_debit: "Возврат Stars (reversal)",
    admin_grant: "Начисление оператора",
  };

  function renderLedger() {
    const box = clear($("#ledger-list"));
    const items = S.boot.recent.ledger || [];
    if (!items.length) {
      box.append(h("div", { class: "empty-note", text: "Движений по кошельку пока нет." }));
      return;
    }
    for (const t of items) {
      const delta = t.delta_balance;
      const sub = [];
      if (t.delta_locked) sub.push(`hold ${fmtSparks(t.delta_locked, { sign: true })}`);
      if (t.delta_wager_req) sub.push(`оборот ${fmtSparks(t.delta_wager_req, { sign: true })}`);
      sub.push(`после: ${fmtSparks(t.balance_after)}`);
      box.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: TXN_LABELS[t.kind] || t.kind }),
            h("div", { class: "list-sub", text: `${fmtTime(t.created_at)} · ${sub.join(" · ")}` }),
          ),
          h(
            "div",
            { class: `list-right ${delta > 0 ? "pos" : delta < 0 ? "neg" : "muted"}`, text: delta ? fmtSparks(delta, { sign: true }) : "hold" },
          ),
        ),
      );
    }
  }

  // --- Admin panel (operator-only UI; server enforces ADMIN_IDS on every /api/admin/* call) ---
  const PROMO_STATUS = {
    active: ["активен", "ok"],
    paused: ["пауза", "warn"],
    exhausted: ["исчерпан", ""],
    expired: ["истёк", "bad"],
  };
  const AUDIT_LABELS = {
    admin_grant: "Начисление оператора",
    user_block: "Блокировка игрока",
    user_unblock: "Разблокировка игрока",
    payout_requested: "Заявка на выплату",
    payout_approve: "Выплата подтверждена",
    payout_reject: "Выплата отклонена",
    promo_create: "Создан промокод",
    promo_toggle: "Переключение промокода",
    seed_rotate: "Ротация server seed",
    stars_refund_requested: "Запрошен возврат Stars",
    star_topup: "Пополнение Stars",
    star_refund: "Возврат Stars применён",
    cli_dev_grant: "CLI-начисление",
  };

  function isOperator() {
    return Boolean(S.boot && S.boot.user && S.boot.user.is_admin);
  }

  function adminKey(name) {
    if (!S.admin.keys[name]) S.admin.keys[name] = uuid();
    return S.admin.keys[name];
  }

  function resetAdminKey(name) {
    S.admin.keys[name] = uuid();
  }

  function parseIntStrict(raw, lo, hi) {
    const s = String(raw ?? "").trim();
    if (!/^-?\d+$/.test(s)) return null;
    const n = Number(s);
    return Number.isSafeInteger(n) && n >= lo && n <= hi ? n : null;
  }

  function statCells(target, cells) {
    const grid = clear(target);
    for (const [label, value, tone] of cells) {
      grid.append(
        h("div", { class: "stat-cell" }, h("small", { text: label }), h("strong", tone ? { class: tone, text: value } : { text: value })),
      );
    }
  }

  function netTone(n) {
    return n > 0 ? "pos" : n < 0 ? "neg" : "";
  }

  function syncAdminBusy() {
    const nav = $("#admin-nav-btn");
    if (!nav || nav.classList.contains("hidden")) return;
    const cardUser = S.admin.card ? S.admin.card.user : null;
    const setDis = (id, key, extra = false) => {
      const el = $(id);
      if (el) el.disabled = S.busy.has(key) || extra;
    };
    setDis("#admin-user-find", "admin-user");
    setDis("#admin-grant-submit", "admin-grant", !cardUser);
    setDis("#admin-block-submit", "admin-block", !cardUser || Boolean(cardUser && cardUser.is_admin && !cardUser.is_blocked));
    setDis("#ap-submit", "admin-promo");
    setDis("#admin-rotate-btn", "admin-rotate");
    setDis("#admin-refund-submit", "admin-refund", !S.admin.bot.enabled);
    const approveBtn = $("#apw-approve");
    if (approveBtn) {
      const sent = $("#apw-sent");
      const tx = $("#apw-tx");
      approveBtn.disabled =
        S.busy.has("admin-review") || !(sent && sent.checked) || !(tx && tx.value.trim().length >= 3);
    }
    const rejectBtn = $("#apw-reject");
    if (rejectBtn) rejectBtn.disabled = S.busy.has("admin-review");
  }

  function renderAdminShell() {
    if (!isOperator()) return;
    $("#admin-operator").textContent = String(S.admin.operatorId || S.boot.user.tg_id);
    const botNote = $("#admin-bot-note");
    if (S.admin.bot.enabled) {
      botNote.className = "inline-note";
      botNote.textContent = `Бот подключён${S.admin.bot.username ? ` (@${S.admin.bot.username})` : ""}: счета Stars, DM-уведомления игроков и refundStarPayment доступны. Решения по выплатам коммитятся в БД до отправки DM.`;
    } else {
      botNote.className = "inline-note warn";
      botNote.textContent = "Бот офлайн (нет BOT_TOKEN или BOT_MODE=disabled): очередь, начисления, блокировки, промо и ротация работают; счета XTR, DM игрокам и возврат Stars через Bot API недоступны.";
    }
    const ov = S.admin.overview;
    $("#admin-queue-count").textContent = ov ? String(ov.pending_payouts_count) : "…";
    if (!ov) return;
    statCells($("#admin-kpis"), [
      ["Обязательство (balance+hold)", fmtSparks(ov.liabilities_sparks)],
      ["Очередь выплат", `${fmtInt(ov.pending_payouts_count)} · ${fmtSparks(ov.pending_payouts_sparks)}`, ov.pending_payouts_count ? "gold-text" : ""],
      ["Игровой GGR", fmtSparks(ov.ggr_sparks, { sign: true }), netTone(ov.ggr_sparks)],
      ["Net cash после обязательств", fmtSparks(ov.net_cash_sparks, { sign: true }), netTone(ov.net_cash_sparks)],
    ]);
    statCells($("#admin-sys-stats"), [
      ["Пользователи", `${fmtInt(ov.users_total)} (24ч: ${fmtInt(ov.active_24h)})`],
      ["Заблокировано", fmtInt(ov.blocked_count), ov.blocked_count ? "neg" : ""],
      ["Балансы игроков", fmtSparks(ov.balance_sparks)],
      ["Hold под выплаты", fmtSparks(ov.locked_sparks)],
      ["Оборот ставок", fmtSparks(ov.wagered_sparks)],
      ["Выплачено в играх", fmtSparks(ov.won_sparks)],
      ["Игровой GGR", fmtSparks(ov.ggr_sparks, { sign: true }), netTone(ov.ggr_sparks)],
      ["Депозиты (учтённые)", fmtSparks(ov.deposited_sparks)],
      ["Выводы (подтверждённые)", fmtSparks(ov.withdrawn_sparks)],
      ["Net cash после обязательств", fmtSparks(ov.net_cash_sparks, { sign: true }), netTone(ov.net_cash_sparks)],
      ["Stars активно / возвращено", `${fmtInt(ov.stars_credited_xtr)} / ${fmtInt(ov.stars_refunded_xtr)} XTR`],
      ["Chargeback-удержания", fmtSparks(ov.debt_sparks), ov.debt_sparks ? "neg" : ""],
      ["Очередь выплат", `${fmtInt(ov.pending_payouts_count)} на ${fmtSparks(ov.pending_payouts_sparks)}`],
      ["Активные Mines", `${fmtInt(ov.active_mines_count)} · TTL ${fmtInt(ov.mines_round_ttl_sec)} с`],
    ]);
    const seed = ov.active_seed;
    $("#admin-seed-tag").textContent = `seed #${seed.seed_id}`;
    $("#admin-seed-hash").textContent = seed.public_hash;
    $("#admin-seed-note").textContent = `Создан: ${fmtTime(seed.created_at)} · активных Mines в БД: ${fmtInt(ov.active_mines_count)}. Если на текущем seed есть незавершённая партия Mines, сервер вернёт ACTIVE_ROUNDS_ON_SEED до её кэшаута или TTL-sweep.`;
    syncAdminBusy();
  }

  async function loadAdminOverview({ silent = false } = {}) {
    if (!isOperator()) return null;
    return locked(
      "admin-ov",
      async () => {
        const d = await api("/api/admin/overview");
        S.admin.overview = d.overview;
        S.admin.bot = d.bot || { enabled: false, username: "" };
        S.admin.operatorId = d.operator_id;
        renderAdminShell();
        return d;
      },
      { silentError: silent },
    );
  }

  function loadAdminView({ refresh = false } = {}) {
    if (!isOperator()) return;
    const jobs = [loadAdminOverview({ silent: !refresh })];
    if (S.admin.sub === "payouts") jobs.push(loadAdminPayouts({ silent: !refresh }));
    else if (S.admin.sub === "promos") jobs.push(loadAdminPromos({ silent: !refresh }));
    else if (S.admin.sub === "system") jobs.push(loadAdminAudit({ silent: !refresh }));
    Promise.all(jobs).catch(() => {});
  }

  function switchAdminSub(sub, { load = true } = {}) {
    if (!isOperator() || !["payouts", "users", "promos", "system"].includes(sub)) return;
    S.admin.sub = sub;
    $$("#admin-sub-seg [data-admin-sub]").forEach((b) => b.classList.toggle("active", b.dataset.adminSub === sub));
    $$("[data-admin-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.adminPanel !== sub));
    if (sub === "users") renderAdminUser();
    if (load) loadAdminView({ refresh: true });
    haptic("light");
  }

  // Latest-filter-wins loader: rapid filter taps neither drop the newest request nor paint stale rows.
  async function loadAdminPayouts({ silent = false } = {}) {
    if (!isOperator()) return null;
    const requested = S.admin.pstatus;
    const seq = (S.admin.poSeq || 0) + 1;
    S.admin.poSeq = seq;
    S.busy.add("admin-po");
    try {
      const d = await api(`/api/admin/payouts?status=${encodeURIComponent(requested)}&limit=25`);
      if (seq !== S.admin.poSeq || requested !== S.admin.pstatus) return d;
      S.admin.payouts = d.items || [];
      if (d.pending_totals) {
        $("#admin-queue-count").textContent = String(d.pending_totals.count);
        if (S.admin.overview) {
          S.admin.overview.pending_payouts_count = d.pending_totals.count;
          S.admin.overview.pending_payouts_sparks = d.pending_totals.amount_sparks;
        }
      }
      renderAdminPayouts();
      return d;
    } catch (err) {
      if (!silent && seq === S.admin.poSeq) {
        toast(err instanceof ApiError ? err.message : "Не удалось загрузить заявки.", "err");
        haptic("error");
      }
      return null;
    } finally {
      if (seq === S.admin.poSeq) {
        S.busy.delete("admin-po");
        syncAdminBusy();
      }
    }
  }

  function renderAdminPayouts(loadingText = "") {
    $$("#admin-payout-filter [data-admin-pstatus]").forEach((b) =>
      b.classList.toggle("active", b.dataset.adminPstatus === S.admin.pstatus),
    );
    const box = clear($("#admin-payout-list"));
    if (!S.admin.payouts.length) {
      const msg =
        loadingText ||
        (S.admin.pstatus === "pending"
          ? "Очередь пуста — все заявки разобраны."
          : "В этом фильтре заявок пока нет.");
      box.append(h("div", { class: "empty-note", text: msg }));
      return;
    }
    for (const p of S.admin.payouts) {
      const [label, tone] = PAYOUT_STATUS[p.status] || [p.status, ""];
      const tags = [
        h("span", { class: "tag accent", text: p.method.toUpperCase() }),
        h("span", { class: "tag", text: `списано ${fmtSparks(p.amount_sparks)} · fee ${fmtSparks(p.fee_sparks)}` }),
      ];
      if (Number(p.user_debt_sparks) > 0) tags.push(h("span", { class: "tag bad", text: `debt ${fmtSparks(p.user_debt_sparks)}` }));
      if (p.status === "pending" && Number(p.user_wager_remaining_sparks) > 0) {
        tags.push(h("span", { class: "tag warn", text: `оборот ${fmtSparks(p.user_wager_remaining_sparks)}` }));
      }
      if (p.user_is_blocked) tags.push(h("span", { class: "tag bad", text: "игрок заблокирован" }));
      box.append(
        h(
          "button",
          { class: "list-row admin-payout-card", type: "button", onclick: () => openAdminPayoutModal(p.id) },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${fmtSparks(p.net_sparks)} → ${p.destination}` }),
            h("div", {
              class: "list-sub",
              text: `#${p.id.slice(0, 10)} · user ${p.user_id}${p.user_label ? ` (${p.user_label})` : ""} · ${fmtTime(p.created_at)}`,
            }),
            h("div", { class: "admin-tags" }, ...tags),
          ),
          h(
            "div",
            { class: "list-right" },
            h("span", { class: `tag ${tone}`, text: label }),
            h("div", { class: "list-sub", text: p.status === "pending" ? "Проверить ›" : "Детали ›" }),
          ),
        ),
      );
    }
  }

  function findAdminPayout(id) {
    const direct = S.admin.payouts.find((p) => p.id === id) || S.admin.payouts.find((p) => p.id.startsWith(id));
    if (direct) return direct;
    if (!S.admin.card) return null;
    const p = (S.admin.card.payouts || []).find((x) => x.id === id || x.id.startsWith(id));
    if (!p) return null;
    const u = S.admin.card.user;
    const w = u.wallet;
    return {
      ...p,
      user_id: u.tg_id,
      user_label: u.display_name,
      user_debt_sparks: w.debt_sparks,
      user_balance_sparks: w.balance_sparks,
      user_locked_sparks: w.locked_sparks,
      user_wager_remaining_sparks: w.wager_remaining_sparks,
      user_is_blocked: u.is_blocked,
    };
  }

  function openAdminPayoutModal(id) {
    const p = findAdminPayout(id);
    if (!p) return;
    resetAdminKey("reviewApprove");
    resetAdminKey("reviewReject");
    const [label, tone] = PAYOUT_STATUS[p.status] || [p.status, ""];
    const nodes = [
      h("div", { class: "admin-tags" }, h("span", { class: `tag ${tone}`, text: label }), h("span", { class: "tag accent", text: p.method.toUpperCase() })),
      h("p", { class: "small", text: `Игрок: ${p.user_id}${p.user_label ? ` · ${p.user_label}` : ""}` }),
      h("p", { class: "small", text: `Списано в hold: ${fmtSparks(p.amount_sparks)} · комиссия ${fmtSparks(p.fee_sparks)} · к отправке: ${fmtSparks(p.net_sparks)}` }),
      h("p", { class: "small", text: `Баланс игрока: ${fmtSparks(p.user_balance_sparks || 0)} · hold ${fmtSparks(p.user_locked_sparks || 0)} · оборот ${fmtSparks(p.user_wager_remaining_sparks || 0)} · debt ${fmtSparks(p.user_debt_sparks || 0)}` }),
      h("code", { class: "hash-box", text: `id: ${p.id}\nto: ${p.destination}` }),
      h(
        "div",
        { class: "row-gap" },
        h("button", { class: "btn btn-ghost btn-sm grow", type: "button", text: "Скопировать получателя", onclick: () => copyText(p.destination) }),
        h(
          "button",
          {
            class: "btn btn-secondary btn-sm grow",
            type: "button",
            text: `Игрок ${p.user_id}`,
            onclick: () => {
              closeModal();
              openAdminUser(p.user_id);
            },
          },
        ),
      ),
    ];
    if (p.status === "pending") {
      if (Number(p.user_debt_sparks) > 0) {
        nodes.push(
          h("div", {
            class: "inline-note bad",
            text: `У игрока chargeback-удержание ${fmtSparks(p.user_debt_sparks)}: сервер не даст подтвердить выплату (DEBT_ACTIVE). Отклони заявку, чтобы вернуть hold на баланс.`,
          }),
        );
      }
      nodes.push(
        h("div", {
          class: "inline-note warn",
          text: `1) Отправь внешний перевод ${fmtSparks(p.net_sparks)} на ${p.destination}. 2) Впиши референс перевода и отметь чекбокс. Hold спишется только после ответа сервера.`,
        }),
        h(
          "label",
          { class: "field" },
          h("span", { text: "tx hash / референс перевода (для подтверждения)" }),
          h("input", {
            type: "text",
            id: "apw-tx",
            class: "mono",
            maxlength: "128",
            placeholder: "ton:abc123… или receipt_42",
            autocomplete: "off",
            oninput: () => {
              resetAdminKey("reviewApprove");
              syncAdminBusy();
            },
          }),
        ),
        h(
          "label",
          { class: "field" },
          h("span", { text: "Заметка / причина отклонения" }),
          h("input", {
            type: "text",
            id: "apw-note",
            maxlength: "240",
            placeholder: "видна игроку при отклонении и в audit",
            autocomplete: "off",
            oninput: () => {
              resetAdminKey("reviewApprove");
              resetAdminKey("reviewReject");
            },
          }),
        ),
        h(
          "label",
          { class: "admin-check" },
          h("input", { type: "checkbox", id: "apw-sent", onchange: () => syncAdminBusy() }),
          h("span", { class: "small", text: `Внешний перевод ${fmtSparks(p.net_sparks)} уже отправлен получателю` }),
        ),
        h(
          "div",
          { class: "admin-actions" },
          h("button", {
            class: "btn btn-danger",
            id: "apw-reject",
            type: "button",
            text: "Отклонить · вернуть hold",
            disabled: S.busy.has("admin-review"),
            onclick: () => reviewAdminPayout(p.id, false),
          }),
          h("button", {
            class: "btn btn-gold",
            id: "apw-approve",
            type: "button",
            text: `Подтвердить ${fmtSparks(p.net_sparks)}`,
            disabled: true,
            onclick: () => reviewAdminPayout(p.id, true),
          }),
        ),
      );
    } else {
      nodes.push(
        h("p", { class: "small", text: `Проверено: ${fmtTime(p.reviewed_at)}${p.tx_ref ? ` · tx: ${p.tx_ref}` : ""}` }),
        p.review_note ? h("p", { class: "muted small", text: `Заметка: ${p.review_note}` }) : null,
        h("button", {
          class: "btn btn-ghost btn-block",
          type: "button",
          text: "Audit log по этой заявке",
          onclick: () => {
            closeModal();
            S.admin.auditTarget = p.id;
            switchAdminSub("system");
          },
        }),
      );
    }
    openModal(`Заявка #${p.id.slice(0, 10)}`, ...nodes);
  }

  async function reviewAdminPayout(id, approve) {
    const txInput = $("#apw-tx");
    const noteInput = $("#apw-note");
    const sentBox = $("#apw-sent");
    const tx = txInput ? txInput.value.trim() : "";
    const note = noteInput ? noteInput.value.trim() : "";
    if (approve && !/^[A-Za-z0-9+/=_:.-]{3,128}$/.test(tx)) {
      toast("tx_ref: 3–128 символов (латиница, цифры, + / = _ : . -)", "err");
      return;
    }
    if (approve && !(sentBox && sentBox.checked)) {
      toast("Сначала отправь перевод и отметь чекбокс подтверждения", "err");
      return;
    }
    const keyName = approve ? "reviewApprove" : "reviewReject";
    await locked("admin-review", async () => {
      const d = await api("/api/admin/payouts/review", {
        method: "POST",
        body: { payout_id: id, approve, tx_ref: tx, note },
        idem: true,
        idemKey: adminKey(keyName),
      });
      resetAdminKey(keyName);
      closeModal();
      const p = d.payout;
      toast(
        approve
          ? `Выплата #${shortId(p.id)} подтверждена · ${p.tx_ref}`
          : `Заявка #${shortId(p.id)} отклонена — ${fmtSparks(p.amount_sparks)} возвращены`,
        "ok",
        3800,
      );
      haptic("success");
      const jobs = [loadAdminPayouts({ silent: true }), loadAdminOverview({ silent: true })];
      if (S.admin.card && String(S.admin.card.user.tg_id) === String(d.user_id)) {
        jobs.push(lookupAdminUser(String(d.user_id), { silent: true }));
      }
      if (S.admin.sub === "system") jobs.push(loadAdminAudit({ silent: true }));
      await Promise.all(jobs);
      if (String(d.user_id) === String(S.boot.user.tg_id)) await refreshBoot({ quiet: true });
    });
  }

  function openAdminUser(tgId) {
    const raw = String(tgId);
    switchAdminSub("users", { load: false });
    $("#admin-tgid").value = raw;
    return lookupAdminUser(raw);
  }

  async function lookupAdminUser(rawId, { silent = false } = {}) {
    if (!isOperator()) return null;
    const clean = String(rawId ?? "").trim();
    if (!/^\d{1,19}$/.test(clean)) {
      if (!silent) toast("Укажи числовой Telegram ID (1–19 цифр)", "err");
      return null;
    }
    return locked(
      "admin-user",
      async () => {
        const card = await api(`/api/admin/users?tg_id=${encodeURIComponent(clean)}`);
        S.admin.card = card;
        resetAdminKey("grant");
        resetAdminKey("block");
        renderAdminUser();
        return card;
      },
      { silentError: silent },
    );
  }

  function renderAdminUser() {
    const box = clear($("#admin-user-card"));
    const card = S.admin.card;
    $("#admin-grant-card").classList.toggle("hidden", !card);
    $("#admin-block-card").classList.toggle("hidden", !card);
    if (!card) {
      box.append(h("div", { class: "empty-note", text: "Введи числовой Telegram ID или открой игрока из очереди выплат." }));
      return;
    }
    const u = card.user;
    const w = u.wallet;
    const st = u.stats;
    const ref = u.referral;
    const headTags = [];
    if (u.is_admin) headTags.push(h("span", { class: "tag accent", text: "ADMIN_IDS" }));
    if (u.is_premium) headTags.push(h("span", { class: "tag", text: "Premium" }));
    headTags.push(
      u.is_blocked
        ? h("span", { class: "tag bad", text: `блок: ${u.block_reason || "да"}` })
        : h("span", { class: "tag ok", text: "активен" }),
    );
    box.append(
      h(
        "div",
        { class: "admin-user-head" },
        h(
          "div",
          {},
          h("div", { class: "list-title", text: `${u.display_name}${u.username ? ` · @${u.username}` : ""}` }),
          h("div", { class: "list-sub", text: `TG ID: ${u.tg_id} · вход ${fmtTime(u.last_seen_at)} · создан ${fmtTime(u.created_at)}` }),
        ),
        h("div", { class: "admin-tags" }, ...headTags),
      ),
      h("div", { class: "stat-grid", id: "admin-user-wallet" }),
      h("div", { class: "stat-grid mt-8", id: "admin-user-stats" }),
      h(
        "div",
        { class: "row-gap" },
        h("button", { class: "btn btn-ghost btn-sm grow", type: "button", text: "Скопировать ID", onclick: () => copyText(String(u.tg_id)) }),
        h("button", {
          class: "btn btn-ghost btn-sm grow",
          type: "button",
          text: "Audit игрока",
          onclick: () => {
            S.admin.auditTarget = String(u.tg_id);
            switchAdminSub("system");
          },
        }),
      ),
    );
    statCells($("#admin-user-wallet"), [
      ["Баланс", fmtSparks(w.balance_sparks)],
      ["Hold", fmtSparks(w.locked_sparks), w.locked_sparks ? "gold-text" : ""],
      ["Остаток оборота", fmtSparks(w.wager_remaining_sparks), w.wager_remaining_sparks ? "gold-text" : ""],
      ["Chargeback debt", fmtSparks(w.debt_sparks), w.debt_sparks ? "neg" : ""],
    ]);
    statCells($("#admin-user-stats"), [
      ["Оборот", fmtSparks(st.total_wagered_sparks)],
      ["Выплачено в игры", fmtSparks(st.total_won_sparks)],
      ["Net игр", fmtSparks(st.net_game_sparks, { sign: true }), netTone(st.net_game_sparks)],
      ["Раундов / кейсов", fmtInt(st.rounds_settled)],
      ["Депозиты Stars", fmtSparks(st.total_deposited_sparks)],
      ["Выведено", fmtSparks(st.total_withdrawn_sparks)],
      ["Лучший выигрыш / mult", `${fmtSparks(st.best_win_sparks)} · ${st.best_mult_bps ? fmtX(st.best_mult_bps) : "—"}`],
      ["Рефералы (активные/все)", `${fmtInt(ref.activated)} / ${fmtInt(ref.count)} · ${fmtSparks(ref.earned_sparks)}`],
      ["Пригласил", ref.referrer_id ? String(ref.referrer_id) : "—"],
      ["Daily серия", `${fmtInt(u.daily_streak)} (лучшая ${fmtInt(u.daily_best_streak)}) · nonce ${fmtInt(u.nonce)}`],
    ]);

    const pwrap = h("div", { class: "admin-sublist" });
    box.append(h("div", { class: "admin-subhead", text: "Последние заявки на выплату" }), pwrap);
    if (!(card.payouts || []).length) pwrap.append(h("div", { class: "empty-note", text: "Заявок не было." }));
    for (const p of card.payouts || []) {
      const [label, tone] = PAYOUT_STATUS[p.status] || [p.status, ""];
      pwrap.append(
        h(
          "button",
          { class: "list-row", type: "button", onclick: () => openAdminPayoutModal(p.id) },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${fmtSparks(p.net_sparks)} → ${p.destination}` }),
            h("div", { class: "list-sub", text: `#${p.id.slice(0, 10)} · ${fmtTime(p.created_at)}${p.tx_ref ? ` · ${p.tx_ref}` : ""}` }),
          ),
          h("span", { class: `tag ${tone}`, text: label }),
        ),
      );
    }

    const swrap = h("div", { class: "admin-sublist" });
    box.append(h("div", { class: "admin-subhead", text: "Stars-платежи и charge_id для возврата" }), swrap);
    if (!(card.star_payments || []).length) swrap.append(h("div", { class: "empty-note", text: "Stars-пополнений не было." }));
    for (const sp of card.star_payments || []) {
      const refundable = sp.status === "credited";
      swrap.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: `${fmtInt(sp.stars)} ⭐ · ${sp.pack_id}${sp.deficit_sparks ? ` · дефицит ${fmtSparks(sp.deficit_sparks)}` : ""}` }),
            h("div", { class: "list-sub mono", text: `${sp.charge_id} · ${fmtTime(sp.created_at)}` }),
          ),
          h(
            "div",
            { class: "row-gap no-mt" },
            h("span", { class: `tag ${refundable ? "ok" : "bad"}`, text: sp.status }),
            h("button", { class: "btn btn-ghost btn-sm", type: "button", text: "Копия", onclick: () => copyText(sp.charge_id) }),
            refundable
              ? h("button", {
                  class: "btn btn-secondary btn-sm",
                  type: "button",
                  text: "Возврат…",
                  onclick: () => {
                    switchAdminSub("system");
                    $("#admin-charge-id").value = sp.charge_id;
                    resetAdminKey("refund");
                    toast("charge_id подставлен в форму возврата Stars", "info", 2400);
                  },
                })
              : null,
          ),
        ),
      );
    }

    $("#admin-grant-submit").textContent = `Начислить игроку ${u.tg_id}`;
    const stateTag = $("#admin-block-state");
    stateTag.className = `tag ${u.is_blocked ? "bad" : u.is_admin ? "accent" : "ok"}`;
    stateTag.textContent = u.is_blocked ? "заблокирован" : u.is_admin ? "админ" : "доступ открыт";
    if (document.activeElement !== $("#admin-block-reason")) $("#admin-block-reason").value = u.block_reason || "";
    const blockBtn = $("#admin-block-submit");
    blockBtn.className = `btn btn-block ${u.is_blocked ? "btn-secondary" : "btn-danger"}`;
    blockBtn.textContent = u.is_blocked ? `Разблокировать ${u.tg_id}` : `Заблокировать ${u.tg_id}`;
    syncAdminBusy();
  }

  async function grantAdminUser(evt) {
    evt.preventDefault();
    const u = S.admin.card ? S.admin.card.user : null;
    if (!u) return;
    const sparks = parseStarsToSparks($("#admin-grant-amount").value, null);
    if (sparks === null || sparks < 100 || sparks > 1_000_000) {
      toast("Сумма начисления: от 1 до 10 000 ⭐, до двух знаков после запятой", "err");
      return;
    }
    const note = $("#admin-grant-note").value.trim();
    await locked("admin-grant", async () => {
      const d = await api("/api/admin/users/grant", {
        method: "POST",
        body: { tg_id: String(u.tg_id), amount_sparks: sparks, note },
        idem: true,
        idemKey: adminKey("grant"),
      });
      resetAdminKey("grant");
      $("#admin-grant-amount").value = "";
      $("#admin-grant-note").value = "";
      toast(`Выдано ${fmtSparks(d.amount_sparks)} → ${d.user_id} · баланс ${fmtSparks(d.wallet.balance_sparks)}`, "ok", 3600);
      haptic("success");
      const jobs = [lookupAdminUser(String(u.tg_id), { silent: true }), loadAdminOverview({ silent: true })];
      if (S.admin.sub === "system") jobs.push(loadAdminAudit({ silent: true }));
      await Promise.all(jobs);
      if (String(u.tg_id) === String(S.boot.user.tg_id)) await refreshBoot({ quiet: true });
    });
  }

  async function toggleAdminBlock(evt) {
    evt.preventDefault();
    const u = S.admin.card ? S.admin.card.user : null;
    if (!u) return;
    const next = !u.is_blocked;
    const reason = $("#admin-block-reason").value.trim();
    await locked("admin-block", async () => {
      const d = await api("/api/admin/users/block", {
        method: "POST",
        body: { tg_id: String(u.tg_id), is_blocked: next, reason },
        idem: true,
        idemKey: adminKey("block"),
      });
      resetAdminKey("block");
      toast(next ? `Игрок ${u.tg_id} заблокирован` : `Игрок ${u.tg_id} разблокирован`, "ok");
      haptic(next ? "warning" : "success");
      const jobs = [lookupAdminUser(String(u.tg_id), { silent: true }), loadAdminOverview({ silent: true })];
      if (S.admin.sub === "system") jobs.push(loadAdminAudit({ silent: true }));
      await Promise.all(jobs);
      if (String(u.tg_id) === String(S.boot.user.tg_id)) await refreshBoot({ quiet: true });
    });
  }

  async function loadAdminPromos({ silent = false } = {}) {
    if (!isOperator()) return null;
    return locked(
      "admin-promos",
      async () => {
        const d = await api("/api/admin/promos?limit=30");
        S.admin.promos = d.items || [];
        if (d.bot_username) S.admin.bot.username = d.bot_username;
        renderAdminPromos();
        return d;
      },
      { silentError: silent },
    );
  }

  function promoShareText(code) {
    const bot = S.admin.bot.username;
    return bot ? `https://t.me/${bot}?start=promo_${code}` : `/start promo_${code}`;
  }

  function renderAdminPromos() {
    const box = clear($("#admin-promo-list"));
    if (!S.admin.promos.length) {
      box.append(h("div", { class: "empty-note", text: "Промокодов пока нет — создай первый формой выше." }));
      return;
    }
    for (const p of S.admin.promos) {
      const [label, tone] = PROMO_STATUS[p.status] || [p.status, ""];
      const limits = [
        `${p.used_count}/${p.max_uses}`,
        p.min_wagered_sparks ? `оборот от ${fmtSparks(p.min_wagered_sparks)}` : "без порога оборота",
        p.expires_at ? `до ${fmtTime(p.expires_at)}` : "бессрочно",
      ].join(" · ");
      const canToggle = p.status === "active" || p.status === "paused";
      const next = p.status !== "active";
      box.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title mono", text: `${p.code} · +${fmtSparks(p.reward_sparks)}` }),
            h("div", { class: "list-sub", text: limits }),
          ),
          h(
            "div",
            { class: "admin-tags" },
            h("span", { class: `tag ${tone}`, text: label }),
            h("button", { class: "btn btn-ghost btn-sm", type: "button", text: "Ссылка", onclick: () => copyText(promoShareText(p.code)) }),
            canToggle
              ? h("button", {
                  class: `btn btn-sm ${next ? "btn-secondary" : "btn-ghost"}`,
                  type: "button",
                  text: next ? "Включить" : "Пауза",
                  disabled: S.busy.has("admin-promo-toggle"),
                  onclick: () => toggleAdminPromo(p.code, next),
                })
              : null,
          ),
        ),
      );
    }
  }

  async function createAdminPromo(evt) {
    evt.preventDefault();
    const code = $("#ap-code").value.trim().toUpperCase();
    const reward = parseStarsToSparks($("#ap-reward").value, null);
    const uses = parseIntStrict($("#ap-uses").value, 1, 100_000);
    const minRaw = $("#ap-min-wager").value.trim();
    const minWager = minRaw === "" ? 0 : parseStarsToSparks(minRaw, null);
    const hoursRaw = $("#ap-hours").value.trim();
    const hours = hoursRaw === "" ? null : parseIntStrict(hoursRaw, 1, 2160);
    if (!/^[A-Z0-9]{4,24}$/.test(code)) return toast("Код: 4–24 латинских символа или цифры", "err");
    if (reward === null || reward < 100 || reward > 1_000_000) return toast("Награда: от 1 до 10 000 ⭐ (до 2 знаков)", "err");
    if (uses === null) return toast("Лимит активаций: целое 1–100 000", "err");
    if (minWager === null || minWager < 0 || minWager > 10_000_000) return toast("Мин. оборот: 0 – 100 000 ⭐", "err");
    if (hoursRaw !== "" && hours === null) return toast("TTL: целое 1–2160 часов или пусто", "err");
    await locked("admin-promo", async () => {
      const d = await api("/api/admin/promos/create", {
        method: "POST",
        body: {
          code,
          reward_sparks: reward,
          max_uses: uses,
          min_wagered_sparks: minWager,
          expires_in_hours: hours,
        },
        idem: true,
        idemKey: adminKey("promo"),
      });
      resetAdminKey("promo");
      $("#ap-code").value = "";
      $("#ap-reward").value = "";
      const p = d.promo;
      const share = promoShareText(p.code);
      haptic("success");
      openModal(
        `Промокод ${p.code} создан`,
        h("p", { class: "small", text: `Награда ${fmtSparks(p.reward_sparks)} (оборот 3×) · ${fmtInt(p.max_uses)} активаций${p.expires_at ? ` · до ${fmtTime(p.expires_at)}` : " · бессрочно"}.` }),
        h("code", { class: "hash-box", text: share }),
        h(
          "div",
          { class: "admin-actions" },
          h("button", { class: "btn btn-primary", type: "button", text: "Скопировать ссылку", onclick: () => copyText(share) }),
          h("button", { class: "btn btn-ghost", type: "button", text: "Закрыть", onclick: closeModal }),
        ),
      );
      await loadAdminPromos({ silent: true });
      if (S.admin.sub === "system") await loadAdminAudit({ silent: true });
    });
  }

  async function toggleAdminPromo(code, next) {
    await locked("admin-promo-toggle", async () => {
      const d = await api("/api/admin/promos/active", {
        method: "POST",
        body: { code, is_active: next },
        idem: true,
      });
      toast(`Промокод ${d.promo.code}: ${next ? "включён" : "поставлен на паузу"}`, "ok");
      haptic("light");
      await loadAdminPromos({ silent: true });
      if (S.admin.sub === "system") await loadAdminAudit({ silent: true });
    });
  }

  function loadAdminSystem({ silent = false } = {}) {
    if (!isOperator()) return Promise.resolve(null);
    return Promise.all([loadAdminOverview({ silent }), loadAdminAudit({ silent })]);
  }

  async function loadAdminAudit({ silent = false } = {}) {
    if (!isOperator()) return null;
    const target = S.admin.auditTarget;
    const seq = (S.admin.auditSeq || 0) + 1;
    S.admin.auditSeq = seq;
    S.busy.add("admin-audit");
    try {
      const q = target ? `&target_id=${encodeURIComponent(target)}` : "";
      const d = await api(`/api/admin/audit?limit=35${q}`);
      if (seq !== S.admin.auditSeq || target !== S.admin.auditTarget) return d;
      S.admin.audit = d.items || [];
      renderAdminAudit();
      return d;
    } catch (err) {
      if (!silent && seq === S.admin.auditSeq) {
        toast(err instanceof ApiError ? err.message : "Не удалось загрузить audit log.", "err");
        haptic("error");
      }
      return null;
    } finally {
      if (seq === S.admin.auditSeq) {
        S.busy.delete("admin-audit");
        syncAdminBusy();
      }
    }
  }

  function renderAdminAudit() {
    const target = S.admin.auditTarget;
    $("#admin-audit-clear").classList.toggle("hidden", !target);
    $("#admin-audit-scope").textContent = target ? `Фильтр по объекту: ${target}` : "Последние действия игроков и операторов (новые сверху).";
    const box = clear($("#admin-audit-list"));
    if (!S.admin.audit.length) {
      box.append(h("div", { class: "empty-note", text: target ? "По этому объекту записей нет." : "Audit log пока пуст." }));
      return;
    }
    for (const row of S.admin.audit) {
      const details = JSON.stringify(row.details || {});
      const shortDetails = details.length > 170 ? `${details.slice(0, 170)}…` : details;
      box.append(
        h(
          "div",
          { class: "list-row" },
          h(
            "div",
            { class: "list-main" },
            h("div", { class: "list-title", text: AUDIT_LABELS[row.action] || row.action }),
            h("div", {
              class: "list-sub",
              text: `${fmtTime(row.created_at)} · actor ${row.actor_id} · ${row.target_type}:${shortId(row.target_id) === "—" ? "" : row.target_id.length > 14 ? `${row.target_id.slice(0, 10)}…` : row.target_id}`,
            }),
            details !== "{}" ? h("div", { class: "admin-audit-details", text: shortDetails }) : null,
          ),
          h("button", { class: "btn btn-ghost btn-sm", type: "button", text: "ID", onclick: () => copyText(String(row.target_id)) }),
        ),
      );
    }
  }

  function confirmAdminRotate() {
    const ov = S.admin.overview;
    const seed = ov ? ov.active_seed : null;
    openModal(
      "Ротировать server seed?",
      h("p", { class: "small", text: `Текущий ${seed ? `seed #${seed.seed_id}` : "seed"} будет раскрыт всем игрокам для проверки прошлых раундов, а новый commitment опубликуется сразу в этой же транзакции.` }),
      seed ? h("code", { class: "hash-box", text: seed.public_hash }) : null,
      h("p", { class: "muted small", text: "Если на текущем seed осталась активная партия Mines, сервер вернёт ACTIVE_ROUNDS_ON_SEED — дождись кэшаута или TTL-sweep." }),
      h(
        "div",
        { class: "admin-actions" },
        h("button", { class: "btn btn-ghost", type: "button", text: "Отмена", onclick: closeModal }),
        h("button", { class: "btn btn-gold", type: "button", text: S.busy.has("admin-rotate") ? "Ротация…" : "Раскрыть и ротировать", disabled: S.busy.has("admin-rotate"), onclick: runAdminRotate }),
      ),
    );
  }

  async function runAdminRotate() {
    await locked("admin-rotate", async () => {
      const d = await api("/api/admin/seed/rotate", { method: "POST", body: {}, idem: true, idemKey: adminKey("rotate") });
      resetAdminKey("rotate");
      haptic("success");
      openModal(
        `Seed #${d.revealed.seed_id} раскрыт`,
        h("p", { class: "small", text: `Новый активный seed #${d.active.seed_id}. Раунды и кейсы на раскрытом seed теперь возвращают verified: true в «Честности».` }),
        h("code", { class: "hash-box", text: `revealed sha256: ${d.revealed.public_hash}\nserver_seed:     ${d.revealed.server_seed_hex}\n\nactive #${d.active.seed_id}:   ${d.active.public_hash}` }),
        h("button", { class: "btn btn-primary btn-block", type: "button", text: "Готово", onclick: closeModal }),
      );
      await loadAdminSystem({ silent: true });
      await refreshBoot({ quiet: true });
    });
  }

  function confirmAdminRefund(evt) {
    evt.preventDefault();
    if (!S.admin.bot.enabled) {
      toast("Бот офлайн: задай BOT_TOKEN и перезапусти сервер для refundStarPayment", "err");
      return;
    }
    const charge = $("#admin-charge-id").value.trim();
    if (!/^[A-Za-z0-9_:.=-]{4,128}$/.test(charge)) {
      toast("Укажи telegram_payment_charge_id без пробелов (4–128 символов)", "err");
      return;
    }
    resetAdminKey("refund");
    openModal(
      "Вернуть Stars покупателю?",
      h("p", { class: "small", text: "Будет вызван Bot API refundStarPayment по конкретному платежу. Stars вернутся покупателю через Telegram; сервер развернёт начисление по апдейту refunded_payment (недостача уйдёт в chargeback-удержание)." }),
      h("code", { class: "hash-box", text: charge }),
      h(
        "div",
        { class: "admin-actions" },
        h("button", { class: "btn btn-ghost", type: "button", text: "Отмена", onclick: closeModal }),
        h("button", { class: "btn btn-gold", type: "button", text: "Вызвать refundStarPayment", onclick: () => runAdminRefund(charge) }),
      ),
    );
  }

  async function runAdminRefund(charge) {
    await locked("admin-refund", async () => {
      const d = await api("/api/admin/stars/refund", {
        method: "POST",
        body: { charge_id: charge },
        idem: true,
        idemKey: adminKey("refund"),
        timeoutMs: 16000,
      });
      resetAdminKey("refund");
      $("#admin-charge-id").value = "";
      haptic("success");
      openModal(
        "refundStarPayment принят Bot API",
        h("p", { class: "small", text: `Платёж на ${fmtInt(d.stars)} ⭐ игрока ${d.user_id} · текущий статус записи: ${d.payment_status}.` }),
        h("p", { class: "muted small", text: d.note }),
        h("code", { class: "hash-box", text: d.charge_id }),
        h("button", { class: "btn btn-primary btn-block", type: "button", text: "Закрыть", onclick: closeModal }),
      );
      const jobs = [loadAdminAudit({ silent: true }), loadAdminOverview({ silent: true })];
      if (S.admin.card && String(S.admin.card.user.tg_id) === String(d.user_id)) {
        jobs.push(lookupAdminUser(String(d.user_id), { silent: true }));
      }
      await Promise.all(jobs);
    });
  }

  // --- Quick bets & navigation ---
  function applyBetOp(inputId, op) {
    if (!S.boot) return;
    const limits = S.boot.limits;
    const input = document.getElementById(inputId);
    const current = parseStarsToSparks(input.value, null) ?? limits.min_bet_sparks;
    let next = current;
    if (op === "half") next = Math.max(limits.min_bet_sparks, Math.floor(current / 2));
    else if (op === "double") next = Math.min(limits.max_bet_sparks, current * 2);
    else if (op === "max") next = Math.max(limits.min_bet_sparks, Math.min(limits.max_bet_sparks, S.boot.wallet.balance_sparks));
    input.value = (next / 100).toFixed(next % 100 === 0 ? 0 : 2).replace(/\.00$/, "");
    if (inputId === "dice-bet") renderDiceControls();
    haptic("light");
  }

  function switchView(name) {
    if (name === "admin" && !isOperator()) {
      toast("Админ-панель доступна только ID из ADMIN_IDS", "err");
      return;
    }
    S.view = name;
    $$(".view").forEach((v) => v.classList.toggle("hidden", v.dataset.view !== name));
    $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.nav === name));
    if (name === "top") loadLeaderboard();
    if (name === "games") window.setTimeout(syncMinesStateQuiet, 10);
    if (name === "admin") window.setTimeout(() => loadAdminView({ refresh: true }), 0);
    window.scrollTo({ top: 0, behavior: "auto" });
    haptic("light");
  }

  async function syncMinesStateQuiet() {
    if (S.mines && S.mines.status === "active" && !S.busy.has("mines")) {
      await locked("mines-sync", syncMinesState, { silentError: true });
    }
  }

  function switchGameTab(tab) {
    S.gameTab = tab;
    $$("[data-game-tab]").forEach((b) => b.classList.toggle("active", b.dataset.gameTab === tab));
    $$("[data-game-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.gamePanel !== tab));
    haptic("light");
  }

  function startTimers() {
    window.setInterval(() => {
      if (!S.boot) return;
      tickDailyButton();
      if (S.mines && S.mines.status === "active") renderMines();
    }, 1000);

    window.setInterval(async () => {
      if (document.visibilityState !== "visible" || !S.boot) return;
      try {
        const data = await api("/api/live-drops");
        renderLiveDrops(data.items || []);
      } catch (_err) {
        // Silent background poll; user actions surface errors explicitly.
      }
    }, 25000);
  }

  function bindEvents() {
    document.addEventListener("click", (evt) => {
      const target = evt.target.closest("[data-nav], [data-action], [data-game-tab], [data-mines-count], [data-dice-dir], [data-wheel-mode], [data-board], [data-payout-method], [data-bet-op], [data-admin-sub], [data-admin-pstatus]");
      if (!target) {
        if (evt.target === $("#modal")) closeModal();
        return;
      }
      if (target.dataset.nav) {
        switchView(target.dataset.nav);
        return;
      }
      if (target.dataset.gameTab) return switchGameTab(target.dataset.gameTab);
      if (target.dataset.minesCount) {
        S.minesCount = Number(target.dataset.minesCount);
        renderMines();
        return;
      }
      if (target.dataset.diceDir) {
        S.diceDir = target.dataset.diceDir;
        renderDiceControls();
        return;
      }
      if (target.dataset.wheelMode) {
        if (S.busy.has("wheel")) return;
        S.wheelMode = target.dataset.wheelMode;
        S.wheelAngle = 0;
        $("#wheel-disc").style.transform = "rotate(0deg)";
        $("#wheel-hub").textContent = "×";
        $("#wheel-result").textContent = `Режим: ${target.textContent}`;
        renderWheel();
        return;
      }
      if (target.dataset.board) {
        S.board = target.dataset.board;
        $$("#lb-seg .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.board === S.board));
        loadLeaderboard();
        return;
      }
      if (target.dataset.payoutMethod) {
        S.payoutMethod = target.dataset.payoutMethod;
        renderPayouts();
        return;
      }
      if (target.dataset.betOp) {
        const box = target.closest("[data-bet-for]");
        if (box && !document.getElementById(box.dataset.betFor).disabled) applyBetOp(box.dataset.betFor, target.dataset.betOp);
        return;
      }
      if (target.dataset.adminSub) {
        switchAdminSub(target.dataset.adminSub);
        return;
      }
      if (target.dataset.adminPstatus) {
        if (S.admin.pstatus === target.dataset.adminPstatus) return;
        S.admin.pstatus = target.dataset.adminPstatus;
        S.admin.payouts = [];
        renderAdminPayouts("Загружаем заявки…");
        loadAdminPayouts();
        return;
      }

      const action = target.dataset.action;
      if (!action) return;
      if (action === "retry-boot") return boot();
      if (action === "close-modal") return closeModal();
      if (action === "open-daily") return openDaily();
      if (action === "craft") return craftKey();
      if (action === "mines-start") return startMines();
      if (action === "mines-cashout") return cashoutMines();
      if (action === "dice-play") return playDice();
      if (action === "wheel-play") return playWheel();
      if (action === "open-fairness") {
        switchView("profile");
        $("#fairness-card").scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      if (action === "scroll-topup") {
        switchView("profile");
        $("#topup-card").scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      if (action === "refresh-fairness") {
        return locked("fair-refresh", async () => {
          S.boot.fairness = await api("/api/fairness");
          renderFairness();
          toast("Данные честности обновлены", "ok", 1500);
        });
      }
      if (action === "refresh-history") {
        return locked("hist-refresh", async () => {
          const data = await api("/api/history?limit=25");
          S.boot.recent = { rounds: data.rounds, cases: data.cases, ledger: data.ledger };
          S.boot.payouts.items = data.payouts;
          renderLedger();
          renderRecentRounds();
          renderRecentCases();
          renderPayouts();
          toast("История обновлена", "ok", 1500);
        });
      }
      if (action === "admin-refresh") return loadAdminView({ refresh: true });
      if (action === "admin-me") return isOperator() ? openAdminUser(S.boot.user.tg_id) : undefined;
      if (action === "admin-promos-reload") return loadAdminPromos();
      if (action === "admin-audit-reload") return loadAdminAudit();
      if (action === "admin-audit-all") {
        S.admin.auditTarget = "";
        return loadAdminAudit();
      }
      if (action === "admin-seed-rotate") return confirmAdminRotate();
      if (action === "payout-max") {
        if (!S.boot) return;
        const { rules } = S.boot.payouts;
        const cap = Math.max(0, Math.min(rules.max_sparks, rules.daily_remaining_sparks, S.boot.wallet.balance_sparks));
        $("#payout-amount").value = (cap / 100).toFixed(cap % 100 === 0 ? 0 : 2).replace(/\.00$/, "");
        renderPayouts();
        return;
      }
      if (action === "copy-ref") {
        const r = S.boot ? S.boot.user.referral : null;
        if (r) copyText(r.link || `/start ${r.code}`);
        return;
      }
      if (action === "share-ref") {
        const r = S.boot ? S.boot.user.referral : null;
        if (!r) return;
        if (r.link) {
          const share = `https://t.me/share/url?url=${encodeURIComponent(r.link)}&text=${encodeURIComponent("Залетай в NOVADROP — ежедневный кейс и мини-игры на Stars")}`;
          openExternal(share, true);
        } else {
          copyText(`/start ${r.code}`);
        }
      }
    });

    $("#promo-form").addEventListener("submit", redeemPromo);
    $("#payout-form").addEventListener("submit", submitPayout);
    $("#payout-amount").addEventListener("input", renderPayouts);
    $("#seed-form").addEventListener("submit", saveClientSeed);
    $("#admin-user-form").addEventListener("submit", (evt) => {
      evt.preventDefault();
      lookupAdminUser($("#admin-tgid").value);
    });
    $("#admin-grant-form").addEventListener("submit", grantAdminUser);
    $("#admin-block-form").addEventListener("submit", toggleAdminBlock);
    $("#admin-promo-form").addEventListener("submit", createAdminPromo);
    $("#admin-refund-form").addEventListener("submit", confirmAdminRefund);
    for (const [formId, keyName] of [
      ["#admin-grant-form", "grant"],
      ["#admin-block-form", "block"],
      ["#admin-promo-form", "promo"],
    ]) {
      $(formId).addEventListener("input", () => resetAdminKey(keyName));
    }
    $("#admin-charge-id").addEventListener("input", () => resetAdminKey("refund"));
    $("#verify-form").addEventListener("submit", (evt) => {
      evt.preventDefault();
      const kind = $("#verify-kind").value;
      const id = $("#verify-id").value.trim().toLowerCase();
      if (!/^[0-9a-f]{32}$/.test(id)) {
        toast("ID объекта — 32 hex-символа (возьми из карточки раунда/кейса)", "err");
        return;
      }
      runVerify(kind, id);
    });

    const onChance = (raw) => {
      const n = Number(raw);
      if (Number.isFinite(n)) {
        S.diceChance = Math.max(5, Math.min(95, Math.round(n)));
        renderDiceControls();
      }
    };
    $("#dice-chance-range").addEventListener("input", (e) => onChance(e.target.value));
    $("#dice-chance-num").addEventListener("change", (e) => onChance(e.target.value));
    $("#dice-bet").addEventListener("input", () => S.boot && renderDiceControls());
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
    });
  }

  initMinesGrid();
  bindEvents();
  boot();
})();
