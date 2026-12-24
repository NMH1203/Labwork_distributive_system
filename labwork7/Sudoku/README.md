# Sudoku on Google App Engine (Python 3, Flask)

## Files
- `src/sudoku.py`: solver, puzzle generator, checker. No web code.
- `src/main.py`: Flask routes.
- `src/templates/index.html`, `src/static/`: the page (plain HTML, CSS, JavaScript).
- `src/app.yaml`: App Engine configuration. `src/requirements.txt`: Python packages.
- `tests/test_sudoku.py`: tests of the logic and of the API.

Only `src/` is uploaded to App Engine.

## API
| Request | Answer |
|---|---|
| `GET /api/new?level=easy\|medium\|hard` | `{"level", "puzzle"}` |
| `POST /api/check` with `{"puzzle", "grid"}` | `{"wrong": [cell indexes], "solved"}` |
| `POST /api/solve` with `{"puzzle"}` | `{"solution"}` |

A grid is a string of 81 digits, row by row, `0` = empty. A bad request gets status 400 and `{"error"}`.

## Run locally
Needs Python 3.10 or newer.
```
cd src
python3 -m venv ../venv && . ../venv/bin/activate
pip install -r requirements.txt pytest
python main.py                 # http://127.0.0.1:8080
python -m pytest ../tests
```

## Deploy to App Engine
Use Cloud Shell (the terminal button on https://console.cloud.google.com), where `gcloud` is already
installed and signed in. The project must have **billing enabled**. The region **cannot be changed** later.
```
git clone https://github.com/NMH1203/Labwork_distributive_system.git
cd Labwork_distributive_system/labwork7/Sudoku/src
gcloud config set project YOUR_PROJECT_ID
gcloud services enable appengine.googleapis.com cloudbuild.googleapis.com
gcloud app create --region=asia-southeast1
gcloud app deploy app.yaml
gcloud app browse
```
Add `-b BRANCH` to `git clone` if this lab is not on `main` yet.

If the build fails with a permission error on Cloud Storage, the App Engine service account lacks access to
the uploaded files. Grant it the build role, then deploy again:
```
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member=serviceAccount:YOUR_PROJECT_ID@appspot.gserviceaccount.com \
  --role=roles/cloudbuild.builds.builder
```

Logs: `gcloud app logs tail -s default`. To stop serving after grading, disable the application in
App Engine > Settings, or delete the project.
