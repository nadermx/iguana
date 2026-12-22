"""The mail monitor counts only mail we wrote toward its alerts (no network: synthetic log lines)."""
import datetime as dt
import importlib.machinery
import importlib.util
import pathlib
import unittest
from unittest import mock

PATH = pathlib.Path(__file__).resolve().parents[2] / 'ansible' / 'files' / 'iguana-mail-health'
loader = importlib.machinery.SourceFileLoader('iguana_mail_health', str(PATH))
health = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(health)

NOW = dt.datetime(2026, 12, 22, 18, 0, tzinfo=dt.timezone.utc)
STAMP = '2026-12-22T17:00:00.000000+00:00 ubuntu'
GMAIL = 'gmail-smtp-in.l.google.com[2607:f8b0::1a]:25'
REFUSED = '(host gmail-smtp-in.l.google.com said: 550-5.7.1 likely suspicious (in reply to end of DATA command))'


def client(qid, ip):
    return f'{STAMP} postfix/smtpd[1]: {qid}: client=host.example[{ip}]'


def delivery(qid, domain, status='sent', dsn='2.0.0', relay=GMAIL, reason='(250 ok)'):
    return (f'{STAMP} postfix/smtp[2]: {qid}: to=<someone@{domain}>, relay={relay}, delay=1, delays=0/0/0/1, '
            f'dsn={dsn}, status={status} {reason}')


def collect(lines):
    with mock.patch.object(health, 'read_lines', return_value=iter(lines)):
        return health.collect(NOW)


class MailHealthTests(unittest.TestCase):
    def test_refused_spam_forward_and_its_notice_are_not_our_bounces(self):
        """One piece of spam to hello@: two forwards Gmail refuses, then our notice to the spammer refused too.
        On 2026-12-22 that was three 'bounces' and two alerts; none of it is mail we wrote."""
        lines = [client(f'A{i}', '127.0.0.1') for i in range(30)] + [delivery(f'A{i}', 'gmail.com') for i in range(30)]
        lines += [client('SPAM1', '45.74.253.127'),
                  delivery('SPAM1', 'gmail.com', 'bounced', '5.7.1', reason=REFUSED),
                  delivery('SPAM1', 'example.org', 'bounced', '5.7.1', reason=REFUSED),
                  f'{STAMP} postfix/qmgr[3]: DSN1: from=<>, size=900, nrcpt=1 (queue active)',
                  delivery('DSN1', 'spammer.example', 'bounced', '5.7.1', relay='mx.spammer.example[192.0.2.1]:25',
                           reason='(host said: 550 5.7.1 DMARC checks failed)')]
        stats, _codes, flags, other = collect(lines)
        self.assertEqual(stats['gmail'], {'sent': 30})
        self.assertEqual(other['forward']['bounced'], 2)
        self.assertEqual(other['notice']['bounced'], 1)
        self.assertEqual(health.problems(stats, flags, 0), {})
        self.assertIn('refused 2', health.report(stats, _codes, 0, other))

    def test_our_own_refusals_and_bounces_still_alert(self):
        lines = [client(f'A{i}', '127.0.0.1') for i in range(30)] + [delivery(f'A{i}', 'gmail.com') for i in range(27)]
        lines += [delivery(f'A{i}', 'gmail.com', 'bounced', '5.7.1', reason=REFUSED) for i in range(27, 30)]
        stats, _codes, flags, _other = collect(lines)
        found = health.problems(stats, flags, 0)
        self.assertEqual(set(found), {'gmail_refused_policy', 'bounce_rate'})
        self.assertIn('3 of 30', found['bounce_rate'])

    def test_a_message_with_no_arrival_in_the_log_counts_as_ours(self):
        """Sent with sendmail (no smtpd client line), or accepted before the log rotated."""
        stats, _codes, _flags, other = collect([delivery('OLD1', 'gmail.com', 'bounced', '5.1.1', reason='(no such user)')])
        self.assertEqual(stats['gmail']['bounced'], 1)
        self.assertFalse(other['forward'] or other['notice'])

    def test_two_bounces_on_a_quiet_day_are_not_a_rate(self):
        lines = [delivery(f'A{i}', 'gmail.com') for i in range(20)]
        lines += [delivery(f'B{i}', 'gmail.com', 'bounced', '5.1.1', reason='(no such user)') for i in range(2)]
        stats, _codes, flags, _other = collect(lines)
        self.assertEqual(health.problems(stats, flags, 0), {})


if __name__ == '__main__':
    unittest.main()
