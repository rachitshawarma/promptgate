"""Usage: python -m app.detection.cli "some text" [--no-ner]"""

from __future__ import annotations

import sys

from app.detection.pipeline import detect


def format_table(text: str, spans: list) -> str:
    headers = ["#", "range", "type", "conf", "severity", "source", "valid", "text"]
    rows = [
        [str(i), f"{s.start}-{s.end}", s.type, f"{s.confidence:.2f}", s.severity, s.source,
         "yes" if s.validated else "-", s.text]
        for i, s in enumerate(spans, 1)
    ]
    widths = [max(len(h), *(len(r[c]) for r in rows)) if rows else len(h) for c, h in enumerate(headers)]
    line = "  ".join("-" * w for w in widths)
    fmt = lambda r: "  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip()  # noqa: E731
    return "\n".join([fmt(headers), line, *map(fmt, rows)]) if rows else "(no entities found)"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    use_ner = "--no-ner" not in args
    args = [a for a in args if a != "--no-ner"]
    if not args:
        print('usage: python -m app.detection.cli "some text" [--no-ner]')
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    text = " ".join(args)
    result = detect(text, use_ner=use_ner)
    print(f"\ntext: {text}\n")
    print(format_table(text, result.spans))
    t = result.timing_ms
    ner = f"{result.ner_backend} ({'loaded' if result.ner_available else 'unavailable'})"
    print(f"\nNER: {ner} | " + ", ".join(f"{k}={v}ms" for k, v in t.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
