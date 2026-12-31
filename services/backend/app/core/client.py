"""Who is asking, as far as the network can tell: for abuse limits only, never identity."""
import hmac
import os


def client_ip(request) -> str:
    """The caller's address.

    - The website calls from its own server, so it passes the visitor's address in
      X-Sendoh-Client-IP. That is believed only with the shared SENDOH_PROXY_KEY.
    - Otherwise the last X-Forwarded-For entry: the one Render's edge added, which a
      caller cannot forge (anything they send sits to its left).
    """
    key = os.getenv('SENDOH_PROXY_KEY', '')
    sent = request.headers.get('x-sendoh-proxy-key', '')
    if len(key) >= 32 and sent and hmac.compare_digest(sent, key):
        forwarded = request.headers.get('x-sendoh-client-ip', '').strip()
        if forwarded:
            return 'web:' + forwarded[:64]
    chain = [part.strip() for part in request.headers.get('x-forwarded-for', '').split(',') if part.strip()]
    if chain:
        return chain[-1][:64]
    return request.client.host if request.client else 'unknown'
