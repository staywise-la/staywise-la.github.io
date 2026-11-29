"""Previously seen, authored synthetic diagnostics; never independent real test data."""
CONTRASTS={
 'pets allowed':('I am travelling with an animal and need a rental that accepts it.',[
 ('Animals may stay in this rental.','Animals may not stay in this rental.'),
 ('You may bring your dog inside the apartment.','You may not bring your dog inside the apartment.'),
 ('The host accepts guests accompanied by pets.','The host refuses guests accompanied by pets.'),
 ('Bringing an animal is permitted here.','Bringing an animal is prohibited here.')]),
 'kitchen':('I want to prepare my meals at the accommodation.',[
 ('Guests can use the cooking facilities.','Guests cannot use the cooking facilities.'),
 ('A stove and cooking space are provided for guests.','A stove and cooking space are not provided for guests.'),
 ('Preparing meals in this apartment is possible.','Preparing meals in this apartment is impossible.'),
 ('The accommodation includes a kitchen for visitors.','The accommodation does not include a kitchen for visitors.')]),
 'wifi':('I need wireless internet access where I am staying.',[
 ('A wireless connection is provided in the apartment.','A wireless connection is not provided in the apartment.'),
 ('Visitors can connect their laptops to the internet here.','Visitors cannot connect their laptops to the internet here.'),
 ('The rental offers Wi-Fi for guests.','The rental does not offer Wi-Fi for guests.'),
 ('Internet access is supplied during your stay.','Internet access is not supplied during your stay.')]),
 'pool':('I would like to swim at the accommodation.',[
 ('Guests may swim in the pool.','Guests may not swim in the pool.'),
 ('Use of the swimming facilities is permitted.','Use of the swimming facilities is prohibited.'),
 ('Visitors can use the pool during their stay.','Visitors cannot use the pool during their stay.'),
 ('The rental includes swimming facilities.','The rental does not include swimming facilities.')]),
 'free parking on premises':('I need a parking spot on the property without an additional charge.',[
 ('A parking spot on the property comes at no extra cost.','A parking spot on the property comes at an extra cost.'),
 ('Guests may park on the premises without paying a fee.','Guests must pay a fee to park on the premises.'),
 ('The onsite parking space is included in the rental price.','The onsite parking space is excluded from the rental price.'),
 ('The host provides a parking space at the house for free.','The host charges a fee for the parking space at the house.')])}
