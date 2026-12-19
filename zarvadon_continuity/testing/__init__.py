"""Local test doubles.

These are not part of the audit path.  They exist so the mail check can be
proven end to end - real SMTP session, real IMAP search - without a live
account, on any machine, in CI.
"""

from .servers import IMAPLite, SMTPSink  # noqa: F401
