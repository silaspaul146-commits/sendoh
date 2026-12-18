"""Sendoh collection pricing (MVP business model v1).

One promise to organizers: **you receive at least what you asked for.**

- The payer approves their share plus "frais": the Mobile Money collection fee
  and Sendoh's small fee, shown line by line before approving.
- When the collection is sent, the pot pays the payout cost: the aggregator's
  payout fee and Sendoh's payout fee (2% together). The target is raised just
  enough to cover that, so the organizer still receives what they asked for.

Rounding is always in the organizer's favour: targets, shares and payer totals
round UP; what the organizer receives is the pot minus a fee that never exceeds
2% of it. Integers only (FCFA has no subunit).

Rates are a versioned table. A collection keeps the version it was created
with (`snapshot`), so changing prices never changes a running collection.
"""
from dataclasses import asdict, dataclass

LIMIT = 1_000_000_000
BPS = 10_000


def ceil_div(n: int, d: int) -> int:
    return -(-n // d)


@dataclass(frozen=True)
class Pricing:
    version: str
    # Paid by the payer, on top of their share.
    collect_bps: int          # Mobile Money collection fee, charged on the whole debit
    sendoh_bps: int           # Sendoh fee on the share
    sendoh_min: int
    sendoh_max: int
    sendoh_free_below: int    # no Sendoh fee on shares below this
    # Paid by the pot when it is sent.
    payout_provider_bps: int  # aggregator payout fee
    payout_sendoh_bps: int    # Sendoh payout fee

    @property
    def payout_bps(self) -> int:
        return self.payout_provider_bps + self.payout_sendoh_bps

    def snapshot(self) -> dict:
        return asdict(self)

    @classmethod
    def from_snapshot(cls, data: dict) -> 'Pricing':
        return cls(**data)


# 17 Dec 2026 business model. 0.6% Sendoh fee (min 25, max 10,000), no Sendoh fee
# under 1,000 FCFA, 2% collection fee, 1% + 1% at payout.
V1 = Pricing(version='2026-12-v1', collect_bps=200, sendoh_bps=60, sendoh_min=25,
             sendoh_max=10_000, sendoh_free_below=1_000,
             payout_provider_bps=100, payout_sendoh_bps=100)
CURRENT = V1
VERSIONS = {V1.version: V1}


def _whole(amount, name='Amount'):
    if type(amount) is not int or not 0 < amount <= LIMIT:
        raise ValueError(f'{name} must be a positive whole FCFA amount.')
    return amount


# ---- Organizer side -------------------------------------------------------

def target_for(desired: int, p: Pricing = CURRENT) -> int:
    """Smallest pot whose payout is at least `desired`."""
    _whole(desired, 'Desired amount')
    return ceil_div(desired * BPS, BPS - p.payout_bps)


def payout_for(pot: int, p: Pricing = CURRENT) -> dict:
    """What leaves the pot when it is sent, and what the receiver gets.

    The combined payout fee is ceil(2% of pot), so `receives` is floor(98% of pot):
    it never goes down when the pot goes up.
    """
    _whole(pot, 'Pot')
    fee = ceil_div(pot * p.payout_bps, BPS)
    provider = min(fee, ceil_div(pot * p.payout_provider_bps, BPS))
    return dict(pot=pot, payout_provider_fee=provider, payout_sendoh_fee=fee - provider,
                payout_fees=fee, receives=pot - fee)


def split(desired: int, people: int, p: Pricing = CURRENT) -> dict:
    """Same amount for everyone: the share each person pays toward `desired`."""
    if type(people) is not int or not 0 < people <= 500:
        raise ValueError('Choose between 1 and 500 people.')
    target = target_for(desired, p)
    share = ceil_div(target, people)
    pot = share * people
    return dict(desired=desired, people=people, target=target, share=share,
                **payout_for(pot, p), rounding_extra=pot - target)


def asked_for(wanted: int, p: Pricing = CURRENT) -> int:
    """Organizer-set amounts: what to ask one person so the organizer gets `wanted` from them."""
    return target_for(wanted, p)


# ---- Payer side -----------------------------------------------------------

def sendoh_fee(share: int, p: Pricing = CURRENT) -> int:
    _whole(share, 'Share')
    if share < p.sendoh_free_below:
        return 0
    return min(p.sendoh_max, max(p.sendoh_min, ceil_div(share * p.sendoh_bps, BPS)))


def contribution(share: int, p: Pricing = CURRENT) -> dict:
    """What a payer approves for `share`.

    Mobile Money takes its fee from the whole debit, so the debit is grossed up:
    after the provider's fee, the pot receives exactly share + Sendoh fee.
    """
    service = sendoh_fee(share, p)
    needed = share + service
    total = ceil_div(needed * BPS, BPS - p.collect_bps)
    collect = total - needed
    if total > LIMIT:
        raise ValueError('This is above the Mobile Money limit.')
    return dict(share=share, collection_fee=collect, sendoh_fee=service,
                frais=collect + service, total=total, pricing_version=p.version)


def for_collection(collection_pricing: dict | None) -> Pricing:
    """The pricing a collection was created with; collections from before pricing use V1."""
    if not collection_pricing:
        return V1
    version = collection_pricing.get('version')
    return VERSIONS.get(version) or Pricing.from_snapshot(collection_pricing)
