// Training page: pick a puzzle, drag a move, get a verdict and the reason for every move.
import { Chessground } from "/static/vendor/chessground.min.js";

const SOLVED_KEY = "training-solved";
let cg = null;
let state = null;

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(`${path}: ${res.status} ${body.detail || res.statusText}`);
  }
  return res.json();
}

function solvedSet() {
  try {
    return new Set(JSON.parse(localStorage.getItem(SOLVED_KEY) || "[]"));
  } catch {
    return new Set();
  }
}

export function destroyTraining() {
  if (cg) cg.destroy();
  cg = null;
  state = null;
}

export async function renderTraining(view, id) {
  const puzzles = await api("/api/training/puzzles");
  const puzzle = puzzles.find((p) => p.id === id);
  if (!puzzle) return renderList(view, puzzles);
  const siblings = puzzles.filter((p) => p.category === puzzle.category);
  const next = siblings[siblings.indexOf(puzzle) + 1];
  const color = puzzle.fen.split(" ")[1] === "w" ? "white" : "black";
  view.innerHTML = `<div class="review">
    <div class="board-col"><div class="board-stack board-size"><div id="board"></div></div></div>
    <aside class="side" dir="rtl">
      <div class="side-head">${esc(puzzle.category)} · ${esc(puzzle.title)}</div>
      <div class="side-body training" id="panel"></div>
      <div class="side-foot">
        <a class="btn" href="#/training">כל האימונים</a>
        <button class="btn" id="t-restart">מהתחלה</button>
        <button class="btn" id="t-hint">רמז</button>
        ${next ? `<a class="btn btn-green" href="#/training/${esc(next.id)}">השלב הבא</a>` : ""}
      </div>
    </aside>
  </div>`;
  cg = Chessground(document.getElementById("board"), { orientation: color, coordinates: true });
  state = { puzzle, color };
  view.querySelector("#t-restart").addEventListener("click", () => restart().catch(fail));
  view.querySelector("#t-hint").addEventListener("click", () =>
    say(esc(puzzle.hint || "אין רמז לתרגיל הזה. בדוק קודם שחים, לכידות ואיומים.")),
  );
  await restart();
}

function renderList(view, puzzles) {
  const solved = solvedSet();
  const groups = Map.groupBy(puzzles, (p) => p.category);
  const cards = [...groups]
    .map(
      ([name, list]) => `<div class="card ladder"><h2>${esc(name)}</h2>${list
        .map(
          (p) => `<a class="btn ${solved.has(p.id) ? "btn-green" : ""}" href="#/training/${esc(p.id)}">
            ${esc(p.title)} <small>${p.level}</small></a>`,
        )
        .join("")}</div>`,
    )
    .join("");
  view.innerHTML = `<div class="page" dir="rtl"><h1>אימונים</h1>
    <p class="muted">בחר סולם ועלה שלב אחר שלב. תרגיל שפתרת צבוע בירוק.</p>${cards}</div>`;
}

const fail = (err) => say(`<div class="err">${esc(err.message)}</div>`);

function say(html) {
  const panel = document.getElementById("panel");
  if (panel) panel.insertAdjacentHTML("afterbegin", `<div class="bubble t-card">${html}</div>`);
}

async function restart() {
  const s = state;
  const { puzzle, color } = s;
  const { dests } = await api(`/api/explore/legal?fen=${encodeURIComponent(puzzle.fen)}`);
  if (state !== s) return; // the page changed while waiting
  document.getElementById("panel").innerHTML = "";
  Object.assign(s, { fen: puzzle.fen, dests, done: 0, busy: false, lastMove: undefined, check: false });
  const who = color === "white" ? "הלבן" : "השחור";
  const goal = puzzle.goal === "mate" ? `מט ב-${puzzle.moves}` : "מצא את הדרך לניצחון";
  say(`<b>${who} בתור.</b> ${goal}. גרור כלי.`);
  show();
}

function show() {
  const s = state;
  cg.set({
    fen: s.fen,
    turnColor: s.color,
    lastMove: s.lastMove,
    check: s.check ? s.color : false,
    movable: {
      free: false,
      color: s.busy || s.done >= s.puzzle.moves ? undefined : s.color,
      dests: new Map(Object.entries(s.dests)),
      events: { after: (from, to) => play(from, to).catch(fail) },
    },
  });
}

async function play(from, to) {
  const s = state;
  const piece = cg.state.pieces.get(to);
  const promotes = piece?.role === "pawn" && (to[1] === "8" || to[1] === "1");
  s.busy = true;
  cg.set({ movable: { color: undefined } });
  say("בודק את המהלך… זה יכול לקחת כמה שניות.");
  const waiting = document.querySelector("#panel .t-card");
  try {
    const res = await api("/api/training/move", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: s.puzzle.id,
        fen: s.fen,
        uci: from + to + (promotes ? "q" : ""), // always queens
        done: s.done,
      }),
    });
    if (state !== s) return;
    waiting.remove();
    say(card(res));
    if (res.verdict !== "wrong") {
      s.done = res.solved ? s.puzzle.moves : s.done + 1;
      const r = res.reply;
      s.fen = r ? r.fen : res.fen;
      s.dests = r ? r.dests : {};
      s.check = r ? r.check : false;
      s.lastMove = r ? [r.uci.slice(0, 2), r.uci.slice(2, 4)] : [from, to];
      if (res.solved) {
        try {
          localStorage.setItem(SOLVED_KEY, JSON.stringify([...solvedSet().add(s.puzzle.id)]));
        } catch {
          // storage can be unavailable; the puzzle just will not be marked as solved
        }
      }
    }
  } finally {
    waiting.remove();
    if (state === s) {
      s.busy = false;
      show(); // a wrong move snaps back to the position before it
    }
  }
}

function card(res) {
  const m = res.move;
  const line = (moves) => `<bdi dir="ltr">${esc(moves.slice(0, 6).join(" "))}</bdi>`;
  const reasons = (list) =>
    list.length ? `<ul dir="ltr">${list.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "";
  const why = m.explain.why_best;
  const head = {
    best: "✓ זה המהלך הטוב ביותר",
    good: "✓ מהלך טוב, גם הוא משיג את המטרה",
    wrong: "✗ לא מספיק טוב, נסה שוב",
  }[res.verdict];
  let html = `<b>${head}: <bdi dir="ltr">${esc(m.san)}</bdi></b>${reasons(m.explain.reasons)}`;
  if (m.reply_san.length) {
    const label = res.verdict === "wrong" ? "למה לא? היריב עונה" : "ההמשך הצפוי";
    html += `<div>${label}: ${line(m.reply_san)}</div>`;
  }
  if (why && res.verdict !== "wrong") html += `<div>למה זה טוב:${reasons(why.reasons)}</div>`;
  if (why && res.verdict !== "best") {
    html += `<details><summary>הצג את המהלך הטוב ביותר</summary>
      <b><bdi dir="ltr">${esc(why.san)}</bdi></b> ${line(m.lines[0].pv_san)}${reasons(why.reasons)}</details>`;
  }
  if (res.reply) html += `<div>היריב שיחק <bdi dir="ltr">${esc(res.reply.san)}</bdi>. תורך.</div>`;
  if (res.solved) html += `<div><b>פתרת!</b> ${esc(res.idea)}</div>`;
  return html;
}
