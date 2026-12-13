import threading
class RoundRobin:
    def __init__(self, backends):
        self.backends = list(backends)
        self.index = 0
        self.lock = threading.Lock()
        if len(self.backends) == 0:
            raise ValueError("No backends provided")

    def get_next_backend(self):
        with self.lock:
            backend = self.backends[self.index]
            self.index = (self.index + 1) % len(self.backends)
        return backend