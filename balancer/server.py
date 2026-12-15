from concurrent.futures import ThreadPoolExecutor
import socket
import logging

from algorithms import RoundRobin, LeastConnections
from protocol import (
    prepare_request,
    send_error,
    HeaderTooLargeError,
    BadRequestError,
    MethodNotAllowedError,
    inspect_request,
)
from dataclasses import dataclass, field
import time
import selectors

import argparse


LISTEN_HOST = '127.0.0.1'
LISTEN_PORT = 8080
BACKENDS = [
    ('127.0.0.1', 9001),
    ('127.0.0.1', 9002),
    ('127.0.0.1', 9003),
]
strategy = RoundRobin(BACKENDS)
TIMEOUT = 5.0
MAX_CONNECTIONS = 400
CONNECT_TIMEOUT = 1.0
MAX_RETRIES = 3

@dataclass
class ClientState:
    addr: tuple
    buffer: bytes = field(default_factory=bytes)
    deadline: float = field(default_factory=lambda: time.monotonic() + TIMEOUT)  # diffrent  timeout
##monotonic zaradi promqna w chasa na sys

def send_client_error(client_sock, status_code, message):
    try:
        client_sock.settimeout(0.5)
        send_error(client_sock, status_code, message)
    except OSError as e:
        logging.debug("Failed to send client error: %s", e)

def close_client_socket(selector, client_sock):
    try:
        selector.unregister(client_sock)
    except (KeyError, ValueError):
        pass

    try:
        client_sock.close()
    except OSError:
        pass


def forward_to_backend(request_data, strategy):
    excluded = set()
    last_error = None

    for attempt in range(1,MAX_RETRIES + 1):
        backend = strategy.get_next_backend(exclude=excluded)
        if backend is None:  # ¬бекенд ==>прекъсваме опитите
            break
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as backend_sock:
                try:
                    backend_sock.settimeout(CONNECT_TIMEOUT)
                    backend_sock.connect(backend)
                except (socket.timeout, OSError) as e:
                    last_error = e
                    excluded.add(backend)
                    if attempt < MAX_RETRIES:  # Ima maks opiti, sled tova ne pyska
                        logging.warning(
                            'Failed to connect to backend %s (attempt %d/%d): %s.'
                            ' Retrying...',
                            backend,
                            attempt,
                            MAX_RETRIES,
                            e,
                        )
                    continue
                backend_sock.settimeout(TIMEOUT)
                backend_sock.sendall(request_data)

                chunks = []
                while True:
                    chunk = backend_sock.recv(4096)
                    if not chunk:  # ¬danni ot backend ==> spira cheteneto
                        break
                    chunks.append(chunk)
        
                response_data = b''.join(chunks)
                return response_data
        finally:
            strategy.release_backend(backend)
    raise ConnectionError('Failed to connect to any backend') from last_error

def process_request(client_sock, prepared_request):
    try:
        try:
            try:
                response_data = forward_to_backend(prepared_request, strategy)
            except socket.timeout:
                send_client_error(client_sock, 504, "Gateway Timeout")
                return
            except OSError as e:
                logging.debug("Failed to process request: %s", e)
                send_client_error(client_sock, 502, "Bad Gateway")
                return
            if not response_data:
                send_client_error(client_sock, 502, "Bad Gateway")
                return

            try:
                client_sock.sendall(response_data)
            except OSError as e:
                logging.debug("Failed to send response to client: %s", e)
                return
        except Exception as e:
            logging.exception("Unexpected error: %s", e)
            try:
                send_client_error(client_sock, 500, "Internal Server Error")
            except OSError:
                pass
    finally:
        try:
            client_sock.close()
        except OSError:
            pass

def parse_args():
    parser = argparse.ArgumentParser(description="Load balancer server")
    parser.add_argument("--workers", type=int, default=10, help="Number of worker threads")
    parser.add_argument("--log-level", type=int, default=logging.INFO, choices=[logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR], help="Logging level")
    parser.add_argument('--algorithm',type=str,default='rr',choices=['rr', 'lc'],help='Load balancing algorithm: rr (RoundRobin) or lc (LeastConnections) (default: rr)',)
    return parser.parse_args()



