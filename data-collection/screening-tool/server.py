"""Screening tool: serves a page with the screening sample and saves each decision straight into its CSV file.

Run from any folder:  python3 screening-tool/server.py
Then open http://127.0.0.1:8765
"""

import csv
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).parent
DATA_COLLECTION = HERE.parent
# One tab per file: the screening sample, and the sample for validating the search queries (relevant: yes / no)
FILES = {
    "sample": DATA_COLLECTION / "screening.csv",
    "validation": DATA_COLLECTION / "search-queries-validation-sample.csv",
    # RQ1: the included skills, labelled with the CI/CD tasks they assign
    "taxonomy": DATA_COLLECTION.parent / "rq1" / "rq1-taxonomy.csv",
    # RQ2: the diagnosis skills, coded for evidence, its use, instruction level, and Zheng et al. failure category
    "rq2": DATA_COLLECTION.parent / "rq2" / "rq2-build-failure-diagnosis.csv",
    # RQ3: the skills that prescribe workflow changes, coded for the change, its verification, and the criterion for success
    "rq3": DATA_COLLECTION.parent / "rq3" / "rq3-workflow-change.csv",
    # RQ3 supplement: the screening sample of skills with workflow-change evidence, screened like the main sample
    "rq3sup": DATA_COLLECTION.parent / "rq3" / "rq3-suplement-screening.csv",
}
# The columns the page can change in each file
EDITABLE = {
    "sample": [
        "screening_decision",
        "screening_criterion",
        "screening_rationale",
        "screening_notes",
        "screening_quote",
    ],
    "validation": ["relevant", "notes"],
    "taxonomy": ["labels"],
    "rq2": [
        "labels",
        "refined_label",
        "taxonomy",
        "screening_quote",
        "evidence",
        "how_to_use_the_evidence",
        "delegated_files",
        "instruction_level",
        "relation_to_zheng_failure_category",
    ],
    "rq3": [
        "labels",
        "refined_label",
        "taxonomy",
        "screening_quote",
        "workflow_change",
        "verification",
        "success_criterion",
    ],
    "rq3sup": [
        "screening_decision",
        "screening_criterion",
        "screening_rationale",
        "screening_notes",
        "screening_quote",
    ],
}
# The patterns of each search: the fields they search and whether they are a regex or a plain substring
with open(
    DATA_COLLECTION / "search-queries.csv", newline="", encoding="utf-8"
) as queries_file:
    QUERIES = list(csv.DictReader(queries_file))


def read_rows(path, editable):
    """Step 1: read a CSV file as text, so saving keeps every other value exactly as it is."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    # Add the editable columns the file does not have yet, at the end
    fields += [column for column in editable if column not in fields]
    return {"path": path, "fields": fields, "rows": rows}


def write_rows(data):
    """Step 2: write a temporary file, then replace the CSV in one step, so the file is never half written."""
    tmp = data["path"].with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=data["fields"], restval="")
        writer.writeheader()
        writer.writerows(data["rows"])
    os.replace(tmp, data["path"])


def load_contents():
    """Step 3a: read the text of the skills whose CSV has no "content" column (e.g., screening.csv, rq3-suplement-screening.csv) from the extracted skills."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    shas = list({row["file_sha"] for data in DATA.values() for row in data["rows"] if not row.get("content")})
    table = pq.read_table(
        DATA_COLLECTION / "data" / "processed" / "eligible_workflow_skills.parquet",
        columns=["file_sha", "content"],
        # A content can have several copies; keep the copies whose text was fetched
        filters=pc.field("file_sha").isin(shas) & pc.field("content").is_valid(),
    )
    return dict(zip(table["file_sha"].to_pylist(), table["content"].to_pylist()))


def find_terms(skill):
    """Step 3b: for each pattern of the searches that found the skill, list the fields it searches and the text it matched there."""
    terms = []
    for query in QUERIES:
        if query["search_type"] not in skill["identified_by"].split(", "):
            continue
        # Match case-insensitively, as the extraction script does; the workflow path is a plain substring, not a regex
        pattern = re.compile(
            query["query"]
            if query["match_type"] == "regex"
            else re.escape(query["query"]),
            re.IGNORECASE,
        )
        found = {
            m.group(0)
            for field in query["field_searched"].split(", ")
            for m in pattern.finditer(skill.get(field) or "")
        }
        terms.append(
            {
                "field": query["field_searched"],
                "query": query["query"],
                "found": sorted(found),
            }
        )
    return terms


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Step 4: serve the page, and the skills of the chosen tab as JSON (/api/skills?set=sample); each skill's text is its CSV "content" column
        url = urlparse(self.path)
        if url.path == "/":
            self.reply(200, "text/html", (HERE / "index.html").read_bytes())
        elif url.path == "/api/skills":
            data = DATA.get(parse_qs(url.query).get("set", ["sample"])[0])
            if data is None:
                return self.reply(404, "text/plain", b"unknown set")
            # Take each skill's text from its CSV "content" column, or from the extracted skills when the CSV has none
            skills = [dict(row, content=row.get("content") or CONTENTS.get(row["file_sha"], "")) for row in data["rows"]]
            # Add the search terms each skill matched (shown on the validation tab)
            for skill in skills:
                skill["terms"] = find_terms(skill)
            self.reply(
                200,
                "application/json",
                json.dumps({"file": data["path"].name, "skills": skills}).encode(),
            )
        else:
            self.reply(404, "text/plain", b"not found")

    def do_POST(self):
        # Step 5: save one skill's editable fields into the CSV of its tab, finding the row by its position (JSON only, so other web pages cannot post here)
        if (
            self.path != "/api/save"
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.reply(400, "text/plain", b"bad request")
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        data = DATA[body["set"]]
        row = data["rows"][body["i"]]
        row.update(
            {field: body[field] for field in EDITABLE[body["set"]] if field in body}
        )
        write_rows(data)
        self.reply(200, "application/json", b'{"saved": true}')

    def reply(self, status, kind, data):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass  # keep the terminal quiet


if __name__ == "__main__":
    # Files not created yet (e.g., the RQ3 supplement before its notebook runs) are skipped
    DATA = {name: read_rows(path, EDITABLE[name]) for name, path in FILES.items() if path.exists()}
    CONTENTS = load_contents()
    print("Open http://127.0.0.1:8765  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
