"""Read Patna's 2017 candidates from the TCPD-CASI urban local body file.

The file stays in in-rolls/local_elections, whose README asks other repositories
to read it there rather than keep a copy.
"""

import csv

from local_elections_bihar.common.municipal import (
    roster,
    row,
    sha,
    validate_winners,
)

TCPD_SHA = "e158240acb5cab355f513c70aa3732cc4198705c0acdd957ee5670834a39a851"


def rows(path, roster_path):
    if sha(path) != TCPD_SHA:
        raise ValueError("TCPD source differs from the pinned central receipt")
    reservations, output = roster(roster_path), []
    with path.open() as stream:
        for number, c in enumerate(csv.DictReader(stream), 2):
            if (c["State_Name"], c["Year"], c["LB_Name"]) != ("Bihar", "2017", "patna"):
                continue
            r = row(
                2017, c["Ward_No"], c["Candidate_Name_O"], c["Gender"], path, number, c
            )
            notified = reservations[r["ward_id"]]
            r.update(
                relative_name=c["Father_Husband_Name_O"],
                age_reported=int(c["Age"]),
                age_reference="2017_source_record",
                education_reported=c["Education"],
                candidate_category=c["Category"],
                votes=int(c["Votes"]),
                position=int(c["Position"]),
                is_winner=c["Position"] == "1",
                reservation_category=notified["reservation_category"],
                is_women_reserved=notified["is_women_reserved"] == "1",
                reservation_source_raw=c["Ward_Reservation"],
                reservation_basis="signed_2017_pdf_transcription",
                source_kind="tcpd_casi_ulb_1.1",
                polling_date_reported=c["Polling_Date"],
            )
            output.append(r)
    if len(output) != 1008:
        raise ValueError("Unexpected TCPD Patna candidate count")
    validate_winners([r for r in output if r["is_winner"]], 2017)
    return output
