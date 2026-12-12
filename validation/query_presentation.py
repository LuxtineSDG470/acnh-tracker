"""Verify encoded query definitions and behavior, including legacy URL tokens."""
import unittest
from app import query_presentation as query, entity_schema as schema, typed_codec as codec
from app.collection_view import sort_items,matches_query,facet_values
from app.identity import search_text


class QueryPresentationTests(unittest.TestCase):
    def test_roundtrip_and_public_compatibility(self):
        data=query.decode_definitions(query.encoded_definitions())
        self.assertEqual(query.BROWSER_SCHEMA,schema.FILTER_SCHEMA)
        self.assertEqual(query.FACETS,schema.FACETS)
        self.assertEqual(query.SEARCH_FIELDS,schema.SEARCH_FIELDS)
        self.assertEqual(query.SEARCH_LIST_FIELDS,schema.SEARCH_LIST_FIELDS)
        self.assertEqual(query.GLOBAL_SEARCH_ALIASES,schema.GLOBAL_SEARCH_ALIASES)
        self.assertEqual(query.KIND_GROUPS,schema.KIND_GROUPS)
        self.assertEqual(len({row[0] for row in data['sorts']}),7)
        self.assertEqual(query.HISTORY_SORTS,('collected_recent','collected_oldest','changed_recent'))
        data['sorts']=()
        with self.assertRaisesRegex(ValueError,'definition differs'):
            query.decode_definitions(codec.encode(data))

    def test_all_encoded_sort_operations_and_unknown_fallback(self):
        rows=[dict(name='B',meta={'display_name':'A'},price=20,position=3,changed_at=10,owned=True),
              dict(name='A',meta={'display_name':'B'},price=None,position=2,changed_at=20,owned=False),
              dict(name='C',meta={},price=20,position=1,changed_at=None,owned=False)]
        expected={'name':'BAC','unknown':'BAC','catalog':'CAB','price_high':'BCA',
                  'price_low':'ABC','collected_recent':'AB','collected_oldest':'BA','changed_recent':'AB'}
        for order,names in expected.items():
            with self.subTest(order=order):
                self.assertEqual(''.join(row['name'] for row in sort_items(list(rows),order)),names)
        self.assertEqual(query.sort_rule('changed_recent')[5],'all')
        self.assertEqual(query.sort_rule('collected_oldest')[5],'owned')

    def test_search_semantics_preserve_separate_global_alias_and_nested_values(self):
        item=dict(name='Golden rod',meta={'paradise_furniture':[{'name':'Chair'}],
                                         'sources':['Shop','Event'],'kind':['not a scalar']})
        self.assertTrue(matches_query(item,'chiar'))
        self.assertFalse(matches_query(item,'golden fishing rod'))
        self.assertIn('golden fishing rod',search_text('diy',item['name'],item['meta']))
        self.assertIn('chair',search_text('diy',item['name'],item['meta']))
        self.assertEqual(facet_values(item,'sources'),['Shop','Event'])
        self.assertEqual(facet_values(item,'kind'),[])
