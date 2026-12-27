// Training: course list, adaptive puzzles, an explanation for every move, and a playable solution.
import { Chessground } from "/static/vendor/chessground.min.js";

const LEVELS = [
  [-200, "קל"],
  [0, "ברמה שלי"],
  [200, "מאתגר"],
  [450, "קשה"],
];
const PIECES = [
  ["", "כל הכלים"],
  ["pawn", "רגלי"],
  ["knight", "פרש"],
  ["bishop", "רץ"],
  ["rook", "צריח"],
  ["queen", "מלכה"],
  ["king", "מלך"],
];
const PREFS_KEY = "training-prefs";
const REPLY_DELAY = 600;

let cg = null;
let s = null; // state of the puzzle on the board
let session = { right: 0, total: 0 };

const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const san = (t) => `<bdi dir="ltr">${esc(t)}</bdi>`;
const paragraphs = (list) => list.map((t) => `<p>${esc(t)}</p>`).join("");

async function api(path, body) {
  const opts = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const res = await fetch(`/api/training${path}`, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(`${path}: ${res.status} ${err.detail || res.statusText}`);
  }
  return res.json();
}

function prefs() {
  try {
    return { level: 0, piece: "", ...JSON.parse(localStorage.getItem(PREFS_KEY) || "{}") };
  } catch {
    return { level: 0, piece: "" };
  }
}

function savePrefs(p) {
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(p));
  } catch {
    // storage can be unavailable; the choice then lasts only for this puzzle
  }
}

export function destroyTraining() {
  if (cg) cg.destroy();
  cg = null;
  s = null;
}

export async function renderTraining(view, course) {
  if (course) return renderCourse(view, course);
  session = { right: 0, total: 0 };
  return renderHome(view);
}

// ---------- home ----------

async function renderHome(view) {
  const home = await api("");
  const rec = home.courses.find((c) => c.id === home.recommended.course);
  const groups = Map.groupBy(home.courses, (c) => c.group);
  const tile = (c) => {
    const pct = c.total ? Math.round((100 * c.solved) / c.total) : 0;
    return `<a class="course" href="#/training/${esc(c.id)}">
      <b>${esc(c.title)}</b>
      <span class="muted">${c.solved} מתוך ${c.total}${c.success === null ? "" : ` · ${c.success}% הצלחה`}</span>
      <span class="bar"><span style="width:${pct}%"></span></span>
    </a>`;
  };
  view.innerHTML = `<div class="page training-home" dir="rtl">
    <h1>אימונים</h1>
    <div class="t-stats">
      <div><b>${home.rating}</b><span>דירוג אימון</span></div>
      <div><b>${home.solved}</b><span>נפתרו מתוך ${home.total.toLocaleString("he")}</span></div>
      <div><b>${home.due}</b><span>מחכים לחזרה</span></div>
    </div>
    <div class="t-actions">
      <a class="btn btn-green" href="#/training/mix">אימון מעורב ברמה שלי</a>
      ${home.due ? `<a class="btn" href="#/training/review">חזרה על מה שנכשלתי (${home.due})</a>` : ""}
      <a class="btn" href="#/training/${esc(rec.id)}">מומלץ: ${esc(rec.title)}</a>
    </div>
    <p class="muted">למה זה מומלץ: ${esc(home.recommended.why)}.</p>
    ${[...groups]
      .map(([name, list]) => `<h2>${esc(name)}</h2><div class="courses">${list.map(tile).join("")}</div>`)
      .join("")}
  </div>`;
}

// ---------- one puzzle ----------

const options = (list, chosen) =>
  list
    .map(([v, label]) => `<option value="${v}" ${String(v) === String(chosen) ? "selected" : ""}>${label}</option>`)
    .join("");

async function renderCourse(view, course) {
  const p = prefs();
  view.innerHTML = `<div class="review">
    <div class="board-col"><div class="board-stack board-size"><div id="board"></div></div></div>
    <aside class="side" dir="rtl">
      <div class="side-head" id="t-head"></div>
      <div class="t-filters">
        <select id="t-level" aria-label="רמת קושי">${options(LEVELS, p.level)}</select>
        <select id="t-piece" aria-label="הכלי שמתחיל">${options(PIECES, p.piece)}</select>
        <span class="muted" id="t-score"></span>
      </div>
      <div class="side-body training" id="panel" aria-live="polite"></div>
      <div class="side-foot training-foot" id="t-foot"></div>
    </aside>
  </div>`;
  cg = Chessground($("board"), { coordinates: true, animation: { duration: 250 } });
  const mine = (s = { course });
  const change = () => {
    savePrefs({ level: Number($("t-level").value), piece: $("t-piece").value });
    load().catch(fail);
  };
  $("t-level").addEventListener("change", change);
  $("t-piece").addEventListener("change", change);
  await load();
  return mine;
}

