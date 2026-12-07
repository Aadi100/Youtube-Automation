"""One-time cleanup: delete the saved data of the removed "Find ideas" (clipping research) page.

It drops two collections, research_runs and research_leads. Nothing else is touched: no videos, no members, no keys, and not the
research of Fill with AI or of Faceless channels (those keep nothing in these collections).

    python deploy/drop_research_data.py          shows what would be deleted and changes nothing
    python deploy/drop_research_data.py --yes    deletes it (this cannot be undone)

Run it from the studio folder, with the studio's own Python (the same one that runs the worker), on the server.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.base import connect                      # noqa: E402  (the path above has to be set first)

COLLECTIONS = ("research_runs", "research_leads")        # fixed names: nothing typed by a person ever reaches this list


def main() -> int:
    go = "--yes" in sys.argv[1:]
    db = connect()
    names = set(db.list_collection_names())
    found = {c: db[c].estimated_document_count() for c in COLLECTIONS if c in names}
    if not found:
        print("Nothing to delete: the research collections do not exist.")
        return 0
    for c, n in found.items():
        print(f"  {c}: {n} document{'s' if n != 1 else ''}")
    if not go:
        print("Nothing was changed. Add --yes to delete them for good.")
        return 0
    for c in found:
        db.drop_collection(c)
        print(f"Deleted {c}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
