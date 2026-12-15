import threading
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8080"
NUM_REQUESTS = 6

results = [None] * NUM_REQUESTS


def send_request(index):
  #Започваме измерване на времето за заявката
  req_start = time.perf_counter()
  try:
    # GET към локалния сървър
    with urllib.request.urlopen(URL, timeout=10) as response:
      body = response.read().decode("utf-8").strip()
      elapsed = time.perf_counter() - req_start
      # Записваме резултата за текущата заявка, всеки пише на своя индекс в списъка
      results[index] = f"[{index + 1}] {response.status} ({elapsed:.2f}s): {body}"
  except urllib.error.HTTPError as e:
    elapsed = time.perf_counter() - req_start
    results[index] = f"[{index + 1}] HTTP {e.code} ({elapsed:.2f}s)"
  except Exception as e:

    elapsed = time.perf_counter() - req_start
    results[index] = f"[{index + 1}] Error ({elapsed:.2f}s): {e}"


def main():
  threads = []
  total_start = time.perf_counter()

  for i in range(NUM_REQUESTS):
    t = threading.Thread(target=send_request, args=(i,))
    threads.append(t)
    t.start()
  # Изчакваме всички заявки да завършат
  for t in threads:
    t.join()

  total_elapsed = time.perf_counter() - total_start

  for res in results:
    print(res)
  # Извеждаме общото време за всички конкурентни заявки
  print(f"\nTotal time for {NUM_REQUESTS} concurrent requests: {total_elapsed:.2f}s")


if __name__ == "__main__":
  main()