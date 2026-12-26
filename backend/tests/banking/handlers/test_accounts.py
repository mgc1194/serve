"""
tests/banking/handlers/test_accounts.py — Unit tests for each account handler.
"""

import json
from io import BytesIO, StringIO

import pandas as pd
import pytest

from banking.handlers.accounts import (
    AmexHandler,
    CapitalOneCheckingHandler,
    CapitalOneQuicksilverHandler,
    CapitalOneSavingsHandler,
    ChaseHandler,
    CitiCostcoHandler,
    DiscoverHandler,
    FNBOAmtrakHandler,
    SoFiCheckingHandler,
    SoFiSavingsHandler,
    WellsFargoCheckingHandler,
    WellsFargoSavingsHandler,
)

# ── SoFi Savings ──────────────────────────────────────────────────────────────


class TestSoFiSavingsHandler:
    CSV = 'Date,Description,Amount,Current balance\n2026-01-15,VENMO PAYMENT,-180.00,20.00\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return SoFiSavingsHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'SoFi Savings'

    def test_amount(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-180.00)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-01-15')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'VENMO PAYMENT'


# ── SoFi Checking ─────────────────────────────────────────────────────────────


class TestSoFiCheckingHandler:
    CSV = 'Date,Description,Amount,Current balance\n2026-02-01,DIRECT DEPOSIT,2500.00,2520.00\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return SoFiCheckingHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'SoFi Checking'

    def test_amount(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(2500.00)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-01')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'DIRECT DEPOSIT'


# ── SoFi dedupe hash ──────────────────────────────────────────────────────────


@pytest.mark.parametrize('handler', [SoFiCheckingHandler, SoFiSavingsHandler])
class TestSoFiDedupeHash:
    HEADER = 'Date,Description,Type,Amount,Current balance\n'
    TRANSFER = '2026-01-15,Miscellaneous Debit,OTHER,-10.00,90.00\n'

    def _hashes(self, handler, *rows):
        result = handler().process(StringIO(self.HEADER + ''.join(rows)))
        assert result is not None
        return result['dedupe_hash'].tolist()

    def test_ignores_a_reworded_description(self, handler):
        reworded = '2026-01-15,To House Vault,INTERNAL_TRANSFER,-10,90.0\n'
        assert self._hashes(handler, self.TRANSFER) == self._hashes(handler, reworded)

    def test_different_balances_get_distinct_hashes(self, handler):
        other = '2026-01-15,Miscellaneous Debit,OTHER,-10.00,80.00\n'
        first, second = self._hashes(handler, self.TRANSFER, other)
        assert first != second
        # Each is found again when it is the only one in the file.
        assert self._hashes(handler, other) == [second]

    def test_rows_sharing_a_balance_get_distinct_hashes(self, handler):
        assert len(set(self._hashes(handler, self.TRANSFER, self.TRANSFER))) == 2

    def test_rejects_a_file_with_a_blank_balance(self, handler):
        """A stored transaction that lost its balance would be imported again."""
        blank = self.TRANSFER.replace('90.00', '')
        other = '2026-01-16,Miscellaneous Debit,OTHER,-10.00,80.00\n'
        csv = self.HEADER + blank + other
        assert handler().process(StringIO(csv)) is None

    def test_rejects_a_file_without_a_balance_column(self, handler):
        csv = 'Date,Description,Amount\n2026-01-15,To House Vault,-10.00\n'
        assert handler().process(StringIO(csv)) is None


# ── Capital One Checking ──────────────────────────────────────────────────────


class TestCapitalOneCheckingHandler:
    DEBIT_CSV = (
        'Transaction Date,Transaction Description,Transaction Amount,Transaction Type\n'
        '01/15/26,TRADER JOES,45.50,Debit\n'
    )
    CREDIT_CSV = (
        'Transaction Date,Transaction Description,Transaction Amount,Transaction Type\n'
        '01/15/26,MOBILE PAYMENT,1152.91,Credit\n'
    )

    @pytest.fixture
    def debit(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.DEBIT_CSV)))
        return CapitalOneCheckingHandler().process('fake.csv')

    @pytest.fixture
    def credit(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CREDIT_CSV)))
        return CapitalOneCheckingHandler().process('fake.csv')

    def test_returns_a_dataframe(self, debit):
        assert debit is not None

    def test_account_name(self, debit):
        assert debit['Account'].iloc[0] == 'CO Checking'

    def test_debit_amount_is_negative(self, debit):
        assert debit['Amount'].iloc[0] == pytest.approx(-45.50)

    def test_credit_amount_is_positive(self, credit):
        assert credit['Amount'].iloc[0] == pytest.approx(1152.91)

    def test_date(self, debit):
        assert debit['Date'].iloc[0] == pd.Timestamp('2026-01-15')

    def test_concept(self, debit):
        assert debit['Concept'].iloc[0] == 'TRADER JOES'


