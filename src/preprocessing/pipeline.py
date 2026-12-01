"""Run all offline preprocessing stages; publish files only after validation succeeds."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from preprocessing_common import ROOT, Context
import clean_weather
import clean_air_quality
import merge_dataset
import feature_engineering
import validate_dataset


def run(root=ROOT):
    root = Path(root).resolve()
    # Stage all outputs on the same filesystem. No raw files/config/mapping are modified.
    with TemporaryDirectory(prefix='.preprocessing-',dir=root/'data') as temp:
        ctx = Context(root,temp)
        for module in [clean_weather,clean_air_quality,merge_dataset,feature_engineering,validate_dataset]:
            module.run(ctx)
        files = sorted(Path(temp).rglob('*'))
        # Publish the summary last as a completion marker. Each file replacement is atomic;
        # the set of files is not a filesystem transaction.
        summary_path = ctx.processed/'dataset_summary.json'
        for source in [p for p in files if p.is_file() and p != summary_path]+[summary_path]:
            target = root/'data'/source.relative_to(temp)
            target.parent.mkdir(parents=True,exist_ok=True)
            source.replace(target)
    print(f"[DONE] Integrated Dataset v{ctx.config.get('dataset_version','1.0')}: data/processed/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT,help='Project root (default: script location)')
    args = parser.parse_args()
    try:
        run(args.root)
    except (OSError,ValueError,KeyError,TypeError,AssertionError) as exc:
        parser.exit(1,f'ERROR: {exc}\nPipeline failed; do not use previous outputs as results of this run.\n')


if __name__ == '__main__':
    main()
