"""Command-line entry point.

Examples:
    python run.py                                   # 500,000 shoppers, seed 42
    python run.py --users 50000                     # quicker run
    python run.py --budget 30000                    # test another budget
    python run.py --config config/ecommerce.yaml --out outputs --save-raw
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from mta.config import ConfigError, load_scenario  # noqa: E402
from mta.pipeline import run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Multi-touch attribution for an online store.")
    ap.add_argument("--config", default=str(ROOT / "config" / "ecommerce.yaml"), help="scenario YAML file")
    ap.add_argument("--users", type=int, default=500_000, help="number of simulated shoppers (default 500000)")
    ap.add_argument("--seed", type=int, default=42, help="random seed; same seed = same numbers (default 42)")
    ap.add_argument("--budget", type=float, default=None, help="total budget in $ (default: from the config)")
    ap.add_argument("--out", default=str(ROOT / "outputs"), help="output folder (default outputs/)")
    ap.add_argument("--save-raw", action="store_true", help="also save every touch to outputs/data/touches.csv")
    args = ap.parse_args(argv)

    try:
        sc = load_scenario(args.config)
    except (ConfigError, FileNotFoundError) as e:
        print(f"Config error: {e}", file=sys.stderr)
        return 2

    run(sc, n_users=args.users, seed=args.seed, budget=args.budget, out_dir=args.out, save_raw=args.save_raw)
    print("\n" + (Path(args.out) / "summary.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
