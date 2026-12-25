"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from typing import TextIO

from .miner import LogEvent, TemplateMiner


def _write_event(event: LogEvent, output_format: str, stream: TextIO) -> None:
    if output_format == "jsonl":
        print(json.dumps(event.to_dict(), ensure_ascii=False), file=stream)
        return
    flag = "!" if event.anomaly else " "
    print(
        f"{event.line_number:>7} {event.template_id:<8} {event.count:>7} "
        f"{event.anomaly_score:>5.2f} {flag} {event.template}",
        file=stream,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="log-pattern-miner",
        description="Mine repeated log templates from files or stdin, one line at a time.",
    )
    parser.add_argument("paths", nargs="*", metavar="PATH", help="log file(s), or - for stdin (default: stdin)")
    parser.add_argument("--format", choices=("jsonl", "table"), default="jsonl", help="output format (default: jsonl)")
    parser.add_argument("--threshold", type=float, default=0.80, help="anomaly threshold from 0 to 1 (default: 0.80)")
    parser.add_argument("--similarity", type=float, default=0.50, help="template match threshold from 0 to 1 (default: 0.50)")
    parser.add_argument("--window-size", type=int, default=256, help="recent-event entropy window (default: 256)")
    parser.add_argument("--summary", action="store_true", help="write a summary to stderr after processing")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        miner = TemplateMiner(
            similarity_threshold=args.similarity,
            anomaly_threshold=args.threshold,
            window_size=args.window_size,
        )
    except ValueError as exc:
        parser.error(str(exc))

    paths = args.paths or ["-"]
    printed_table_header = False

    def consume(stream: TextIO, source: str) -> None:
        nonlocal printed_table_header
        if args.format == "table" and not printed_table_header:
            print("  LINE TEMPLATE     COUNT SCORE  TEMPLATE", file=sys.stdout)
            printed_table_header = True
        for raw_line in stream:
            event = miner.parse(raw_line, source=source)
            _write_event(event, args.format, sys.stdout)

    for path in paths:
        if path == "-":
            consume(sys.stdin, "<stdin>")
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as log_file:
                consume(log_file, path)
        except OSError as exc:
            print(f"log-pattern-miner: cannot read {path}: {exc}", file=sys.stderr)
            return 2

    if args.summary:
        report = miner.summary()
        print(
            f"summary: lines={report['lines']} templates={report['templates']} "
            f"anomalies={report['anomalies']}",
            file=sys.stderr,
        )
        for item in report["template_counts"]:
            print(f"  {item['template_id']} count={item['count']} {item['template']}", file=sys.stderr)
    return 0
