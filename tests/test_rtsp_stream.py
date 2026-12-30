"""Exercise four independent real RTSP connections to the in-process fixture."""
import time
import unittest
from app.rtsp import readers
from synthetic_rtsp import synthetic_server, wait_for


class StreamTests(unittest.TestCase):
    def test_four_channels_disconnect_recovery_and_stop(self):
        with synthetic_server() as server:
            with readers(server.urls, time.monotonic()+55) as active:
                def sample(i, after=0):
                    return active[i][0].latest(after)
                wait_for(lambda: all(sample(i)[2] is not None for i in active))
                frames = [sample(i)[2] for i in active]
                self.assertEqual([f.shape for f in frames], [(96,160,3)] * 4)
                self.assertEqual([f[0,0].argmax() for f in frames[:3]], [2,1,0])
                self.assertGreater(frames[3].mean(), 220)
                server.up[2].clear()
                wait_for(lambda: sample(2)[0] == "retrying")
                self.assertIsNone(sample(2)[2])
                stamps = {i: sample(i)[1] for i in (1,3,4)}
                wait_for(lambda: all(sample(i, old)[2] is not None for i, old in stamps.items()))
                server.up[2].set()
                wait_for(lambda: sample(2)[2] is not None)
                self.assertGreaterEqual(server.plays[2], 2)
                self.assertEqual([server.plays[i] for i in (1,3,4)], [1,1,1])
                before = time.monotonic()
            self.assertLess(time.monotonic()-before, 4)
