"""Copy the seeded datasets into a scratch folder the Stage 08 write tools may change.

Run: uv run python experiments/08_hil/hil_seed.py [--reset] [--dest DIR]
Default DIR is <repo>/.cache/hil_data (gitignored). Without --reset, existing files are kept.
Then point the lab servers at it: OC_FASTMCP_DATA_DIR=.cache/hil_data
"""

import argparse
import shutil
from pathlib import Path

from oc_fastmcp.lib.paths import find_repo_root


def default_dest() -> Path:
    return find_repo_root() / ".cache" / "hil_data"


def seed(dest: Path | None = None, *, reset: bool = False) -> list[Path]:
    """Copy data/*.csv into dest. Returns the files written."""
    dest = dest or default_dest()
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for src in sorted((find_repo_root() / "data").glob("*.csv")):
        target = dest / src.name
        if reset or not target.exists():
            shutil.copyfile(src, target)
            written.append(target)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="overwrite existing copies")
    parser.add_argument("--dest", type=Path, default=None, help="target folder")
    args = parser.parse_args()
    dest = args.dest or default_dest()
    written = seed(dest, reset=args.reset)
    print(f"{dest}: wrote {len(written)} file(s): {', '.join(p.name for p in written) or '-'}")


if __name__ == "__main__":
    main()
