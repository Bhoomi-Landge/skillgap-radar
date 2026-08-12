"""
Flask API for the DTM Chainage complete system.
Serves /api/defaults and /api/run.
"""

from __future__ import annotations

import traceback
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

from engine import run_pipeline

app = Flask(__name__)
CORS(app)

# ------------------------------------------------------------
# Hardcoded defaults (editable from the webpage)
# On Windows, point these at your Desktop folder.
# If those files are missing, /api/defaults falls back to sample_data.
# ------------------------------------------------------------
WINDOWS_BASE = Path(r"C:\Users\Node\Desktop\scripting\dtm chainage update")
SAMPLE_BASE = Path(__file__).resolve().parents[1] / "sample_data"

WINDOWS_DEFAULTS = {
    "file_1": str(WINDOWS_BASE / "line1.xlsx"),
    "file_2": str(WINDOWS_BASE / "line2.xlsx"),
    "middle_file": str(WINDOWS_BASE / "middle_line.xlsx"),
    "start_z": 200.785,
    "end_z": 505.285,
    "interval": 2.0,
}

SAMPLE_DEFAULTS = {
    "file_1": str(SAMPLE_BASE / "line1.xlsx"),
    "file_2": str(SAMPLE_BASE / "line2.xlsx"),
    "middle_file": str(SAMPLE_BASE / "middle_line.xlsx"),
    "start_z": 200.785,
    "end_z": 505.285,
    "interval": 2.0,
}


def active_defaults() -> dict:
    if Path(WINDOWS_DEFAULTS["file_1"]).exists():
        return dict(WINDOWS_DEFAULTS)
    return dict(SAMPLE_DEFAULTS)


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.get("/api/defaults")
def defaults():
    return jsonify(active_defaults())


@app.post("/api/run")
def run():
    try:
        data = request.get_json(force=True) or {}
        defaults_map = active_defaults()
        file_1 = data.get("file_1", defaults_map["file_1"])
        file_2 = data.get("file_2", defaults_map["file_2"])
        middle_file = data.get("middle_file", defaults_map["middle_file"])
        start_z = float(data.get("start_z", defaults_map["start_z"]))
        end_z = float(data.get("end_z", defaults_map["end_z"]))
        interval = float(data.get("interval", defaults_map["interval"]))

        for label, path in [
            ("Line 1", file_1),
            ("Line 2", file_2),
            ("Middle", middle_file),
        ]:
            if not Path(path).exists():
                return jsonify({"error": f"{label} file not found: {path}"}), 400

        result = run_pipeline(
            file_1=file_1,
            file_2=file_2,
            middle_file=middle_file,
            start_z=start_z,
            end_z=end_z,
            interval=interval,
            z_source_file=file_1,
        )
        return jsonify(result)
    except Exception as exc:
        return jsonify({
            "error": str(exc),
            "trace": traceback.format_exc(),
        }), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
