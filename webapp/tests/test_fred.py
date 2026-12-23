import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import update_intelligence as feeds


@patch.object(feeds.time, 'sleep')
class FredTests(unittest.TestCase):
    def test_recovers(self, sleep):
        get=Mock(side_effect=[TimeoutError(), URLError(TimeoutError()),
                              HTTPError('https://example.org',503,'busy',{},None), b'csv'])
        self.assertEqual(feeds.fetch_fred(get,'url'), b'csv')
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1,2,4])

    def test_exhausted(self, sleep):
        get=Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):
            feeds.fetch_fred(get,'url')
        self.assertEqual(get.call_count,4)
        self.assertEqual(sleep.call_count,3)

    def test_no_retry(self, sleep):
        for exc in [HTTPError('https://example.org',404,'missing',{},None),
                    URLError('invalid certificate'),ValueError('bad feed')]:
            get=Mock(side_effect=exc)
            with self.assertRaises(type(exc)):
                feeds.fetch_fred(get,'url')
            get.assert_called_once()
        sleep.assert_not_called()
