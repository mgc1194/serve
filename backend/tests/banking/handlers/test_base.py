"""
tests/banking/handlers/test_base.py — Unit tests for BaseHandler.
"""

import hashlib
import json
from io import StringIO

import pandas as pd
import pytest

from banking.handlers.base import BaseHandler

# ── Minimal concrete handlers for testing ─────────────────────────────────────


class SimpleHandler(BaseHandler):
    account = 'Test Account'
    date_format = '%Y-%m-%d'
    col_date = 'Date'
    col_concept = 'Description'
    col_amount = 'Amount'


class BalanceHandler(SimpleHandler):
    col_balance = 'Balance'


class NegatingHandler(BaseHandler):
    account = 'Negating Account'
    date_format = '%Y-%m-%d'
    col_date = 'Date'
    col_concept = 'Description'
    col_amount = 'Amount'
    negate_amount = True


# ── Test data ─────────────────────────────────────────────────────────────────

SIMPLE_CSV = 'Date,Description,Amount\n2026-01-15,TRADER JOES,-45.50\n'
MULTI_ROW_CSV = (
    'Date,Description,Amount\n2026-01-15,TRADER JOES,-45.50\n2026-01-16,METRO FARE,-2.45\n'
)
EMPTY_CSV = 'Date,Description,Amount\n'
BAD_CSV = 'Date,WrongColumn,Amount\n2026-01-15,TRADER JOES,-45.50\n'


# ── Dedupe hash ─────────────────────────────────────────────────────────────


def _hashes(csv: str, handler=SimpleHandler) -> list[str]:
    result = handler().process(StringIO(csv))
    assert result is not None
    return result['dedupe_hash'].tolist()


class TestDedupeHash:
    HEADER = 'Date,Description,Type,Amount,Balance\n'
    COFFEE = '2026-01-15,COFFEE,Debit,-5.00,95.00\n'
    COFFEE_AGAIN = '2026-01-15,COFFEE,Debit,-5.00,90.00\n'
    LUNCH = '2026-01-15,LUNCH,Debit,-9.50,80.50\n'

    def test_is_a_valid_sha256_hex_string(self):
        (dedupe_hash,) = _hashes(self.HEADER + self.COFFEE)
        assert len(dedupe_hash) == 64
        assert all(c in '0123456789abcdef' for c in dedupe_hash)

    def test_format_is_stable(self):
        """Stored hashes depend on this exact format — changing it needs a migration."""
        expected = hashlib.sha256(b'["2026-01-15", "-5.00", "COFFEE", 1]').hexdigest()
        assert _hashes(self.HEADER + self.COFFEE) == [expected]

    @pytest.mark.parametrize(
        'other',
        [
            '2026-01-16,COFFEE,Debit,-5.00,95.00\n',
            '2026-01-15,TEA,Debit,-5.00,95.00\n',
            '2026-01-15,COFFEE,Debit,-5.01,95.00\n',
            '2026-01-15,COFFEE,Debit,5.00,95.00\n',
        ],
    )
    def test_changes_with_date_description_and_amount(self, other):
        assert _hashes(self.HEADER + self.COFFEE) != _hashes(self.HEADER + other)

    def test_ignores_changes_in_other_columns(self):
        renamed = self.COFFEE.replace('Debit', 'ACH').replace('95.00', '42.00')
        assert _hashes(self.HEADER + self.COFFEE) == _hashes(self.HEADER + renamed)

    def test_ignores_added_columns(self):
        without_extras = 'Date,Description,Amount\n2026-01-15,COFFEE,-5.00\n'
        assert _hashes(self.HEADER + self.COFFEE) == _hashes(without_extras)

    def test_ignores_amount_formatting_and_description_padding(self):
        padded = '2026-01-15,  COFFEE   ,Debit,-5,95.00\n'
        assert _hashes(self.HEADER + self.COFFEE) == _hashes(self.HEADER + padded)

    def test_identical_transactions_get_distinct_hashes(self):
        csv = self.HEADER + self.COFFEE + self.COFFEE
        assert len(set(_hashes(csv))) == 2

    def test_row_order_does_not_change_the_set_of_hashes(self):
        csv = self.HEADER + self.COFFEE + self.COFFEE_AGAIN + self.LUNCH
        reordered = self.HEADER + self.LUNCH + self.COFFEE_AGAIN + self.COFFEE
        assert set(_hashes(csv)) == set(_hashes(reordered))

    def test_overlapping_exports_share_hashes_for_the_same_day(self):
        day = self.COFFEE + self.COFFEE_AGAIN
        longer = '2026-01-14,COFFEE,Debit,-5.00,100.00\n' + day
        assert set(_hashes(self.HEADER + day)) < set(_hashes(self.HEADER + longer))


