"""The payment port: what Sendoh needs from any Mobile Money provider.

Sendoh's payment flows (contributions, person payments, payouts) talk only to a
PaymentGateway. Each provider is one adapter that implements it (MeSomb today, in
app/payments/providers/mesomb.py). Adding a provider means writing one adapter,
registering it in GATEWAYS, and setting SENDOH_PAYMENTS_PROVIDER: no flow changes.

The rules every adapter must keep:
- collect/deposit only start a payment. Their answer is never proof of an outcome.
- lookup(reference) returns the provider's records for Sendoh's reference. Empty
  means "not resolved yet", never "safe to charge again".
- verify_* check a record against what Sendoh persisted (amount, network, number,
  reference) and raise ReconciliationRequired on any mismatch.
- States are Sendoh's: PENDING, SUCCEEDED, FAILED, REFUNDED.
- Nothing returned or logged carries a phone number, credential or provider text.
"""
import re
from decimal import Decimal
from typing import Protocol, runtime_checkable


class ReconciliationRequired(Exception):
    """No trustworthy outcome is available. Do not initiate a replacement charge."""


def local_phone(phone: str) -> str:
    """A Cameroon mobile number in its 9-digit local form."""
    if not isinstance(phone, str) or not re.fullmatch(r'(?:\+?237)?6[0-9]{8}', phone):
        raise ValueError('Use a Cameroon mobile number in local or +237 format.')
    return phone[-9:]


@runtime_checkable
class PaymentGateway(Protocol):
    name: str

    def collect(self, *, external_id: str, amount: int, payer: str, service: str,
                fees_included: bool) -> dict: ...

    def deposit(self, *, external_id: str, amount: int, receiver: str, service: str) -> dict: ...

    def lookup(self, external_id: str) -> list[dict]: ...

    def verify_collection(self, record: dict, *, amount: int, service: str, payer: str,
                          provider_id: str | None = None) -> str:
        """Sendoh state of a collection record, after checking it matches."""

    def collection_amounts(self, record: dict, *, amount: int) -> tuple[Decimal, Decimal, Decimal] | None:
        """(gross, fee, net) the provider confirms, or None when it doesn't say."""

    def verify_delivery(self, record: dict, *, amount: int, service: str, phone: str,
                        provider_id: str | None = None) -> tuple[str, Decimal, Decimal]:
        """(state, delivered amount, fee) of a payout record, after checking it matches."""

    def reference(self, record: dict) -> str:
        """The provider's own id for a record (checked by verify_*)."""

    def status(self, record: dict) -> str:
        """The provider's status text for a record, short and safe to store."""

    def evidence(self, record) -> dict:
        """Allowlisted numbers from a record, safe for the logs."""

    def failure(self, exc: Exception) -> str:
        """Why a submission wasn't acknowledged, safe for the logs."""


def _mesomb(config):
    from app.payments.providers.mesomb import MeSombClient, MeSombGateway
    return MeSombGateway(MeSombClient(config.credentials))


# Provider name (as in PaymentConfig.provider) -> builder from the configuration.
GATEWAYS = {'MESOMB': _mesomb}


def build(config) -> PaymentGateway | None:
    if config is None:
        return None
    try:
        return GATEWAYS[config.provider](config)
    except KeyError:
        raise RuntimeError(f'No payment adapter for provider {config.provider}.') from None


def as_gateway(api) -> PaymentGateway:
    """The gateway for a client. A bare transport (tests' fakes speak MeSomb's
    format) is wrapped in the MeSomb adapter."""
    if isinstance(api, PaymentGateway):
        return api
    from app.payments.providers.mesomb import MeSombGateway
    return MeSombGateway(api)
