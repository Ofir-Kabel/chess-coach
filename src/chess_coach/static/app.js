import { Chessground } from "/static/vendor/chessground.min.js";

const view = document.getElementById("view");
const PAGE_SIZE = 50;

// ---------- helpers ----------
async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(`${path}: ${res.status} ${body.detail || res.statusText}`);
  }
  return res.json();
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

function fmtClock(sec) {
  if (sec == null) return "";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function fmtDate(ts) {
  return new Date(ts * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

// ---------- move classification ----------
const CLASS_ORDER = ["great", "best", "excellent", "good", "inaccuracy", "mistake", "miss", "blunder"];
const GOOD = new Set(["great", "best", "excellent", "good"]);
const SHOW_BADGE = new Set(["great", "inaccuracy", "mistake", "miss", "blunder"]);
const SYMBOL = { great: "!", best: "★", excellent: "👍", good: "✓", inaccuracy: "?!", mistake: "?", miss: "✗", blunder: "??" };
const LABEL = {
  great: "a great move", best: "the best move", excellent: "excellent", good: "good",
  inaccuracy: "an inaccuracy", mistake: "a mistake", miss: "a miss", blunder: "a blunder",
};
const LABEL_TITLE = {
  great: "Great", best: "Best", excellent: "Excellent", good: "Good",
  inaccuracy: "Inaccuracy", mistake: "Mistake", miss: "Miss", blunder: "Blunder",
};
const clsColor = (c) => getComputedStyle(document.documentElement).getPropertyValue(`--c-${c}`).trim();

function badge(cls) {
  return `<span class="badge" style="background:var(--c-${cls})" title="${LABEL_TITLE[cls]}">${SYMBOL[cls]}</span>`;
}

// icon drawn in the top-right corner of the destination square (square = 100x100 units)
function badgeSvg(cls) {
  return `<g transform="translate(62 -2)"><circle cx="20" cy="20" r="19" fill="${clsColor(cls)}" stroke="#fff" stroke-width="3"/>
    <text x="20" y="27" text-anchor="middle" font-size="${SYMBOL[cls].length > 1 ? 18 : 22}" font-weight="900" fill="#fff" font-family="Segoe UI, sans-serif">${SYMBOL[cls]}</text></g>`;
}

// white-POV winning chances 0..100 (same formula as the server)
function winPct(s) {
  if ("winner" in s) return s.winner === "white" ? 100 : 0;
  if ("mate" in s) return s.mate > 0 ? 100 : 0;
  const cp = Math.max(-1000, Math.min(1000, s.cp));
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * cp)) - 1);
}

function fmtScore(s, short = false) {
  if (!s) return "";
  if ("winner" in s) return s.winner === "white" ? "1-0" : "0-1";
  if ("mate" in s) return short ? `M${Math.abs(s.mate)}` : `${s.mate > 0 ? "" : "-"}M${Math.abs(s.mate)}`;
  if (Math.abs(s.cp) < 5) return "0.0";
  const v = (s.cp / 100).toFixed(1);
  if (short) return Math.abs(s.cp / 100).toFixed(1);
  return s.cp > 0 ? `+${v}` : v;
}

function showError(err) {
  console.error(err);
  view.innerHTML = `<div class="page"><div class="card empty">Error: ${esc(err.message)}</div></div>`;
}

// ---------- router ----------
function route() {
  const hash = location.hash || "#/";
  const current = hash.startsWith("#/profile") ? "profile" : "games";
  document.querySelectorAll(".nav-item").forEach((a) => a.classList.toggle("active", a.dataset.route === current));
  if (review) review.destroy();
  review = null;
  const m = hash.match(/^#\/game\/([\w-]+)(?:\/(\d+))?/);
  if (m) return openReview(m[1], Number(m[2] || 0)).catch(showError);
  const p = hash.match(/^#\/page\/(\d+)/);
  return renderGames(p ? Number(p[1]) : 0).catch(showError);
}
window.addEventListener("hashchange", route);

document.getElementById("sync").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.querySelector("span").textContent = "Syncing…";
  try {
    const r = await api("/api/sync", { method: "POST" });
    btn.querySelector("span").textContent = `+${r.added} games`;
    if (!location.hash.startsWith("#/game")) route();
  } catch (err) {
    alert(err.message);
    btn.querySelector("span").textContent = "Sync games";
  } finally {
    btn.disabled = false;
  }
});