class TestDedupeHashWithBalance:
    HEADER = 'Date,Description,Amount,Balance\n'
    TRANSFER = '2026-01-15,Miscellaneous Debit,-10.00,90.00\n'

    def _hashes(self, *rows):
        return _hashes(self.HEADER + ''.join(rows), BalanceHandler)

    def test_ignores_a_reworded_description(self):
        reworded = '2026-01-15,To House Vault,-10,90.0\n'
        assert self._hashes(self.TRANSFER) == self._hashes(reworded)

    def test_different_balances_get_distinct_hashes(self):
        other = '2026-01-15,Miscellaneous Debit,-10.00,80.00\n'
        first, second = self._hashes(self.TRANSFER, other)
        assert first != second
        # Each is found again when it is the only one in the file.
        assert self._hashes(other) == [second]

    def test_rows_sharing_a_balance_get_distinct_hashes(self):
        assert len(set(self._hashes(self.TRANSFER, self.TRANSFER))) == 2

    def test_falls_back_to_the_description_without_a_balance(self):
        house = '2026-01-15,To House Vault,-10.00,\n'
        car = '2026-01-15,To Car Vault,-10.00,\n'
        assert self._hashes(house) != self._hashes(car)
        assert self._hashes(house) == _hashes(self.HEADER + house)


# ── Output DataFrame shape ────────────────────────────────────────────────────


class TestOutputShape:
    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(SIMPLE_CSV)))
        return SimpleHandler().process('fake_path.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_has_correct_columns(self, subject):
        expected = [
            'dedupe_hash',
            'raw_data',
            'Date',
            'Concept',
            'Account',
            'Amount',
            'Label',
            'Category',
            'Additional Labels',
        ]
        assert list(subject.columns) == expected

    def test_has_correct_row_count(self, subject):
        assert len(subject) == 1

    def test_dedupe_hash_is_a_64_char_sha256(self, subject):
        assert subject['dedupe_hash'].str.len().eq(64).all()

    def test_raw_data_is_a_json_string(self, subject):
        assert isinstance(subject['raw_data'].iloc[0], str)

    def test_raw_data_is_deserializable(self, subject):
        assert json.loads(subject['raw_data'].iloc[0]) == {
            'Date': '2026-01-15',
            'Description': 'TRADER JOES',
            'Amount': '-45.5',
        }

    def test_account_name_is_set(self, subject):
        assert subject['Account'].iloc[0] == 'Test Account'

    def test_date_is_datetime(self, subject):
        assert pd.api.types.is_datetime64_any_dtype(subject['Date'])

    def test_label_is_none(self, subject):
        assert subject['Label'].iloc[0] is None

    def test_category_is_none(self, subject):
        assert subject['Category'].iloc[0] is None

    def test_additional_labels_is_none(self, subject):
        assert subject['Additional Labels'].iloc[0] is None


# ── Multiple rows ─────────────────────────────────────────────────────────────


class TestMultipleRows:
    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(MULTI_ROW_CSV)))
        return SimpleHandler().process('fake_path.csv')

    def test_returns_correct_row_count(self, subject):
        assert len(subject) == 2

    def test_all_dedupe_hashes_are_unique(self, subject):
        assert subject['dedupe_hash'].nunique() == 2


# ── Amount handling ───────────────────────────────────────────────────────────


class TestAmountPassthrough:
    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(SIMPLE_CSV)))
        return SimpleHandler().process('fake_path.csv')

    def test_amount_is_preserved(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-45.50)


class TestAmountNegation:
    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(SIMPLE_CSV)))
        return NegatingHandler().process('fake_path.csv')

    def test_amount_is_negated(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(45.50)


# ── Error handling ────────────────────────────────────────────────────────────


class TestErrorHandling:
    def test_returns_none_for_missing_file(self):
        result = SimpleHandler().process('nonexistent_file.csv')
        assert result is None

    def test_logs_error_for_missing_file(self, mocker):
        mock_logger = mocker.patch('banking.handlers.base.logger')
        SimpleHandler().process('nonexistent_file.csv')
        mock_logger.error.assert_called_once()
        assert 'nonexistent_file.csv' in mock_logger.error.call_args[0][0]

    def test_returns_empty_dataframe_for_empty_csv(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(EMPTY_CSV)))
        result = SimpleHandler().process('fake_path.csv')
        assert result is not None
        assert result.empty

    def test_returns_none_for_empty_data_error(self, mocker):
        mocker.patch('pandas.read_csv', side_effect=pd.errors.EmptyDataError)
        assert SimpleHandler().process('fake_path.csv') is None

    def test_logs_error_for_empty_data_error(self, mocker):
        mocker.patch('pandas.read_csv', side_effect=pd.errors.EmptyDataError)
        mock_logger = mocker.patch('banking.handlers.base.logger')
        SimpleHandler().process('fake_path.csv')
        mock_logger.error.assert_called_once_with('No data in file: fake_path.csv')

    def test_returns_none_for_parser_error(self, mocker):
        mocker.patch('pandas.read_csv', side_effect=pd.errors.ParserError)
        assert SimpleHandler().process('fake_path.csv') is None

    def test_logs_error_for_parser_error(self, mocker):
        mocker.patch('pandas.read_csv', side_effect=pd.errors.ParserError)
        mock_logger = mocker.patch('banking.handlers.base.logger')
        SimpleHandler().process('fake_path.csv')
        mock_logger.error.assert_called_once()
        assert 'fake_path.csv' in mock_logger.error.call_args[0][0]

    def test_returns_none_for_missing_column(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(BAD_CSV)))
        assert SimpleHandler().process('fake_path.csv') is None

    def test_logs_error_for_unexpected_exception(self, mocker):
        mocker.patch('pandas.read_csv', side_effect=Exception('unexpected'))
        mock_logger = mocker.patch('banking.handlers.base.logger')
        SimpleHandler().process('fake_path.csv')
        mock_logger.error.assert_called_once()
        assert 'unexpected' in mock_logger.error.call_args[0][0]