async function load(after) {
  const course = s.course;
  const mine = (s = { course });
  const { level, piece } = prefs();
  const query = new URLSearchParams({ course, offset: level });
  if (piece) query.set("piece", piece);
  if (after) query.set("after", after);
  const { puzzle, rating } = await api(`/next?${query}`);
  if (s !== mine) return; // the page or the filters changed while waiting
  $("panel").innerHTML = "";
  if (!puzzle) {
    $("t-head").textContent = "אין תרגיל מתאים";
    say(course === "review" ? "אין כרגע תרגילים לחזרה. כל הכבוד!" : "אין תרגיל שמתאים לסינון. נסה כלי אחר.");
    foot([["כל האימונים", home]]);
    return;
  }
  Object.assign(s, { puzzle, rating, clean: true, recorded: false });
  // ordered courses go step by step, so the filters do not apply
  for (const id of ["t-level", "t-piece"]) $(id).hidden = Boolean(puzzle.step) && course !== "review";
  $("t-head").textContent = puzzle.lesson.title + (puzzle.title ? `: ${puzzle.title}` : "");
  start();
}

function start() {
  const { puzzle } = s;
  Object.assign(s, { fen: puzzle.fen, dests: puzzle.dests, check: puzzle.check, done: 0, hint: 0 });
  s.last = puzzle.last ? squares(puzzle.last) : undefined;
  s.mode = "play";
  $("panel").innerHTML = "";
  const who = puzzle.color === "white" ? "הלבן" : "השחור";
  const goal = puzzle.goal === "mate" ? `מצא מט ב-${puzzle.moves}` : "מצא את המהלך שמכריע";
  say(`<b>${who} בתור. ${goal}.</b><p>${esc(puzzle.lesson.idea)}</p>`);
  score();
  playFoot();
  show();
}

function score() {
  const p = s.puzzle;
  const level = p.step ? `שלב ${p.step}` : `תרגיל ${p.rating}`;
  const run = session.total ? ` · ${session.right}/${session.total} באימון הזה` : "";
  $("t-score").textContent = `${level} · אתה ${s.rating}${run}`;
}

const squares = (uci) => [uci.slice(0, 2), uci.slice(2, 4)];
const home = () => (location.hash = "#/training");

function foot(buttons) {
  const el = $("t-foot");
  el.innerHTML = "";
  for (const [label, fn, green, disabled] of buttons) {
    const b = document.createElement("button");
    b.className = green ? "btn btn-green" : "btn";
    b.textContent = label;
    b.disabled = Boolean(disabled);
    b.addEventListener("click", () => Promise.resolve(fn()).catch(fail));
    el.append(b);
  }
}

function playFoot() {
  foot([
    ["רמז", hint],
    ["הצג פתרון", giveUp],
    ["דלג", () => load(s.puzzle.id)],
  ]);
}

function doneFoot() {
  foot([
    ["התרגיל הבא", () => load(s.puzzle.id), true],
    ["עבור על הפתרון", () => openSolution(0)],
    ["כל האימונים", home],
  ]);
}

function show(shapes = []) {
  const p = s.puzzle;
  const mine = s.mode === "play";
  cg.set({
    fen: s.fen,
    orientation: "white", // never flipped, so the coordinates stay where the player knows them
    turnColor: mine ? p.color : undefined,
    lastMove: s.last,
    check: Boolean(s.check),
    movable: {
      free: false,
      color: mine ? p.color : undefined,
      dests: new Map(Object.entries(mine ? s.dests : {})),
      events: { after: (from, to) => play(from, to).catch(fail) },
    },
  });
  cg.setAutoShapes(shapes);
}

// lessons with a title of their own teach that idea, not the general one of the course
const principle = (p) =>
  p.title && p.goal === "win"
    ? `<p><b>העיקרון:</b> ${esc(p.title)}</p>`
    : `<p><b>העיקרון:</b> ${esc(p.lesson.idea)}</p><p>טעות נפוצה: ${esc(p.lesson.mistake)}</p>`;

const arrow = (uci, brush) => ({ orig: uci.slice(0, 2), dest: uci.slice(2, 4), brush });

function fail(err) {
  if ($("panel")) say(`<div class="err">${esc(err.message)}</div>`);
  else throw err;
}

function say(html, kind = "") {
  const el = document.createElement("div");
  el.className = `bubble t-card ${kind}`;
  el.innerHTML = html;
  $("panel").prepend(el);
  $("panel").scrollTop = 0;
  return el;
}

async function hint() {
  const { puzzle, course, done } = s;
  const mine = s;
  const list = await api(`/puzzles/${encodeURIComponent(puzzle.id)}/hints?course=${course}&done=${done}`);
  if (s !== mine || s.done !== done) return;
  say(`<b>רמז ${Math.min(s.hint + 1, list.length)}</b><p>${esc(list[Math.min(s.hint, list.length - 1)])}</p>`);
  s.hint += 1;
}

