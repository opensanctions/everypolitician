"""Map Wikidata appointments at state-owned enterprises."""

from pepkit.leadership import Role, Roles

CEO = Role("ceo", "Chief Executive", "soe.head")
CHAIR_CEO = Role("chair-ceo", "Chair and Chief Executive", "soe.head")
CFO = Role("cfo", "Chief Financial Officer", "soe.senior_executive")
DEPUTY_MANAGING = Role(
    "deputy-managing-director", "Deputy Managing Director", "soe.senior_executive"
)
DEPUTY_MANAGER = Role(
    "deputy-general-manager", "Deputy General Manager", "soe.senior_executive"
)
DIRECTOR = Role("director", "Director", None)
DIRECTOR_GENERAL = Role("director-general", "Director General", "soe.head")
PRESIDENT = Role("president", "President", None)
CHAIR = Role("chair", "Chairperson", "soe.chair")
SUPERVISORY_CHAIR = Role(
    "supervisory-chair", "Chair of the Supervisory Board", "soe.chair"
)
SUPERVISORY_DEPUTY = Role(
    "supervisory-deputy", "Deputy Chair of the Supervisory Board", "soe.board_member"
)
SUPERVISORY = Role(
    "supervisory-member", "Member of the Supervisory Board", "soe.board_member"
)
DEPUTY = Role("deputy-chair", "Deputy Chair of the Board", "soe.board_member")
EXECUTIVE = Role(
    "executive-member", "Member of the Executive Board", "soe.senior_executive"
)
MANAGING = Role("managing-director", "Managing Director", "soe.senior_executive")
BOARD = Role("board-member", "Member of the Board", "soe.board_member")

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
