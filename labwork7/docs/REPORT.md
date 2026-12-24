# Report: Sudoku on Google App Engine

Course: Introduction to Distributed Systems – Practical Work 7

Members:
- Nguyen Minh Hoang (2410315)
- Member 2 (Student ID)

The full report is [`07.sudoku.tex`](07.sudoku.tex). This page is a summary.

# Structure

- **Browser** (`game.js`): draws the board and stores the game in `localStorage`.
- **App Engine front end**: HTTPS and routing; serves `/static` itself.
- **Flask instances** (`main.py`, `sudoku.py`): create, check and solve puzzles. They keep no game state, so any instance can answer any request.

# Important Snippets

- **Solver**: backtracking with one bit mask per row, column and box; the cell with the fewest candidates goes first; the search stops after 50 000 steps.
- **Generator**: fill a random grid, then empty cells in random order, undoing any removal that allows a second solution.
- **`app.yaml`**: `python313`, `F1`, 0 to 2 instances.

# Results

**Deployed URL:** _to be added after deployment._

Measured locally, with the server started by the `entrypoint` command of `app.yaml`:
- 18 automated tests pass; a full game was also played in Chromium.
- Generation time over 100 puzzles per level:

| Level | Given cells | Mean (ms) | Maximum (ms) |
|---|---:|---:|---:|
| Easy | 40 | 3.5 | 6.0 |
| Medium | 32 | 5.5 | 10.5 |
| Hard | 26–28 | 15.8 | 57.9 |

![A wrong cell found by Check](images/game_playing.png)

# Who Does What

| Member | Responsibilities |
|---|---|
| Nguyen Minh Hoang (2410315) | Solver and generator, API, App Engine configuration and deployment, report assembly. |
| Member 2 (Student ID) | Game page, tests, measurements and screenshots. |
