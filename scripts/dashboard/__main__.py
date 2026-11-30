"""Command line entry: render the dashboard output tree."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dashboard.build import build, write_package
from dashboard.schema import SchemaException

REPO_ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    """Run the generator and return the exit code (0 ok, 2 invalid config or error).

    argv: arguments, defaults to sys.argv
    """
    parser = argparse.ArgumentParser(prog="dashboard")
    parser.add_argument("--site", required=True, help="site name, for example vie")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--out", type=Path, help="render the tree without packages into this folder")
    modes.add_argument(
        "--packages-out",
        type=Path,
        help="write only the generated package files into this folder",
    )
    parser.add_argument("--www-root", type=Path, help="www folder to pick installed component versions")
    args = parser.parse_args(argv)

    config_path = REPO_ROOT / "sites" / args.site / "dashboard" / "config.yaml"
    if not config_path.is_file():
        print(f"config not found: {config_path}", file=sys.stderr)
        return 2
    try:
        if args.packages_out:
            write_package(config_path, args.packages_out)
            print(f"wrote packages into {args.packages_out}")
            return 0
        version = build(config_path, args.out, www_root=args.www_root)
    except SchemaException as ex:
        print(f"invalid config {config_path}:", file=sys.stderr)
        for problem in ex.problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    print(f"rendered {version} into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
