"""Show which tools the generator would build from a module.

Run: uv run python -m oc_fastmcp.generator MODULE [--include GLOB ...] [--exclude GLOB ...]
     [--prefix P] [--summary]
"""

import argparse
import sys

from oc_fastmcp.generator.core import type_name
from oc_fastmcp.generator.provider import ModuleProvider


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("module", help="import path, e.g. statistics or oc_fastmcp.lib.csvtools")
    parser.add_argument("--include", action="append", help="fnmatch glob (repeatable)")
    parser.add_argument("--exclude", action="append", default=[], help="fnmatch glob (repeatable)")
    parser.add_argument("--prefix", default="")
    parser.add_argument("--summary", action="store_true", help="first docstring paragraph only")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    provider = ModuleProvider(
        args.module,
        include=args.include,
        exclude=args.exclude,
        prefix=args.prefix,
        description="summary" if args.summary else "full",
    )
    print(
        f"{args.module}: {len(provider.tools)} tools, {len(provider.skipped)} skipped, "
        f"{len(provider.warnings)} warnings"
    )
    for plan in provider.plans:
        params = ", ".join(f"{n}: {type_name(t)}" for n, t in plan.params.items())
        mark = "  [synthesised]" if plan.synthesised else ""
        print(f"  {plan.name}({params}) -> {type_name(plan.returns)}{mark}")
    if provider.skipped:
        print("Skipped:")
        for name, reason in provider.skipped.items():
            print(f"  {name}: {reason}")
    if provider.warnings:
        print("Warnings:")
        for warning in provider.warnings:
            print(f"  {warning}")


if __name__ == "__main__":
    main()