// ---------- games list ----------
async function renderGames(page) {
  const games = await api(`/api/games?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`);
  if (!games.length && page === 0) {
    view.innerHTML = `<div class="page"><h1>Games</h1><div class="card empty">No games yet. Click <b>Sync games</b>.</div></div>`;
    return;
  }
  const rows = games
    .map((g) => {
      const me = { name: "You", rating: g.my_rating };
      const opp = { name: g.opponent, rating: g.opponent_rating };
      const [w, b] = g.my_color === "white" ? [me, opp] : [opp, me];
      const sym = { win: "+", loss: "−", draw: "=" }[g.outcome];
      return `<tr class="row" data-id="${g.uuid}">
        <td class="muted">${esc(g.time_class)}</td>
        <td class="players">
          <div><span class="dot white"></span>${esc(w.name)} <span class="rating">(${w.rating ?? "?"})</span></div>
          <div><span class="dot black"></span>${esc(b.name)} <span class="rating">(${b.rating ?? "?"})</span></div>
        </td>
        <td><span class="res ${g.outcome}">${sym}</span></td>
        <td class="muted">${esc(g.result_code)}</td>
        <td class="acc-cell" data-id="${g.uuid}">${g.accuracy != null ? `<b>${g.accuracy.toFixed(1)}</b>` : '<span class="muted">—</span>'}</td>
        <td class="muted">${fmtDate(g.end_time)}</td>
        <td><a class="btn btn-green" href="#/game/${g.uuid}">Review</a></td>
      </tr>`;
    })
    .join("");
  view.innerHTML = `<div class="page">
    <h1>Games</h1>
    <div class="card">
      <table class="games-table">
        <thead><tr><th></th><th>Players</th><th>Result</th><th></th><th>Accuracy</th><th>Date</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <div class="pager">
        ${page > 0 ? `<a class="btn" href="#/page/${page - 1}">‹ Newer</a>` : ""}
        ${games.length === PAGE_SIZE ? `<a class="btn" href="#/page/${page + 1}">Older ›</a>` : ""}
      </div>
    </div>
  </div>`;
  view.querySelectorAll("tr.row").forEach((tr) =>
    tr.addEventListener("click", (e) => {
      if (!e.target.closest("a")) location.hash = `#/game/${tr.dataset.id}`;
    }),
  );
}

// ---------- review ----------
let review = null;

class Review {
  constructor(data, reviewResp) {
    this.data = data;
    this.rv = reviewResp.review; // null until the game has been analysed
    this.status = reviewResp.status;
    this.showEngine = false;
    this.showMarks = true;
    this.game = data.game;
    this.moves = data.moves;
    this.ply = 0; // 0 = start position
    this.orientation = this.game.my_color;
    this.onKey = this.onKey.bind(this);
    this.onResize = () => this.cg && this.cg.redrawAll();
    this.render();
    document.addEventListener("keydown", this.onKey);
    window.addEventListener("resize", this.onResize);
  }

  destroy() {
    this.destroyed = true;
    clearTimeout(this.pollTimer);
    document.removeEventListener("keydown", this.onKey);
    window.removeEventListener("resize", this.onResize);
    if (this.cg) this.cg.destroy();
  }

