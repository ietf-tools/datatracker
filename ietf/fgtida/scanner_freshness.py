"""Bounded verification of ClamAV's published daily database version.

Only a fixed public DNS question leaves the service; no document data is sent.
HTTPS authenticates the recursive resolver. This is not a claim that the
ClamAV TXT zone is DNSSEC-signed, or a replacement for signed database loading.
"""
import http.client
import json
import re
import ssl
import threading
import time

from django.utils import timezone

NAME = 'current.cvd.clamav.net'
QUERY = '/resolve?name=current.cvd.clamav.net&type=TXT&cd=0&edns_client_subnet=0.0.0.0%2F0'
_lock = threading.Lock()
_cached = None


def publication_response():
    connection = http.client.HTTPSConnection('dns.google', timeout=4, context=ssl.create_default_context())
    try:
        connection.request('GET', QUERY, headers={'Accept': 'application/dns-json'})
        response = connection.getresponse()
        if response.status != 200:
            raise OSError('ClamAV publication lookup failed.')
        body = response.read(8193)
        if len(body) > 8192:
            raise OSError('ClamAV publication response exceeds its size limit.')
        return json.loads(body)
    except (ValueError, http.client.HTTPException) as error:
        raise OSError('Invalid ClamAV publication response.') from error
    finally:
        connection.close()


def parse_publication(payload):
    try:
        if (not isinstance(payload, dict) or payload.get('Status') != 0
                or payload.get('TC') is not False or payload.get('CD') is not False):
            raise ValueError
        rows = [row for row in payload['Answer'] if isinstance(row, dict)
                and row.get('type') == 16 and row.get('name', '').rstrip('.').casefold() == NAME]
        if len(rows) != 1:
            raise ValueError
        row = rows[0]
        value = row['data']
        # Resolver JSON commonly returns decoded TXT data. Also accept a
        # single quoted DNS presentation string, never concatenated records.
        if isinstance(value, str) and value.startswith('"'):
            value = json.loads(value)
        if not isinstance(value, str) or len(value) > 255:
            raise ValueError
        fields = value.split(':')
        if (not 8 <= len(fields) <= 10 or not re.fullmatch(r'[0-9A-Za-z.\-]{1,32}', fields[0])
                or any(not re.fullmatch(r'[0-9]{1,12}', field) for field in fields[1:])):
            raise ValueError
        daily, stamp, ttl = int(fields[2]), int(fields[3]), row['TTL']
        if daily < 1 or type(ttl) is not int or ttl <= 0:
            raise ValueError
        return daily, stamp, min(ttl, 60)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise OSError('Invalid ClamAV publication metadata.') from error


def current_daily_version():
    global _cached
    with _lock:
        if _cached is None or time.monotonic() >= _cached[2]:
            # Network failures never extend an old cached success.
            daily, stamp, ttl = parse_publication(publication_response())
            _cached = daily, stamp, time.monotonic() + ttl
        daily, stamp, _ = _cached
    # FreshClam itself bounds the publisher record age at 12 hours. Check on
    # every call, including cache hits, rather than trusting a recent fetch.
    age = timezone.now().timestamp() - stamp
    if not -300 <= age <= 12 * 3600:
        raise OSError('ClamAV publication metadata is stale or future-dated.')
    return daily


def require_current_older_database(daily, age):
    if age > 7 * 86400:
        raise OSError('Scanner definitions are over seven days old. Update them before accepting uploads.')
    try:
        published = current_daily_version()
    except OSError as error:
        raise OSError('Cannot verify that the older scanner definitions are current. Files remain private.') from error
    if daily != published:
        raise OSError(f'Scanner database {daily} does not match published version {published}. Update definitions or reload the scanner.')
