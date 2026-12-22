
import json
from pathlib import Path
import pandas as pd
from src.smc_scanner import load_ohlc, scan_pair

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "DATA"
REPORTS = ROOT / "REPORTS"
REPORTS.mkdir(exist_ok=True)

cfg = json.loads((ROOT / "config.json").read_text())
all_results = []

for pair in cfg["pairs"]:
    candidates = [
        DATA / f"{pair}_Final.csv",
        DATA / f"{pair}.csv"
    ]
    path = next((p for p in candidates if p.exists()), None)

    if path is None:
        print(f"{pair}: data file not found")
        continue

    df = load_ohlc(path)
    results = scan_pair(df, pair, cfg)
    all_results.extend(results)
    print(f"{pair}: {len(df)} candles, {len(results)} setups")

out = pd.DataFrame(all_results)
out.to_csv(REPORTS / "Forward_Setups.csv", index=False)

if not out.empty:
    print("\nSignal counts:")
    print(out["status"].value_counts().to_string())
else:
    print("\nNo qualifying forward setups found.")

print("Report:", REPORTS / "Forward_Setups.csv")
