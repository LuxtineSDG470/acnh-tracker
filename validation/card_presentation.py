"""Verify decoded card profiles and render every category."""
import unittest
from app import card_presentation as cards, entity_schema as schema, typed_codec as codec
from .support import card_template_environment


class CardPresentationTests(unittest.TestCase):
    def test_complete_decoded_profile_inventory(self):
        data=cards.decode_definitions(cards.encoded_definitions())
        self.assertEqual(set(data['cards']),{'',*schema.CATEGORIES})
        for category in schema.CATEGORIES:
            profile=cards.card_profile(category)
            self.assertEqual(profile['classification'],schema.CATEGORIES[category])
            self.assertEqual(profile['action'],schema.CARD_ACTIONS.get(category,schema.DEFAULT_CARD_ACTION))
            self.assertEqual(profile['placeholder'],schema.CARD_PLACEHOLDERS.get(category,'📦'))
            expected=schema.CARD_FIELDS.get(category,())
            if category=='art':
                expected+=(('forgery','Forgery','🔎'),)
            self.assertEqual(tuple(slot[:3] for slot in profile['slots']),expected)
            self.assertEqual(profile['features'],
                frozenset(name for name,categories in cards.FEATURES.values() if category in categories))
        self.assertEqual(cards.card_profile('fish')['catch_noun'],'fish')
        self.assertEqual(cards.card_profile('bugs')['catch_noun'],'bugs')
        self.assertNotIn('catch_requirement',cards.card_profile('deepsea')['features'])
        self.assertEqual(cards.card_profile('miles')['acquisition_label'],'Completion')
        self.assertEqual(cards.card_profile('supplies')['price_prefix'],'Buy: ')
        self.assertEqual(cards.card_profile('unknown'),cards.card_profile(''))

    def test_changed_definition_fails_closed(self):
        data=codec.decode(cards.encoded_definitions())
        data['cards']['fish']['features']=0
        with self.assertRaisesRegex(ValueError,'definition differs'):
            cards.decode_definitions(codec.encode(data))
        with self.assertRaises(ValueError):
            cards.decode_definitions(cards.encoded_definitions()[:-1])

    def test_cards_read_decoded_profiles(self):
        env=card_template_environment()
        macro=env.get_template('_item_card.html').module.item_card
        item=dict(name='Example',position=1,price=0,image=False,owned=False,meta={})
        for category in schema.CATEGORIES:
            entry=dict(item,meta=dict(requirement='Test',material_stack=1,paradise_request='Test',
                                      npc_appearance_ids=[],sources=[]))
            html=str(macro(entry,category,'secret','north'))
            self.assertIn('item-card-'+category,html)
            self.assertIn(cards.card_profile(category)['action'][0],html)
        self.assertIn('Full postcard unavailable',str(macro(item,'miles','secret','north')))
        for value,label in ((False,'Always genuine'),(True,'Fake version exists')):
            html=str(macro(dict(item,meta={'forgery':value}),'art','secret','north'))
            self.assertIn(label,html)
        self.assertIn('Buy:',str(macro(dict(item,meta={'material_stack':1}),'supplies','secret','north')))
        self.assertNotIn('Buy:',str(macro(item,'fish','secret','north')))