# ── Capital One Savings ───────────────────────────────────────────────────────


class TestCapitalOneSavingsHandler:
    DEBIT_CSV = (
        'Transaction Date,Transaction Description,Transaction Amount,Transaction Type\n'
        '01/15/26,TRANSFER OUT,500.00,Debit\n'
    )
    CREDIT_CSV = (
        'Transaction Date,Transaction Description,Transaction Amount,Transaction Type\n'
        '01/15/26,TRANSFER IN,500.00,Credit\n'
    )

    @pytest.fixture
    def debit(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.DEBIT_CSV)))
        return CapitalOneSavingsHandler().process('fake.csv')

    @pytest.fixture
    def credit(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CREDIT_CSV)))
        return CapitalOneSavingsHandler().process('fake.csv')

    def test_returns_a_dataframe(self, debit):
        assert debit is not None

    def test_account_name(self, debit):
        assert debit['Account'].iloc[0] == 'CO Savings'

    def test_debit_amount_is_negative(self, debit):
        assert debit['Amount'].iloc[0] == pytest.approx(-500.00)

    def test_credit_amount_is_positive(self, credit):
        assert credit['Amount'].iloc[0] == pytest.approx(500.00)

    def test_date(self, debit):
        assert debit['Date'].iloc[0] == pd.Timestamp('2026-01-15')


# ── Capital One Quicksilver ───────────────────────────────────────────────────


class TestCapitalOneQuicksilverHandler:
    PURCHASE_CSV = 'Transaction Date,Description,Credit,Debit\n2026-01-15,TRADER JOES,,45.50\n'
    PAYMENT_CSV = 'Transaction Date,Description,Credit,Debit\n2026-01-15,MOBILE PAYMENT,1152.91,\n'

    @pytest.fixture
    def purchase(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.PURCHASE_CSV)))
        return CapitalOneQuicksilverHandler().process('fake.csv')

    @pytest.fixture
    def payment(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.PAYMENT_CSV)))
        return CapitalOneQuicksilverHandler().process('fake.csv')

    def test_returns_a_dataframe(self, purchase):
        assert purchase is not None

    def test_account_name(self, purchase):
        assert purchase['Account'].iloc[0] == 'Quicksilver'

    def test_purchase_amount_is_negative(self, purchase):
        assert purchase['Amount'].iloc[0] == pytest.approx(-45.50)

    def test_payment_amount_is_positive(self, payment):
        assert payment['Amount'].iloc[0] == pytest.approx(1152.91)

    def test_empty_credit_debit_cells_do_not_produce_nan(self, purchase):
        assert not purchase['Amount'].isna().any()

    def test_date(self, purchase):
        assert purchase['Date'].iloc[0] == pd.Timestamp('2026-01-15')


# ── Amex ──────────────────────────────────────────────────────────────────────


class TestAmexHandler:
    CSV = 'Date,Description,Amount\n02/04/2026,METRO FARE,2.45\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return AmexHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'Delta'

    def test_amount_is_negated(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-2.45)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-04')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'METRO FARE'


# ── Chase ─────────────────────────────────────────────────────────────────────


class TestChaseHandler:
    CSV = 'Transaction Date,Description,Amount\n02/15/2026,WHOLEFDS,-67.89\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return ChaseHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'Chase'

    def test_amount(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-67.89)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-15')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'WHOLEFDS'


