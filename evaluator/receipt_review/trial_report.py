"""Inspect a paired receipt trial offline after both reviews are finished."""

import argparse
from collections import Counter
import json
from pathlib import Path

from . import local_audit, review_batch, trial

TEMPLATE = Path(__file__).with_suffix(".html")
VIEWS = ("proposal", "image_only", "assisted")


def example_exports(rows):
    """Scripted image-only and assisted entries, in cents, for the frozen trial."""
    # Include a corrected fee, a missed voucher, a bad fill and an unverifiable entry.
    entries = [
        (2150, 2150), (3100, 3450), (None, 12645), (106800, 106800),
        (9140, 8740), (6705, 6705), (11900, None), (None, None),
        (14000, 16000), (4899, 4899), (201035, 201035), (None, 890),
    ]
    for arm in ("A", "B"):
        cards = trial.packet(rows, arm)["cards"]
        answers = [
            dict(token=card["token"], cents=pair[int(trial.assisted(arm, i))], elapsed_ms=0)
            for i, (card, pair) in enumerate(zip(cards, entries, strict=True))
        ]
        yield dict(arm=arm, answers=answers)


def summarize(rows, responses, *, operator=False):
    """Use the original grader and separate fill volume from successful recovery."""
    result = trial.score(rows, responses, operator=operator)
    fills = Counter()
    for record in result["rows"]:
        del record["token"]
        record["outcomes"] = {
            name: review_batch.outcome(record[name], record["reference"]) for name in VIEWS
        }
        record["fill"] = record["proposal"] is None and record["assisted"] is not None
        if record["fill"]:
            fills[record["outcomes"]["assisted"]] += 1
    result["fills"] = dict(exact=fills["exact"], wrong=fills["wrong"],
                           unknown=fills["unknown_proposed"])
    return result


def render(result):
    payload = json.dumps(result, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("{{report}}", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Original trial build directory")
    parser.add_argument("report", type=Path, help="New private HTML file containing the answer key")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--exports", type=Path, nargs=2, metavar=("FORM_A", "FORM_B"))
    source.add_argument("--example", action="store_true", help="Use fictional scripted entries")
    parser.add_argument("--operator", action="store_true",
                        help="Include timings only for two independent human exports")
    args = parser.parse_args()
    if args.example and args.operator:
        parser.error("Scripted entries cannot be reported as human reviews")
    rows = trial.retained(args.output, pictures=True)
    responses = example_exports(rows) if args.example else (
        local_audit._load_manifest(path) for path in args.exports
    )
    result = summarize(rows, responses, operator=args.operator)
    for record, case in zip(result["rows"], trial.plan()["cases"], strict=True):
        record["transcript"] = [line for _, _, line in case["rows"]]
    html = render(result)
    with args.report.open("x", encoding="utf-8") as handle:
        handle.write(html)
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()
