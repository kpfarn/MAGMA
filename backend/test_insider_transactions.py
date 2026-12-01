import csv
import io
import unittest
import zipfile

import insider_transactions as insider


def tsv(headers, rows):
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode()


class InsiderDatasetParsingTests(unittest.TestCase):
    def test_filters_as_filed_open_market_common_stock_purchases_and_sales(self):
        submission_headers = ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK", "AFF10B5ONE"]
        submission_rows = [
            ["a1", "01-MAY-2025", "4", "0000001234", "1.0"],
            ["a2", "02-MAY-2025", "4/A", "0000001234", "0"],
            ["a3", "03-MAY-2025", "4", "0000009999", "0"],
        ]
        trans_headers = ["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "SECURITY_TITLE", "TRANS_FORM_TYPE",
                         "TRANS_CODE", "TRANS_DATE", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                         "TRANS_ACQUIRED_DISP_CD"]
        trans_rows = [
            ["a1", "1", "Common Stock", "4", "P", "30-APR-2025", "100", "10", "A"],
            ["a1", "2", "Common Stock", "4", "S", "30-APR-2025", "50", "12", "D"],
            ["a1", "3", "Stock Option", "4", "P", "30-APR-2025", "100", "10", "A"],
            ["a2", "4", "Common Stock", "4", "P", "01-MAY-2025", "100", "10", "A"],
            ["a3", "5", "Common Stock", "4", "P", "02-MAY-2025", "100", "10", "A"],
        ]
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, "w") as archive:
            archive.writestr("SUBMISSION.tsv", tsv(submission_headers, submission_rows))
            archive.writestr("NONDERIV_TRANS.tsv", tsv(trans_headers, trans_rows))
        events = insider.parse_period_zip(memory.getvalue(), {"0000001234"}, "2025q2")
        self.assertEqual(len(events), 2)
        self.assertEqual({event["code"] for event in events}, {"P", "S"})
        self.assertEqual(sorted(event["value"] for event in events), [600, 1000])
        self.assertEqual(events[0]["filing_date"], "2025-05-01")
        self.assertTrue(events[0]["plan_10b5_1"])


if __name__ == "__main__":
    unittest.main()