# ── Discover ──────────────────────────────────────────────────────────────────


class TestDiscoverHandler:
    CSV = 'Trans. Date,Description,Amount\n02/04/2026,AMAZON,29.99\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return DiscoverHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'Discover'

    def test_amount_is_negated(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-29.99)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-04')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'AMAZON'


# ── Citi Costco ───────────────────────────────────────────────────────────────


# CitiCostcoHandler overrides _read_and_process to fix up raw CSV text before
# pandas ever tokenizes it (see base.py's docstring and accounts.py), so
# these tests feed it a real file-like buffer — the same io.BytesIO shape
# the import endpoint hands every handler (api/v1/transactions.py) — rather
# than mocking pandas.read_csv and a fake path, which that override would
# never reach (it reads file_path itself, before any read_csv call).
def _process_citi_costco_csv(csv_text: str):
    return CitiCostcoHandler().process(BytesIO(csv_text.encode('latin1')))


class TestCitiCostcoHandler:
    PURCHASE_CSV = (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,08/04/2026,COSTCO WHSE,89.32,,MARIO GIL CORREA\n'
    )
    PAYMENT_CSV = (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,08/04/2026,"ONLINE PAYMENT, THANK YOU",,-578.05,MARIO GIL CORREA\n'
    )

    @pytest.fixture
    def purchase(self):
        return _process_citi_costco_csv(self.PURCHASE_CSV)

    @pytest.fixture
    def payment(self):
        return _process_citi_costco_csv(self.PAYMENT_CSV)

    def test_returns_a_dataframe(self, purchase):
        assert purchase is not None

    def test_account_name(self, purchase):
        assert purchase['Account'].iloc[0] == 'Costco Visa'

    def test_purchase_amount_is_negative(self, purchase):
        assert purchase['Amount'].iloc[0] == pytest.approx(-89.32)

    def test_payment_amount_is_positive(self, payment):
        assert payment['Amount'].iloc[0] == pytest.approx(578.05)

    def test_empty_debit_credit_cells_do_not_produce_nan(self, purchase):
        assert not purchase['Amount'].isna().any()

    def test_date(self, purchase):
        assert purchase['Date'].iloc[0] == pd.Timestamp('2026-08-04')

    def test_concept(self, purchase):
        assert purchase['Concept'].iloc[0] == 'COSTCO WHSE'


