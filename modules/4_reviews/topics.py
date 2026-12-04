"""Complaint topics and the keyword-rule baseline.

TOPICS is the fixed list of complaint topics shown on the site. KEYWORDS is the
baseline classifier: a sentence gets the topic whose patterns match most often
(ties: the topic listed first), or "Other" when nothing matches.
"""
from __future__ import annotations

import re

OTHER = "Other"

KEYWORDS: dict[str, list[str]] = {
    "Noise": [r"nois", r"\bloud", r"thin walls?", r"\bhear(d|ing)?\b", r"traffic", r"bark", r"construction",
              r"sirens?", r"\bmusic\b", r"footsteps", r"sound ?proof", r"earplugs?", r"freeway", r"helicopter"],
    "Cleanliness": [r"dirty", r"filthy", r"not (very |that |really )?clean", r"unclean", r"stain", r"dust",
                    r"\bhairs?\b", r"mou?ld", r"grim[ey]", r"sticky", r"\bcrumbs?\b", r"wasn'?t clean", r"\bgross\b"],
    "Smell": [r"smell", r"odou?r", r"stink", r"stank", r"musty", r"mildew", r"cigarette", r"\bweed\b",
              r"marijuana", r"\bsmok", r"sewage", r"reek"],
    "Pests": [r"roach", r"\bbugs?\b", r"\bants?\b", r"spiders?", r"\bmice\b", r"\bmouse\b", r"\brats?\b",
              r"bed ?bugs?", r"fleas?", r"mosquito", r"insects?", r"\bflies\b", r"pests?\b", r"infest"],
    "Parking": [r"parking", r"\bpark(ed)?\b", r"\btow(ed|ing)?\b", r"garage", r"driveway", r"parking ticket"],
    "Broken or worn": [r"broken", r"not work", r"n'?t work", r"did not work", r"out of order", r"\bleak",
                       r"clogged", r"maintenance", r"worn", r"outdated", r"run[- ]?down", r"needs? (repair|updat|fix)",
                       r"falling apart", r"\bfix(ed)?\b", r"\bdated\b"],
    "Bed and sleep": [r"\bbeds?\b", r"mattress", r"pillows?", r"sofa ?bed", r"\bcouch\b", r"sheets?", r"blankets?",
                      r"linens?", r"bedding", r"futon", r"air mattress"],
    "Bathroom and water": [r"shower", r"hot water", r"water pressure", r"toilet", r"bathroom", r"\bdrain",
                           r"\bsink\b", r"\btub\b", r"cold water", r"plumbing"],
    "Temperature": [r"\bhot\b", r"\bcold\b", r"\ba/?c\b", r"air ?con", r"heater", r"heating", r"\bheat\b",
                    r"\bfans?\b", r"stuffy", r"freezing", r"thermostat", r"\bwarm\b", r"humid"],
    "Wifi and TV": [r"wi-?fi", r"internet", r"\btv\b", r"television", r"netflix", r"cell (service|signal|reception)",
                    r"\bsignal\b", r"streaming", r"remote control"],
    "Host and communication": [r"\bhosts?\b", r"respon", r"\brude\b", r"communicat", r"\brepl(y|ied)\b",
                               r"unhelpful", r"never (answered|got back)", r"owner", r"property manager"],
    "Check-in and access": [r"check[- ]?in", r"check[- ]?out", r"lock ?box", r"\bkeys?\b", r"\bcode\b",
                            r"hard to find", r"difficult to find", r"instructions", r"\bgate\b", r"entrance",
                            r"door ?code", r"locked out", r"\block\b"],
    "Not as described": [r"photos?", r"pictures?", r"descri", r"misleading", r"not as ", r"advertis",
                         r"the listing", r"inaccurate", r"false", r"\blied?\b", r"expect"],
    "Safety and surroundings": [r"unsafe", r"not (feel |very |that )?safe", r"sketchy", r"homeless", r"neighbou?rhood",
                                r"break[- ]?in", r"broken into", r"scary", r"\bthe area\b", r"stolen", r"theft",
                                r"shady", r"rough area", r"dangerous"],
    "Privacy and shared space": [r"privacy", r"\bshared\b", r"cameras?", r"other guests", r"roommates?",
                                 r"not private", r"walked in", r"curtains?", r"blinds", r"strangers"],
    "Small space": [r"\bsmall", r"\btiny\b", r"cramped", r"\btight\b", r"not (much|enough) (space|room)", r"\bnarrow"],
    "Price and fees": [r"\bprice", r"expensive", r"overpriced", r"\bfees?\b", r"refund", r"\bcharg", r"not worth",
                       r"\bmoney\b", r"\bcost", r"deposit", r"\$\d"],
    "Stairs and access": [r"stairs?", r"\bsteps\b", r"steep", r"\bhill\b", r"elevator", r"luggage", r"climb"],
    "Kitchen and supplies": [r"kitchen", r"utensils?", r"\bpots?\b", r"\bpans?\b", r"toilet paper", r"\bsoap\b",
                             r"shampoo", r"towels?", r"coffee", r"supplies", r"dishes", r"fridge", r"refrigerator",
                             r"microwave", r"stove", r"\boven\b", r"amenities", r"washer", r"dryer", r"laundry"],
    "Location and distance": [r"\bfar\b", r"\bdrive\b", r"distance", r"\buber\b", r"walkable", r"walking distance",
                              r"location", r"\bcommute", r"public transport", r"nothing (nearby|around)"],
}
TOPICS = list(KEYWORDS)
_COMPILED = {t: [re.compile(p, re.IGNORECASE) for p in pats] for t, pats in KEYWORDS.items()}


def keyword_topic(text: str) -> str:
    best, best_n = OTHER, 0
    for t, pats in _COMPILED.items():
        n = sum(1 for p in pats if p.search(text))
        if n > best_n:
            best, best_n = t, n
    return best
