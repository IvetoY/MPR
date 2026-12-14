MAX_HEADER_SIZE = 8192  # Maximum size of the request header in bytes

class HeaderTooLargeError(Exception):
  pass

class BadRequestError(Exception):
  pass

class MethodNotAllowedError(Exception):
  pass

def prepare_request(request_data):
    header_part, sep, body_part = request_data.partition(b'\r\n\r\n')
    lines = header_part.split(b'\r\n')

    request_line = lines[0]
    parsed_request_line = request_line.split(b' ')
    if len(parsed_request_line) != 3:
        raise BadRequestError("Malformed request line")
    method, path, version = parsed_request_line
    if method != b'GET':
        raise MethodNotAllowedError("Only GET method is supported")
    if not path.startswith(b'/'):
        raise BadRequestError("Missing request path")
    if not version in (b'HTTP/1.0', b'HTTP/1.1'):
        raise BadRequestError("Missing HTTP version")
    filtered_headers = [line for line in lines[1:] if not line.lower().startswith(b'connection:')]
    filtered_headers.append(b'Connection: close')

    headers = b'\r\n'.join([request_line] + filtered_headers)
    return headers + b'\r\n\r\n' + body_part

def send_error(client_sock, status_code, status_text, body=None):
    
    if body is None:
        body =f'{status_code} {status_text}'
    body_bytes = body.encode('utf-8')
    response = (
        f'HTTP/1.1 {status_code} {status_text}\r\n'
        'Content-Type: text/plain\r\n'
        f'Content-Length: {len(body_bytes)}\r\n'
        'Connection: close\r\n'
        '\r\n'
    ).encode('utf-8') + body_bytes
    client_sock.sendall(response)

def inspect_request(buffer):
    header_end_index = buffer.find(b'\r\n\r\n')
    if header_end_index == -1:
        if len(buffer) > MAX_HEADER_SIZE:
            raise HeaderTooLargeError("Request header too large")
        return None

    if header_end_index > MAX_HEADER_SIZE:
        raise HeaderTooLargeError("Request header too large")
    return header_end_index
    