# Citi has changed this export to dollar-format Debit/Credit (e.g. "$ 291.80",
# " -$ 500.00") instead of bare numbers, without any notice. Debit/Credit
# then read in as strings, and fillna(0) on an otherwise-empty cell left an
# int 0 sitting next to those strings, so summing the two columns raised
# "unsupported operand type(s) for +: 'int' and 'str'" and every CitiCostco
# import failed.
class TestCitiCostcoHandlerDollarFormattedCsv:
    PURCHASE_CSV = (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,10/12/2026,COSTCO WHSE #1120 WASHINGTON DC,$ 291.80,,MARIO GIL CORREA\n'
    )
    PAYMENT_CSV = (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,10/19/2026,"ONLINE PAYMENT, THANK YOU",, -$ 500.00,MARIO GIL CORREA\n'
    )

    @pytest.fixture
    def purchase(self):
        return _process_citi_costco_csv(self.PURCHASE_CSV)

    @pytest.fixture
    def payment(self):
        return _process_citi_costco_csv(self.PAYMENT_CSV)

    def test_returns_a_dataframe(self, purchase):
        assert purchase is not None

    def test_purchase_amount_is_negative(self, purchase):
        assert purchase['Amount'].iloc[0] == pytest.approx(-291.80)

    def test_payment_amount_is_positive(self, payment):
        assert payment['Amount'].iloc[0] == pytest.approx(500.00)

    def test_empty_debit_credit_cells_do_not_produce_nan(self, purchase):
        assert not purchase['Amount'].isna().any()

    # df.fillna(0) covers every column, including non-amount ones, so blanks
    # are recorded as "0" rather than "nan".
    def test_blank_member_name_is_recorded_as_zero_not_nan(self):
        # A second, populated Member Name row matters here: pandas only infers
        # an object (mixed-type) dtype for the column — matching the real CSV,
        # where some rows carry a name and others don't — when at least one
        # entry is a string; an all-blank column would be float64 and
        # fillna(0) would yield 0.0 regardless of this fix.
        csv = (
            'Status,Date,Description,Debit,Credit,Member Name\n'
            'Cleared,10/12/2026,COSTCO WHSE #1120 WASHINGTON DC,$ 291.80,,MARIO GIL CORREA\n'
            'Cleared,10/11/2026,SHELL OIL 57544201403 STRASBURG VA,$ 40.03,,\n'
        )
        result = _process_citi_costco_csv(csv)
        raw = json.loads(result['raw_data'].iloc[1])
        assert raw['Member Name'] == '0'

    # pandas reads an all-integer Debit/Credit column (no blanks) as int64,
    # e.g. 500 rather than 500.00. If _apply_amount_logic overwrote Debit with
    # a normalized float, raw_data would no longer be the untouched audit copy
    # of the CSV row (transactions/models.py).
    def test_integer_debit_is_not_coerced_to_a_float_in_raw_data(self):
        csv = (
            'Status,Date,Description,Debit,Credit,Member Name\n'
            'Cleared,10/12/2026,COSTCO WHSE #1120 WASHINGTON DC,500,,MARIO GIL CORREA\n'
        )
        result = _process_citi_costco_csv(csv)
        raw = json.loads(result['raw_data'].iloc[0])
        assert raw['Debit'] == '500'

    # raw_data (base.py) records the derived Amount column too. When neither
    # Debit nor Credit has a blank cell anywhere in the file, pandas reads
    # both as int64 and their sum should stay an integer.
    def test_fully_populated_integer_columns_keep_an_integer_amount(self):
        csv = (
            'Status,Date,Description,Debit,Credit,Member Name\n'
            'Cleared,10/12/2026,ROW A,500,0,MARIO GIL CORREA\n'
            'Cleared,10/11/2026,ROW B,0,500,MARIO GIL CORREA\n'
        )
        result = _process_citi_costco_csv(csv)
        raw = json.loads(result['raw_data'].iloc[0])
        assert raw['Amount'] == '500'


# Citi's export doesn't quote Debit/Credit, so a thousands-separator comma in
# an amount (e.g. "$ 2,910.60") was otherwise indistinguishable from a column
# delimiter: pandas silently split that one field into two and shifted every
# column after it for that row, corrupting Concept/Member Name/Amount alike
# without raising any error.
class TestCitiCostcoHandlerThousandsSeparator:
    CSV = (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,07/02/2026,"ONLINE PAYMENT, THANK YOU",, -$ 4,242.86,MARIO GIL CORREA\n'
        'Cleared,06/17/2026,"WWW COSTCO COM 800-955-2292 WA",$ 841.76,,MARIO GIL CORREA\n'
        'Cleared,06/13/2026,"WWW COSTCO COM 800-955-2292 WA",$ 2,910.60,,MARIO GIL CORREA\n'
    )

    @pytest.fixture
    def result(self):
        return _process_citi_costco_csv(self.CSV)

    def test_returns_a_dataframe(self, result):
        assert result is not None

    def test_payment_amount_with_thousands_separator_is_positive(self, result):
        assert result['Amount'].iloc[0] == pytest.approx(4242.86)

    def test_purchase_amount_without_thousands_separator_is_unaffected(self, result):
        assert result['Amount'].iloc[1] == pytest.approx(-841.76)

    def test_purchase_amount_with_thousands_separator_is_negative(self, result):
        assert result['Amount'].iloc[2] == pytest.approx(-2910.60)

    def test_member_name_is_not_shifted_into_the_wrong_column(self, result):
        member_names = result['raw_data'].apply(lambda r: json.loads(r)['Member Name'])
        assert (member_names == 'MARIO GIL CORREA').all()

    def test_concept_is_not_corrupted(self, result):
        assert result['Concept'].iloc[0] == 'ONLINE PAYMENT, THANK YOU'
        assert result['Concept'].iloc[2] == 'WWW COSTCO COM 800-955-2292 WA'

    # The thousands-separator cleanup is anchored to a whole CSV field (a
    # preceding comma, a following comma or line end) specifically so it
    # can't reach into a quoted Description that happens to contain its own
    # dollar-formatted, comma'd amount — stripping that comma would corrupt
    # Concept/raw_data instead of fixing a real column-delimiter ambiguity.
    def test_a_dollar_amount_inside_the_description_is_left_alone(self):
        csv = (
            'Status,Date,Description,Debit,Credit,Member Name\n'
            'Cleared,06/14/2026,"COSTCO $1,200 REFUND",$ 50.00,,MARIO GIL CORREA\n'
        )
        result = _process_citi_costco_csv(csv)
        assert result['Concept'].iloc[0] == 'COSTCO $1,200 REFUND'
        raw = json.loads(result['raw_data'].iloc[0])
        assert raw['Description'] == 'COSTCO $1,200 REFUND'


