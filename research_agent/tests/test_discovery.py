import unittest
from nse_research.discovery import registry, discover, receipt, valid_isin

class DiscoveryTests(unittest.TestCase):
    def test_registry(self):
        raw=b"SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nTCS,Tata Consultancy Services,EQ,INE467B01029\nINFY,Infosys,EQ,INE009A01021\n"
        companies=registry(raw)
        self.assertEqual(len(companies),2)
        self.assertTrue(valid_isin("INE467B01029"))
        self.assertFalse(valid_isin("INE467B01028"))
        with self.assertRaises(ValueError):
            registry(raw+b"TCS,Tata,EQ,INE467B01029\n")
    def test_discovery(self):
        row={"isin":"INE467B01029","url":"https://example.org/a.pdf"}
        companies={row["isin"]:{}}
        self.assertEqual(len(list(discover([row,row],companies,{"example.org"}))),1)
        with self.assertRaises(ValueError):
            list(discover([row],companies,{"other.org"}))
    def test_receipt(self):
        a=receipt(b"abc","INE467B01029","https://example.org/a.pdf","local permission")
        self.assertEqual(a["status"],"unverified")
        self.assertEqual(len(a["sha256"]),64)
        with self.assertRaises(ValueError):
            receipt(b"abc","INE467B01029","https://example.org/a.pdf","")
