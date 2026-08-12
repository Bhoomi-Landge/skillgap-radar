# DTM Chainage — Complete System

Combines `plot.py` (plan view + 2 m perpendiculars) and `mani.py`
(before/after Z generation) into one API + React page.

## Layout

1. **Configuration** — file paths, start/end Z, interval, **Run**
2. **Plan view** — Line 1 / Line 2 / Middle + perpendiculars
3. **Before** — Z graph (left) + table (right)
4. **After** — Z graph (left) + table (right)

## Folder

```
complete_system/
  backend/          Flask API + engine
  frontend/         Vite + React UI
  sample_data/      optional smoke-test Excels
  README.md
```

Copy this whole folder to:

`C:\Users\Node\Desktop\scripting\dtm chainage update\complete_system`

Keep your real Excels in the parent folder (`line1.xlsx`, `line2.xlsx`,
`middle_line.xlsx`) — those paths are the defaults in `backend/app.py`.

## Setup (Windows)

### Backend

```bat
cd complete_system\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

API: `http://127.0.0.1:5050`

### Frontend

```bat
cd complete_system\frontend
npm install
npm run dev
```

UI: `http://127.0.0.1:5173`

## Defaults

Hardcoded in `backend/app.py` and loaded into the form:

| Field | Default |
|-------|---------|
| Line 1 | `...\dtm chainage update\line1.xlsx` |
| Line 2 | `...\dtm chainage update\line2.xlsx` |
| Middle | `...\dtm chainage update\middle_line.xlsx` |
| Start Z | `200.785` |
| End Z | `505.285` |
| Interval | `2.0` m |

All fields are editable in the UI before pressing **Run**.
Z before/after uses **Line 1** as the source (same as `mani.py`).

## Smoke test without your real files

```bat
cd complete_system\backend
python make_sample_data.py
```

Then temporarily set the three paths in the webpage to:

`...\complete_system\sample_data\line1.xlsx` (and line2 / middle_line).
