"use strict";

// The whole game lives here and in localStorage; the server is stateless.
const KEY = "sudoku-game";
const $ = (id) => document.getElementById(id);
const cells = [];
let game = null;      // {level, puzzle, grid, seconds, solved}
let selected = 0;
let wrong = new Set();
let busy = false;

async function api(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Server error " + response.status);
  return data;
}

// Runs one server action at a time, with the controls locked meanwhile.
async function run(action) {
  if (busy) return;
  busy = true;
  render();
  try {
    await action();
  } catch (err) {
    say("Request failed: " + err.message);
  } finally {
    busy = false;
    render();
  }
}

const say = (text) => { $("message").textContent = text; };
const save = () => {
  try { localStorage.setItem(KEY, JSON.stringify(game)); } catch { /* storage blocked */ }
};

function load() {
  try {
    const g = JSON.parse(localStorage.getItem(KEY));
    const ok = g && /^\d{81}$/.test(g.puzzle) && /^\d{81}$/.test(g.grid)
      && Number.isInteger(g.seconds);
    return ok ? g : null;
  } catch {
    return null;
  }
}

const samePeer = (a, b) =>
  Math.floor(a / 9) === Math.floor(b / 9) || a % 9 === b % 9 ||
  (Math.floor(a / 27) === Math.floor(b / 27) &&
   Math.floor((a % 9) / 3) === Math.floor((b % 9) / 3));

function render() {
  cells.forEach((cell, i) => {
    const digit = game && game.grid[i] !== "0" ? game.grid[i] : "";
    const given = Boolean(game) && game.puzzle[i] !== "0";
    cell.textContent = digit;
    cell.tabIndex = i === selected ? 0 : -1;
    cell.classList.toggle("given", given);
    cell.classList.toggle("peer", samePeer(i, selected));
    cell.classList.toggle("selected", i === selected);
    cell.classList.toggle("wrong", wrong.has(i));
    cell.setAttribute("aria-label",
      `Row ${Math.floor(i / 9) + 1}, column ${i % 9 + 1}, ${digit || "empty"}` +
      (given ? ", given" : "") + (wrong.has(i) ? ", wrong" : ""));
  });
  const locked = busy || !game || game.solved;
  document.querySelectorAll("#pad button, #check, #hint, #solve")
    .forEach((b) => { b.disabled = locked; });
  $("new").disabled = busy;
  $("reset").disabled = busy || !game;
  const s = game ? game.seconds : 0;
  $("timer").textContent =
    String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}

function setCell(i, digit) {
  game.grid = game.grid.slice(0, i) + digit + game.grid.slice(i + 1);
  wrong.delete(i);
  save();
}

function enter(digit) {
  if (busy || !game || game.solved || game.puzzle[selected] !== "0") return;
  setCell(selected, digit);
  say("");
  render();
  if (!game.grid.includes("0")) run(check);
}

async function check() {
  const result = await api("/api/check", { puzzle: game.puzzle, grid: game.grid });
  wrong = new Set(result.wrong);
  game.solved = result.solved;
  save();
  if (result.solved) say("Solved in " + $("timer").textContent + ". Well done!");
  else if (wrong.size) say(wrong.size + (wrong.size === 1 ? " wrong cell." : " wrong cells."));
  else say("No mistakes so far.");
}

async function newGame() {
  say("Creating a puzzle...");
  const data = await api("/api/new?level=" + $("level").value);
  game = { level: data.level, puzzle: data.puzzle, grid: data.puzzle, seconds: 0, solved: false };
  wrong.clear();
  selected = Math.max(0, game.puzzle.indexOf("0"));
  save();
  say("");
}

// Fills the selected cell if it is empty or wrong, otherwise the first such cell.
async function hint() {
  const { solution } = await api("/api/solve", { puzzle: game.puzzle });
  const open = (i) => game.grid[i] !== solution[i];
  const i = open(selected) ? selected : cells.findIndex((_, k) => open(k));
  if (i >= 0) {
    selected = i;
    setCell(i, solution[i]);
    say("Hint placed.");
  }
  if (!game.grid.includes("0")) await check();
}

async function solve() {
  const { solution } = await api("/api/solve", { puzzle: game.puzzle });
  game.grid = solution;
  game.solved = true;
  wrong.clear();
  save();
  say("Solution shown.");
}

function reset() {
  game.grid = game.puzzle;
  game.seconds = 0;
  game.solved = false;
  wrong.clear();
  save();
  say("");
  render();
}

for (let i = 0; i < 81; i++) {
  const cell = document.createElement("button");
  cell.addEventListener("click", () => { selected = i; render(); });
  $("board").append(cell);
  cells.push(cell);
}
for (const digit of "1234567890") {
  const button = document.createElement("button");
  button.textContent = digit === "0" ? "⌫" : digit;
  button.setAttribute("aria-label", digit === "0" ? "Erase" : digit);
  button.addEventListener("click", () => enter(digit));
  $("pad").append(button);
}

$("board").addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const row = Math.floor(selected / 9), col = selected % 9;
  const move = {
    ArrowUp: [(row + 8) % 9, col], ArrowDown: [(row + 1) % 9, col],
    ArrowLeft: [row, (col + 8) % 9], ArrowRight: [row, (col + 1) % 9],
  }[e.key];
  if (move) {
    selected = move[0] * 9 + move[1];
    render();
    cells[selected].focus();
  } else if (/^[1-9]$/.test(e.key)) {
    enter(e.key);
  } else if (["0", "Backspace", "Delete"].includes(e.key)) {
    enter("0");
  } else {
    return;
  }
  e.preventDefault();
});

$("new").addEventListener("click", () => run(newGame));
$("check").addEventListener("click", () => run(check));
$("hint").addEventListener("click", () => run(hint));
$("solve").addEventListener("click", () => run(solve));
$("reset").addEventListener("click", reset);

setInterval(() => {
  if (!game || game.solved || busy || document.hidden) return;
  game.seconds += 1;
  save();
  render();
}, 1000);

game = load();
if (game) {
  $("level").value = game.level;
  render();
} else {
  run(newGame);
}
