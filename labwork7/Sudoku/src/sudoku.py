"""Sudoku logic: solver and puzzle generator. No web code here.

A grid is a list of 81 ints, row by row; 0 means empty.
"""
import random

# Number of given cells the generator aims for.
LEVELS = {"easy": 40, "medium": 32, "hard": 26}
ALL = 0b1111111110          # bits 1..9: every digit is still possible
MAX_STEPS = 50_000          # stops the search on hostile grids


class SudokuError(ValueError):
    """The grid is malformed, has no unique solution, or is too costly."""


def parse(text):
    """Turn an 81-character string ('0' = empty) into a grid."""
    if (not isinstance(text, str) or len(text) != 81
            or any(c not in "0123456789" for c in text)):
        raise SudokuError("grid must be a string of 81 digits")
    return [int(c) for c in text]


def to_text(grid):
    return "".join(map(str, grid))


def _box(i):
    return i // 27 * 3 + i % 9 // 3


def solutions(grid, limit=1, rng=None):
    """Return up to `limit` solutions, found by backtracking.

    One bit mask per row, column and box records the digits already used.
    The empty cell with the fewest candidates is always tried first.
    `rng` shuffles the candidates, which is how a random full grid is made.
    """
    grid = list(grid)
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    for i, d in enumerate(grid):
        if d:
            bit = 1 << d
            if (rows[i // 9] | cols[i % 9] | boxes[_box(i)]) & bit:
                return []                       # the givens break a rule
            rows[i // 9] |= bit
            cols[i % 9] |= bit
            boxes[_box(i)] |= bit

    empty = {i for i, d in enumerate(grid) if d == 0}
    found = []
    steps = 0

    def search():
        nonlocal steps
        steps += 1
        if steps > MAX_STEPS:
            raise SudokuError("grid is too costly to solve")
        if not empty:
            found.append(list(grid))
            return
        best, best_mask, best_count = -1, 0, 10
        for i in empty:
            mask = ALL & ~(rows[i // 9] | cols[i % 9] | boxes[_box(i)])
            count = mask.bit_count()
            if count < best_count:
                best, best_mask, best_count = i, mask, count
                if count <= 1:
                    break
        digits = [d for d in range(1, 10) if best_mask >> d & 1]
        if rng:
            rng.shuffle(digits)
        r, c, b = best // 9, best % 9, _box(best)
        empty.remove(best)
        for d in digits:
            bit = 1 << d
            grid[best] = d
            rows[r] |= bit
            cols[c] |= bit
            boxes[b] |= bit
            search()
            rows[r] ^= bit
            cols[c] ^= bit
            boxes[b] ^= bit
            if len(found) >= limit:
                break
        grid[best] = 0
        empty.add(best)

    search()
    return found


def solve(puzzle):
    """Return the solution of a puzzle that has exactly one."""
    found = solutions(puzzle, limit=2)
    if len(found) != 1:
        raise SudokuError("no solution" if not found
                          else "more than one solution")
    return found[0]


def generate(level, rng=None):
    """Make a puzzle with exactly one solution.

    Fill a random grid, then empty cells in random order. A removal that
    allows a second solution is undone.
    """
    rng = rng or random.Random()
    puzzle = solutions([0] * 81, rng=rng)[0]
    clues = 81
    for i in rng.sample(range(81), 81):
        if clues == LEVELS[level]:
            break
        digit, puzzle[i] = puzzle[i], 0
        if len(solutions(puzzle, limit=2)) == 1:
            clues -= 1
        else:
            puzzle[i] = digit
    return puzzle


def check(puzzle, grid):
    """Return (indexes of wrong cells, True if the game is won)."""
    if any(p and p != g for p, g in zip(puzzle, grid)):
        raise SudokuError("a given cell was changed")
    solution = solve(puzzle)
    wrong = [i for i, d in enumerate(grid) if d and d != solution[i]]
    return wrong, grid == solution
