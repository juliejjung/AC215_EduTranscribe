from __future__ import annotations
import os
from concurrent.futures import ProcessPoolExecutor
from typing import Callable, Iterable, TypeVar

T = TypeVar("T")
R = TypeVar("R")


# Default worker count: CPUs this process may use
def default_workers() -> int:
    if hasattr(os, "sched_getaffinity"):
        return max(1, len(os.sched_getaffinity(0)))

    return max(1, os.cpu_count() or 1)


# Apply a function to every item, in worker processes when workers > 1
# function - top-level (picklable) function of one argument
# items - inputs; results are returned in the same order
# workers - number of processes; 1 runs in this process
def parallel_map(
    function: Callable[[T], R],
    items: Iterable[T],
    workers: int = 1,
) -> list[R]:
    items = list(items)

    if workers <= 1 or len(items) <= 1:
        return [function(item) for item in items]

    with ProcessPoolExecutor(max_workers=min(workers, len(items))) as executor:
        return list(executor.map(function, items))
