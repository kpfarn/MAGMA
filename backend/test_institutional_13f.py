import unittest
import io
import zipfile

import institutional_13f as thirteenf


class Institution13FTests(unittest.TestCase):
    def test_archive_reader_finds_period_subdirectory(self):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("2025Q3/SUBMISSION.tsv", "a\tb\n1\t2\n")
        with zipfile.ZipFile(io.BytesIO(content.getvalue())) as archive:
            self.assertEqual(thirteenf._archive_member(archive, "SUBMISSION.tsv").read().decode(), "a\tb\n1\t2\n")

    def test_issuer_normalization_removes_legal_suffixes(self):
        self.assertEqual(thirteenf.normalize_name("Apple Inc."), "APPLE")
        self.assertEqual(thirteenf.normalize_name("Berkshire Hathaway Inc. Class B"), "BERKSHIRE HATHAWAY CLASS B")

    def test_filename_period_parser_handles_quarters_and_date_ranges(self):
        quarter = thirteenf._period_key("/files/2018q3_form13f.zip")
        self.assertEqual(quarter[0], "2018q3")
        self.assertEqual(quarter[1].date().isoformat(), "2018-07-01")
        monthset = thirteenf._period_key("/files/01dec2025-28feb2026_form13f.zip")
        self.assertEqual(monthset[0], "01dec2025-28feb2026")
        self.assertEqual(monthset[1].date().isoformat(), "2025-12-01")


if __name__ == "__main__":
    unittest.main()
