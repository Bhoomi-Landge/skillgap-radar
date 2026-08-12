"""
Combined DTM chainage engine:
  - plot logic: 3 alignments + 2 m centerline perpendiculars to Line 1 / Line 2
  - mani logic: regenerate Z between start/end, before vs after comparison
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point


INTERVAL = 2.0
EXTENSION_FACTOR = 20
DETAILED_WEIGHT = 1.0  # unused; kept for clarity
TITLE_ONLY_WEIGHT = 0.4  # unused


def read_alignment(filename: str) -> pd.DataFrame:
    df = pd.read_excel(filename)
    required = ["Idx", "X", "Y"]
    for column in required:
        if column not in df.columns:
            raise ValueError(f"Column '{column}' was not found in {filename}")

    df = df.sort_values("Idx").reset_index(drop=True)
    df["X"] = pd.to_numeric(df["X"], errors="coerce")
    df["Y"] = pd.to_numeric(df["Y"], errors="coerce")
    if "Z" in df.columns:
        df["Z"] = pd.to_numeric(df["Z"], errors="coerce")

    df = df.dropna(subset=["X", "Y"]).reset_index(drop=True)
    return df


def get_intersection_points(geometry, perpendicular, origin, normal):
    intersection = geometry.intersection(perpendicular)
    points = []

    if intersection.is_empty:
        return points

    if intersection.geom_type == "Point":
        points.append(intersection)
    elif intersection.geom_type == "MultiPoint":
        points.extend(list(intersection.geoms))
    elif intersection.geom_type == "GeometryCollection":
        for part in intersection.geoms:
            if part.geom_type == "Point":
                points.append(part)
            elif part.geom_type == "MultiPoint":
                points.extend(list(part.geoms))

    result = []
    for point in points:
        vector = np.array([point.x - origin[0], point.y - origin[1]])
        signed_distance = float(np.dot(vector, normal))
        result.append((point, signed_distance))
    return result


def compute_perpendiculars(
    file_1: str,
    file_2: str,
    middle_file: str,
    interval: float = INTERVAL,
) -> dict[str, Any]:
    line1 = read_alignment(file_1)
    line2 = read_alignment(file_2)
    middle = read_alignment(middle_file)

    X1, Y1 = line1["X"].to_numpy(float), line1["Y"].to_numpy(float)
    X2, Y2 = line2["X"].to_numpy(float), line2["Y"].to_numpy(float)
    XM, YM = middle["X"].to_numpy(float), middle["Y"].to_numpy(float)

    line1_geometry = LineString(np.column_stack((X1, Y1)))
    line2_geometry = LineString(np.column_stack((X2, Y2)))
    middle_geometry = LineString(np.column_stack((XM, YM)))

    middle_length = float(middle_geometry.length)
    distances = np.arange(0, middle_length, interval)
    if len(distances) == 0 or distances[-1] < middle_length:
        distances = np.append(distances, middle_length)

    middle_points = [middle_geometry.interpolate(d) for d in distances]

    all_x = np.concatenate([X1, X2, XM])
    all_y = np.concatenate([Y1, Y2, YM])
    extension = max(all_x.max() - all_x.min(), all_y.max() - all_y.min()) * EXTENSION_FACTOR
    if extension == 0:
        extension = 1000.0

    results = []
    perpendicular_lines = []

    for station, P_shapely in zip(distances, middle_points):
        P = np.array([P_shapely.x, P_shapely.y], dtype=float)

        small_step = min(0.5, middle_length / 100 if middle_length else 0.5)
        before_point = middle_geometry.interpolate(max(0, station - small_step))
        after_point = middle_geometry.interpolate(min(middle_length, station + small_step))

        tangent = np.array(
            [after_point.x - before_point.x, after_point.y - before_point.y],
            dtype=float,
        )
        tangent_length = float(np.linalg.norm(tangent))
        if tangent_length == 0:
            continue
        tangent = tangent / tangent_length
        normal = np.array([-tangent[1], tangent[0]], dtype=float)

        point_a = P - normal * extension
        point_b = P + normal * extension
        perpendicular = LineString([tuple(point_a), tuple(point_b)])

        intersections_1 = get_intersection_points(line1_geometry, perpendicular, P, normal)
        intersections_2 = get_intersection_points(line2_geometry, perpendicular, P, normal)

        line1_negative = [i for i in intersections_1 if i[1] < 0]
        line1_positive = [i for i in intersections_1 if i[1] > 0]
        line2_negative = [i for i in intersections_2 if i[1] < 0]
        line2_positive = [i for i in intersections_2 if i[1] > 0]

        L1_negative = min(line1_negative, key=lambda x: abs(x[1])) if line1_negative else None
        L1_positive = min(line1_positive, key=lambda x: abs(x[1])) if line1_positive else None
        L2_negative = min(line2_negative, key=lambda x: abs(x[1])) if line2_negative else None
        L2_positive = min(line2_positive, key=lambda x: abs(x[1])) if line2_positive else None

        selected_line1 = selected_line2 = None
        if L1_negative is not None and L2_positive is not None:
            selected_line1, selected_line2 = L1_negative, L2_positive
        elif L1_positive is not None and L2_negative is not None:
            selected_line1, selected_line2 = L1_positive, L2_negative

        if selected_line1 is None or selected_line2 is None:
            results.append({
                "Station": float(station),
                "Middle_X": float(P[0]),
                "Middle_Y": float(P[1]),
                "Line1_X": None,
                "Line1_Y": None,
                "Distance_to_Line1": None,
                "Line2_X": None,
                "Line2_Y": None,
                "Distance_to_Line2": None,
                "Total_Width": None,
            })
            continue

        Q1 = np.array([selected_line1[0].x, selected_line1[0].y], dtype=float)
        Q2 = np.array([selected_line2[0].x, selected_line2[0].y], dtype=float)
        distance1 = float(np.linalg.norm(Q1 - P))
        distance2 = float(np.linalg.norm(Q2 - P))

        perpendicular_lines.append({
            "x": [float(Q1[0]), float(Q2[0])],
            "y": [float(Q1[1]), float(Q2[1])],
        })
        results.append({
            "Station": float(station),
            "Middle_X": float(P[0]),
            "Middle_Y": float(P[1]),
            "Line1_X": float(Q1[0]),
            "Line1_Y": float(Q1[1]),
            "Distance_to_Line1": distance1,
            "Line2_X": float(Q2[0]),
            "Line2_Y": float(Q2[1]),
            "Distance_to_Line2": distance2,
            "Total_Width": distance1 + distance2,
        })

    successful = sum(1 for r in results if r["Total_Width"] is not None)

    return {
        "line1": {"x": X1.tolist(), "y": Y1.tolist()},
        "line2": {"x": X2.tolist(), "y": Y2.tolist()},
        "middle": {"x": XM.tolist(), "y": YM.tolist()},
        "center_points": {
            "x": [float(p.x) for p in middle_points],
            "y": [float(p.y) for p in middle_points],
        },
        "perpendiculars": perpendicular_lines,
        "results": results,
        "summary": {
            "middle_length": middle_length,
            "interval": float(interval),
            "centerline_points": len(middle_points),
            "perpendiculars": successful,
            "failed": len(results) - successful,
        },
    }


def compute_z_profiles(
    z_source_file: str,
    start_z: float,
    end_z: float,
) -> dict[str, Any]:
    """Before = original Z; After = linspace(start_z, end_z, n)."""
    df = pd.read_excel(z_source_file)
    if "Z" not in df.columns:
        raise ValueError(f"Column 'Z' was not found in {z_source_file}")

    valid = df.loc[df["Z"].notna()].copy()
    valid["Z"] = pd.to_numeric(valid["Z"], errors="coerce")
    valid = valid.dropna(subset=["Z"]).reset_index(drop=True)

    n = len(valid)
    if n < 2:
        raise ValueError("The Z column must contain at least 2 values.")

    z_before = valid["Z"].to_numpy(dtype=float)
    z_after = np.linspace(float(start_z), float(end_z), n)
    x = np.arange(1, n + 1)

    slope_b, intercept_b = np.polyfit(x, z_before, 1)
    slope_a, intercept_a = np.polyfit(x, z_after, 1)

    before_rows = [
        {"sr": int(i), "z": round(float(z), 3)}
        for i, z in enumerate(z_before, start=1)
    ]
    after_rows = [
        {"sr": int(i), "z": round(float(z), 3)}
        for i, z in enumerate(z_after, start=1)
    ]

    return {
        "before": {
            "x": x.tolist(),
            "z": z_before.tolist(),
            "trend": (slope_b * x + intercept_b).tolist(),
            "slope": float(slope_b),
            "table": before_rows,
        },
        "after": {
            "x": x.tolist(),
            "z": z_after.tolist(),
            "trend": (slope_a * x + intercept_a).tolist(),
            "slope": float(slope_a),
            "table": after_rows,
        },
        "meta": {
            "rows": n,
            "start_z": float(start_z),
            "end_z": float(end_z),
            "source_file": z_source_file,
        },
    }


def run_pipeline(
    file_1: str,
    file_2: str,
    middle_file: str,
    start_z: float,
    end_z: float,
    interval: float = INTERVAL,
    z_source_file: str | None = None,
) -> dict[str, Any]:
    """Full run: plan-view perpendiculars + before/after Z profiles."""
    z_file = z_source_file or file_1
    plan = compute_perpendiculars(file_1, file_2, middle_file, interval=interval)
    profiles = compute_z_profiles(z_file, start_z, end_z)
    return {
        "plan": plan,
        "profiles": profiles,
        "config": {
            "file_1": file_1,
            "file_2": file_2,
            "middle_file": middle_file,
            "z_source_file": z_file,
            "start_z": float(start_z),
            "end_z": float(end_z),
            "interval": float(interval),
        },
    }
