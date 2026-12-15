import csv
import os
import subprocess
import sys
import time
import math

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from client.bench import run_benchmark

WORKERS_LIST = [1, 2, 4, 8,16]
REPEATS = 3
REQUESTS = 200
CONCURRENCY = 32
BACKEND_DELAY = '0.1'
CSV_FILE = 'experiment_results.csv'

def std_dev(values):
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(variance)

def start_backends():
    procs = []
    for port in (9001, 9002, 9003):
        p = subprocess.Popen(
            [sys.executable, 'backend/server.py', str(port), BACKEND_DELAY],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(p)
    time.sleep(1.0)
    return procs


def start_balancer(workers, algorithm='rr'):
    # log-level 30 = logging.WARNING
    p = subprocess.Popen(
        [
            sys.executable,
            'balancer/server.py',
            '--workers',
            str(workers),
            '--algorithm',
            algorithm,
            '--log-level',
            '30',
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.8)
    return p


def stop_processes(procs):
    for p in procs:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()


def save_charts(rows):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print('matplotlib not installed; skipping chart generation.')
        return

    w_vals = [r['workers'] for r in rows]
    s_vals = [r['speedup'] for r in rows]
    rps_vals = [r['avg_rps'] for r in rows]
    rps_stds = [r.get('rps_std', r.get('std_rps', 0.0)) for r in rows]
    avg_lat_vals = [r['avg_latency_ms'] for r in rows]
    p95_lat_vals = [r['p95_latency_ms'] for r in rows]

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    fig.suptitle(
        'Load Balancer Performance Scaling (3 backends @ 100ms delay, 200 requests)',
        fontsize=13,
        fontweight='bold',
    )

    # Speedup
    axes[0].plot(
        w_vals,
        s_vals,
        marker='o',
        linewidth=2,
        color='#1f77b4',
        label='Measured Speedup',
    )
    axes[0].plot(
        w_vals,
        w_vals,
        linestyle='--',
        color='gray',
        label='Ideal Linear',
    )
    for x, y in zip(w_vals, s_vals):
        axes[0].annotate(
            f'{y:.2f}x',
            (x, y),
            textcoords='offset points',
            xytext=(0, 8),
            ha='center',
            fontsize=9,
        )
    axes[0].set_title('Speedup (Amdahl Scaling)')
    axes[0].set_xlabel('Worker Threads (MAX_WORKERS)')
    axes[0].set_ylabel('Speedup (RPS_N / RPS_1)')
    axes[0].set_xticks(w_vals)
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()

    # Throughput (RPS)
    axes[1].bar([str(w) for w in w_vals], rps_vals, yerr=rps_stds, color='#2ca02c', width=0.5, capsize=4)
    for i, v in enumerate(rps_vals):
        axes[1].text(
            i,
            v + (max(rps_vals) * 0.02),
            f'{v:.1f}',
            ha='center',
            fontsize=9,
            fontweight='bold',
        )
    axes[1].set_title('Throughput (Requests / sec)')
    axes[1].set_xlabel('Worker Threads (MAX_WORKERS)')
    axes[1].set_ylabel('Throughput (req/s)')
    axes[1].set_ylim(0, max(rps_vals) * 1.18)
    axes[1].grid(True, axis='y', alpha=0.3)

    # Latency (Avg & P95)
    axes[2].plot(
        w_vals,
        avg_lat_vals,
        marker='o',
        linewidth=2,
        color='#ff7f0e',
        label='Avg Latency',
    )
    axes[2].plot(
        w_vals,
        p95_lat_vals,
        marker='s',
        linewidth=2,
        color='#d62728',
        label='P95 Latency',
    )
    for x, y in zip(w_vals, avg_lat_vals):
        axes[2].annotate(
            f'{y:.0f}ms',
            (x, y),
            textcoords='offset points',
            xytext=(0, -14),
            ha='center',
            fontsize=8,
        )
    for x, y in zip(w_vals, p95_lat_vals):
        axes[2].annotate(
            f'{y:.0f}ms',
            (x, y),
            textcoords='offset points',
            xytext=(0, 7),
            ha='center',
            fontsize=8,
        )
    axes[2].set_title('Request Latency (ms)')
    axes[2].set_xlabel('Worker Threads (MAX_WORKERS)')
    axes[2].set_ylabel('Latency (ms)')
    axes[2].set_xticks(w_vals)
    axes[2].grid(True, alpha=0.3)
    axes[2].legend()

    plt.tight_layout()
    plt.savefig('benchmark_charts.png', dpi=150)
    print('Saved detailed charts to benchmark_charts.png')


def main():
    backends = start_backends()
    rows = []
    baseline_time = None

    try:
        for workers in WORKERS_LIST:
            run_times = []
            run_rps = []
            run_avg_lat = []
            run_p95_lat = []

            print(f'=== Testing MAX_WORKERS = {workers} ({REPEATS} repeats) ===')
            balancer = start_balancer(workers=workers, algorithm='rr')
            try:
                for rep in range(1, REPEATS + 1):
                    res = run_benchmark(
                        url='http://127.0.0.1:8080/',
                        requests=REQUESTS,
                        concurrency=CONCURRENCY,
                        timeout=30.0,
                    )
                    elapsed = res.get('total_time_s') or res.get('total_time_s') or res.get('time')
                    rps = res.get('rps') or (REQUESTS / elapsed if elapsed else 0.0)
                    avg_lat = res.get('avg_latency_ms', 0.0)
                    p95_lat = res.get('p95_latency_ms', 0.0)
                    statuses = res.get('status_counts') or res.get('statuses') or {}

                    run_times.append(elapsed)
                    run_rps.append(rps)
                    run_avg_lat.append(avg_lat)
                    run_p95_lat.append(p95_lat)
                    print(
                        f'  Run {rep}: time={elapsed:.2f}s, '
                        f'rps={rps:.2f}, avg_lat={avg_lat:.1f}ms, '
                        f'status={statuses}'
                    )
            finally:
                stop_processes([balancer])

            avg_time = sum(run_times) / REPEATS
            std_time = std_dev(run_times)
            avg_rps = sum(run_rps) / REPEATS
            std_rps = std_dev(run_rps)
            avg_lat = sum(run_avg_lat) / REPEATS
            avg_p95 = sum(run_p95_lat) / REPEATS

            if baseline_time is None:
                baseline_time = avg_time
            speedup = baseline_time / avg_time if baseline_time > 0 else 1.0
            efficiency = (speedup / workers) * 100.0
            rows.append({
                'workers': workers,
                'avg_time_s': round(avg_time, 3),
                'std_time_s': round(std_time, 3),
                'avg_rps': round(avg_rps, 2),
                'std_rps': round(std_rps, 2),
                'speedup': round(speedup, 2),
                'efficiency': round(efficiency, 2),
                'avg_latency_ms': round(avg_lat, 2),
                'p95_latency_ms': round(avg_p95, 2),
            })
            print(
                f'--> Average (workers={workers}): {avg_rps:.2f} req/s | '
                f'Speedup: {speedup:.2f}x | Efficiency: {efficiency:.2f}% | Avg latency: {avg_lat:.1f} ms\n'
            )

        with open(CSV_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    'workers',
                    'avg_time_s',
                    'std_time_s',
                    'avg_rps',
                    'std_rps',
                    'speedup',
                    'efficiency',
                    'avg_latency_ms',
                    'p95_latency_ms',
                ],
            )
            writer.writeheader()
            writer.writerows(rows)
        print(f'Saved results to {CSV_FILE}')

        save_charts(rows)
    finally:
        stop_processes(backends)


if __name__ == '__main__':
    main()