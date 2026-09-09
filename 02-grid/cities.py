"""City sample sites for grid-collapse detection.

CONTROL SELECTION IS NOT ARBITRARY. Benin, Togo and Niger import Nigerian power
through the West African Power Pool, so Cotonou, Lome and Niamey can go dark
*with* Nigeria -- they are contaminated controls, not independent ones. Ghana
and Cameroon run their own grids and are the defensible references.

Port Harcourt and Warri sit inside the Niger Delta flaring field. Gas flares
burn whether or not the grid is up, so flare light masks a blackout. Those
sites are flagged and their flare pixels removed before integration.
"""

# name, lon, lat, radius_km, role
NIGERIA = [
    ("Lagos",          3.379,  6.524, 25, "target"),
    ("Abuja",          7.398,  9.076, 18, "target"),
    ("Kano",           8.516, 12.002, 18, "target"),
    ("Ibadan",         3.947,  7.378, 15, "target"),
    ("Kaduna",         7.438, 10.520, 15, "target"),
    ("Benin City",     5.626,  6.335, 12, "target"),
    ("Enugu",          7.510,  6.459, 12, "target"),
    ("Port Harcourt",  7.010,  4.824, 15, "target_flare"),
]

# independent grids only
CONTROLS = [
    ("Accra (GH)",     -0.187, 5.604, 22, "control"),
    ("Kumasi (GH)",    -1.624, 6.700, 15, "control"),
    ("Douala (CM)",     9.708, 4.061, 15, "control"),
    ("Yaounde (CM)",   11.502, 3.848, 15, "control"),
]

# imports Nigerian power -- NOT valid as controls, sampled to show the coupling
COUPLED = [
    ("Cotonou (BJ)",    2.425, 6.365, 12, "coupled"),
    ("Lome (TG)",       1.222, 6.131, 12, "coupled"),
    ("Niamey (NE)",     2.109,13.512, 12, "coupled"),
]

ALL = NIGERIA + CONTROLS + COUPLED

# bbox that must be covered by a single granule for same-night comparability
REGION = (-3.0, 3.0, 13.0, 14.5)
