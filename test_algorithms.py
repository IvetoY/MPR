from concurrent.futures import ThreadPoolExecutor
from balancer.algorithms import LeastConnections

def test_basic_counts():
    backends = [('127.0.0.1', 9001), ('127.0.0.1', 9002), ('127.0.0.1', 9003)]
    lc = LeastConnections(backends)

    picked = [lc.get_next_backend() for _ in range(3)]
    assert set(picked) == set(backends), f"Expected all 3 backends once, got {picked}"
    assert all(count == 1 for count in lc.active_connections.values()), f"Expected all counts == 1, got {lc.active_connections}"

    for b in picked:
        lc.release_backend(b)
    assert all(count == 0 for count in lc.active_connections.values()), f"Expected all counts == 0, got {lc.active_connections}"
    print("Basic counts test PASSED!")


def test_thread_safety():
    backends = [('127.0.0.1', 9001), ('127.0.0.1', 9002), ('127.0.0.1', 9003)]
    lc = LeastConnections(backends)

    def worker():
        for _ in range(10_000):
            b = lc.get_next_backend()
            lc.release_backend(b)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker) for _ in range(8)]
        for f in futures:
            f.result()

    assert all(count == 0 for count in lc.active_connections.values()), f"Race condition detected! Counts: {lc.active_connections}"
    print("Thread safety test (8 threads x 10,000 ops) PASSED!")


if __name__ == '__main__':
    test_basic_counts()
    test_thread_safety()