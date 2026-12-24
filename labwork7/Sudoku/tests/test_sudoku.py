import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import main
import sudoku

PUZZLE = ("530070000600195000098000060800060003400803001"
          "700020006060000280000419005000080079")
SOLUTION = ("534678912672195348198342567859761423426853791"
            "713924856961537284287419635345286179")


@pytest.fixture
def client():
    return main.app.test_client()


def is_full_valid(grid):
    digits = set(range(1, 10))
    return all(
        {grid[i] for i in range(81) if group(i) == k} == digits
        for group in (lambda i: i // 9, lambda i: i % 9, sudoku._box)
        for k in range(9))


def test_solves_known_puzzle():
    assert sudoku.to_text(sudoku.solve(sudoku.parse(PUZZLE))) == SOLUTION


@pytest.mark.parametrize("level", sudoku.LEVELS)
def test_generated_puzzles_are_unique(level):
    for seed in range(20):
        puzzle = sudoku.generate(level, random.Random(seed))
        assert sum(map(bool, puzzle)) >= sudoku.LEVELS[level]
        found = sudoku.solutions(puzzle, limit=2)
        assert len(found) == 1 and is_full_valid(found[0])
        assert all(p in (0, s) for p, s in zip(puzzle, found[0]))


def test_new_game(client):
    for level in sudoku.LEVELS:
        r = client.get(f"/api/new?level={level}")
        assert r.status_code == 200 and len(r.json["puzzle"]) == 81
        assert r.headers["Cache-Control"] == "no-store"
    assert client.get("/api/new?level=x").status_code == 400


def test_check(client):
    def post(grid):
        return client.post("/api/check", json={"puzzle": PUZZLE, "grid": grid})
    assert post(PUZZLE).json == {"wrong": [], "solved": False}
    assert post(SOLUTION).json == {"wrong": [], "solved": True}
    assert post(PUZZLE[:2] + "9" + PUZZLE[3:]).json == {"wrong": [2], "solved": False}
    assert post("1" + PUZZLE[1:]).status_code == 400      # given cell changed


def test_solve(client):
    r = client.post("/api/solve", json={"puzzle": PUZZLE})
    assert r.json == {"solution": SOLUTION}


@pytest.mark.parametrize("puzzle", [
    None, 5, "", "0" * 80, "x" * 81, "²" * 81,
    "0" * 81,               # many solutions
    "55" + "0" * 79,        # breaks a rule
])
def test_bad_puzzles_are_rejected(client, puzzle):
    r = client.post("/api/solve", json={"puzzle": puzzle})
    assert r.status_code == 400 and r.json["error"]


def test_bad_bodies_are_rejected(client):
    assert client.post("/api/solve", data="nope").status_code == 400
    assert client.post("/api/solve", json=[1]).status_code == 400
    assert client.post("/api/solve", json={"puzzle": "0" * 5000}).status_code in (400, 413)


def test_search_is_bounded(monkeypatch):
    monkeypatch.setattr(sudoku, "MAX_STEPS", 10)
    with pytest.raises(sudoku.SudokuError, match="too costly"):
        sudoku.solve(sudoku.parse(PUZZLE))


def test_index(client):
    assert b"Sudoku" in client.get("/").data