async function record(clean) {
  if (s.recorded) return "";
  s.recorded = true;
  const { rating, change } = await api("/attempt", { id: s.puzzle.id, course: s.course, clean });
  session.total += 1;
  session.right += clean ? 1 : 0;
  s.rating = rating;
  score();
  if (!change) return "";
  return `<p class="muted">דירוג האימון: ${rating} (${change > 0 ? "עלה" : "ירד"} ב-${Math.abs(change)})</p>`;
}

async function play(from, to) {
  const mine = s;
  const piece = cg.state.pieces.get(to);
  const promotes = piece?.role === "pawn" && (to[1] === "8" || to[1] === "1");
  s.mode = "wait";
  cg.set({ movable: { color: undefined } });
  // known solutions answer at once; only other moves wait for the engine
  const timer = setTimeout(() => s === mine && (s.waiting = say("בודק את המהלך במנוע…")), 300);
  let res;
  try {
    res = await api("/move", {
      id: s.puzzle.id,
      fen: s.fen,
      uci: from + to + (promotes ? "q" : ""), // always queens
      done: s.done,
    });
  } catch (err) {
    if (s === mine) {
      s.mode = "play";
      show();
    }
    throw err;
  } finally {
    clearTimeout(timer);
    mine.waiting?.remove();
  }
  if (s !== mine) return;
  if (res.verdict === "wrong") return wrong(res);
  const title = res.verdict === "best" ? "✓ המהלך הטוב ביותר" : "✓ מהלך טוב, גם הוא מנצח";
  const card = say(`<b>${title}: ${san(res.san)}</b>${paragraphs(res.text)}`, "ok");
  Object.assign(s, { fen: res.fen, last: [from, to], check: res.check });
  if (res.solved) {
    s.mode = "done";
    show();
    doneFoot();
    const change = await record(s.clean);
    if (s !== mine) return;
    card.insertAdjacentHTML(
      "beforeend",
      `<p><b>פתרת${s.clean ? "" : ", אחרי תיקון"}!</b></p>${principle(s.puzzle)}${change}`,
    );
    return;
  }
  show();
  await pause(REPLY_DELAY);
  if (s !== mine) return;
  const r = res.reply;
  Object.assign(s, { fen: r.fen, dests: r.dests, check: r.check, last: squares(r.uci) });
  s.done += 1;
  s.hint = 0;
  s.mode = "play";
  card.insertAdjacentHTML("beforeend", `<p>היריב ענה ${esc(r.text)} <b>תורך.</b></p>`);
  show();
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function wrong(res) {
  const mine = s;
  s.clean = false;
  s.mode = "wrong";
  const back = { fen: s.fen, last: s.last, check: s.check };
  const reply = res.reply;
  say(`<b>✗ ${san(res.san)} לא מספיק טוב</b>${paragraphs(res.text)}`, "bad");
  foot([
    [
      "נסה שוב",
      () => {
        Object.assign(s, back, { mode: "play" });
        playFoot();
        show();
      },
      true,
    ],
    ["הצג פתרון", giveUp],
  ]);
  Object.assign(s, { fen: res.fen, last: squares(res.uci), check: res.check });
  show();
  const id = s.puzzle.id;
  await record(false);
  if (!reply) return;
  await pause(REPLY_DELAY);
  // still looking at the same mistake? then show the answer that punishes it
  if (s !== mine || s.puzzle.id !== id || s.mode !== "wrong") return;
  Object.assign(s, { fen: reply.fen, last: squares(reply.uci), check: reply.check });
  show([arrow(reply.uci, "red")]);
}

// ---------- the solution, one move at a time ----------

async function giveUp() {
  const mine = s;
  s.clean = false;
  await record(false);
  if (s === mine) await openSolution(0);
}

async function openSolution(index) {
  const mine = s;
  s.steps ??= await api(`/puzzles/${encodeURIComponent(s.puzzle.id)}/solution`);
  if (s !== mine) return;
  showStep(index);
}

function showStep(i) {
  const { steps, puzzle } = s;
  const step = steps[i];
  s.mode = "solution";
  Object.assign(s, { fen: step.fen, last: squares(step.uci), check: step.check });
  show([arrow(step.uci, step.mine ? "green" : "red")]);
  $("panel").innerHTML = "";
  const end = i === steps.length - 1;
  say(
    `<b>פתרון, מהלך ${i + 1} מתוך ${steps.length}: ${san(step.san)}</b>${paragraphs(step.text)}
     ${end ? principle(puzzle) : ""}`,
    step.mine ? "ok" : "",
  );
  foot([
    ["הקודם", () => showStep(i - 1), false, i === 0],
    ["המהלך הבא", () => showStep(i + 1), !end, end],
    ["פתור שוב", start],
    ["התרגיל הבא", () => load(puzzle.id), end],
  ]);
}
