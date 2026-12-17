"""Map Wikidata appointments at state-owned enterprises."""

from pepkit.wikidata.positions import Role, Roles

ALIGNMENTS = {
    "ceo": "soe.head",
    "chair-ceo": "soe.head",
    "cfo": "soe.senior_executive",
    "deputy-managing-director": "soe.senior_executive",
    "deputy-general-manager": "soe.senior_executive",
    "director-general": "soe.head",
    "chair": "soe.chair",
    "supervisory-chair": "soe.chair",
    "supervisory-deputy": "soe.board_member",
    "supervisory-member": "soe.board_member",
    "deputy-chair": "soe.board_member",
    "executive-member": "soe.senior_executive",
    "managing-director": "soe.senior_executive",
    "board-member": "soe.board_member",
}

CEO = Role("ceo", "Chief Executive")
CHAIR_CEO = Role("chair-ceo", "Chair and Chief Executive")
CFO = Role("cfo", "Chief Financial Officer")
DEPUTY_MANAGING = Role("deputy-managing-director", "Deputy Managing Director")
DEPUTY_MANAGER = Role("deputy-general-manager", "Deputy General Manager")
DIRECTOR = Role("director", "Director")
DIRECTOR_GENERAL = Role("director-general", "Director General")
PRESIDENT = Role("president", "President")
CHAIR = Role("chair", "Chairperson")
SUPERVISORY_CHAIR = Role("supervisory-chair", "Chair of the Supervisory Board")
SUPERVISORY_DEPUTY = Role("supervisory-deputy", "Deputy Chair of the Supervisory Board")
SUPERVISORY = Role("supervisory-member", "Member of the Supervisory Board")
DEPUTY = Role("deputy-chair", "Deputy Chair of the Board")
EXECUTIVE = Role("executive-member", "Member of the Executive Board")
MANAGING = Role("managing-director", "Managing Director")
BOARD = Role("board-member", "Member of the Board")

SEATS = {
    "P169": CEO,
    "P1037": DIRECTOR,
    "P488": CHAIR,
    "P5052": SUPERVISORY,
    "P3320": BOARD,
}
REFINEMENTS = {
    SUPERVISORY: {
        "Q15818143": SUPERVISORY_CHAIR,
        "Q140686": SUPERVISORY_CHAIR,
        "Q1127270": SUPERVISORY_DEPUTY,
    },
    BOARD: {
        "Q63858690": SUPERVISORY,
        "Q1127270": DEPUTY,
        "Q141755781": EXECUTIVE,
        "Q2824523": BOARD,
        "Q19940089": MANAGING,
    },
}
GENERIC = {
    "Q484876": CEO,
    "Q428322": CHAIR_CEO,
    "Q623268": CFO,
    "Q25378518": DEPUTY_MANAGING,
    "Q108399360": DEPUTY_MANAGER,
    "Q2534525": CEO,
    "Q1162163": DIRECTOR,
    "Q1501800": DIRECTOR_GENERAL,
    "Q1255921": PRESIDENT,
    "Q140686": CHAIR,
    "Q15818143": SUPERVISORY_CHAIR,
    "Q63858690": SUPERVISORY,
    "Q1127270": DEPUTY,
    "Q141755781": EXECUTIVE,
    "Q19940089": MANAGING,
    "Q2824523": BOARD,
    "Q55168644": BOARD,
}


ROLES = Roles(SEATS, GENERIC, REFINEMENTS)
