# Copyright The IETF Trust 2026, All Rights Reserved

from ietf.sync.utils import expand_rfc_number_range_list
from ietf.utils.test_utils import TestCase


class ExpandRfcNumberRangeListTests(TestCase):
    def test_expands_bare_numbers_and_ranges(self):
        # ranges follow Python range() conventions: right value is excluded
        self.assertEqual(
            expand_rfc_number_range_list("[1,100,1000-1004]"),
            [1, 100, 1000, 1001, 1002, 1003],
        )

    def test_accepts_input_without_brackets_and_whitespace(self):
        self.assertEqual(
            expand_rfc_number_range_list(" 1 , 3 - 5 , 9 "),
            [1, 3, 4, 9],
        )

    def test_overlapping_ranges_are_sorted_and_deduplicated(self):
        self.assertEqual(
            expand_rfc_number_range_list("[5,1-4,3-6,2]"),
            [1, 2, 3, 4, 5],
        )

    def test_empty_input_yields_empty_list(self):
        self.assertEqual(expand_rfc_number_range_list("[]"), [])
        self.assertEqual(expand_rfc_number_range_list(""), [])

    def test_rejects_invalid_input(self):
        for bad in [
            "[0]",  # zero is not positive
            "[-5]",  # negatives are not accepted
            "[abc]",  # non-numeric
            "[5-3]",  # reversed range
            "[5-5]",  # empty range (start not less than end)
            "[1-]",  # missing end
            "[-1]",  # missing start
            "[1-2-3]",  # malformed range
            "[1.5]",  # not an integer
        ]:
            with self.assertRaises(ValueError, msg=f"expected ValueError for {bad!r}"):
                expand_rfc_number_range_list(bad)
