"""Compile a recovered function into a standalone CLI program.

    python scripts/compile_recovered.py --session <session_id> --function calc --out ./recovered
    ./recovered 200 6
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import code_reconstructor, function_extractor, probe_engine  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True)
    parser.add_argument("--function", required=True, help="original decompiled function name")
    parser.add_argument("--out", default="recovered_program", help="output binary path")
    args = parser.parse_args()

    item = code_reconstructor.find_recovered(args.session, args.function)
    if not item:
        print(f"No recovered function '{args.function}' in session {args.session}.")
        return 1
    fn = function_extractor.get_function(args.session, args.function) or {}
    arity = function_extractor.arity(fn)
    binary = probe_engine.compile_recovered(
        args.session, item["code"], item["recovered_name"], arity, tag="cli_recovered"
    )
    target = Path(args.out)
    target.write_bytes(binary.read_bytes())
    target.chmod(0o755)
    print(f"compiled {item['recovered_name']} -> {target} (arity {arity})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
