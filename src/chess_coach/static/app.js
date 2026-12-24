import { Chessground } from "/static/vendor/chessground.min.js";
import { renderTraining, destroyTraining } from "/static/training.js";

const view = document.getElementById("view");
const PAGE_SIZE = 50;

// ---------- lifecycle: lets a launcher-started server stop when this window closes ----------
const beat = () => fetch("/api/heartbeat", { method: "POST", keepalive: true }).catch(() => {});
beat();
setInterval(beat, 5000);
// "closing" is cancelled by the next heartbeat, so a reload does not stop the server
window.addEventListener("pagehide", () => navigator.sendBeacon("/api/closing"));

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

const ratingText = (r) => (r == null ? "" : `(${r})`);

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
  const current = hash.startsWith("#/profile") ? "profile" : hash.startsWith("#/training") ? "training" : "games";
  document.querySelectorAll(".nav-item").forEach((a) => a.classList.toggle("active", a.dataset.route === current));
  if (review) review.destroy();
  review = null;
  destroyTraining();
  if (current === "training") return renderTraining(view, hash.split("/")[2]).catch(showError);
  const m = hash.match(/^#\/game\/([\w-]+)(?:\/(\d+))?/);
  if (m) return openReview(m[1], Number(m[2] || 0)).catch(showError);
  if (current === "profile") return renderProfile().catch(showError);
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
          <div><span class="dot white"></span>${esc(w.name)} <span class="rating">${ratingText(w.rating)}</span></div>
          <div><span class="dot black"></span>${esc(b.name)} <span class="rating">${ratingText(b.rating)}</span></div>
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

// ---------- profile ----------
let profileTimer = null;

async function renderProfile() {
  clearTimeout(profileTimer);
  const [p, q] = await Promise.all([api("/api/profile"), api("/api/analyze/status")]);
  const busy = q.queued + q.running;
  const queueNote = busy
    ? `<span class="muted">Analyzing… ${busy} game${busy > 1 ? "s" : ""} left in the queue. This page refreshes itself.</span>`
    : "";
  const header = `<div style="display:flex;align-items:center;gap:12px;margin-bottom:16px;flex-wrap:wrap">
      <h1 style="margin:0">Your Profile</h1>
      <button class="btn btn-green" id="analyze-more">Analyze 20 more games</button>${queueNote}
    </div>`;
  if (!p.games_analyzed) {
    view.innerHTML = `<div class="page">${header}<div class="card empty">No analyzed games yet. Click <b>Analyze 20 more games</b> (≈1 min per game).</div></div>`;
  } else {
    const pg = p.per_game;
    const tiles = [
      ["Games analyzed", p.games_analyzed],
      ["Average accuracy", p.avg_accuracy ?? "—"],
      ["Blunders per game", pg.blunder],
      ["Mistakes + misses per game", Math.round((pg.mistake + pg.miss) * 100) / 100],
      ["Errors made under time pressure", `${p.time_pressure_pct}%`],
    ]
      .map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`)
      .join("");
    const phases = Object.entries(p.phase_accuracy)
      .map(
        ([ph, v]) => `<div class="stat"><div class="k">${ph[0].toUpperCase() + ph.slice(1)} accuracy</div>
          <div class="v">${v ?? "—"}</div><div class="bar"><div style="width:${v ?? 0}%;background:var(--green)"></div></div></div>`,
      )
      .join("");
    const maxCost = Math.max(1, ...p.weaknesses.map((w) => w.cost));
    const weak = p.weaknesses
      .map(
        (w, i) => `<div class="weak">
          <h3><span>${i < 3 ? `<span class="rank">#${i + 1}</span>` : ""}${esc(w.name)}</span>
            <span class="muted" style="font-weight:400;font-size:13px">${w.count}× · in ${w.games_pct}% of games</span></h3>
          <div class="bar" title="Winning chances lost: ${w.cost} points"><div style="width:${(100 * w.cost) / maxCost}%;background:var(--c-mistake)"></div></div>
          <p style="margin:8px 0 4px">${esc(w.principle)}</p>
          <p class="drill"><b>Practice:</b> ${esc(w.drill)}</p>
          ${w.examples.length ? `<div class="examples">${w.examples
            .map((e) => `<a href="#/game/${e.uuid}/${e.ply}" title="${esc(e.text)}">${badge(e.cls)} ${esc(e.san)}</a>`)
            .join("")}</div>` : ""}
        </div>`,
      )
      .join("");
    const openings = p.openings
      .map(
        (o) => `<tr><td>${esc(o.name)}</td><td class="muted">${o.color}</td><td>${o.games}</td>
          <td><div class="bar" style="width:120px;display:inline-block;vertical-align:middle"><div style="width:${o.score_pct}%;background:var(--green)"></div></div> ${o.score_pct}%</td></tr>`,
      )
      .join("");
    view.innerHTML = `<div class="page">${header}
      <div class="grid tiles">${tiles}</div>
      <div class="grid">
        <div class="stat"><div class="k">Accuracy per game (analyzed games)</div><div class="chart" id="chart-acc"></div></div>
        <div class="stat"><div class="k">Rating over time (${esc(p.rating.time_class || "")})</div><div class="chart" id="chart-rating"></div></div>
      </div>
      <div class="grid">${phases}</div>
      <h2>What to work on</h2>
      <p class="muted" style="margin-top:-6px">Ranked by how much winning chance each habit cost you. Click a move to see it on the board.</p>
      ${weak || '<div class="card empty">No recurring weaknesses yet.</div>'}
      <h2>Your openings (all games)</h2>
      <div class="card"><table class="games-table"><thead><tr><th>Opening</th><th>You played</th><th>Games</th><th>Score</th></tr></thead><tbody>${openings}</tbody></table></div>
    </div>`;
    lineChart(document.getElementById("chart-acc"), p.trend.filter((g) => g.accuracy != null), {
      y: (g) => g.accuracy, yMin: 0, yMax: 100,
      tip: (g) => `${fmtDate(g.end_time)} · vs ${esc(g.opponent)} · ${g.outcome}<br><b>${g.accuracy}</b> accuracy`,
      href: (g) => `#/game/${g.uuid}`,
    });
    lineChart(document.getElementById("chart-rating"), p.rating.points, {
      y: (d) => d.rating,
      tip: (d) => `${fmtDate(d.end_time)}<br><b>${d.rating}</b>`,
    });
  }
  document.getElementById("analyze-more").addEventListener("click", async () => {
    await api("/api/analyze/recent?n=20", { method: "POST" });
    renderProfile().catch(showError);
  });
  if (busy) profileTimer = setTimeout(() => location.hash === "#/profile" && renderProfile().catch(showError), 15000);
}

