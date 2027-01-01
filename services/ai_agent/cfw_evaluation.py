"""Check a sanitized local comparison from stdin without uploading or publishing it."""

import argparse
import json
import sys

from .agents.project_evaluation import Manifest, compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", action="store_true", help="Print the version 1 JSON schema")
    if parser.parse_args().schema:
        print(json.dumps(Manifest.model_json_schema(), indent=2))
        return 0
    try:
        manifest = Manifest.model_validate_json(sys.stdin.buffer.read())
    except ValueError:
        print("Invalid comparison. Check the schema and frozen labels.", file=sys.stderr)
        return 2
    report = compare(manifest)
    print(
        json.dumps({"version": "cfw-v1", "approved": manifest.approved, **report}, sort_keys=True)
    )
    return 1 if report["gaps"] or not manifest.approved else 0


if __name__ == "__main__":
    sys.exit(main())
