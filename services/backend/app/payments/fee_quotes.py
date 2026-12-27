"""Person payment fees (Near2Pay, direct payments, Request and Pay).

The person receiving gets exactly the amount; the payer covers the costs, all
from the versioned pricing table in app.payments.pricing. Current (v2): Mobile
Money's 3% to collect, worked backwards on the whole debit; delivery is free;
no Sendoh fee. v1: 2% to collect, 1% to deliver, and Sendoh's 0.8% fee. SENDOH_SANDBOX_PERSON_FEE_POLICY, when
set, overrides it (tests and controlled experiments only).
"""
import hashlib
import json
import os
from pydantic import BaseModel, ConfigDict, Field, model_validator

LIMIT = 1_000_000_000


class FeePolicy(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    version: str = Field(min_length=1, max_length=60, pattern=r'^[A-Za-z0-9_.-]+$')
    collect_bps: int = Field(ge=0, lt=10000)
    collect_fixed: int = Field(ge=0, le=LIMIT)
    payout_bps: int = Field(ge=0, lt=10000)
    payout_fixed: int = Field(ge=0, le=LIMIT)
    sendoh_bps: int = Field(ge=0, lt=10000)
    sendoh_min: int = Field(ge=0, le=LIMIT)
    sendoh_cap: int = Field(ge=0, le=LIMIT)

    @model_validator(mode='after')
    def bounds(self):
        if self.sendoh_cap < self.sendoh_min:
            raise ValueError('Fee cap must not be below the minimum.')
        return self

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()


class PricedPolicy:
    """The pricing table, seen as a person payment fee policy."""

    def __init__(self, p):
        self.pricing = p
        self.version = 'person-' + p.version

    def model_dump(self):
        return dict(self.pricing.snapshot(), kind='PERSON', version=self.version)

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()


def configured_policy():
    raw = os.getenv('SENDOH_SANDBOX_PERSON_FEE_POLICY')
    if not raw:
        from app.payments import pricing
        return PricedPolicy(pricing.CURRENT)
    # Invalid configuration disables quotes rather than assuming free payments.
    try:
        return FeePolicy.model_validate_json(raw)
    except ValueError:
        return None


def payout_fee_budgeted(q):
    """True when the quote came from the pricing table: the payer's debit already
    holds the 1% payout fee, as for collection settlements. Older custom policies
    had no agreed payout fee, so they may only send when that fee is zero."""
    return q.amounts['delivery_fee'] == 0 or str(q.policy.get('version', '')).startswith('person-')


def ceiling_div(n, d):
    return (n + d - 1) // d


def calculate_priced(principal: int, policy: PricedPolicy):
    """Payer sees plain rates: 2% collect + 1% deliver + Sendoh fee on the amount.
    Mobile Money keeps 2% of the whole debit, a few francs more than shown;
    that comes out of Sendoh's fee, so the recipient still gets every franc."""
    from app.payments import pricing
    p = policy.pricing
    service = pricing.sendoh_fee(principal, p) if p.person_sendoh else 0
    delivery = ceiling_div(principal * p.payout_provider_bps, 10000)
    if p.gross_up:
        total = ceiling_div((principal + delivery + service) * 10000, 10000 - p.collect_bps)
        collect = total - principal - delivery - service
    else:
        collect = ceiling_div(principal * p.collect_bps, 10000)
        total = principal + collect + delivery + service
    if total > LIMIT:
        raise ValueError('Total exceeds the payment limit.')
    expected_net = total - ceiling_div(total * p.collect_bps, 10000)
    assert expected_net >= principal + delivery
    return dict(recipient_amount=principal, sendoh_fee=service,
        collection_fee=collect, delivery_fee=delivery,
        total_fees=total - principal, total_debit=total,
        expected_collection_net=expected_net, currency='XAF')


def calculate(principal: int, policy):
    if type(principal) is not int or not 0 < principal <= LIMIT:
        raise ValueError('Principal must be a positive whole XAF amount.')
    if isinstance(policy, PricedPolicy):
        return calculate_priced(principal, policy)
    service = min(policy.sendoh_cap, max(policy.sendoh_min,
        ceiling_div(principal * policy.sendoh_bps, 10000)))
    payout = policy.payout_fixed + ceiling_div(principal * policy.payout_bps, 10000)
    required_net = principal + payout + service
    # Smallest whole debit that covers a fee rounded UP on the gross debit.
    total = ceiling_div((required_net + policy.collect_fixed) * 10000,
                        10000 - policy.collect_bps)
    if total > LIMIT:
        raise ValueError('Total exceeds the payment limit.')
    collect = policy.collect_fixed + ceiling_div(total * policy.collect_bps, 10000)
    assert total - collect == required_net
    return dict(recipient_amount=principal, sendoh_fee=service,
        collection_fee=collect, delivery_fee=payout,
        total_fees=total - principal, total_debit=total,
        expected_collection_net=required_net, currency='XAF')
