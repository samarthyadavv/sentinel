"""Run from backend with uv run python ../scripts/benchmark.py."""
import platform
from statistics import median
from timeit import repeat

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.provider import mock_embedding

sample = "Engineers use hardware keys to access production systems. " * 16
def run():
    return len(mock_embedding(sample)) == 1536

if __name__ == "__main__":
    assert run()
    times = repeat(run, number=1000, repeat=7)
    print(platform.python_version(), platform.machine())
    print(f"Median of seven batches of 1,000 calls: {median(times)*1000:.2f} µs/call")
