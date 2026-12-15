from balancer.protocol import HeaderTooLargeError, MAX_HEADER_SIZE, inspect_request


def run_tests():
  #Непълна заявка (няма \r\n\r\n)
  assert inspect_request(b'GET / HTTP/1.1\r\nHost: localhost\r\n') is None

  #Разцепен разделител \r\n\r\n между две парчета
  buf = b''
  buf += b'GET / HTTP/1.1\r\nHost: localhost\r\n\r'  # свършва по средата на \r\n\r\n
  assert inspect_request(buf) is None

  buf += b'\n'  #пристига последният байт от разделителя
  end_idx = inspect_request(buf)
  assert end_idx == len(b'GET / HTTP/1.1\r\nHost: localhost')
  assert buf[end_idx : end_idx + 4] == b'\r\n\r\n'

  #Пълна заявка с допълнителни данни след \r\n\r\n
  full = b'GET / HTTP/1.1\r\n\r\nextra'
  assert inspect_request(full) == 14

  #Прекалено голям буфер без разделител трябва да хвърли HeaderTooLargeError
  try:
    inspect_request(b'A' * (MAX_HEADER_SIZE + 1))
    assert False, 'Expected HeaderTooLargeError'
  except HeaderTooLargeError:
    pass

  #Валиден размер на хедъра + голямо тяло след \r\n\r\n, НЕ трябва да гърми
  valid_headers_large_body = (
      b'GET / HTTP/1.1\r\n\r\n' + b'B' * (MAX_HEADER_SIZE + 500)
  )
  assert inspect_request(valid_headers_large_body) == 14

  print('All protocol buffer tests passed!')


if __name__ == '__main__':
  run_tests()