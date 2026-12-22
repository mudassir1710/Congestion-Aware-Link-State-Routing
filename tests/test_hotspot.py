import unittest

from hotspot_metrics import summarize_hotspot


def sample(delays):
    congestion = [0, 0, 40, 20, 10, 0, 20, 0, 0, 0]
    return [dict(avg_delay_ms=d, congested_links_pct=congestion[t],
                 overloaded_links_pct=10 if t == 2 else 0,
                 excess_load_mbps=20 if t == 2 else 0,
                 route_changes=int(t in (2, 4))) for t, d in enumerate(delays)]


class HotspotTests(unittest.TestCase):
    def test_phases_peaks_and_event_windows(self):
        a = sample([10, 10, 50, 20, 20, 10, 20, 11, 10, 10])
        b = sample([10, 10, 10, 40, 20, 10, 20, 20, 11, 10])
        stats, curve, events = summarize_hotspot([a, b], 2, 6)
        self.assertEqual(curve[2:6], [30, 30, 20, 10])
        self.assertEqual(stats["pre_delay_ms"], 10)
        self.assertEqual(stats["delay_during_hotspot_ms"], 22.5)
        self.assertEqual(stats["post_delay_ms"], 14)
        self.assertEqual(stats["peak_mean_curve_ms"], 30)
        self.assertEqual(stats["mean_run_peak_ms"], 45)
        self.assertEqual(stats["absolute_peak_ms"], 50)
        self.assertEqual(stats["during_congested_link_time_pct"], 17.5)
        self.assertEqual(stats["during_overloaded_link_time_pct"], 2.5)
        self.assertEqual(stats["during_mean_excess_mbps"], 5)
        self.assertEqual(events[0], dict(reaction_steps=2, target_steps=2, recovery_steps=1))
        self.assertEqual(events[1]["recovery_steps"], 2)
        self.assertEqual(stats["mean_recovery_steps"], 1.5)

    def test_unreached_and_missing(self):
        a = sample([10, 10, 50, 20, 20, 10, 10, None, 50, 10])
        for row in a:
            row["route_changes"] = 0
        stats, _, events = summarize_hotspot([a], 2, 6, target_pct=0)
        self.assertEqual(events[0], dict(reaction_steps=None, target_steps=None,
                                         recovery_steps=None))
        self.assertIsNone(stats["mean_recovery_steps"])
        self.assertEqual(stats["recovery_steps_observed_runs"], 0)
        missing = sample([None] * 10)
        stats, _, events = summarize_hotspot([missing], 2, 6)
        self.assertIsNone(stats["absolute_peak_ms"])
        self.assertIsNone(events[0]["recovery_steps"])

    def test_configurable_thresholds_and_zero_offset(self):
        a = sample([10] * 10)
        stats, _, events = summarize_hotspot([a], 2, 6, target_pct=40, recovery_margin=0,
                                             target_window=4, recovery_window=3)
        self.assertEqual(events[0]["target_steps"], 0)
        self.assertEqual(stats["mean_recovery_steps"], 0)
        for bad in (dict(target_window=0), dict(recovery_window=1.5),
                    dict(target_pct=101), dict(recovery_margin=-1)):
            with self.assertRaises(ValueError):
                summarize_hotspot([a], 2, 6, **bad)
