"""Hard-filter contracts: numeric semantics, missing values and duplicate membership."""
import unittest
from integrated_search.filters import parse,merge,matches,validate,select_groups,generic_request

AREAS=['Santa Monica','Venice','Hollywood','West Hollywood','Beverly Hills','Downtown','Pasadena']
class HardConstraints(unittest.TestCase):
    def test_colloquial_combination(self):
        r=parse('I need a dog-friendly place in Santa Monica under $250 a night for four people, with two bedrooms.',AREAS)
        self.assertFalse(r['issues']);self.assertEqual(r['filters']['max_price'],250);self.assertTrue(r['filters']['max_price_exclusive']);self.assertEqual(r['filters']['guests'],4);self.assertEqual(r['filters']['bedrooms'],2);self.assertEqual(r['filters']['areas'],['Santa Monica']);self.assertIn('dog-friendly',r['semantic_query']);self.assertNotIn('250',r['semantic_query'])
    def test_range_and_boundaries(self):
        r=parse('between $100 and $200 per night in Venice',AREAS);self.assertFalse(r['issues']);f=r['filters']
        self.assertTrue(matches({'price':100,'neighbourhood':'Venice'},f));self.assertTrue(matches({'price':200,'neighbourhood':'Venice'},f));self.assertFalse(matches({'price':201,'neighbourhood':'Venice'},f))
        f=parse('under $200',AREAS)['filters'];self.assertFalse(matches({'price':200},f))
    def test_word_price_and_capacity(self):
        r=parse('under two hundred dollars, at least two bedrooms for three guests',AREAS);self.assertEqual(r['filters']['max_price'],200);self.assertNotIn('min_price',r['filters']);self.assertEqual(r['filters']['bedrooms'],2);self.assertEqual(r['filters']['guests'],3)
    def test_longest_location_and_exclusion(self):
        r=parse('West Hollywood or Santa Monica, not in Venice',AREAS);self.assertEqual(set(r['filters']['areas']),{'West Hollywood','Santa Monica'});self.assertEqual(r['filters']['exclude_areas'],['Venice']);self.assertNotIn('Hollywood',r['filters']['areas'])
    def test_unknown_or_near_location_needs_confirmation(self):
        self.assertTrue(parse('in Paris under $200',AREAS)['issues']);self.assertTrue(parse('near Santa Monica under $200',AREAS)['issues'])
    def test_missing_fields_fail_hard_filter(self):
        self.assertFalse(matches({'price':None},{'max_price':200}));self.assertFalse(matches({'price':float('nan')},{'max_price':200}));self.assertFalse(matches({'accommodates':None},{'guests':2}))
    def test_quote_basis_not_short_stay_monthly_price(self):
        r={'price':100,'price_quote_nights':30,'min_nights':1,'max_nights':365}
        self.assertFalse(matches(r,{'nights':3,'max_price':200}));self.assertTrue(matches(r,{'nights':3}));self.assertTrue(matches(dict(r,price_quote_nights=3),{'nights':3,'max_price':200}))
    def test_stay_length_and_room_type(self):
        r=parse('an entire home in Pasadena for five nights',AREAS);self.assertEqual(r['filters']['nights'],5);self.assertEqual(r['filters']['room_type'],'Entire home/apt');self.assertFalse(matches({'neighbourhood':'Pasadena','room_type':'Entire home/apt','min_nights':30,'max_nights':365},r['filters']))
    def test_conflicting_manual_filters_are_not_silently_broadened(self):
        f=merge({'max_price':200,'max_price_exclusive':True},{'max_price':300},AREAS);self.assertEqual(f['max_price'],200);self.assertTrue(f['max_price_exclusive'])
        with self.assertRaises(ValueError):merge({'areas':['Venice']},{'areas':['Pasadena']},AREAS)
        with self.assertRaises(ValueError):merge({'nights':3},{'nights':5},AREAS)
    def test_invalid_types_and_unfeasible_ranges(self):
        for f in [{'guests':True},{'max_price':float('inf')},{'nights':0},{'guests':2.5},{'max_price':-1},{'min_price':300,'max_price':200},{'areas':['Paris']},{'amenities':['pets']}]:
            with self.assertRaises(ValueError):validate(f,AREAS)
    def test_total_budget_dates_and_unsupported_count(self):
        for q in ['total budget $1000 for five nights','under $300 per month','check-in December 20','exactly two bedrooms','two bathrooms']:
            self.assertTrue(parse(q,AREAS)['issues'],q)
    def test_numeric_capacity_is_not_price(self):
        r=parse('at least 3 bedrooms for 4 people',AREAS);self.assertNotIn('min_price',r['filters']);self.assertEqual(r['filters']['bedrooms'],3)
    def test_hard_filter_before_duplicate_representative_selection(self):
        records={'a':{'id':'a','price':500},'b':{'id':'b','price':120},'c':{'id':'c','price':None}}
        groups=[{'canonical_id':'a','members':['a','b']},{'canonical_id':'c','members':['c']}]
        selected,count=select_groups(records,groups,{'max_price':150})
        self.assertEqual(count,1);self.assertEqual(selected[0]['id'],'b');self.assertNotIn(1,selected)
    def test_generic_hard_only_residue_does_not_discard_actual_needs(self):
        self.assertTrue(generic_request('Find a place in'))
        for text in ['my poodle needs to stay','I need a pool','I have no dog','I need quiet']:
            self.assertFalse(generic_request(text))

if __name__=='__main__':unittest.main()
