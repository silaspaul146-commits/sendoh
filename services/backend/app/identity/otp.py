import logging
import os
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import Settings


logger = logging.getLogger('sendoh.otp')


def test_code(settings: Settings, code: str) -> str | None:
    """Testing without SMS: the code is returned to the app, outside production only.

    Needs SENDOH_SHOW_TEST_CODES=1 on a development or staging server. Production
    never returns a code, whatever its settings say.
    """
    if settings.environment in ('development', 'staging') and os.getenv('SENDOH_SHOW_TEST_CODES') == '1':
        return code
    return None


def otp_directory() -> Path:
    return Path(os.getenv('SENDOH_DEV_OTP_DIR', '.dev-otp'))


# One short SMS in both languages, plain GSM characters only (no accents), so it
# always fits a single 160-character message on every network.
SMS_TEXT = 'Sendoh: {code} est votre code / is your code. Ne le partagez pas. Never share it.'
CAMOO_URL = 'https://api.camoo.cm/v1/sms.json'


def deliver_camoo(phone: str, challenge_id: str, code: str, receipt: dict | None) -> str:
    """Camoo (Yaounde): one message on the premium route, so the sender reads "Sendoh"."""
    response = httpx.post(
        CAMOO_URL,
        headers={'X-Api-Key': os.environ['SENDOH_SMS_API_KEY'],
                 'X-Api-Secret': os.environ['SENDOH_SMS_API_SECRET'],
                 'Accept': 'application/json'},
        data={'from': os.getenv('SENDOH_SMS_SENDER', 'Sendoh'),
              'to': phone.removeprefix('+'),
              'message': SMS_TEXT.format(code=code),
              'datacoding': 'plain',
              'route': 'premium',
              'validity': '300',
              'reference': challenge_id.replace('-', '')[:32]},
        timeout=10,
    )
    response.raise_for_status()
    messages = ((response.json() or {}).get('sms') or {}).get('messages') or []
    # HTTP 200 can still carry a rejected message: only status 0 is accepted.
    if len(messages) != 1 or str(messages[0].get('status')) != '0':
        raise RuntimeError('SMS provider did not accept this message.')
    if receipt is not None:
        receipt['provider_id'] = str(messages[0].get('message-id') or '')[:64] or None
    return 'sms'


def deliver_local(phone: str, challenge_id: str, code: str, receipt: dict | None) -> str:
    """Development: the code is written to a private file, never sent."""
    directory = otp_directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / challenge_id
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(code)
    return 'local-development'


def deliver_log(phone: str, challenge_id: str, code: str, receipt: dict | None) -> str:
    # Staging only. Render redacts configured secrets, but this value is not
    # a secret variable, so remove this mode before inviting public users.
    logger.warning('SENDOH_STAGING_OTP challenge=%s phone=%s code=%s', challenge_id, phone, code)
    return 'staging-log'


def deliver_infobip(phone: str, challenge_id: str, code: str, receipt: dict | None) -> str:
    base_url = os.environ['INFOBIP_BASE_URL'].rstrip('/')
    response = httpx.post(
        f'{base_url}/sms/3/messages',
        headers={
            'Authorization': f"App {os.environ['INFOBIP_API_KEY']}",
            'Accept': 'application/json',
            'Content-Type': 'application/json',
        },
        json={
            'messages': [{
                'sender': os.environ['INFOBIP_SENDER'],
                'destinations': [{'to': phone.removeprefix('+')}],
                'content': {'text': f'Your Sendoh verification code is {code}. It expires in 5 minutes.'},
            }]
        },
        timeout=10,
    )
    response.raise_for_status()
    messages = response.json().get('messages', [])
    if len(messages) != 1 or messages[0].get('status', {}).get('groupId') not in (1, 3):
        # HTTP 200 can still contain a rejected destination/sender result.
        raise RuntimeError('SMS provider did not accept this message.')
    return 'sms'


class SmsSender(Protocol):
    """The SMS port: send one code, fill receipt['provider_id'] when the provider
    gives one, return how it went out ('sms' for a real message). Raise when the
    provider did not accept the message. Limits, records and wording of errors
    stay outside, so they don't change with the provider."""

    def __call__(self, phone: str, challenge_id: str, code: str, receipt: dict | None) -> str: ...


# One line per provider. OTP_PROVIDER picks the adapter; config.py checks the
# name at startup (tests keep the two lists the same).
SENDERS: dict[str, SmsSender] = {
    'local': deliver_local,
    'log': deliver_log,
    'camoo': deliver_camoo,
    'infobip': deliver_infobip,
}


def deliver_otp(settings: Settings, phone: str, challenge_id: str, code: str,
                receipt: dict | None = None) -> str:
    return SENDERS[settings.otp_provider](phone, challenge_id, code, receipt)