  render() {
    const g = this.game;
    view.innerHTML = `<div class="review">
      <div class="board-col">
        <div class="eval-bar ${this.orientation === "black" ? "flipped" : ""}" id="eval"><div class="fill"></div><div class="val"></div></div>
        <div class="board-stack board-size">
          <div class="player-bar" id="bar-top"></div>
          <div id="board"></div>
          <div class="player-bar" id="bar-bottom"></div>
        </div>
      </div>
      <aside class="side">
        <div class="side-head">Game Review</div>
        <div id="coach"></div>
        <div class="side-body">
          <div class="moves" id="moves"></div>
        </div>
        <div class="side-foot">
          <button class="btn" data-nav="first" title="Start (Home)">⏮</button>
          <button class="btn" data-nav="prev" title="Previous (←)">◀</button>
          <button class="btn" data-nav="next" title="Next (→)">▶</button>
          <button class="btn" data-nav="last" title="End (End)">⏭</button>
          <button class="btn" data-nav="flip" title="Flip board (F)">⇅</button>
          <button class="btn" data-nav="engine" title="Show engine's best move in this position (E)">💡</button>
          <button class="btn btn-green" data-nav="marks" title="King squares and hanging pieces (K)">♚</button>
          <a class="btn" href="${esc(g.url)}" target="_blank" rel="noopener" title="Open on chess.com">↗</a>
        </div>
      </aside>
    </div>`;
    this.cg = Chessground(document.getElementById("board"), {
      fen: this.data.start_fen,
      orientation: this.orientation,
      coordinates: true,
      movable: { color: undefined },
      draggable: { enabled: false },
      selectable: { enabled: false },
      drawable: { enabled: true, visible: true },
      animation: { enabled: true, duration: 150 },
    });
    view.querySelectorAll("[data-nav]").forEach((b) =>
      b.addEventListener("click", () => this.nav(b.dataset.nav)),
    );
    this.renderMoves();
    this.goto(0);
  }

  renderMoves() {
    let html = "";
    for (let i = 0; i < this.moves.length; i += 2) {
      const cell = (m) => {
        if (!m) return "<div></div>";
        const r = this.rv && this.rv.moves[m.ply - 1];
        const icon = r && SHOW_BADGE.has(r.cls) ? badge(r.cls) : "";
        return `<div class="mv" data-ply="${m.ply}">${icon}${esc(m.san)}<span class="clk">${fmtClock(m.clock)}</span></div>`;
      };
      html += `<div class="move-row"><div class="num">${i / 2 + 1}.</div>${cell(this.moves[i])}${cell(this.moves[i + 1])}</div>`;
    }
    const el = document.getElementById("moves");
    el.innerHTML = html;
    el.querySelectorAll(".mv").forEach((d) => d.addEventListener("click", () => this.goto(Number(d.dataset.ply))));
  }

  // clock shown for each side = their clock after their latest move at this ply
  clockAt(color) {
    for (let i = this.ply - 1; i >= 0; i--) if (this.moves[i].color === color) return this.moves[i].clock;
    const tc = this.data.headers.TimeControl || "";
    return tc.includes("/") ? null : parseInt(tc, 10) || null; // daily games have no clock
  }

  renderBars() {
    const g = this.game;
    const me = { name: "You", rating: g.my_rating, color: g.my_color };
    const opp = { name: g.opponent, rating: g.opponent_rating, color: g.my_color === "white" ? "black" : "white" };
    const bottom = this.orientation === g.my_color ? me : opp;
    const top = bottom === me ? opp : me;
    const bar = (p) => `<div class="avatar">${p.color === "white" ? "♔" : "♚"}</div>
      <span class="name">${esc(p.name)}</span><span class="rating">(${p.rating ?? "?"})</span>
      <span class="clock ${p.color === "white" ? "white-side" : ""}">${fmtClock(this.clockAt(p.color))}</span>`;
    document.getElementById("bar-top").innerHTML = bar(top);
    document.getElementById("bar-bottom").innerHTML = bar(bottom);
  }

  goto(ply) {
    this.ply = Math.max(0, Math.min(ply, this.moves.length));
    const m = this.moves[this.ply - 1];
    this.cg.set({
      fen: m ? m.fen : this.data.start_fen,
      lastMove: m ? [m.from, m.to] : undefined,
      check: m && m.check ? (m.color === "white" ? "black" : "white") : false,
      turnColor: m ? (m.color === "white" ? "black" : "white") : "white",
    });
    document.querySelectorAll(".mv.active").forEach((d) => d.classList.remove("active"));
    const active = document.querySelector(`.mv[data-ply="${this.ply}"]`);
    if (active) {
      active.classList.add("active");
      active.scrollIntoView({ block: "nearest" });
    }
    this.renderBars();
    this.afterGoto();
  }

  // ---- analysis overlays ----
  afterGoto() {
    this.renderEval();
    this.renderShapes();
    this.renderCoach();
  }

  // engine score of the position currently on the board (white POV)
  scoreNow() {
    if (!this.rv) return null;
    return this.ply === 0 ? this.rv.start_score : this.rv.moves[this.ply - 1].eval_after;
  }

