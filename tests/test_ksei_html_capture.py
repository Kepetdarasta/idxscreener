import unittest

from scripts.reconcile_idx_candidates_with_ksei import parse_ksei_table


class KseiHtmlCaptureTests(unittest.TestCase):
    def test_parses_official_shares_table_headers(self):
        html = """
        <html><body><table>
        <thead><tr><th>No.</th><th>Kode</th><th>Deskripsi</th>
        <th>Biro Administrasi Efek</th><th>Nominal</th></tr></thead>
        <tbody><tr><td>1</td><td>AADI</td><td>ADARO ANDALAN INDONESIA Tbk</td>
        <td>DAEN1 - DATINDO ENTRYCOM, PT</td><td>3,125</td></tr></tbody>
        </table></body></html>
        """
        rows = parse_ksei_table(html)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["stock_code"], "AADI")
        self.assertEqual(rows[0]["description"], "ADARO ANDALAN INDONESIA Tbk")
        self.assertEqual(rows[0]["nominal"], "3,125")

    def test_rejects_unknown_table_shape(self):
        with self.assertRaisesRegex(ValueError, "recognizable"):
            parse_ksei_table("<table><tr><th>Foo</th></tr><tr><td>bar</td></tr></table>")

    def test_rejects_duplicate_codes(self):
        html = """
        <table><tr><th>No.</th><th>Kode</th><th>Deskripsi</th></tr>
        <tr><td>1</td><td>AADI</td><td>A</td></tr>
        <tr><td>2</td><td>AADI</td><td>A</td></tr></table>
        """
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_ksei_table(html)


if __name__ == "__main__":
    unittest.main()
