import threading
class RoundRobin:
    def __init__(self, backends):
        self.backends = list(backends)
        self.index = 0
        self.lock = threading.Lock()
        if len(self.backends) == 0:
            raise ValueError("No backends provided")

    def get_next_backend(self, exclude=None):
        exclude_set = set(exclude) if exclude else set()
        with self.lock:
            n = len(self.backends)

            for offset in range(n):
                idx = (self.index + offset) % n
                candidate = self.backends[idx]
                if candidate not in exclude_set:
                    self.index = (idx + 1) % n
                    return candidate
        return None

    def release_backend(self, backend):
        pass

class LeastConnections:
    def __init__(self, backends):
        if not backends:
            raise ValueError("Backends list cannot be empty")
        self.backends = list(backends)
        self.active_connections = {b: 0 for b in self.backends}
        self.start_index = 0
        self.lock = threading.Lock()

    def get_next_backend(self, exclude=None):
        exclude_set = set(exclude) if exclude else set()
        with self.lock:
            n = len(self.backends)
            best_backend = None
            min_count = None    
            best_idx = None

            for offset in range(n):
                idx = (self.start_index + offset) % n
                candidate = self.backends[idx]
                if candidate in exclude_set:
                    continue
                count = self.active_connections[candidate]
                if min_count is None or count < min_count:
                    min_count = count
                    best_backend = candidate
                    best_idx = idx

            if best_backend is None:
                return None
            self.active_connections[best_backend] += 1
            self.start_index = (best_idx + 1) % n
            return best_backend
    

    def release_backend(self, backend):
        with self.lock:
            if backend in self.active_connections and self.active_connections[backend] > 0:
                self.active_connections[backend] -= 1