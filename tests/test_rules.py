from pathlib import Path
from unittest import TestCase

from rules import assemble, compile_text, evaluate


def make_rule(text, identifier='X', priority=10, enabled=True):
    return dict(text=text, id=identifier, priority=priority, enabled=enabled)


class RuleTests(TestCase):
    def test_feature_paraphrases(self):
        fixture = Path(__file__).with_name('feature-phrases.txt')
        text_features = {
            'last_memo': 'send it', 'last_out_memo': 'send it',
            'last_reset_method': 'SMS_OTP', 'new_device': 'mobile',
        }
        for line in fixture.read_text().splitlines():
            name, phrase = line.split('|')
            with self.subTest(feature=name):
                if name in text_features:
                    expected = ('eq', text_features[name])
                else:
                    operation = 'lte' if name.startswith('mins_since_') else 'gte'
                    expected = (operation, 2 if name == 'agents_90m' else 3)
                condition, *_ = compile_text(
                    f'If {phrase}, hold it as mule activity and keep checking the rest.'
                )
                self.assertEqual(condition, ('leaf', f'f.{name}', *expected))

    def test_negated_group_and_large_integer(self):
        condition, *_ = compile_text(
            'If it is not the case that either the available balance is at least 5000000000 Taka '
            'or the transfer rail is one of RTGS and BEFTN, decline it as mule activity '
            "and don't check any further rules."
        )
        self.assertTrue(evaluate(condition, {'account.balance': 100, 'event.rail': 'INTERNAL'}))
        self.assertFalse(evaluate(condition, {'account.balance': 100, 'event.rail': 'RTGS'}))
        self.assertFalse(evaluate(condition, {'account.balance': 5000000000, 'event.rail': 'NPSB'}))

    def test_unicode_and_oxford_comma_list(self):
        condition, *_ = compile_text(
            'If the memo contains any of these, ignoring case: "Cash", "ঋণ", and "café", '
            'hold it as a social engineering scam and keep checking the rest.'
        )
        self.assertEqual(condition, ('leaf', 'event.memo', 'contains_any', ['Cash', 'ঋণ', 'café']))
        self.assertTrue(evaluate(condition, {'event.memo': 'A CAFE\u0301 transfer'}))
        self.assertTrue(evaluate(condition, {'event.memo': 'ঋণ পরিশোধ'}))

    def test_missing_values_and_strict_booleans(self):
        self.assertFalse(evaluate(('leaf', 'event.memo', 'neq', 'A'), {'event.memo': None}))
        self.assertTrue(evaluate(('not', ('leaf', 'event.memo', 'neq', 'A')), {'event.memo': None}))
        self.assertFalse(evaluate(('leaf', 'counterparty.is_new', 'eq', 1), {'counterparty.is_new': True}))
        self.assertFalse(evaluate(('leaf', 'counterparty.is_new', 'neq', 1), {'counterparty.is_new': True}))
        self.assertTrue(evaluate(('leaf', 'event.memo', 'is_missing', None), {'event.memo': None}))
        self.assertFalse(evaluate(('leaf', 'event.memo', 'is_missing', None), {'event.memo': ''}))

    def test_priority_stop_disabled_and_fact_collection(self):
        rules = assemble({
            'default': {'decision': 'APPROVE', 'reason': 'NONE'},
            'rules': [
                make_rule('If the memo is missing or null, hold it for the analysts as mule activity and keep checking the rest.', 'C', 20),
                make_rule('If the amount is at least 10 Taka, approve it with no fraud reason and keep checking the rest.', 'B'),
                make_rule("If the amount is at least 10 Taka, decline it as an account takeover, freeze the account and don't check any further rules.", 'A'),
                make_rule('The disabled rule does not need to compile.', 'D', enabled=False),
            ],
        })
        self.assertEqual(rules.reads, ('event.amount', 'event.memo'))
        self.assertEqual(rules.decide({'event.amount': 25, 'event.memo': None}),
                         ('DECLINE', ['ACCOUNT_TAKEOVER'], ['A'], True))
