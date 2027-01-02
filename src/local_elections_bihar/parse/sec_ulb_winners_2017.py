"""Read the SEC's 2017 municipal winner grid, with the notified reservation."""

from bs4 import BeautifulSoup

from local_elections_bihar.common.municipal import (
    reservation,
    roster,
    row,
    validate_winners,
)


def rows(raw, roster_path):
    reservations, output, conflicts = roster(roster_path), [], []
    for page in range(1, 5):
        path = raw / f"winners_2017_page{page}.html"
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        for tr in soup.select("#gvWard tr"):
            cells = tr.find_all("td", recursive=False)
            if len(cells) != 13:
                continue
            c = [cell.get_text(" ", strip=True) for cell in cells]
            r = row(2017, c[1], c[3], c[5], path, int(c[0]), c)
            notified = reservations[r["ward_id"]]
            category, female = reservation(c[2])
            adopted = (
                notified["reservation_category"],
                notified["is_women_reserved"] == "1",
            )
            if (category, female) != adopted:
                conflicts.append(
                    {
                        "year": 2017,
                        "ward_id": r["ward_id"],
                        "field": "ward_reservation",
                        "winner_grid": c[2],
                        "adopted_category": adopted[0],
                        "adopted_women_reserved": adopted[1],
                        "basis": "signed_reservation_notification",
                        "pdf_page": int(notified["source_pdf_page"]),
                        "pdf_row": int(notified["source_row"]),
                    }
                )
            r.update(
                relative_name=c[4],
                age_reported=int(c[6]),
                age_reference="2017_source_record",
                education_reported=c[8],
                candidate_category=c[7],
                is_winner=True,
                position=1,
                reservation_category=adopted[0],
                is_women_reserved=adopted[1],
                reservation_source_raw=c[2],
                reservation_basis="signed_2017_pdf_transcription",
                source_kind="official_2017_winner_grid",
            )
            output.append(r)
    validate_winners(output, 2017)
    return output, conflicts
