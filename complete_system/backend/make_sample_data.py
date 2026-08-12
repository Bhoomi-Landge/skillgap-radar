"""
Generate tiny sample alignments so the system can be smoke-tested.
Writes into ../sample_data/
"""

from pathlib import Path

import numpy as np
import pandas as pd

out = Path(__file__).resolve().parents[1] / "sample_data"
out.mkdir(parents=True, exist_ok=True)

n = 40
t = np.linspace(0, 80, n)

# Two roughly parallel corridors with a middle centerline
line1 = pd.DataFrame({
    "Idx": np.arange(1, n + 1),
    "X": t,
    "Y": 10 + 0.02 * t + np.sin(t / 18) * 0.4,
    "Z": np.linspace(200.785, 220.0, n),
})
line2 = pd.DataFrame({
    "Idx": np.arange(1, n + 1),
    "X": t,
    "Y": 18 + 0.02 * t + np.sin(t / 16) * 0.35,
    "Z": np.linspace(201.0, 221.0, n),
})
middle = pd.DataFrame({
    "Idx": np.arange(1, n + 1),
    "X": t,
    "Y": 14 + 0.02 * t + np.sin(t / 17) * 0.3,
    "Z": np.linspace(200.9, 220.5, n),
})

line1.to_excel(out / "line1.xlsx", index=False)
line2.to_excel(out / "line2.xlsx", index=False)
middle.to_excel(out / "middle_line.xlsx", index=False)
print(f"Wrote sample files to {out}")
