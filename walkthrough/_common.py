"""Shared helpers for the walkthrough scripts.

Every step script imports this module, which:
  * adds the repo root to sys.path (so the `dedup` package can be imported)
  * reads brandnames.csv
  * provides small functions for printing titles / explanations / tables
  * waits for [Enter] between sections (skip with: --no-pause)
"""

from __future__ import annotations

import sys
import textwrap
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dedup.__main__ import read_names  # noqa: E402

DATA = ROOT / "brandnames.csv"
OUT_DIR = Path(__file__).resolve().parent / "output"

_PAUSE = sys.stdin.isatty() and "--no-pause" not in sys.argv


def load_names() -> list[str]:
    return read_names(str(DATA))


def title(text: str) -> None:
    line = "=" * 78
    print(f"\n{line}\n{text}\n{line}")


def section(text: str) -> None:
    print(f"\n\033[1m── {text} \033[0m" + "─" * max(0, 72 - len(text)))


def explain(text: str) -> None:
    """Print an explanation paragraph (with indentation removed)."""
    print(textwrap.dedent(text).rstrip("\n"))


def table(rows: list[tuple], headers: tuple, max_width: int = 45) -> None:
    """Simple fixed-width table."""
    def cut(v):
        s = str(v)
        return s if len(s) <= max_width else s[: max_width - 1] + "…"

    rows = [tuple(cut(v) for v in r) for r in rows]
    headers = tuple(cut(h) for h in headers)
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for r in rows:
        print(fmt.format(*r))


def pause() -> None:
    if _PAUSE:
        input("\n   [Enter] continue ...")


@contextmanager
def timer(label: str):
    t0 = time.perf_counter()
    yield
    print(f"   ⏱  {label}: {time.perf_counter() - t0:.2f} s")
