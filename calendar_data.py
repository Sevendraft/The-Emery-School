"""Indicative academic calendar. Dates are planning guides — the Registry
confirms exact dates each intake. Keyed by intake year."""

CALENDAR = {
    2027: {
        "title": "2027/2028 Academic Year",
        "intakes": [
            ("January – February 2027", "February intake — applications open from January 2027"),
            ("June – August 2027", "September intake — applications open from June 2027"),
        ],
        "terms": [
            {"name": "Orientation & registration",
             "events": [("Aug 23 – Sep 03, 2027", "Course registration opens for Semester 1"),
                        ("Sep 07 – Sep 11, 2027", "Orientation week for new students")]},
            {"name": "Semester 1",
             "events": [("Sep 13 – Dec 10, 2027", "Teaching sessions"),
                        ("Oct 29 – Nov 05, 2027", "Mid-semester break"),
                        ("Dec 13 – Dec 24, 2027", "End-of-semester examinations"),
                        ("Jan 15, 2028", "Semester 1 results published")]},
            {"name": "Semester 2",
             "events": [("Jan 10 – Jan 21, 2028", "Course registration opens for Semester 2"),
                        ("Jan 24 – Apr 28, 2028", "Teaching sessions"),
                        ("Mar 25 – Mar 31, 2028", "Easter break"),
                        ("May 02 – May 13, 2028", "End-of-semester examinations"),
                        ("Jun 24, 2028", "Semester 2 results published")]},
            {"name": "Year end",
             "events": [("Jul 15, 2028", "Graduation ceremony")]},
        ],
    },
}

def calendar_for(year):
    return CALENDAR.get(year) or CALENDAR[max(CALENDAR)]
