"""Sendoh collection pricing.

Current model (27 Dec 2026, version 2026-12-v2):
- The contributor pays their share + one "Fees" amount, once.
- Fees = Sendoh 0.7% (minimum 25, maximum 10,000; a flat 20 under 1,000) +
  Mobile Money. MeSomb keeps 3% of everything it collects, fees included, so
  the debit is worked backwards: total = ceil((share + Sendoh fee) / 0.97).
  The pot gets every franc of the share and Sendoh keeps its whole fee.
- Sending the money out is free (MeSomb: 0% on outgoing transactions), so the
  organizer receives the whole pot. Shares are not raised.
- Person payments: the payer covers Mobile Money only; no Sendoh fee.

The first version (2026-12-v1), kept for collections created with it:
- Mobile Money gets its 2% on every contribution, as on any transfer.
- Sendoh gets a small fee on every contribution: 0.8% (minimum 25, maximum 10,000).
- The contributor sees only those two on top of their share, the same 2% they
  already pay on any MoMo transfer plus Sendoh's small fee. Nothing at settlement.
- The organizer receives at least what they asked for.

The only cost left is the aggregator's 1% payout fee, charged once when the
collection is sent. It is shared across the whole group: each share is raised
by about 1% (200,000 from 20 people: 10,102 each, not 10,000), so the organizer
still receives what they asked for. Sendoh takes nothing at settlement.

Rounding is always in the organizer's favour: targets, shares and fees round UP;
what the organizer receives is the pot minus a fee that never exceeds 1% of it.
Mobile Money takes its 2% from the whole debit (share + fees), a few francs more
than 2% of the share; Sendoh absorbs that difference out of its own fee, so the
payer sees a plain 2% and the pot still gets every franc of every share.
Integers only (FCFA has no subunit).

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
    sendoh_small_below: int   # shares below this pay the flat small fee instead
    sendoh_small: int
    # Paid by the pot when it is sent.
    payout_provider_bps: int  # aggregator payout fee, charged once on the whole pot
    payout_sendoh_bps: int    # Sendoh fee at payout (0: Sendoh earns on contributions only)
    # v2: the debit is worked backwards so Mobile Money's cut on the whole
    # debit never comes out of the share or Sendoh's fee.
    gross_up: bool = False
    person_sendoh: bool = True  # Sendoh fee on person payments

    @property
    def payout_bps(self) -> int:
        return self.payout_provider_bps + self.payout_sendoh_bps

    def snapshot(self) -> dict:
        return asdict(self)

    @classmethod
    def from_snapshot(cls, data: dict) -> 'Pricing':
        return cls(**data)


# 18 Dec 2026 business model. Contributor: share + 2% Mobile Money + 0.8% Sendoh
# (min 25, max 10,000; a flat 20 under 1,000). Settlement: the aggregator's 1%,
# once. Nothing else. MeSomb's 2% on the whole debit is confirmed by sandbox
# transactions (10,000 → 9,800; 100,000 → 98,000; 2,500 → 2,450).
V1 = Pricing(version='2026-12-v1', collect_bps=200, sendoh_bps=80, sendoh_min=25,
             sendoh_max=10_000, sendoh_small_below=1_000, sendoh_small=20,
             payout_provider_bps=100, payout_sendoh_bps=0)
# 27 Dec 2026 business model. MeSomb: 3% on incoming, 0% on outgoing
# (docs.mesomb.com/products/payments/faq). Contributor: share + fees, where
# fees = Sendoh 0.7% (min 25, max 10,000; flat 20 under 1,000) + Mobile Money's
# 3% of the whole debit. Settlement: free. Person payments: Mobile Money only.
V2 = Pricing(version='2026-12-v2', collect_bps=300, sendoh_bps=70, sendoh_min=25,
             sendoh_max=10_000, sendoh_small_below=1_000, sendoh_small=20,
             payout_provider_bps=0, payout_sendoh_bps=0, gross_up=True,
             person_sendoh=False)
CURRENT = V2
VERSIONS = {V1.version: V1, V2.version: V2}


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
    if share < p.sendoh_small_below:
        return p.sendoh_small
    return min(p.sendoh_max, max(p.sendoh_min, ceil_div(share * p.sendoh_bps, BPS)))


def contribution(share: int, p: Pricing = CURRENT) -> dict:
    """What a payer approves for `share`: share + Mobile Money fee + Sendoh fee.

    v2 works the debit backwards, so Mobile Money's cut is shown exactly and
    `sendoh_keeps` is the whole Sendoh fee. v1 showed a plain 2% of the share;
    `provider_takes` is what Mobile Money actually keeps (its rate on the whole
    debit); the difference from the 2% shown comes out of Sendoh's fee, never the
    share. `sendoh_keeps` is Sendoh's fee after that.
    """
    service = sendoh_fee(share, p)
    if p.gross_up:
        total = ceil_div((share + service) * BPS, BPS - p.collect_bps)
        collect = total - share - service
    else:
        collect = ceil_div(share * p.collect_bps, BPS)
        total = share + collect + service
    if total > LIMIT:
        raise ValueError('This is above the Mobile Money limit.')
    takes = ceil_div(total * p.collect_bps, BPS)
    return dict(share=share, collection_fee=collect, sendoh_fee=service,
                fees=collect + service, total=total, provider_takes=takes,
                pot_receives=total - takes, sendoh_keeps=service - (takes - collect),
                pricing_version=p.version)


def for_collection(collection_pricing: dict | None) -> Pricing:
    """The pricing a collection was created with; collections from before pricing use V1."""
    if not collection_pricing:
        return V1
    version = collection_pricing.get('version')
    return VERSIONS.get(version) or Pricing.from_snapshot(collection_pricing)
