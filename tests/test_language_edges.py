from unittest import TestCase
from tests.test_english import compile_clause
from rules import evaluate


FIELDS = {
'type':'the event type','amount':'the amount of this payment','account_id':'the customer’s own account number',
'customer.id':'the customer identifier','customer.segment':'the customer segment','customer.age_band':'the customer’s age band',
'customer.account_age_days':'the days since the customer opened the account',
'customer.last_active_days':'the number of days since the customer was last active before tonight',
'customer.avg_monthly_out':'the customer’s average monthly outgoing amount','customer.home_geo':'the customer’s usual city',
'geo':'the district where this payment was made','device_id':'the identifier of the device used for this payment',
'rail':'the rail the transfer used','memo':'the text written by the customer on this payment',
'counterparty.account_id':'the account number of the payee','counterparty.bank':'the bank of the recipient',
'counterparty.name':'the name of the recipient','counterparty.first_seen':'the date on which this customer first paid this payee',
'agent_id':'the cash-out agent identifier','card_id':'the identifier of the card used',
'merchant.id':'the identifier of the merchant','merchant.category':'the kind of goods the merchant sells',
'merchant.country':'the country of the merchant','entry_mode':'how the card was used online or at a point of sale',
'biller_category':'the kind of bill being paid','source':'the employer who paid this salary',
'source_country':'the country where this remittance originated','success':'whether the login worked',
'old_device_id':'the device before the change','new_device_id':'the device after the change',
'method':'the method used for this password reset','beneficiary.account_id':'the account saved as a beneficiary',
'beneficiary.bank':'the bank of the saved beneficiary','beneficiary.name':'the name of the saved beneficiary',
'ref_seq':'the sequence number referenced by the analyst verdict','verdict':'the analyst verdict',
}


class LanguageEdges(TestCase):
    def test_event_fields(self):
        for key, words in FIELDS.items():
            with self.subTest(key=key):
                self.assertEqual(compile_clause(words+' is missing or null'),('leaf','event.'+key,'is_missing',None))

    def test_leaf_values(self):
        cases=[
            ('the amount is less than -5',-6,True),('the amount is less than -5',-5,False),
            ('the amount is more than 25',25,False),('the amount is more than 25',26,True),
            ('the amount is at least 5000000001',5000000001,True),
            ('the amount is no more than 13',13,True),('the amount is no more than 13',14,False),
            ('the amount is 10 or less',True,False),('the amount is not equal to the string "123"',123,False),
            ('the memo is something other than "A"',None,False),('the memo is equal to " A "','A',False),
            ('the memo is one of an empty list of values, which is never true',True,False),
            ('the memo is none of an empty list of values, which is always true',None,False),
            ('the memo is none of these: " A "','A',True),('the memo is none of these: " A "',None,False),
            ('the memo is none of these: true',1,True),('the memo is one of these: 1',True,False),
            ('the memo contains any of these, ignoring case: "CAFÉ", "ঋণ"','Cafe\u0301 debit',True),
            ('the memo contains any of these, ignoring case: "CAFÉ", "ঋণ"','ঋণের কিস্তি',True),
            ('the memo contains any of these, ignoring case: ""','',True),
            ('the memo contains any of these, ignoring case: ""',None,False),
            ('the memo contains any of these, ignoring case: ""',1,False),
            ('the memo contains any of an empty list of values, which is never true','',False),
            ('the memo equals "CAFÉ"','Cafe\u0301',False),('the memo equals "SECRET"','secret',False),
            ('the memo contains any of these, ignoring case: "ss"','ß',False),
            ('the memo equals "decline it as card testing and freeze the account"','decline it as card testing and freeze the account',True),
            ('it is not the case that the memo is not equal to "A"',None,True),
        ]
        for clause,value,truth in cases:
            with self.subTest(clause=clause,value=value):
                node=compile_clause(clause)
                self.assertEqual(evaluate(node,{'event.amount':value,'event.memo':value}),truth)

    def test_undefined_features(self):
        for words in ('the account’s risk score','the count of card payments using the same card in the last 7 minutes',
                      'the total of earlier card payments on this card in the last 30 minutes',
                      'the count of MFS cash-outs by the same account in the last 60 minutes',
                      'the number of transfers or MFS cash-outs on the same device where the amount is at least 7000, in the last 60 minutes'):
            with self.subTest(words=words):
                node = compile_clause(words+' is missing or null')
                self.assertTrue(node[1].startswith('unknown.'),node)
                self.assertTrue(evaluate(node,{node[1]:None}))