# ── Wells Fargo Checking ──────────────────────────────────────────────────────


class TestWellsFargoCheckingHandler:
    CSV = 'DATE,DESCRIPTION,AMOUNT,CHECK #,STATUS\n02/15/2026,GROCERY STORE,-45.50,,Posted\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return WellsFargoCheckingHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'WF Checking'

    def test_amount(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-45.50)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-15')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'GROCERY STORE'


# ── Wells Fargo Savings ───────────────────────────────────────────────────────


class TestWellsFargoSavingsHandler:
    CSV = 'DATE,DESCRIPTION,AMOUNT,CHECK #,STATUS\n02/15/2026,TRANSFER IN,500,,Posted\n'

    @pytest.fixture
    def subject(self, mocker):
        mocker.patch('pandas.read_csv', return_value=pd.read_csv(StringIO(self.CSV)))
        return WellsFargoSavingsHandler().process('fake.csv')

    def test_returns_a_dataframe(self, subject):
        assert subject is not None

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'WF Savings'

    def test_amount(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(500.00)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-02-15')

    def test_concept(self, subject):
        assert subject['Concept'].iloc[0] == 'TRANSFER IN'


# ── FNBO Amtrak ───────────────────────────────────────────────────────────────


class TestFNBOAmtrakHandler:
    PURCHASE = '2026-01-15,-17.80,SQ *CORNER CAFE          Springfield  VA USA                \n'
    FEE = '2026-01-16,-99.00,ANNUAL MEMBERSHIP FEE                                       \n'

    def _process(self, csv):
        return FNBOAmtrakHandler().process(BytesIO(csv.encode('latin1')))

    @pytest.fixture
    def subject(self):
        return self._process(self.PURCHASE + self.FEE)

    def test_reads_the_first_row_as_a_transaction(self, subject):
        assert len(subject) == 2

    def test_account_name(self, subject):
        assert subject['Account'].iloc[0] == 'Amtrak Card'

    def test_charge_amount_is_negative(self, subject):
        assert subject['Amount'].iloc[0] == pytest.approx(-17.80)

    def test_credit_amount_is_positive(self):
        result = self._process('2026-01-20,50.00,PAYMENT\n')
        assert result['Amount'].iloc[0] == pytest.approx(50.00)

    def test_date(self, subject):
        assert subject['Date'].iloc[0] == pd.Timestamp('2026-01-15')

    def test_concept_has_no_padding(self, subject):
        assert subject['Concept'].tolist() == [
            'SQ *CORNER CAFE Springfield VA USA',
            'ANNUAL MEMBERSHIP FEE',
        ]

    def test_raw_data_keeps_the_original_padding(self, subject):
        raw = json.loads(subject['raw_data'].iloc[1])
        assert raw['Description'].startswith('ANNUAL MEMBERSHIP FEE   ')

    def test_identical_purchases_get_distinct_hashes(self):
        result = self._process(self.PURCHASE + self.PURCHASE)
        assert result['dedupe_hash'].nunique() == 2
