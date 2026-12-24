"""Flask entry point of the Sudoku game on Google App Engine.

The server keeps no game state: each request carries the grid, so any
App Engine instance can answer it.
"""
from flask import Flask, jsonify, render_template, request

import sudoku

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096     # two grids are far below this


def grid_from_body(field):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise sudoku.SudokuError("body must be a JSON object")
    return sudoku.parse(body.get(field))


@app.errorhandler(sudoku.SudokuError)
def bad_grid(err):
    return jsonify(error=str(err)), 400


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/new")
def new_game():
    level = request.args.get("level", "easy")
    if level not in sudoku.LEVELS:
        return jsonify(error="unknown level"), 400
    puzzle = sudoku.generate(level)
    response = jsonify(level=level, puzzle=sudoku.to_text(puzzle))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/check")
def check():
    wrong, solved = sudoku.check(grid_from_body("puzzle"),
                                 grid_from_body("grid"))
    return jsonify(wrong=wrong, solved=solved)


@app.post("/api/solve")
def solve():
    solution = sudoku.solve(grid_from_body("puzzle"))
    return jsonify(solution=sudoku.to_text(solution))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8080)
