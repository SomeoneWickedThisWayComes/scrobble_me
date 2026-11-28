# Тести логіки без Qt і D-Bus — ті самі випадки, що й tests/ScrobbleMe.Tests/CoreTests.cs у Windows-версії.
# Запуск: cd linux && python3 -m unittest discover -s tests
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scrobbleme.core.lastfm import LastFmError, NetworkError, QueuedScrobble, sign  # noqa: E402
from scrobbleme.core.metadata import join_artists, normalize  # noqa: E402
from scrobbleme.core.models import EMPTY_SNAPSHOT, MediaSnapshot, TrackInfo  # noqa: E402
from scrobbleme.core.queue import ScrobbleQueue  # noqa: E402
from scrobbleme.core.tracker import (  # noqa: E402
    NowPlayingEvent, ScrobbleEvent, ScrobbleTracker, compute_threshold,
)

SONG = TrackInfo("Artist", "Song", "Album", 200.0)
T0 = 1_700_000_000.0


def play(tracker, track, seconds, start, playing=True, pos0=0.0):
    """Опитування раз на секунду протягом seconds; повертає всі події."""
    events = []
    for i in range(seconds + 1):
        events += tracker.update(MediaSnapshot(track, playing, pos0 + i), start + i)
    return events


class ThresholdTests(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(compute_threshold(200), 100)  # половина
        self.assertEqual(compute_threshold(600), 240)  # але не більше 4 хв
        self.assertEqual(compute_threshold(30), 15)  # рівно 30 с — ще приймається

    def test_short_track_never_scrobbled(self):
        self.assertIsNone(compute_threshold(29))

    def test_unknown_duration_waits_four_minutes(self):
        self.assertEqual(compute_threshold(None), 240)


class TrackerTests(unittest.TestCase):
    def test_now_playing_then_scrobble_at_half(self):
        t = ScrobbleTracker()
        ev = t.update(MediaSnapshot(SONG, True, 0), T0)
        self.assertEqual(ev, [NowPlayingEvent(SONG)])
        ev = play(t, SONG, 98, T0 + 1, pos0=1)  # до T0+99 включно
        self.assertEqual(ev, [])
        ev = t.update(MediaSnapshot(SONG, True, 100), T0 + 100)
        self.assertEqual(ev, [ScrobbleEvent(SONG, T0)])
        # Повторно той самий трек не скроблиться.
        self.assertEqual(play(t, SONG, 50, T0 + 102, pos0=102), [])

    def test_pause_does_not_count(self):
        t = ScrobbleTracker()
        play(t, SONG, 50, T0)
        play(t, SONG, 500, T0 + 51, playing=False, pos0=50)
        self.assertLess(t.played, 60)
        self.assertFalse(t.scrobbled)

    def test_skipped_track_not_scrobbled(self):
        t = ScrobbleTracker()
        play(t, SONG, 20, T0)
        other = TrackInfo("Other", "Next", "", 200.0)
        ev = play(t, other, 5, T0 + 21)
        self.assertEqual(ev, [NowPlayingEvent(other)])
        self.assertFalse(t.scrobbled)

    def test_sleep_gap_not_counted(self):
        t = ScrobbleTracker()
        play(t, SONG, 10, T0)
        t.update(MediaSnapshot(SONG, True, 15), T0 + 3600)  # ПК спав годину
        self.assertLessEqual(t.played, 16)
        self.assertFalse(t.scrobbled)

    def test_repeat_one_scrobbles_each_play(self):
        t = ScrobbleTracker()
        scrobbles = [e for e in play(t, SONG, 199, T0) if isinstance(e, ScrobbleEvent)]
        scrobbles += [e for e in play(t, SONG, 199, T0 + 200) if isinstance(e, ScrobbleEvent)]
        self.assertEqual(len(scrobbles), 2)
        self.assertEqual(scrobbles[1].started_at, T0 + 200)

    def test_track_selected_on_pause_starts_when_played(self):
        t = ScrobbleTracker()
        self.assertEqual(play(t, SONG, 30, T0, playing=False), [])
        ev = t.update(MediaSnapshot(SONG, True, 0), T0 + 100)
        self.assertEqual(ev, [NowPlayingEvent(SONG)])
        self.assertEqual(t.started_at, T0 + 100)

    def test_player_gone_resets(self):
        t = ScrobbleTracker()
        play(t, SONG, 50, T0)
        t.update(EMPTY_SNAPSHOT, T0 + 51)
        self.assertIsNone(t.current)
        ev = t.update(MediaSnapshot(SONG, True, 52), T0 + 52)
        self.assertEqual(ev, [NowPlayingEvent(SONG)])

    def test_duration_appearing_later_is_same_song(self):
        t = ScrobbleTracker()
        no_dur = TrackInfo("Artist", "Song", "Album", None)
        play(t, no_dur, 3, T0)
        self.assertEqual(play(t, SONG, 3, T0 + 4, pos0=4), [])
        self.assertEqual(t.current.duration, 200.0)


class MetadataTests(unittest.TestCase):
    def test_splits_artist_and_album(self):
        t = normalize("Artist — Album", None, "", "Song", 100)
        self.assertEqual((t.artist, t.album), ("Artist", "Album"))

    def test_keeps_artist_when_album_present(self):
        t = normalize("A — B", None, "Album", "Song", 100)
        self.assertEqual((t.artist, t.album), ("A — B", "Album"))

    def test_falls_back_to_album_artist(self):
        self.assertEqual(normalize("", "AA", "Album", "Song", None).artist, "AA")

    def test_rejects_empty(self):
        self.assertIsNone(normalize("", "", "", "Song", None))
        self.assertIsNone(normalize("Artist", None, "", "", None))

    def test_zero_duration_is_unknown(self):
        self.assertIsNone(normalize("A", None, "", "S", 0).duration)

    def test_join_artists(self):
        self.assertEqual(join_artists(["A", " B ", ""]), "A, B")
        self.assertEqual(join_artists("A"), "A")
        self.assertEqual(join_artists(None), "")


class SignatureTests(unittest.TestCase):
    def test_matches_spec(self):
        p = {"username": "USER", "password": "PW", "method": "auth.getMobileSession",
             "api_key": "KEY", "format": "json"}
        expected = hashlib.md5(
            b"api_keyKEYmethodauth.getMobileSessionpasswordPWusernameUSERsecret").hexdigest()
        self.assertEqual(sign(p, "secret"), expected)

    def test_sorts_ordinally(self):
        # artist[10] < artist[1]] за кодами символів: '0' (0x30) < ']' (0x5D).
        p = {"artist[1]": "b", "artist[10]": "a"}
        self.assertEqual(sign(p, "s"), hashlib.md5(b"artist[10]aartist[1]bs").hexdigest())


class FakeClient:
    def __init__(self, error=None):
        self.batches = []
        self.error = error

    def scrobble(self, batch):
        if self.error:
            raise self.error
        self.batches.append(list(batch))


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "queue.json")
        self.now = time.time()

    def tearDown(self):
        self.dir.cleanup()

    def item(self, i, age=0):
        return QueuedScrobble("A", f"T{i}", "", 200, int(self.now - 3600 - age - i))

    def test_sends_in_batches_of_50_and_persists(self):
        q = ScrobbleQueue(self.path)
        for i in range(120):
            q.enqueue(self.item(i))
        self.assertEqual(len(ScrobbleQueue(self.path)), 120)  # пережило «перезапуск»
        c = FakeClient()
        self.assertEqual(q.flush(c, self.now), 120)
        self.assertEqual([len(b) for b in c.batches], [50, 50, 20])
        self.assertEqual(len(ScrobbleQueue(self.path)), 0)

    def test_keeps_items_on_temporary_error(self):
        q = ScrobbleQueue(self.path)
        q.enqueue(self.item(1))
        with self.assertRaises(LastFmError):
            q.flush(FakeClient(LastFmError(11, "offline")), self.now)
        with self.assertRaises(NetworkError):
            q.flush(FakeClient(NetworkError("no net")), self.now)
        self.assertEqual(len(q), 1)

    def test_drops_invalid_batch(self):
        q = ScrobbleQueue(self.path)
        q.enqueue(self.item(1))
        self.assertEqual(q.flush(FakeClient(LastFmError(6, "bad")), self.now), 0)
        self.assertEqual(len(q), 0)

    def test_prunes_older_than_14_days(self):
        q = ScrobbleQueue(self.path)
        q.enqueue(self.item(1, age=15 * 86400))
        q.enqueue(self.item(2))
        c = FakeClient()
        self.assertEqual(q.flush(c, self.now), 1)
        self.assertEqual(c.batches[0][0].title, "T2")

    def test_ignores_duplicate(self):
        q = ScrobbleQueue(self.path)
        q.enqueue(self.item(1))
        q.enqueue(self.item(1))
        self.assertEqual(len(q), 1)

    def test_survives_corrupt_file(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertEqual(len(ScrobbleQueue(self.path)), 0)
        self.assertTrue(os.path.exists(self.path + ".broken"))

    def test_json_roundtrip(self):
        s = QueuedScrobble("А", "Т", "", None, 123)
        self.assertEqual(QueuedScrobble.from_json(json.loads(json.dumps(s.to_json()))), s)


if __name__ == "__main__":
    unittest.main()
