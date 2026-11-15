# Reproducing research checks

Install `python -m pip install -e '.[models,test]'` once. All commands below then
run offline; neither source URLs nor private artifacts are opened.

```sh
python scripts/validate_research.py --as-of 2026-11-15
python scripts/validate_candidates.py models/research/A-university/candidates.yaml --as-of 2026-11-15 --strict --format json
python scripts/validate_candidates.py models/research/B-publishers/candidates.yaml --as-of 2026-11-15 --strict --format json
python -m pytest tests/models -q
python tools/check_release.py
git diff --check
```

The research CLI prints a deterministic JSON object and exits 0 on success,
1 for invalid/unreadable input, or argparse's 2 for invalid CLI arguments.
`--root` changes the research input directory; schema definitions still come
from this checkout. `--as-of` is an explicit inclusive date cutoff; omitting it
checks calendar syntax without consulting the system clock. All structured
`*_date`/`*_on` dates in C/D and the map receive this cutoff, including known
leaderboard/execution dates. Unknown run dates remain unknown. Publication dates
embedded in historical prose are preserved and require human interpretation.

Coverage: A/B full candidate validation (warnings fail); strict duplicate-key
YAML loading; globally unique A–D record IDs; C method/B references; C provenance
and scope/match enums; required D provenance and paper references; pinned URL
path/commit/hash syntax and dates; map relationship enums, unique link IDs,
source references, and complete record coverage through links or unmatched.
Provenance uses the existing v2 envelope definitions and shared URL/date/private
metadata checks. D record-level metadata is projected into an evidence envelope
for validation only; source files and the candidate schema are not redesigned.
CI runs the CLI and `tests/models` on Python 3.10, 3.12 and 3.14.

The map's four identity relationships are `exact-version`, `tentative-label`,
`different-version`, and `family-only`. No exact-version deployment link is
currently confirmed. Grouped links are scoped evidence context, not equivalence
classes. A-U1/A-U2 prose-only discovery records and unmatched submodel labels
are retained in `contextual_unmatched_notes`; automated coverage applies to the
structured A–D record IDs, not every named model embedded in prose or role lists.
`paper_ref` is an author-source association, never proof of model/run identity.

These checks establish structure and references, not factual support, authenticity,
statistical independence, access or model suitability. They do not download pinned
files, verify their public hashes, authenticate private contents, or establish
that a pin matches an earlier retrieval or published experiment. The manual
pin inspection is recorded separately in D. Arbitrary nonempty prose can pass
structural checks; focused tests demonstrate this boundary.

`validation-results.json` is preserved as the historical first-pass check record.
Its one-off C/D checks should be reproduced using the maintained CLI above, not
interpreted as a new factual audit or evidence that every record was reopened.
