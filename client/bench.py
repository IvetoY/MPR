import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import time
import urllib.error
import urllib.request


PORT_PATTERN = re.compile(r'\b(900\d)\b')


def send_single_request(url, timeout=30.0):
    start = time.perf_counter()  #Започваме измерване на времето за заявката
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            status = resp.status
            body = resp.read().decode('utf-8', errors='replace')
            latency = time.perf_counter() - start
            match = PORT_PATTERN.search(body)
            backend_port = match.group(1) if match else 'unknown'
            return status, backend_port, latency
    except urllib.error.HTTPError as e:
        latency = time.perf_counter() - start
        return e.code, None, latency
    except Exception as e:
        latency = time.perf_counter() - start
        return f'ERR({type(e).__name__})', None, latency


def run_benchmark(url='http://127.0.0.1:8080/', requests=200, concurrency=32, timeout=30.0):
    status_counts = Counter()
    backend_counts = Counter()
    latencies = []  #Съхраняваме латентността(latency) на отделните заявки

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(send_single_request, url, timeout) for _ in range(requests)]
        for future in as_completed(futures):
            status, backend_port, latency = future.result()
            status_counts[status] += 1
            latencies.append(latency)
            if backend_port is not None:
                backend_counts[backend_port] += 1

    elapsed = time.perf_counter() - start  #Общо време за изпълнение на всички заявки
    rps = requests / elapsed if elapsed > 0 else 0.0  #requests per second

    latencies.sort()
    avg_latency_ms = sum(latencies) / len(latencies) * 1000 if latencies else 0.0
    p95_idx = max(0, int(len(latencies) * 0.95) - 1)  #Индекс на 95-тия перцентил
    p95_latency_ms = latencies[p95_idx] * 1000 if latencies else 0.0  #95-тият перцентил на латентността в ms

    return {
        'requests': requests,
        'concurrency': concurrency,
        'total_time_s': elapsed,
        'rps': rps,
        'status_counts': dict(status_counts),
        'backend_counts': dict(backend_counts),
        'avg_latency_ms': avg_latency_ms,
        'p95_latency_ms': p95_latency_ms
    }

def main():
    parser = argparse.ArgumentParser(description='HTTP Load Balancer Benchmark Client')
    parser.add_argument('-n', '--requests', type=int, default=200, help='Total number of requests (default: 200)')
    parser.add_argument('-c', '--concurrency', type=int, default=32, help='Concurrent client threads (default: 32)')
    parser.add_argument('--url', type=str, default='http://127.0.0.1:8080/', help='Target URL')
    parser.add_argument('--timeout', type=float, default=30.0, help='Client request timeout in seconds (default: 30.0)')
    args = parser.parse_args()


    results = run_benchmark(url=args.url, requests=args.requests, concurrency=args.concurrency, timeout=args.timeout)
    

    print(f'=== Benchmark Results ({args.requests} requests, concurrency={args.concurrency}) ===')
    print(f'Total time: {results["total_time_s"]:.3f} s')
    print(f'Throughput: {results["rps"]:.2f} req/s')
    print(f"Avg latency:  {results['avg_latency_ms']:.2f} ms")
    print(f"P95 latency:  {results['p95_latency_ms']:.2f} ms")
    print('\nStatus codes:')
    for status, count in sorted(results['status_counts'].items(), key=lambda x: str(x[0])):
        print(f'  {status}: {count}')
    print('\nBackend distribution:')
    for port, count in sorted(results['backend_counts'].items()):
        print(f'  Port {port}: {count}')


if __name__ == '__main__':
    main()