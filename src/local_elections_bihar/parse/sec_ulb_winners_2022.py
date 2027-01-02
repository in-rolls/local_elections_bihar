"""Read the SEC's 2022 municipal winner records."""

import json

from local_elections_bihar.common.municipal import (
    reservation,
    row,
    validate_winners,
)


def rows(raw):
    path = raw / "winners_2022.json"
    records = json.loads(json.loads(path.read_bytes())["d"])
    output = []
    for number, c in enumerate(records, 1):
        if c["post_id"] != 3 or c["Phase"] != 2 or c["NPNameHn"] != "पटना नगर निगम":
            raise ValueError("Non-Patna ward councilor in 2022 source")
        category, female = reservation(c["ReservedFor"])
        r = row(2022, c["wardno"], c["name_hn"], c["gender"], path, number, c)
        r.update(
            relative_name=c["guardian_name_hn"].strip(),
            age_reported=int(c["age"]),
            age_reference="dynamic_retrieval_year_not_election_age",
            candidate_category=c["cname"],
            is_winner=True,
            position=1,
            reservation_category=category,
            is_women_reserved=female,
            reservation_source_raw=c["ReservedFor"],
            reservation_basis="2022_winner_api",
            source_kind="official_2022_phase2_winner_api",
            affidavit_url=(
                "http://sec2021.bihar.gov.in/ForPublicPdf/SEC_Nomination2/Uploads/"
                f"{c['user_id']}/{c['NomID']}/Documents/aff_prapatra_kh.pdf"
            ),
        )
        output.append(r)
    validate_winners(output, 2022)
    return output
