"""urllib JSON transport shared by the HTTP providers.

Policy copied from the app transports: error messages never relay the upstream body, a redirect
target, or any key material, because some gateways echo the Authorization header.
"""
from __future__ import annotations

import http.client
import json
import socket
from urllib import error as urlerror, request as urlrequest

from .base import ProviderError
from .retry import DEFAULT_RETRY_STATUS

CHUNK = 65536


def retry_after_seconds(headers):
    """The numeric `Retry-After` header as a float, or None when absent or an HTTP-date."""
    value = headers.get('Retry-After') if headers is not None and hasattr(headers, 'get') else None
    if value is None:
        return None
    try:
        return max(0.0, float(str(value).strip()))
    except ValueError:
        return None


def map_http_error(exc, *, retry_status=DEFAULT_RETRY_STATUS):
    """Turn an `HTTPError` into a `ProviderError` without reading or relaying its body."""
    status = exc.code
    retry_after = retry_after_seconds(getattr(exc, 'headers', None))
    try:
        exc.close()
    except (AttributeError, OSError):
        pass
    if status in (401, 403):
        err = ProviderError(f'HTTP {status}: authentication or authorization rejected', status=status, kind='auth')
    elif status == 429:
        err = ProviderError('HTTP 429: rate limited', status=status, retryable=True, kind='rate_limit')
    else:
        retryable = status in retry_status or status >= 500
        err = ProviderError(f'HTTP {status} from provider', status=status, retryable=retryable, kind='provider')
    err.retry_after = retry_after
    return err


def map_transport_error(exc):
    """Network failures and timeouts are retryable; the exception text is not relayed."""
    return ProviderError(f'connection failed or timed out ({type(exc).__name__})', retryable=True, kind='timeout')


def read_bounded(response, max_bytes):
    """Read a response body, failing if it exceeds `max_bytes`."""
    chunks, size = [], 0
    while True:
        chunk = response.read(CHUNK)
        if not chunk:
            return b''.join(chunks)
        size += len(chunk)
        if size > max_bytes:
            raise ProviderError(f'response larger than {max_bytes} bytes', kind='provider')
        chunks.append(chunk)


def request_json(opener, req, *, timeout_s, max_bytes, retry_status=DEFAULT_RETRY_STATUS):
    """Send a prepared `urllib.request.Request` and return the parsed JSON body."""
    try:
        with (opener or urlrequest.urlopen)(req, timeout=timeout_s) as response:
            raw = read_bounded(response, max_bytes)
    except urlerror.HTTPError as exc:
        raise map_http_error(exc, retry_status=retry_status) from None
    except (urlerror.URLError, TimeoutError, socket.timeout, ConnectionResetError) as exc:
        raise map_transport_error(exc) from None
    except http.client.HTTPException as exc:
        raise ProviderError(f'malformed HTTP response ({type(exc).__name__})', retryable=True, kind='provider') from None
    try:
        return json.loads(raw.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ProviderError('response body is not valid JSON', retryable=True, kind='provider') from None


def json_request(url, body, headers, method='POST'):
    """Build a JSON `urllib.request.Request`; `body` None means no payload (GET probes)."""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    return urlrequest.Request(url, data=data, method=method, headers=headers)


def auth_headers(api_key, *, json_body=True):
    """Standard headers; the bearer token is attached only when a key is configured."""
    headers = {'Accept': 'application/json', 'User-Agent': 'SlideMateResearch/1.0'}
    if json_body:
        headers['Content-Type'] = 'application/json'
    if api_key:
        headers['Authorization'] = 'Bearer ' + api_key
    return headers


def status_ok(response):
    """True for a 2xx `status` (fakes and `HTTPResponse` expose it; absent means success)."""
    status = getattr(response, 'status', 200)
    return 200 <= int(status) < 300
