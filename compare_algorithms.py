import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from client.bench import run_benchmark
### Сравняваме двата алгоритъма, очаква се LeastConnections да разпределя натоварването равномерно между бекендите и да приключи за по-кратко време.

def start_backend(port, delay):
    return subprocess.Popen(
        [sys.executable, 'backend/server.py', str(port), str(delay)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def start_balancer(algorithm):
    return subprocess.Popen(
        [
            sys.executable,
            'balancer/server.py',
            '--workers',
            '10',
            '--algorithm',
            algorithm,
            '--log-level',
            '30',
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def stop_all(procs):
    for p in procs:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()


def main():
    backends = [
        start_backend(9001, '0.05'),
        start_backend(9002, '0.50'),
        start_backend(9003, '0.05'),
    ]
    time.sleep(0.8)

    results = {}
    try:
        for alg in ('rr', 'lc'):
            bal = start_balancer(alg)
            time.sleep(0.6)
            try:
                res = run_benchmark(
                    url='http://127.0.0.1:8080/',
                    requests=100,
                    concurrency=32,
                    timeout=30.0,
                )
                results[alg] = res
            finally:
                stop_all([bal])
    finally:
        stop_all(backends)

    print('| Алгоритъм | Разпределение по портове (9001 / 9002 / 9003) | Общо време (s) | Пропускателна способност (req/s) | Средна латентност (ms) | P95 латентност (ms) |')
    print('| :---: | :---: | :---: | :---: | :---: | :---: |')
    for alg, label in [('rr', 'Round-Robin (`rr`)'), ('lc', 'Least-Connections (`lc`)')]:
        r = results[alg]
        bc = r['backend_counts']
        dist = f"{bc.get('9001', 0)} / {bc.get('9002', 0)} / {bc.get('9003', 0)}"
        t_tot = r.get('total_time_s') or r.get('total_time') or 0.0
        rps = r.get('rps') or (100 / t_tot if t_tot else 0.0)
        print(
            f"| {label} | {dist} | {t_tot:.2f} | {rps:.2f} | "
            f"{r['avg_latency_ms']:.2f} | {r['p95_latency_ms']:.2f} |"
        )


if __name__ == '__main__':
    main()