// Single-series SVG line chart with a hover crosshair + tooltip.
function lineChart(el, data, { y, yMin, yMax, tip, href }) {
  if (data.length < 2) {
    el.innerHTML = `<div class="muted" style="padding:30px 0">Not enough data yet.</div>`;
    return;
  }
  const W = 560, H = 190, L = 34, R = 8, T = 10, B = 24;
  const ys = data.map(y);
  const lo = yMin ?? Math.floor((Math.min(...ys) - 10) / 10) * 10;
  const hi = yMax ?? Math.ceil((Math.max(...ys) + 10) / 10) * 10;
  const px = (i) => L + ((W - L - R) * i) / (data.length - 1);
  const py = (v) => T + ((H - T - B) * (hi - v)) / (hi - lo);
  const ticks = [lo, (lo + hi) / 2, hi];
  const path = data.map((d, i) => `${i ? "L" : "M"}${px(i).toFixed(1)},${py(y(d)).toFixed(1)}`).join("");
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="line-chart" role="img">
      ${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${py(t)}" y2="${py(t)}" class="grid-line"/><text x="${L - 6}" y="${py(t) + 4}" class="axis" text-anchor="end">${Math.round(t)}</text>`).join("")}
      <text x="${L}" y="${H - 6}" class="axis">${fmtDate(data[0].end_time)}</text>
      <text x="${W - R}" y="${H - 6}" class="axis" text-anchor="end">${fmtDate(data[data.length - 1].end_time)}</text>
      <path d="${path}" class="series"/>
      <line class="cross" y1="${T}" y2="${H - B}" visibility="hidden"/>
      <circle class="dot-hover" r="5" visibility="hidden"/>
      <rect x="${L}" y="0" width="${W - L - R}" height="${H}" fill="transparent" class="hit"/>
    </svg><div class="tip" hidden></div>`;
  const svg = el.querySelector("svg");
  const cross = svg.querySelector(".cross");
  const dot = svg.querySelector(".dot-hover");
  const tipEl = el.querySelector(".tip");
  let idx = -1;
  const hit = svg.querySelector(".hit");
  hit.addEventListener("mousemove", (e) => {
    const box = svg.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * W;
    idx = Math.max(0, Math.min(data.length - 1, Math.round(((x - L) / (W - L - R)) * (data.length - 1))));
    const d = data[idx];
    cross.setAttribute("x1", px(idx)); cross.setAttribute("x2", px(idx));
    dot.setAttribute("cx", px(idx)); dot.setAttribute("cy", py(y(d)));
    cross.setAttribute("visibility", "visible"); dot.setAttribute("visibility", "visible");
    tipEl.innerHTML = tip(d);
    tipEl.hidden = false;
    const left = (px(idx) / W) * box.width;
    tipEl.style.left = `${Math.min(left, box.width - 170)}px`;
    tipEl.style.top = `${(py(y(d)) / H) * box.height - 54}px`;
  });
  hit.addEventListener("mouseleave", () => {
    cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden");
    tipEl.hidden = true;
  });
  if (href) {
    hit.style.cursor = "pointer";
    hit.addEventListener("click", () => idx >= 0 && (location.hash = href(data[idx])));
  }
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
    this.explore = null; // {stack, baseDests, busy, error} while trying your own moves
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
          <button class="btn btn-green" data-nav="marks" title="King squares, hanging pieces and your least active piece (K)">♚</button>
          <button class="btn" data-nav="explore" title="Try a different move: drag the pieces (X)">♟</button>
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
    el.querySelectorAll(".mv").forEach((d) => d.addEventListener("click", () => {
        if (this.explore) this.exitExplore();
        this.goto(Number(d.dataset.ply));
      }));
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
      <span class="name">${esc(p.name)}</span><span class="rating">${ratingText(p.rating)}</span>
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
    if (this.explore && this.explore.stack.length) return this.explore.stack.at(-1).rec.eval_after;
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
    const r = this.shownRec();
    const marks = r ? r.explain.marks : this.rv && this.rv.start_marks;
    if (marks && this.showMarks) {
      const add = (sq, cls) => custom.set(sq, custom.has(sq) ? `${custom.get(sq)} ${cls}` : cls);
      marks.hanging.forEach((sq) => add(sq, "hanging"));
      marks.king.danger.forEach((sq) => add(sq, "king-danger"));
      marks.king.blocked.forEach((sq) => add(sq, "king-blocked"));
      marks.king.escape.forEach((sq) => add(sq, "king-escape"));
      if (marks.weak) add(marks.weak, "weak-piece");
    }
    if (r) {
      shapes.push({ orig: r.uci.slice(2, 4), customSvg: { html: badgeSvg(r.cls), center: "orig" } });
      // the best move is always marked (green) when it differs from the move played
      if (r.best_uci && r.uci !== r.best_uci) {
        shapes.push({ orig: r.best_uci.slice(0, 2), dest: r.best_uci.slice(2, 4), brush: "green" });
      }
      // where the engine expects the opponent to go next after an explored move (red)
      const top = this.explore && this.explore.stack.at(-1);
      if (top && !top.over && r.reply_pv[0]) {
        shapes.push({ orig: r.reply_pv[0].slice(0, 2), dest: r.reply_pv[0].slice(2, 4), brush: "red" });
      }
      // a better square for your least active piece (yellow)
      const wp = this.showMarks && r.explain.weak_piece;
      if (wp && wp.ideas.length) shapes.push({ orig: wp.square, dest: wp.ideas[0].to, brush: "yellow" });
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

  // the move record whose feedback is on screen: the last explored move, or the game move
  shownRec() {
    if (this.explore && this.explore.stack.length) return this.explore.stack.at(-1).rec;
    return this.rv && this.ply > 0 ? this.rv.moves[this.ply - 1] : null;
  }

  legendHtml(marks) {
    if (!this.showMarks || !marks) return "";
    const k = marks.king;
    const items = [
      k.danger.length && `<span><i class="sw king-danger"></i>attacked next to the king</span>`,
      k.blocked.length && `<span><i class="sw king-blocked"></i>own piece blocks the king</span>`,
      k.escape.length && `<span><i class="sw king-escape"></i>safe king square</span>`,
      marks.hanging.length && `<span><i class="sw hanging"></i>piece under-protected</span>`,
      marks.weak && `<span><i class="sw weak-piece"></i>your least active piece</span>`,
    ].filter(Boolean);
    return items.length ? `<div class="legend">${items.join("")}</div>` : "";
  }

  // the coach bubble for one move (used for game moves and for explored moves)
  moveCard(r) {
    const ex = r.explain;
    const mine = r.color === this.game.my_color;
    const who = mine ? "You" : esc(this.game.opponent);
    const list = (a) => (a.length ? `<ul>${a.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "");
    const wb = ex.why_best;
    let best = "";
    if (wb && wb.same_as_played) {
      best = `<div class="best"><b>★ ${who} found the best move.</b> Why it is the best here:${list(wb.reasons)}</div>`;
    } else if (wb) {
      best = `<div class="best"><b>★ Best here: ${esc(wb.san)}</b> (${fmtScore(r.lines[0].score)}). Why:${list(wb.reasons)}</div>`;
    }
    const wp = ex.weak_piece;
    const squares = (n) => `${n} square${n === 1 ? "" : "s"}`;
    const weak = wp
      ? `<div class="tip-weak"><b>Your least active piece:</b> the ${esc(wp.piece)} on ${wp.square}
          (controls ${squares(wp.mobility)}: ${esc(wp.why)}).${
            wp.ideas.length
              ? ` It would do more on ${wp.ideas.map((i) => `${i.to} (${squares(i.mobility)})`).join(" or ")}.`
              : ""
          }</div>`
      : "";
    const leads =
      r.reply_san && r.reply_san.length && (this.explore || !GOOD.has(r.cls))
        ? `<div class="leads">After ${esc(r.san)} the engine expects: <b>${esc(r.reply_san.slice(0, 6).join(" "))}</b></div>`
        : "";
    const principle = ex.principle
      ? `<div class="principle"><b>Principle: ${esc(ex.principle.name)}.</b> ${esc(ex.principle.text)}</div>`
      : "";
    return `<div class="coach">
      <div class="coach-avatar">♞</div>
      <div class="bubble">
        <div class="title">${badge(r.cls)} ${who}: ${esc(r.san)} is ${LABEL[r.cls]}</div>
        <div class="muted" style="color:#666">Eval ${fmtScore(r.eval_before)} → ${fmtScore(r.eval_after)} · ${esc(ex.phase)}</div>
        ${list(ex.reasons)}
        ${leads}
        ${best}
        ${weak}
        ${principle}
      </div>
    </div>${this.legendHtml(ex.marks)}`;
  }

  renderCoach() {
    const el = document.getElementById("coach");
    if (this.explore) return this.renderExplore(el);
    if (!this.rv) return this.renderAnalyzePrompt(el);
    if (this.ply === 0) return this.renderSummary(el);
    el.innerHTML = this.moveCard(this.rv.moves[this.ply - 1]);
    // "best move in the position now" for the side to move (E)
    if (this.showEngine) {
      const next = this.rv.moves[this.ply];
      if (next && next.explain.why_best) {
        const wb = next.explain.why_best;
        el.querySelector(".bubble").insertAdjacentHTML(
          "beforeend",
          `<div class="best now"><b>Best now for ${next.color === this.game.my_color ? "you" : esc(this.game.opponent)}: ${esc(wb.san)}</b>
            <ul>${wb.reasons.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`,
        );
      }
    }
  }

  // ---- explore: play your own moves from the current position ----
  baseFen() {
    return this.ply > 0 ? this.moves[this.ply - 1].fen : this.data.start_fen;
  }

  exploreFen() {
    const s = this.explore.stack;
    return s.length ? s[s.length - 1].fen : this.baseFen();
  }

  async enterExplore() {
    if (this.explore) return;
    clearTimeout(this.pollTimer);
    this.explore = { stack: [], baseDests: {}, busy: true, error: null };
    document.querySelector('[data-nav="explore"]').classList.add("btn-green");
    document.getElementById("board").classList.add("exploring");
    this.renderCoach();
    try {
      this.explore.baseDests = (await api(`/api/explore/legal?fen=${encodeURIComponent(this.baseFen())}`)).dests;
    } catch (err) {
      this.explore.error = err.message;
    }
    this.explore.busy = false;
    this.syncExplore();
  }

  exitExplore() {
    this.explore = null;
    document.querySelector('[data-nav="explore"]').classList.remove("btn-green");
    document.getElementById("board").classList.remove("exploring");
    this.cg.set({
      movable: { color: undefined, dests: undefined },
      draggable: { enabled: false },
      selectable: { enabled: false },
    });
    this.goto(this.ply);
  }

  // board, eval bar, arrows and panel follow the explore stack
  syncExplore() {
    const ex = this.explore;
    const top = ex.stack.at(-1);
    const fen = this.exploreFen();
    const turn = fen.split(" ")[1] === "w" ? "white" : "black";
    const m = this.moves[this.ply - 1];
    const lastMove = top ? [top.rec.uci.slice(0, 2), top.rec.uci.slice(2, 4)] : m ? [m.from, m.to] : undefined;
    const inCheck = top ? top.check : m && m.check;
    const dests = top ? top.dests : ex.baseDests;
    this.cg.set({
      fen,
      lastMove,
      turnColor: turn,
      check: inCheck ? turn : false,
      movable: {
        free: false,
        color: ex.busy || (top && top.over) ? undefined : turn,
        dests: new Map(Object.entries(dests)),
        showDests: true,
        events: { after: (orig, dest) => this.onExploreMove(orig, dest) },
      },
      draggable: { enabled: true },
      selectable: { enabled: true },
    });
    this.renderEval();
    this.renderShapes();
    this.renderCoach();
  }

  async onExploreMove(orig, dest) {
    if (!this.explore || this.explore.busy) return;
    const piece = this.cg.state.pieces.get(dest);
    const lastRank = dest[1] === "8" || dest[1] === "1";
    const promotion = piece && piece.role === "pawn" && lastRank ? "q" : ""; // always queens
    await this.playExplore(orig + dest + promotion);
  }

  async playExplore(uci) {
    const ex = this.explore;
    ex.busy = true;
    ex.error = null;
    this.cg.set({ movable: { color: undefined } });
    this.renderCoach();
    const top = ex.stack.at(-1);
    const prev = top ? top.rec : this.rv && this.ply > 0 ? this.rv.moves[this.ply - 1] : null;
    try {
      const res = await api("/api/explore/move", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fen: this.exploreFen(),
          uci,
          my_color: this.game.my_color,
          ply: this.ply + ex.stack.length + 1,
          prev_cls: prev ? prev.cls : null,
        }),
      });
      if (this.explore !== ex) return; // left explore mode while waiting
      ex.stack.push({ fen: res.fen, rec: res.move, dests: res.dests, over: res.over, check: res.check });
    } catch (err) {
      ex.error = err.message;
    }
    ex.busy = false;
    if (this.explore === ex) this.syncExplore();
  }

  exploreUndo() {
    const ex = this.explore;
    if (!ex || ex.busy || !ex.stack.length) return;
    ex.stack.pop();
    ex.error = null;
    this.syncExplore();
  }

  // the engine's move in the position on the board (its expected reply, or the best move at the start)
  engineMove() {
    const top = this.explore.stack.at(-1);
    if (top) return top.over ? null : top.rec.reply_pv[0] || null;
    const next = this.rv && this.rv.moves[this.ply];
    return next ? next.best_uci : null;
  }

  renderExplore(el) {
    const ex = this.explore;
    const top = ex.stack.at(-1);
    const chips = ex.stack
      .map((s) => `<span class="chip">${badge(s.rec.cls)}${esc(s.rec.san)}</span>`)
      .join("");
    const turn = this.exploreFen().split(" ")[1] === "w" ? "White" : "Black";
    let body;
    if (ex.busy) {
      body = `<div class="coach"><div class="coach-avatar">♞</div><div class="bubble"><div class="title">Analyzing…</div>
        <div class="progress"><div style="width:60%"></div></div></div></div>`;
    } else if (top) {
      const over = top.over === "checkmate" ? "Checkmate!" : top.over ? "The game is drawn." : "";
      body = this.moveCard(top.rec) + (over ? `<div class="legend"><b>${over}</b></div>` : "");
    } else {
      body = `<div class="coach"><div class="coach-avatar">♞</div><div class="bubble">
        <div class="title">Try a different move</div>
        <p style="margin:6px 0 0">Drag a piece (or click it, then a square) to play <b>${turn}</b>'s move from this position.
        You'll see how it compares with the best move and where it leads. You can play both sides.</p></div></div>`;
    }
    const err = ex.error ? `<div class="err">${esc(ex.error)}</div>` : "";
    const canEngine = !ex.busy && this.engineMove();
    el.innerHTML = `<div class="explore-bar">
        <b>Exploring</b>${chips}
        <span class="grow"></span>
        <button class="btn" id="ex-undo" ${ex.busy || !ex.stack.length ? "disabled" : ""} title="Take back (←)">↶ Undo</button>
        <button class="btn" id="ex-engine" ${canEngine ? "" : "disabled"} title="Play the engine's move">🤖 Engine move</button>
        <button class="btn btn-green" id="ex-exit" title="Back to the game (Esc)">Back to game</button>
      </div>${err}${body}`;
    el.querySelector("#ex-undo").addEventListener("click", () => this.exploreUndo());
    el.querySelector("#ex-exit").addEventListener("click", () => this.exitExplore());
    el.querySelector("#ex-engine").addEventListener("click", () => {
      const uci = this.engineMove();
      if (uci) this.playExplore(uci);
    });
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
    if (what === "explore") return this.explore ? this.exitExplore() : this.enterExplore();
    if (this.explore) {
      // inside explore mode the arrows step through your own line, not the game
      if (what === "prev") return this.exploreUndo();
      if (!["flip", "engine", "marks"].includes(what)) return;
    }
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
    const map = { ArrowLeft: "prev", ArrowRight: "next", Home: "first", End: "last", ArrowUp: "first", ArrowDown: "last", f: "flip", e: "engine", k: "marks", x: "explore" };
    if (e.key === "Escape" && this.explore) return this.exitExplore();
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
