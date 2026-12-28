"""
tests/api/v1/summary/test_get_year.py — Integration tests for
GET /api/v1/summary/year/.

Covers: access control, year validation, the month-by-month breakdown,
section/category totals, and the exclusion rules shared with GET /summary/.
"""

import pytest
from django.test import Client

from tests.api.v1.summary.conftest import _tx
from tests.factories import AccountFactory, LabelFactory


def _url(household, year=2026):
    return f'/api/v1/summary/year/?household_id={household.id}&year={year}'


def _months(**values):
    """A 12-month list of zeros with some months set, e.g. _months(m1=-5)."""
    return [values.get(f'm{month}', 0.0) for month in range(1, 13)]


@pytest.mark.django_db
class TestYearSummaryAccess:
    def test_403_for_non_member(self, auth_client, other_household):
        assert auth_client.get(_url(other_household)).status_code == 403

    def test_404_for_missing_household(self, auth_client):
        response = auth_client.get('/api/v1/summary/year/?household_id=99999&year=2026')
        assert response.status_code == 404

    def test_401_for_unauthenticated(self, household):
        assert Client().get(_url(household)).status_code == 401

    @pytest.mark.parametrize('year', [0, -1, 10000])
    def test_400_for_year_out_of_range(self, auth_client, household, year):
        assert auth_client.get(_url(household, year)).status_code == 400

    def test_422_when_year_is_missing(self, auth_client, household):
        response = auth_client.get(f'/api/v1/summary/year/?household_id={household.id}')
        assert response.status_code == 422


@pytest.mark.django_db
class TestYearSummaryAggregation:
    def test_empty_year_returns_twelve_zero_months(self, auth_client, household):
        data = auth_client.get(_url(household)).json()
        empty_section = {'monthly': _months(), 'total': 0.0, 'categories': []}
        assert data == {
            'year': 2026,
            'earnings': empty_section,
            'spending': empty_section,
            'uncategorised_monthly': _months(),
            'uncategorised_total': 0.0,
            'balance_monthly': _months(),
            'balance': 0.0,
            'earliest_transaction_date': None,
        }

    def test_breaks_label_down_by_month(self, auth_client, account, household, food_label):
        _tx(account, '-10.10', food_label, date='2026-01-01')
        _tx(account, '-20.20', food_label, date='2026-01-31')
        _tx(account, '-5.00', food_label, date='2026-12-31')
        data = auth_client.get(_url(household)).json()

        category = data['spending']['categories'][0]
        assert category['category_name'] == 'Food'
        assert category['labels'][0]['label_name'] == 'Groceries'
        for row in (category['labels'][0], category, data['spending']):
            assert row['monthly'] == _months(m1=-30.30, m12=-5.00)
            assert row['total'] == -35.30

    def test_counts_transactions_in_a_month_that_nets_to_zero(
        self, auth_client, account, household, food_label
    ):
        _tx(account, -25, food_label, date='2026-03-01')
        _tx(account, 25, food_label, date='2026-03-09')
        data = auth_client.get(_url(household)).json()
        label = data['spending']['categories'][0]['labels'][0]
        assert label['monthly'] == _months()
        assert label['monthly_counts'] == _months(m3=2)

    def test_excludes_other_years(self, auth_client, account, household, food_label):
        _tx(account, -1, food_label, date='2025-12-31')
        _tx(account, -2, food_label, date='2026-06-15')
        _tx(account, -4, food_label, date='2027-01-01')
        data = auth_client.get(_url(household)).json()
        assert data['spending']['total'] == -2.0

    def test_category_and_section_sum_their_rows(
        self, auth_client, account, household, food_label, transport_label
    ):
        restaurants = LabelFactory(
            name='Restaurants', category=food_label.category, household=household
        )
        _tx(account, -10, food_label, date='2026-02-01')
        _tx(account, -20, restaurants, date='2026-02-02')
        _tx(account, -40, transport_label, date='2026-03-01')
        spending = auth_client.get(_url(household)).json()['spending']

        food, transport = spending['categories']
        assert [label['label_name'] for label in food['labels']] == ['Groceries', 'Restaurants']
        assert food['monthly'] == _months(m2=-30.0)
        assert transport['monthly'] == _months(m3=-40.0)
        assert spending['monthly'] == _months(m2=-30.0, m3=-40.0)

    def test_balance_nets_earnings_spending_and_unlabelled(
        self, auth_client, account, household, food_label, earnings_label
    ):
        _tx(account, 1000, earnings_label, date='2026-04-01')
        _tx(account, -300, food_label, date='2026-04-02')
        _tx(account, -50, date='2026-04-03')
        _tx(account, -75, date='2026-05-01')
        data = auth_client.get(_url(household)).json()

        assert data['earnings']['monthly'] == _months(m4=1000.0)
        assert data['uncategorised_monthly'] == _months(m4=-50.0, m5=-75.0)
        assert data['uncategorised_total'] == -125.0
        assert data['balance_monthly'] == _months(m4=650.0, m5=-75.0)
        assert data['balance'] == 575.0

    def test_category_type_wins_over_sign(
        self, auth_client, account, household, misc_spending_label, earning_category_refund_label
    ):
        _tx(account, 25, misc_spending_label)
        _tx(account, -30, earning_category_refund_label)
        data = auth_client.get(_url(household)).json()
        assert data['spending']['total'] == 25.0
        assert data['earnings']['total'] == -30.0

    def test_label_without_category_is_placed_once_by_year_total(
        self, auth_client, account, household, no_category_label
    ):
        _tx(account, 40, no_category_label, date='2026-01-10')
        _tx(account, -100, no_category_label, date='2026-02-10')
        data = auth_client.get(_url(household)).json()
        assert data['earnings']['categories'] == []
        assert data['spending']['categories'][0]['category_id'] is None
        assert data['spending']['monthly'] == _months(m1=40.0, m2=-100.0)

    def test_uncategorised_bucket_comes_last(
        self, auth_client, account, household, no_category_label, transport_label
    ):
        _tx(account, -1, no_category_label)
        _tx(account, -2, transport_label)
        spending = auth_client.get(_url(household)).json()['spending']
        assert [c['category_name'] for c in spending['categories']] == ['Transport', '']

    def test_skips_transactions_excluded_from_summary(
        self, auth_client, account, household, food_label
    ):
        tx = _tx(account, -500, food_label)
        tx.exclude_from_summary = True
        tx.save()
        data = auth_client.get(_url(household)).json()
        assert data['spending']['categories'] == []
        assert data['balance'] == 0.0

    def test_ignores_other_households(self, auth_client, household, account_type, other_household):
        other_account = AccountFactory(account_type=account_type, household=other_household)
        _tx(other_account, -99)
        assert auth_client.get(_url(household)).json()['balance'] == 0.0

    def test_earliest_date_is_not_limited_to_the_year(self, auth_client, account, household):
        _tx(account, -1, date='2024-07-04')
        data = auth_client.get(_url(household)).json()
        assert data['earliest_transaction_date'] == '2024-07-04'
