"""License-key email delivery.

Log-only until SMTP_HOST is set — in that mode the key is written to the
logs and nothing is emailed. Never log the full key in production mode;
the build function keeps the key only inside the message body.
"""
import logging
import smtplib
from email.message import EmailMessage

log = logging.getLogger("fulfillment.mailer")


def build_license_email(to: str, api_key: str, token: str, tier: str,
                        term_days: int, sender: str,
                        support_email: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = "Your Aegis license key"
    msg.set_content(
        f"""Your Aegis gate license is active.

Product tier : {tier}
API key      : {api_key}
Access token : {token}
Term         : {term_days} days (renews with your subscription)

Present the access token to the Aurora license server (/verify) to prove
your license. Keep both the key and the token private — they are your
access to the gate.
Questions: {support_email}

— Alexander Leonard / Unityinix
"""
    )
    return msg


class Mailer:
    def __init__(self, *, host=None, port=587, user=None, password=None,
                 sender="noreply@example.com", support_email="unityinix@gmail.com",
                 term_days=30):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.sender = sender
        self.support_email = support_email
        self.term_days = term_days

    @property
    def live(self) -> bool:
        return bool(self.host)

    def send_license(self, to: str, api_key: str, token: str, tier: str) -> str:
        """Returns 'sent' or 'logged' (log-only mode)."""
        msg = build_license_email(to, api_key, token, tier, self.term_days,
                                  self.sender, self.support_email)
        if not self.live:
            log.warning("LOG-ONLY mail mode: license for %s tier=%s not emailed "
                        "(set SMTP_HOST to send)", to, tier)
            return "logged"
        with smtplib.SMTP(self.host, self.port, timeout=20) as s:
            s.starttls()
            if self.user:
                s.login(self.user, self.password or "")
            s.send_message(msg)
        log.info("license emailed to %s tier=%s", to, tier)
        return "sent"
