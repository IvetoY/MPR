from concurrent.futures import ThreadPoolExecutor
import socket
import logging
from algorithms import RoundRobin

class HeaderTooLargeError(Exception):
  pass

class BadRequestError(Exception):
  pass

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s',
)

MAX_WORKERS = 10
LISTEN_HOST = '127.0.0.1'
LISTEN_PORT = 8080
BACKENDS = [
    ('127.0.0.1', 9001),
    ('127.0.0.1', 9002),
    ('127.0.0.1', 9003),
]
strategy = RoundRobin(BACKENDS)
TIMEOUT = 5.0
MAX_HEADER_SIZE = 8192

def read_request(client_sock):
    request_data = b''
    while b'\r\n\r\n' not in request_data:
        chunk = client_sock.recv(4096)
        if not chunk:
            return None
        request_data += chunk
        header_end_index = request_data.find(b'\r\n\r\n')
        if header_end_index == -1:
            if len(request_data) > MAX_HEADER_SIZE:
                raise HeaderTooLargeError("Request header too large")
        else:
            if  header_end_index > MAX_HEADER_SIZE:
                raise HeaderTooLargeError("Request header too large")
    return request_data

def prepare_request(request_data):
    header_part, sep, body_part = request_data.partition(b'\r\n\r\n')
    lines = header_part.split(b'\r\n')

    request_line = lines[0]
    parsed_request_line = request_line.split(b' ')
    if len(parsed_request_line) != 3:
        raise BadRequestError("Malformed request line")
    method, path, version = parsed_request_line
    if method != b'GET':
        raise BadRequestError("Only GET method is supported")
    if not path.startswith(b'/'):
        raise BadRequestError("Missing request path")
    if not version in (b'HTTP/1.0', b'HTTP/1.1'):
        raise BadRequestError("Missing HTTP version")
    filtered_headers = [line for line in lines[1:] if not line.lower().startswith(b'connection:')]
    filtered_headers.append(b'Connection: close')

    headers = b'\r\n'.join([request_line] + filtered_headers)
    return headers + b'\r\n\r\n' + body_part

def handle_client(client_sock):
    try:
        with client_sock:
            client_sock.settimeout(TIMEOUT)
            try:
                try:
                    request_data = read_request(client_sock)
                    if not request_data:
                        return
                    request_data = prepare_request(request_data)
                except HeaderTooLargeError:
                    error_response = (
                        b'HTTP/1.1 431 Request Header Fields Too Large\r\n'
                        b'Content-Type: text/plain\r\n'
                        b'Content-Length: 35\r\n'
                        b'Connection: close\r\n'
                        b'\r\n'
                        b'431 Request Header Fields Too Large'
                    )
                    client_sock.sendall(error_response)
                    return
                except BadRequestError:
                    error_response = (
                        b'HTTP/1.1 400 Bad Request\r\n'
                        b'Content-Type: text/plain\r\n'
                        b'Content-Length: 15\r\n'
                        b'Connection: close\r\n'
                        b'\r\n'
                        b'400 Bad Request'
                    )
                    client_sock.sendall(error_response)
                    return  
                except socket.timeout:
                    error_response = (
                        b'HTTP/1.1 408 Request Timeout\r\n'
                        b'Content-Type: text/plain\r\n'
                        b'Content-Length: 19\r\n'
                        b'Connection: close\r\n'
                        b'\r\n'
                        b'408 Request Timeout'
                    )
                    client_sock.sendall(error_response)
                    return
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as backend_sock:
                        backend_sock.settimeout(TIMEOUT)
                        backend_host, backend_port = strategy.get_next_backend()
                        backend_sock.connect((backend_host, backend_port))
                        backend_sock.sendall(request_data)

                        chunks = []
                        while True:
                            chunk = backend_sock.recv(4096)
                            if not chunk:
                                break
                            chunks.append(chunk)

                        response_data = b''.join(chunks)
                        client_sock.sendall(response_data)
                except socket.timeout:
                    error_response = (
                        b'HTTP/1.1 504 Gateway Timeout\r\n'
                        b'Content-Type: text/plain\r\n'
                        b'Content-Length: 19\r\n'
                        b'Connection: close\r\n'
                        b'\r\n'
                        b'504 Gateway Timeout'
                    )
                    client_sock.sendall(error_response)
                except OSError:
                    error_response = (
                        b'HTTP/1.1 502 Bad Gateway\r\n'
                        b'Content-Type: text/plain\r\n'
                        b'Content-Length: 15\r\n'
                        b'Connection: close\r\n'
                        b'\r\n'
                        b'502 Bad Gateway'
                    )
                    client_sock.sendall(error_response)
            except Exception:
                logging.exception("Unexpected error occurred")
    except OSError:
        pass  # Ignore errors when closing the client socket

if __name__ == '__main__':
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((LISTEN_HOST, LISTEN_PORT))
    server_sock.listen()

    try:
        print(f'Balancer listening on {LISTEN_HOST}:{LISTEN_PORT}...')
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            while True:
                client_sock, addr = server_sock.accept()
                executor.submit(handle_client, client_sock)
        
    except KeyboardInterrupt:
        print('\nShutting down server...')
    finally:
        server_sock.close()