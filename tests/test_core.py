import unittest
from app.core import origin, regions, crop_bounds, DEFAULT_REGIONS

class CoreTests(unittest.TestCase):
    def test_origins(self):
        self.assertEqual(origin("https://Example.com/playback?x=4"),"https://example.com")
        self.assertEqual(origin("https://example.com:8443/live"),"https://example.com:8443")
        for bad in ["http://example.com","https://user:pass@example.com","file:///tmp/video",""]:
            with self.assertRaises(ValueError): origin(bad)
    def test_regions(self):
        self.assertEqual(regions(DEFAULT_REGIONS),DEFAULT_REGIONS)
        self.assertEqual(crop_bounds(DEFAULT_REGIONS[3],1280,720),(640,360,1280,720))
        for bad in [[],[[0,0,2,1]]*4,[[0,0,float('nan'),1]]*4,[[0,0,.01,.1]]*4]:
            with self.assertRaises(ValueError): regions(bad)

if __name__=="__main__":
    unittest.main()
