import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import direction_panel as panel
import direction_trial as trial


class DirectionTests(unittest.TestCase):
    def test_purge(self):
        days = np.arange(12)
        train, test = trial.split(days, np.arange(9), 5, 11)
        self.assertEqual(np.flatnonzero(train).tolist(), [0, 1])
        self.assertEqual(np.flatnonzero(test).tolist(), [5, 6, 7])

    def test_peers(self):
        u = SimpleNamespace(groups=dict.fromkeys(range(4), 'banks'),
                            ret=np.array([[99., .01, -.02, .04], [1., 2., np.nan, 4.]]))
        r, breadth = panel.peer_series(u, 0, 0)
        np.testing.assert_allclose(r, [.01, np.nan])
        np.testing.assert_allclose(breadth, [2/3, np.nan])
        self.assertTrue(np.isnan(panel.peer_series(u, 5, 0)[0]).all())

    def test_causal(self):
        rng = np.random.default_rng(40)
        keys = ('stock1 vol20 move3 rsi14 move5 macd_hist location move10 move20 relative5 '
                'relative20 breadth mktvol5 mktvol60 nifty1 market1 risk_regime market20 '
                'rel_volume20 delivery_gap5 delivery_gap20 turnover_rank').split()
        f = {key: rng.random(60) for key in keys}
        p = rng.random(60)
        full = panel.features(f, p, p)
        early = panel.features({k: v[:45] for k, v in f.items()}, p[:45], p[:45])
        np.testing.assert_allclose(full[:45], early, equal_nan=True)
        self.assertEqual(full.shape[1], len(' '.join(panel.GROUPS.values()).split()))

    def test_price(self):
        with patch.object(trial, 'fit', side_effect=[np.array([1.2]), np.array([.8])]):
            result = trial.magnitude(np.ones((2, 1)), np.array([True, False]),
                                     np.array([.024, -.016]), np.full(2, .02),
                                     np.ones((1, 1)), np.array([.02]), np.array([.62]))
        np.testing.assert_allclose(result, [.0088])

    def test_falls_separate(self):
        s = trial.score(np.array([-1, 0, 1]), np.array([False, True, True]))
        self.assertEqual((s['down'], s['other'], s['precision']), (100, 50, 50))
        self.assertFalse(trial.compare(dict(other=51, down=100, mae_pp=1), dict(s, mae_pp=1)))

    def test_equal_daily_counts(self):
        flags = trial.matched_calls(np.array([1, 1, 2]), np.array([True, False, False]),
                                    np.array([.3, .8, .9]))
        self.assertEqual(flags.tolist(), [False, True, False])
