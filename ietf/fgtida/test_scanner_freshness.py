import json
from datetime import datetime, timedelta, timezone as utc
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from . import scanner_freshness as freshness
from .file_safety import scan_stream, scanner_version


class ScannerFreshnessTests(SimpleTestCase):
    now = datetime(2026, 11, 28, 20, 21, 28, tzinfo=utc.utc)

    def setUp(self):
        self.enterContext(patch.object(freshness, '_cached', None))
        self.clock = self.enterContext(patch('ietf.fgtida.file_safety.timezone.now', return_value=self.now))
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        self.enterContext(patch('ietf.fgtida.file_safety.scanner_connection', return_value=connection))
        self.reply = self.enterContext(patch('ietf.fgtida.file_safety.reply', return_value=self.version(self.now - timedelta(hours=86))))
        self.raw_fetch = freshness.publication_response
        self.fetch = self.enterContext(patch.object(freshness, 'publication_response', return_value=self.metadata()))

    def version(self, stamp, daily=28194):
        return f'ClamAV 1.4.6/{daily}/' + stamp.strftime('%a %b %d %H:%M:%S %Y')

    def metadata(self, daily=28194, stamp=None, ttl=300):
        stamp = stamp or self.now - timedelta(hours=1)
        return {'Status': 0, 'TC': False, 'CD': False, 'Answer': [{
            'name': 'current.cvd.clamav.net.', 'type': 16, 'TTL': ttl,
            'data': f'1.4.7:63:{daily}:{int(stamp.timestamp())}:1:90:49192:339'}]}

    def test_quoted_txt_presentation_is_also_accepted(self):
        payload = self.metadata()
        payload['Answer'][0]['data'] = json.dumps(payload['Answer'][0]['data'])
        self.assertEqual(freshness.parse_publication(payload)[0], 28194)

    def test_current_database_over_three_days_old_still_requires_antivirus_controls(self):
        with patch('ietf.fgtida.file_safety._scan_stream', side_effect=['Win.Test.EICAR', '', '']) as scan:
            version, finding = scan_stream(b'actual contribution')
        self.assertIn('/28194/', version)
        self.assertEqual(finding, '')
        self.assertEqual(scan.call_count, 3)
        self.assertEqual(scan.call_args.args, (b'actual contribution',))
        self.fetch.assert_called_once()

    def test_advertised_newer_version_blocks_before_any_file_is_scanned(self):
        self.fetch.return_value = self.metadata(daily=28195)
        with patch('ietf.fgtida.file_safety._scan_stream') as scan:
            with self.assertRaisesMessage(OSError, 'does not match published version 28195'):
                scan_stream(b'actual contribution')
        scan.assert_not_called()

    def test_scanner_newer_than_advertised_does_not_bypass_exact_match(self):
        self.reply.return_value = self.version(self.now - timedelta(days=4), daily=28195)
        with self.assertRaises(OSError):
            scanner_version()

    def test_network_failure_keeps_older_database_blocked(self):
        self.fetch.side_effect = OSError('Network unavailable')
        with self.assertRaisesMessage(OSError, 'Files remain private'):
            scanner_version()

    def test_stale_or_future_publisher_timestamp_is_not_freshness_evidence(self):
        for stamp in (self.now - timedelta(hours=12, seconds=1), self.now + timedelta(minutes=5, seconds=1)):
            with self.subTest(stamp=stamp):
                freshness._cached = None
                self.fetch.return_value = self.metadata(stamp=stamp)
                with self.assertRaises(OSError):
                    scanner_version()

    def test_seven_day_hard_limit_cannot_be_extended_by_publisher_match(self):
        self.reply.return_value = self.version(self.now - timedelta(days=7, seconds=1))
        with self.assertRaisesMessage(OSError, 'over seven days old'):
            scanner_version()
        self.fetch.assert_not_called()

    def test_recent_database_needs_no_external_lookup(self):
        self.reply.return_value = self.version(self.now - timedelta(hours=72))
        self.assertIn('/28194/', scanner_version())
        self.fetch.assert_not_called()

    def test_expired_success_cannot_mask_failed_lookup(self):
        with patch.object(freshness.time, 'monotonic', return_value=0):
            self.assertEqual(freshness.current_daily_version(), 28194)
        self.fetch.side_effect = OSError('Resolver unavailable')
        with patch.object(freshness.time, 'monotonic', return_value=59):
            self.assertEqual(freshness.current_daily_version(), 28194)
        with patch.object(freshness.time, 'monotonic', return_value=60):
            with self.assertRaises(OSError):
                freshness.current_daily_version()

    def test_shorter_dns_ttl_is_respected(self):
        self.fetch.return_value = self.metadata(ttl=5)
        with patch.object(freshness.time, 'monotonic', return_value=0):
            freshness.current_daily_version()
        self.fetch.return_value = self.metadata(daily=28195, ttl=5)
        with patch.object(freshness.time, 'monotonic', return_value=5):
            self.assertEqual(freshness.current_daily_version(), 28195)

    def test_publisher_date_is_rechecked_on_cache_hits(self):
        with patch.object(freshness.time, 'monotonic', return_value=0):
            freshness.current_daily_version()
        self.clock.return_value = self.now + timedelta(hours=12)
        with patch.object(freshness.time, 'monotonic', return_value=1):
            with self.assertRaises(OSError):
                freshness.current_daily_version()
        self.fetch.assert_called_once()

    def test_invalid_or_unrelated_dns_answers_cannot_authorize_an_older_database(self):
        malformed = [None, {}, {'Status': 2, 'TC': False, 'CD': False},
                     self.metadata(ttl=0), self.metadata(ttl=True)]
        for field, value in [('TC', True), ('CD', True)]:
            row = self.metadata(); row[field] = value
            malformed.append(row)
        for field, value in [('name', 'unrelated.example.test.'), ('type', 1),
                             ('data', json.dumps('1.4.7:63:not-a-version:123:1:90:1:339'))]:
            row = self.metadata(); row['Answer'][0][field] = value
            malformed.append(row)
        ambiguous = self.metadata()
        ambiguous['Answer'].append(self.metadata(daily=28195)['Answer'][0])
        malformed.append(ambiguous)
        for payload in malformed:
            with self.subTest(payload=payload):
                with self.assertRaises(OSError):
                    freshness.parse_publication(payload)

    def test_http_errors_redirects_and_oversized_responses_are_rejected(self):
        with patch.object(freshness.http.client, 'HTTPSConnection') as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value
            for status, body in [(503, b''), (302, b''), (200, b'x' * 8193), (200, b'not json')]:
                with self.subTest(status=status, length=len(body)):
                    response.status, response.read.return_value = status, body
                    with self.assertRaises(OSError):
                        self.raw_fetch()
            connection.close.assert_called()
