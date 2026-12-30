"""The only way to send marketing mail from here, so an unsubscribe link cannot be left off by accident.

Transactional mail (a ticket confirmation, a sign-in code) deliberately does not go through this: someone who
unsubscribes from the newsletter still needs the tickets they paid for, and putting an unsubscribe link on a
receipt teaches people to unsubscribe from receipts.
"""

import logging
import time

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils import timezone

from sales.i18n import normalize, tr

from .unsubscribe import bulk_headers, unsubscribe_url

logger = logging.getLogger(__name__)


def marketing_recipients(contacts):
    """Only people who are still opted in. Anyone unsubscribed is dropped here rather than at the send site."""
    return [c for c in contacts if c.subscribed and c.email_marketing_eligible and c.email]


def reader_language(contact):
    """The ONE language a person gets marketing mail in (owner, 2026-09-28: one language, never both).

    What they told us, in order: the site language they signed up in or last clicked through from
    (`contact.locale`), else the language of their most recent booking, else English. The blank ones are almost
    all the Kintana import, which predates any record of language.
    """
    locale = getattr(contact, 'locale', '') or ''
    if not locale and getattr(contact, 'email', ''):
        from sales.models import Order

        locale = (Order.objects.filter(customer_email__iexact=contact.email).exclude(locale='')
                  .order_by('-created_at').values_list('locale', flat=True).first() or '')
    return normalize(locale or 'en')


def with_footer(body, email, lang):
    """Every marketing message ends the same way: the merch, why they got it, and how to stop it."""
    from store import promo

    merch = promo.lines(lang)
    return '\n\n'.join([
        body.rstrip(),
        *(['\n'.join(merch)] if merch else []),
        '-- ',
        tr(lang, 'You are receiving this because you signed up at iguanacomedy.com.'),
        tr(lang, 'Unsubscribe: {0}', unsubscribe_url(email)),
    ])


def _resolve(value, lang, contact):
    """A subject or body may be a plain string, or a function of the language, or of both.

    A fixed string goes through `tr()` so it is translated like everything else. Anything that has to be built
    per person, such as the weekly what-is-on mail whose links are marked with the reader, passes a callable
    instead, because there is no single string to translate.
    """
    if callable(value):
        try:
            return value(lang, contact)
        except TypeError:
            return value(lang)
    return tr(lang, value)


def html_part(text, html, lang, contact):
    """The HTML alternative: the caller's own design when it gives one, else the text in the club's frame.

    The logo, the footer and the unsubscribe link are added here, never by the caller, so an HTML part cannot
    leave without them. A failure to build it costs the reader the pictures, not the mail: the text still goes.
    """
    from . import email_html

    try:
        inner = _resolve(html, lang, contact) if html is not None else email_html.from_text(text, lang)
        return email_html.page(inner, lang, contact.email, preheader=email_html.preheader_from(text))
    except Exception:  # noqa: BLE001 - the text part is the mail; the HTML is the dressing
        logger.warning('could not build the HTML part for contact %s', contact.pk, exc_info=True)
        return ''


def send_marketing(subject, body, contacts, dry_run=False, campaign=None, rate=0.0, html=None):
    """Send one message to many contacts, each in their own language, one email per person.

    Returns (sent, skipped). A per-person send is slower than one big BCC, but it is what lets the footer and the
    List-Unsubscribe header name that person's own link, which is what Gmail's one-click button needs.

    `html`, like `body`, is a string or a callable of (lang, contact) giving the mail's inner HTML; without it the
    text is set in the club's frame (logo, links, footer). Every message carries both parts.

    `campaign` records who it actually went to, so a second run can tell. `rate` puts a pause between messages:
    this box delivers its own mail and a few hundred at once is a spike worth flattening.
    """
    from .models import CampaignRecipient

    recipients = marketing_recipients(contacts)
    skipped = len(contacts) - len(recipients)
    if dry_run:
        return 0, skipped

    sent = 0
    # 🚨 `fail_silently` belongs to the CONNECTION, not to the message. Django raises TypeError when a message
    # built with a connection is sent with `fail_silently=True`, and it raises it on the FIRST recipient, so the
    # whole run dies having sent nothing. That is not theoretical: the weekly newsletter was scheduled, ran every
    # Monday, prepared its 627 contacts, and crashed here every single time. Nothing was ever delivered and no
    # alert said so, because the only evidence was a traceback in journalctl under `iguana-newsletter`.
    connection = get_connection(fail_silently=True)
    for index, contact in enumerate(recipients):
        lang = reader_language(contact)
        text = _resolve(body, lang, contact)
        message = EmailMultiAlternatives(
            subject=_resolve(subject, lang, contact),
            body=with_footer(text, contact.email, lang),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[contact.email],
            # A newsletter people cannot reply to is a newsletter that loses the reply. Receipts keep no-reply.
            reply_to=[settings.MARKETING_REPLY_TO] if getattr(settings, 'MARKETING_REPLY_TO', '') else None,
            headers=bulk_headers(contact.email),
            connection=connection,
        )
        rich = html_part(text, html, lang, contact)
        if rich:
            message.attach_alternative(rich, 'text/html')
        # A malformed stored address ("name@gmail .com") makes Django's SMTP backend raise ValueError (or
        # IndexError) while preparing the envelope, OUTSIDE the SMTPException that fail_silently covers. From
        # 9 to 30 Nov 2026 one such address ended the weekly mail about 340 people into a list of about 1,280,
        # every Monday, so everyone after it never heard of a show. One person's bad address costs that person.
        try:
            delivered = message.send()
        except Exception:  # noqa: BLE001 - any failure for one reader must not stop the rest
            logger.warning('marketing mail to contact %s failed', contact.pk, exc_info=True)
            delivered = 0
        sent += delivered
        if campaign is not None:
            CampaignRecipient.objects.create(
                campaign=campaign, contact=contact, email=contact.email,
                status='SENT' if delivered else 'FAILED',
                sent_at=timezone.now() if delivered else None, send_attempts=1,
            )
        if rate and index + 1 < len(recipients):
            time.sleep(rate)
    return sent, skipped
