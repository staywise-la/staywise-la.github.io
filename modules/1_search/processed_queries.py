"""Fixed, authored English queries. Labels are used ONLY by evaluation.

These are 12 intent families, not independent human queries. Prototype wording
is separate from validation/test wording. Negative user intent is out of scope.
"""
PROTOTYPES = {
 'pool': 'I want a swimming pool at my accommodation.',
 'pool_private': 'I want a private swimming pool just for our group.',
 'hot_tub': 'I want a hot tub or jacuzzi at the accommodation.',
 'beach_access': 'I want access to a beach during my stay.',
 'waterfront': 'I want a home directly on the waterfront.',
 'outdoor_space': 'I want a patio, balcony or backyard.',
 'bbq_grill': 'I want a barbecue grill for cooking outside.',
 'ocean_view': 'I want a view of the ocean from the rental.',
 'city_view': 'I want a city skyline view from the rental.',
 'mountain_view': 'I want mountain views from the rental.',
 'pets_allowed': 'I need a pet friendly rental that allows dogs or cats.',
 'free_parking': 'I need free parking, either on the street or on the property.',
 'parking_on_premises': 'I need parking on the property, paid or free.',
 'ev_charger': 'I need an electric vehicle charger at the accommodation.',
 'workspace': 'I need a dedicated workspace in the rental.',
 'wifi': 'I need wireless internet access in the rental.',
 'kitchen': 'I need an indoor kitchen or kitchenette to cook meals.',
 'washer': 'I need a washing machine for laundry during my stay.',
 'dryer': 'I need a clothes dryer at my accommodation.',
 'dishwasher': 'I want a dishwasher in the rental.',
 'air_conditioning': 'I need air conditioning in the rental.',
 'heating': 'I need indoor heating in the rental.',
 'indoor_fireplace': 'I want an indoor fireplace in the rental.',
 'gym': 'I want a gym or exercise equipment on site.',
 'elevator': 'I need an elevator in the building.',
 'self_check_in': 'I want self check in at the accommodation.',
 'family_friendly': 'I need a crib, high chair or items for children.',
 'tv': 'I want a television in the rental.',
 'long_term_stays': 'I need a rental that allows long term stays.',
 'smoking_allowed': 'I want a rental that permits smoking.',
}

# First two phrases validate model selection; last three are a frozen test.
PHRASES = {
 'pool': ['Somewhere with a pool would be great.', 'We would love swimming facilities where we stay.',
          'After exploring LA, I fancy a dip without leaving the rental.', 'My kids keep asking for a place where they can splash around in a pool.', 'Can you find a stay that comes with somewhere to swim?'],
 'pets_allowed': ['I need somewhere dog friendly.', 'Please find accommodation that welcomes pets.',
          'Our terrier is coming along, so he needs to be welcome too.', 'It will be me, my partner, and our cat staying together.', 'Leaving my dog with a sitter is not an option; can he stay with us?'],
 'kitchen': ['We want a kitchen in the accommodation.', 'Find a place with indoor cooking facilities.',
          'Eating out every night gets expensive, so I would like to make dinner at home.', 'I plan to buy groceries and cook my own meals while visiting.', 'A kitchenette would do; I just want somewhere indoors to prepare food.'],
 'wifi': ['I need Wi-Fi in the apartment.', 'The accommodation needs wireless internet.',
          'I will be bringing my laptop and need to get online from the rental.', 'Can I connect my devices to the internet while staying there?', 'My mobile data is limited, so I need the place to provide a wireless connection.'],
 'free_parking': ['I want parking without a fee.', 'Please find a rental with free parking nearby or on site.',
          'We are renting a car and do not want an extra bill just for leaving it overnight.', 'Street parking is fine as long as I do not have to pay for it.', 'I would rather spend money on food than on parking the car.'],
 'workspace': ['I need a dedicated workspace.', 'Find a rental with a place set aside for working.',
          'I have a few workdays during the trip and need a proper spot to sit with my laptop.', 'Working from the bed all week sounds awful; I want a desk or designated work area.', 'This is partly a business trip, so a dedicated place to work would help.'],
 'hot_tub': ['I would like a hot tub.', 'Find somewhere with a jacuzzi.',
          'A warm bubbly soak after a long day would be lovely.', 'Can you find a stay where we can unwind in a hot tub at night?', 'I am picturing an evening in a jacuzzi after sightseeing.'],
 'ev_charger': ['I need an electric car charger.', 'Please find a rental with EV charging.',
          'We will arrive in an electric vehicle and want to plug it in where we stay.', 'I would like to recharge my car overnight at the accommodation.', 'Having somewhere to charge our EV would save a separate stop each day.'],
 'washer': ['I need a washing machine.', 'Find a place where guests can wash their clothes.',
          'I am packing light and will need to wash a load of clothes during the trip.', 'We will have dirty laundry after hiking and would like a machine to clean it.', 'I would like to do my laundry where we are staying instead of finding a laundromat.'],
 'gym': ['I want a gym at the property.', 'Find a rental with exercise equipment.',
          'I do not want to skip my workouts just because I am travelling.', 'Some fitness equipment in the building would help me keep my exercise routine.', 'Is there a place where I can work out without buying a separate gym pass?'],
 'air_conditioning': ['The rental should have air conditioning.', 'I want a place with AC.',
          'I struggle to sleep in the heat and need the room cooled by air conditioning.', 'A fan alone will not do for me in summer; I need proper cooling.', 'Please find somewhere I can turn on the AC when it gets hot.'],
 'beach_access': ['I want beach access.', 'Find accommodation with access to a beach.',
          'I want to spend part of the trip on the sand and be able to get to a beach.', 'We are looking for a stay that offers access to the seaside beach.', 'Getting onto the beach during our stay matters more to me than a view of it.'],
}

def queries(split):
    indices = range(2) if split == 'validation' else range(2, 5)
    return [dict(id=f'{kind}-{i}', family=kind, text=phrases[i], attributes=[kind])
            for kind, phrases in PHRASES.items() for i in indices]
