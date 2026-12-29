"""Re-apply confirmed attributes to every case's card fields, once.

The card sync only runs when an owner saves their attributes, so cases confirmed
before that code shipped keep their old colour and pattern. This walks every
case with confirmed attributes and applies the same rule.

Run it once after deploying the sync change:

    DATABASE_URL=... python scripts/resync_card_from_attributes.py
"""

from sqlmodel import Session, select

from app import board
from app.attribute_models import CaseAttribute
from app.db import engine
from app.models import Case


def main() -> None:
    with Session(engine) as session:
        case_ids = {
            row.case_id
            for row in session.exec(
                select(CaseAttribute).where(CaseAttribute.confirmed == True)  # noqa: E712
            ).all()
        }
        changed = 0
        for case_id in sorted(case_ids):
            case = session.get(Case, case_id)
            if case is None:
                continue
            before = (case.colour, case.pattern)
            board._sync_case_colour(session, case)
            session.refresh(case)
            if (case.colour, case.pattern) != before:
                changed += 1
                print(f"{case.code}: {before} -> {(case.colour, case.pattern)}")
        print(f"{changed} case(s) corrected out of {len(case_ids)} with confirmed attributes")


if __name__ == "__main__":
    main()