  renderEval() {
    const bar = document.getElementById("eval");
    const s = this.scoreNow();
    bar.style.visibility = s ? "visible" : "hidden";
    if (!s) return;
    const wp = winPct(s);
    bar.querySelector(".fill").style.height = `${wp}%`; // white's share, anchored on white's side
    const val = bar.querySelector(".val");
    val.textContent = fmtScore(s, true);
    // label sits at the end of the bar belonging to the side that is better
    const whiteBetter = wp >= 50;
    const atBottom = whiteBetter === (this.orientation === "white");
    val.style.top = atBottom ? "auto" : "4px";
    val.style.bottom = atBottom ? "4px" : "auto";
    val.style.color = whiteBetter ? "#000" : "#fff";
  }

  renderShapes() {
    const shapes = [];
    const custom = new Map();
    const r = this.rv && this.ply > 0 ? this.rv.moves[this.ply - 1] : null;
    const marks = r ? r.explain.marks : this.rv && this.rv.start_marks;
    if (marks && this.showMarks) {
      const add = (sq, cls) => custom.set(sq, custom.has(sq) ? `${custom.get(sq)} ${cls}` : cls);
      marks.hanging.forEach((sq) => add(sq, "hanging"));
      marks.king.danger.forEach((sq) => add(sq, "king-danger"));
      marks.king.blocked.forEach((sq) => add(sq, "king-blocked"));
      marks.king.escape.forEach((sq) => add(sq, "king-escape"));
    }
    if (r) {
      shapes.push({ orig: r.uci.slice(2, 4), customSvg: { html: badgeSvg(r.cls), center: "orig" } });
      if (r.best_uci && r.uci !== r.best_uci && !GOOD.has(r.cls)) {
        shapes.push({ orig: r.best_uci.slice(0, 2), dest: r.best_uci.slice(2, 4), brush: "green" });
      }
    }
    if (this.showEngine && this.rv) {
      const next = this.rv.moves[this.ply]; // lines of the current position live on the next move
      if (next && next.lines[0]) {
        const pv = next.lines[0].pv;
        shapes.push({ orig: pv[0].slice(0, 2), dest: pv[0].slice(2, 4), brush: "blue" });
        if (pv[1]) shapes.push({ orig: pv[1].slice(0, 2), dest: pv[1].slice(2, 4), brush: "paleBlue" });
      }
    }
    this.cg.set({ drawable: { autoShapes: shapes }, highlight: { lastMove: true, check: true, custom } });
  }

