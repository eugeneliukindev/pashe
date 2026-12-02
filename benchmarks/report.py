"""The tables of the page Benchmarks, from what bench.py measured: python -m benchmarks.report benchmarks/results.json.

A time is the median of pyperf, in microseconds; the bytes are counted here, as they do not vary.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pyperf

from benchmarks.bench import CODECS, COMPRESSORS, ITEMS, compressor_input, value_of
from benchmarks.products import COUNTS

if TYPE_CHECKING:
    from collections.abc import Sequence

_MARKS = ("pashe-best", "pashe-second", "pashe-worst")


def main(path: str) -> None:
    medians = {bench.get_name(): bench.median() * 1e6 for bench in pyperf.BenchmarkSuite.load(path).get_benchmarks()}
    columns = [f"{count:,} product{'s' * (count > 1)}".replace(",", " ") for count in COUNTS]

    _table(
        "Codecs: bytes",
        "Codec",
        columns,
        {name: [len(CODECS[name][0].encode(value_of(name, count)[0])) for count in COUNTS] for name in CODECS},
    )
    for step in ("encode", "decode"):
        _table(
            f"Codecs: {step}, us",
            "Codec",
            columns,
            {name: [medians[f"codec {name} {step} {count}"] for count in COUNTS] for name in CODECS},
        )
    _table(
        "Compressors: bytes",
        "Compressor",
        columns,
        {name: [len(COMPRESSORS[name].compress(compressor_input(count))) for count in COUNTS] for name in COMPRESSORS},
    )
    for step in ("compress", "decompress"):
        _table(
            f"Compressors: {step}, us",
            "Compressor",
            columns,
            {
                name: [medians[f"compressor {name} {step} {count}"] for count in COUNTS]
                for name in COMPRESSORS
                if name != "none"
            },
        )
    _table(
        "A cached call, us",
        "Backend",
        ["Hit", "Miss"],
        {
            backend: [medians[f"call {backend} hit"], medians[f"call {backend} miss"]]
            for backend in ("MemoryBackend", "SQLiteBackend", "RedisBackend")
        },
    )
    print(f"hit with 2 tags and a hook: {medians['call MemoryBackend hit, 2 tags and a hook']:.3g} us")
    for step in ("hit", "miss"):
        print(f"batch of {ITEMS}, {step}: {medians[f'call MemoryBackend batch of {ITEMS} {step}']:.3g} us")
    print()
    for store in ("memory", "redis"):
        _table(
            f"Against other libraries, async, over {store}, us",
            "Library",
            ["Hit", "Miss"],
            {
                library: [medians[f"compare {library} {store} hit"], medians[f"compare {library} {store} miss"]]
                for library in ("pashe", "cashews", "aiocache")
            },
        )


def _table(title: str, first: str, columns: Sequence[str], rows: dict[str, list[float]]) -> None:
    """A table of Markdown; in each column the least is best, then second, and the most worst."""
    print(f"### {title}\n")
    print(f"| {first} | " + " | ".join(columns) + " |")
    print("| --- | " + " | ".join("---:" for _ in columns) + " |")
    marks: dict[tuple[str, int], str] = {}
    for index in range(len(columns)):
        ranked = sorted({values[index] for values in rows.values()})
        for name, values in rows.items():
            place = ranked.index(values[index])
            if len(ranked) > 2 and place == len(ranked) - 1:  # noqa: PLR2004 - a worst among three or more
                marks[name, index] = _MARKS[2]
            elif place < 2:  # noqa: PLR2004 - the best two
                marks[name, index] = _MARKS[place]
    for name, values in rows.items():
        cells = [_cell(value, marks.get((name, index))) for index, value in enumerate(values)]
        print(f"| `{name}` | " + " | ".join(cells) + " |")
    print()


def _cell(value: float, mark: str | None) -> str:
    text = f"{value:,.0f}".replace(",", " ") if value >= 100 else f"{value:.2g}"  # noqa: PLR2004 - whole above 100
    return f'<span class="{mark}">{text}</span>' if mark else text


if __name__ == "__main__":
    main(sys.argv[1])
