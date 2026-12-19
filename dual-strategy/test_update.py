import unittest
from update import analyze,number
class Signals(unittest.TestCase):
    def setUp(self):
        self.h=[dict(date=str(i),open=10,close=10,high=11,low=9,volume=100) for i in range(121)]
        self.h[0]["high"]=20
        self.h[-1].update(close=12,high=12,volume=200)
    def test_breakout(self):
        r=analyze(dict(code="000001",name="test"),self.h)
        self.assertTrue(r["shortSignal"])
        self.assertTrue(r["longSignal"])
        self.assertEqual(r["volumeRatio"],2)
    def test_insufficient(self):
        self.assertIsNone(analyze({},self.h[:20]))
    def test_invalid(self):
        self.assertIsNone(number("NaN"))
        self.assertIsNone(number("--"))
    def test_no_breakout(self):
        self.h[-1].update(close=10.5)
        self.assertFalse(analyze({},self.h)["shortSignal"])
if __name__=="__main__": unittest.main()