if __name__ == '__main__':
    args = parse_args()
    if args.algorithm == 'rr':
        strategy = RoundRobin(BACKENDS)
    elif args.algorithm == 'lc':
        strategy = LeastConnections(BACKENDS)
    else:
        raise ValueError(f"Unknown algorithm: {args.algorithm}")
    
    logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=args.log_level)
    
    selector = selectors.DefaultSelector()
    executor = ThreadPoolExecutor(max_workers=args.workers, thread_name_prefix="worker")

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((LISTEN_HOST, LISTEN_PORT))
    server_sock.listen(128)
    server_sock.setblocking(False)

    selector.register(server_sock, selectors.EVENT_READ, data = 'Accept')

    try:
        logging.info(
        'Reactor balancer listening on %s:%s (workers=%d)...',
        LISTEN_HOST,
        LISTEN_PORT,
        args.workers,
    )
        while True:
            events = selector.select(timeout=1)
            for key, mask in events:
                if key.data == 'Accept':  # Има нова връзка
                    while True:
                        try:
                            client_sock, addr = server_sock.accept()
                        except BlockingIOError:
                            break
                        except OSError as e:
                            logging.debug(f'Error accepting connection {e}')
                            break
                        if len(selector.get_map()) - 1 >= MAX_CONNECTIONS:
                            logging.warning(
                                'Max connections (%d) reached; rejecting %s with 503',
                                MAX_CONNECTIONS,
                                addr,
                            )
                            send_client_error(client_sock, 503, 'Service Unavailable')
                            try:
                                client_sock.close()
                            except OSError:
                                pass
                            continue
                        client_sock.setblocking(False)
                        state = ClientState(addr=addr)
                        selector.register(client_sock, selectors.EVENT_READ, data = state)
                        logging.debug(f'Accepted connection from {addr}')

                else:
                        state = key.data
                        client_sock = key.fileobj
                        try:
                            try:
                                chunk = client_sock.recv(4096)
                            except BlockingIOError:
                                continue
                            except OSError as e:
                                logging.debug(f'Error receiving data from {state.addr}: {e}')
                                close_client_socket(selector, client_sock)
                                continue

                            if not chunk:
                                logging.debug(f'Connection closed by {state.addr}')
                                close_client_socket(selector, client_sock)
                                continue

                            state.buffer += chunk
                            
                            try:
                                header_end = inspect_request(bytes(state.buffer))
                                if header_end is None:
                                    continue
                                prepared = prepare_request(bytes(state.buffer))
                                logging.debug(f'Forwarding request from {state.addr} to backend...')
                                try:
                                    selector.unregister(client_sock)
                                except (KeyError, ValueError):
                                    pass    
                                client_sock.settimeout(TIMEOUT*2)
                                executor.submit(process_request, client_sock, prepared)

                                
                            except HeaderTooLargeError as e:
                                logging.debug(f'Request header Fields too large from {state.addr}: {e}')
                                send_client_error(client_sock, 431, "Request Header Too Large")
                                close_client_socket(selector, client_sock)
                            except BadRequestError as e:
                                logging.debug(f'Bad request from {state.addr}: {e}')
                                send_client_error(client_sock, 400, "Bad Request")
                                close_client_socket(selector, client_sock)
                            except MethodNotAllowedError as e:
                                logging.debug(f'Method not allowed from {state.addr}: {e}')
                                send_client_error(client_sock, 405, "Method Not Allowed")
                                close_client_socket(selector, client_sock)
                        except Exception:
                            logging.exception(f'Unexpected error handling client ')
                            close_client_socket(selector,client_sock)
                    
            now = time.monotonic()
            # Проверка за изтекли връзки!!!!
            for key in list(selector.get_map().values()):
                if key.data == 'Accept':
                    continue
                state = key.data
                if now >= state.deadline:
                    logging.debug(f'Connection timed out for {state.addr}')
                    send_client_error(key.fileobj, 408, "Request Timeout")
                    close_client_socket(selector, key.fileobj)

    except KeyboardInterrupt:
        logging.info('\nShutting down server...')
    finally:
        for key in list(selector.get_map().values()):
            close_client_socket(selector, key.fileobj)
        if hasattr(strategy, 'active_connections'):
          logging.info(
              'Final active connections: %s', dict(strategy.active_connections)
          )
        selector.close()
        executor.shutdown(wait=True)
