from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer ##otvarq nova nishka za vsqka zaqwka
import sys
import time

class FastThreadingHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128

class MakeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(self.delay)  # забавяне преди отг
        
        response = f"Response from backend to port {self.port}"
        self.send_response(200)
        self.send_header('Content-type', 'text/plain; charset=utf-8')
        body = response.encode('utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        

        self.wfile.write(body)

    def log_message(self, format, *args):
        pass
    
if __name__ == "__main__":
    try:
        port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
        delay = float(sys.argv[2]) if len(sys.argv) > 2 else 0
    except (ValueError, IndexError):
        print("Usage: python script.py <port> [<delay>]")
        sys.exit(1)
    # Задаваме забавянето и порта като атрибути на обработващия клас
    MakeHandler.delay = delay
    MakeHandler.port = port

    server = FastThreadingHTTPServer(('127.0.0.1', port), MakeHandler)
    print(f"Server running on port {port}...")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()
