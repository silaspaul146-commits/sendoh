"""Price previews for screens: pure arithmetic, nothing is created or charged.

The create screen asks "what will each person pay, and what will I receive?";
the contribute screen asks "what will I approve?". Both get the server's
numbers, so no screen ever computes a fee on its own.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.payments import pricing


class Preview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    # split: same amount for everyone toward `amount`; asked: one person's amount the
    # organizer wants to receive; contribution: a payer's share; payout: a pot being sent.
    # asked_many: the same as asked, for several people at once (organizer sets
    # each person's amount); `amounts` instead of `amount`.
    kind: Literal['split', 'asked', 'asked_many', 'contribution', 'payout']
    amount: int | None = Field(default=None, strict=True, gt=0, le=pricing.LIMIT)
    amounts: list[int] | None = Field(default=None, max_length=200)
    people: int | None = Field(default=None, strict=True, gt=0, le=500)


def router():
    r = APIRouter(prefix='/api/v1/pricing')

    @r.post('/preview')
    def preview(data: Preview):
        p = pricing.CURRENT
        if data.kind == 'asked_many':
            if not data.amounts or any(type(a) is not int or not 0 < a <= pricing.LIMIT for a in data.amounts):
                raise HTTPException(422, 'Enter an amount for each person.')
            asks = [pricing.asked_for(a, p) for a in data.amounts]
            return dict(wanted=data.amounts, asks=asks, total_asked=sum(asks),
                        receives=pricing.payout_for(sum(asks), p)['receives'],
                        pricing_version=p.version, currency='XAF')
        if data.amount is None:
            raise HTTPException(422, 'Enter an amount.')
        try:
            if data.kind == 'split':
                if data.people is None:
                    raise HTTPException(422, 'Choose how many people.')
                result = pricing.split(data.amount, data.people, p)
                result['contribution'] = pricing.contribution(result['share'], p)
            elif data.kind == 'asked':
                ask = pricing.asked_for(data.amount, p)
                result = dict(wanted=data.amount, ask=ask, contribution=pricing.contribution(ask, p))
            elif data.kind == 'contribution':
                result = pricing.contribution(data.amount, p)
            else:
                result = pricing.payout_for(data.amount, p)
        except ValueError:
            raise HTTPException(422, 'This is above the Mobile Money limit. Try a smaller amount.')
        return dict(result, pricing_version=p.version, currency='XAF')

    return r
