"""Generate seasonal, regional, and weather-correlation EDA outputs."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from TimeAndSpaceAnalysis.eda_analysis import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "processed" / "integrated_dataset.csv",
        help="Path to the integrated dataset CSV",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "TimeAndSpaceAnalysis",
        help="Directory for generated figures and tables",
    )
    args = parser.parse_args()
    run(args.input, args.output)


if __name__ == "__main__":
    main()
