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
  const m = hash.match(/^#\/game\/([\w-]+)/);
  if (m) return openReview(m[1]).catch(showError);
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
  constructor(data) {
    this.data = data;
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
    document.removeEventListener("keydown", this.onKey);
    window.removeEventListener("resize", this.onResize);
    if (this.cg) this.cg.destroy();
  }

  render() {
    const g = this.game;
    view.innerHTML = `<div class="review">
      <div class="board-col">
        <div class="board-stack board-size">
          <div class="player-bar" id="bar-top"></div>
          <div id="board"></div>
          <div class="player-bar" id="bar-bottom"></div>
        </div>
      </div>
      <aside class="side">
        <div class="side-head">Game Review</div>
        <div class="side-body">
          <div id="coach"></div>
          <div class="moves" id="moves"></div>
        </div>
        <div class="side-foot">
          <button class="btn" data-nav="first" title="Start (Home)">⏮</button>
          <button class="btn" data-nav="prev" title="Previous (←)">◀</button>
          <button class="btn" data-nav="next" title="Next (→)">▶</button>
          <button class="btn" data-nav="last" title="End (End)">⏭</button>
          <button class="btn" data-nav="flip" title="Flip board (F)">⇅</button>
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
      const cell = (m) =>
        m ? `<div class="mv" data-ply="${m.ply}">${esc(m.san)}<span class="clk">${fmtClock(m.clock)}</span></div>` : "<div></div>";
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

  // hook for analysis overlays (arrows, coach panel)
  afterGoto() {}

  nav(what) {
    if (what === "first") this.goto(0);
    else if (what === "prev") this.goto(this.ply - 1);
    else if (what === "next") this.goto(this.ply + 1);
    else if (what === "last") this.goto(this.moves.length);
    else if (what === "flip") {
      this.orientation = this.orientation === "white" ? "black" : "white";
      this.cg.set({ orientation: this.orientation });
      this.renderBars();
    }
  }

  onKey(e) {
    const map = { ArrowLeft: "prev", ArrowRight: "next", Home: "first", End: "last", ArrowUp: "first", ArrowDown: "last", f: "flip" };
    if (map[e.key]) {
      e.preventDefault();
      this.nav(map[e.key]);
    }
  }
}

async function openReview(uuid) {
  view.innerHTML = `<div class="empty">Loading…</div>`;
  const data = await api(`/api/games/${uuid}/moves`);
  review = new Review(data);
}

route();
