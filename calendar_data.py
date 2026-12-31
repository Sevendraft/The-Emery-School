"""Indicative academic calendar. Dates are planning guides — the Registry
confirms exact dates each intake. Keyed by intake year."""

CALENDAR = {
    2027: {
        "title": "2027/2028 Academic Year",
        "intakes": [
            ("January – February 2027", "February intake — applications open from January 2027"),
            ("June – August 2027", "September intake — applications open from June 2027"),
        ],
        "terms": [],
    },
}

def calendar_for(year):
    return CALENDAR.get(year) or CALENDAR[max(CALENDAR)]
