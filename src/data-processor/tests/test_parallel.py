from processor.parallel import default_workers, parallel_map


def square(value):
    return value * value


def test_parallel_map_keeps_input_order():
    assert parallel_map(square, range(20), workers=4) == [n * n for n in range(20)]


def test_parallel_map_runs_inline_with_one_worker():
    seen = []

    # a closure is not picklable, so this only works without processes
    assert parallel_map(lambda v: seen.append(v) or v, [1, 2, 3], workers=1) == [1, 2, 3]
    assert seen == [1, 2, 3]


def test_parallel_map_empty():
    assert parallel_map(square, [], workers=4) == []


def test_default_workers_is_positive():
    assert default_workers() >= 1