  renderCoach() {
    const el = document.getElementById("coach");
    if (!this.rv) return this.renderAnalyzePrompt(el);
    if (this.ply === 0) return this.renderSummary(el);
    const r = this.rv.moves[this.ply - 1];
    const who = r.color === this.game.my_color ? "You" : esc(this.game.opponent);
    const ex = r.explain;
    const reasons = ex.reasons.length ? `<ul>${ex.reasons.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "";
    let best = "";
    if (r.best_uci && r.uci !== r.best_uci) {
      best = `<div class="best"><b>Best: ${esc(r.best_san)}</b> (${fmtScore(r.lines[0].score)}). ${esc(ex.best_reason || "")}</div>`;
    }
    const principle = ex.principle
      ? `<div class="principle"><b>Principle: ${esc(ex.principle.name)}.</b> ${esc(ex.principle.text)}</div>`
      : "";
    const k = ex.marks.king;
    const legend =
      this.showMarks && (k.danger.length || ex.marks.hanging.length)
        ? `<div class="legend">
            ${k.danger.length ? `<span><i class="sw king-danger"></i>attacked next to the king</span>` : ""}
            ${k.blocked.length ? `<span><i class="sw king-blocked"></i>own piece blocks the king</span>` : ""}
            ${k.escape.length ? `<span><i class="sw king-escape"></i>safe king square</span>` : ""}
            ${ex.marks.hanging.length ? `<span><i class="sw hanging"></i>piece under-protected</span>` : ""}
          </div>`
        : "";
    el.innerHTML = `<div class="coach">
      <div class="coach-avatar">♞</div>
      <div class="bubble">
        <div class="title">${badge(r.cls)} ${who}: ${esc(r.san)} is ${LABEL[r.cls]}</div>
        <div class="muted" style="color:#666">Eval ${fmtScore(r.eval_before)} → ${fmtScore(r.eval_after)} · ${esc(ex.phase)}</div>
        ${reasons}
        ${best}
        ${principle}
      </div>
    </div>${legend}`;
  }

  renderSummary(el) {
    const s = this.rv.summary;
    const g = this.game;
    const [wName, bName] = g.my_color === "white" ? ["You", g.opponent] : [g.opponent, "You"];
    const rows = CLASS_ORDER.map(
      (c) => `<tr><td class="n">${s.white.counts[c]}</td><td>${badge(c)} ${LABEL_TITLE[c]}</td><td class="n">${s.black.counts[c]}</td></tr>`,
    ).join("");
    el.innerHTML = `<div class="summary">
      <table>
        <tr><td class="n">${esc(wName)}</td><td></td><td class="n">${esc(bName)}</td></tr>
        <tr><td class="n acc">${s.white.accuracy ?? "—"}</td><td class="muted" style="text-align:center">Accuracy</td><td class="n acc">${s.black.accuracy ?? "—"}</td></tr>
        ${rows}
      </table>
      <div class="muted" style="font-size:12px;margin-top:6px">Stockfish depth ${this.status.depth}. Press → to step through the game.</div>
    </div>`;
  }

  renderAnalyzePrompt(el) {
    const st = this.status || { state: "none" };
    if (st.state === "queued" || st.state === "running") {
      const pct = st.total ? Math.round((100 * st.done) / st.total) : 0;
      el.innerHTML = `<div class="summary"><b>Analyzing with Stockfish…</b>
        <div class="progress"><div style="width:${pct}%"></div></div>
        <span class="muted">${st.state === "queued" ? "Waiting in queue" : `${st.done}/${st.total} positions`}</span></div>`;
      this.pollTimer = setTimeout(() => this.poll(), 1000);
      return;
    }
    const err = st.state === "error" ? `<div style="color:var(--c-blunder);margin-top:8px">${esc(st.error)}</div>` : "";
    el.innerHTML = `<div class="summary" style="text-align:center;padding:20px">
      <button class="btn btn-green" id="analyze">Analyze this game</button>${err}</div>`;
    el.querySelector("#analyze").addEventListener("click", async () => {
      this.status = await api(`/api/games/${this.game.uuid}/analyze`, { method: "POST" });
      this.renderCoach();
    });
  }

  async poll() {
    if (this.destroyed) return;
    const resp = await api(`/api/games/${this.game.uuid}/review`).catch(showError);
    if (!resp || this.destroyed) return;
    this.status = resp.status;
    if (resp.review) {
      this.rv = resp.review;
      this.renderMoves();
      this.goto(this.ply);
    } else {
      this.renderCoach();
    }
  }

  nav(what) {
    if (what === "first") this.goto(0);
    else if (what === "prev") this.goto(this.ply - 1);
    else if (what === "next") this.goto(this.ply + 1);
    else if (what === "last") this.goto(this.moves.length);
    else if (what === "flip") {
      this.orientation = this.orientation === "white" ? "black" : "white";
      this.cg.set({ orientation: this.orientation });
      document.getElementById("eval").classList.toggle("flipped", this.orientation === "black");
      this.renderBars();
      this.renderEval();
    } else if (what === "engine") {
      this.showEngine = !this.showEngine;
      document.querySelector('[data-nav="engine"]').classList.toggle("btn-green", this.showEngine);
      this.renderShapes();
    } else if (what === "marks") {
      this.showMarks = !this.showMarks;
      document.querySelector('[data-nav="marks"]').classList.toggle("btn-green", this.showMarks);
      this.renderShapes();
    }
  }

  onKey(e) {
    const map = { ArrowLeft: "prev", ArrowRight: "next", Home: "first", End: "last", ArrowUp: "first", ArrowDown: "last", f: "flip", e: "engine", k: "marks" };
    if (map[e.key]) {
      e.preventDefault();
      this.nav(map[e.key]);
    }
  }
}

async function openReview(uuid, ply) {
  view.innerHTML = `<div class="empty">Loading…</div>`;
  const [data, rv] = await Promise.all([api(`/api/games/${uuid}/moves`), api(`/api/games/${uuid}/review`)]);
  review = new Review(data, rv);
  if (ply) review.goto(ply);
}

route();
