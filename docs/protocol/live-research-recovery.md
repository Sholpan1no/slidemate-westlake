# Live research execution and recovery

Generation, preparation, judging, and publication have separate completion gates.
Successful configuration loading does not establish server reachability or complete
coverage. A finalized run with missing candidates is partial.

## Private setup

Run `python tools/setup_research_credentials.py` once in an interactive terminal.
It stores credentials under `~/.config/slidemate/research-credentials.json` with
permissions 600, outside this checkout. The primary judge uses the HPC credential;
the secondary judge has its own gateway credential. Keys are never CLI arguments.

`python tools/research_execution.py COMMAND ...` supplies those values to one
child process. It scopes the proxy bypass to the configured HPC hostname. It does
not change system proxy, VPN, DNS, or certificate settings. Verify both endpoints
before inference: local fake-IP DNS, proxy chains, and campus-only resolution can
make a previously working route fail. HTTP 403 and TLS failures are different
failure classes; a configured key alone does not prove authorization.

## Bounded generation recovery

The generator accepts an inventory, a generation config, and a new output folder:

```sh
python tools/research_execution.py python tools/generate_goal_candidates.py \
  --inventory PRIVATE_INVENTORY.json --config PRIVATE_GENERATION_CONFIG.json \
  --output results/NEW_RUN --run-id NEW_RUN
```

For recovery, supply `--missing-slots MISSING.jsonl`. The ledger requires
`system`, `lecture_id`, `goal_id`, `slot` (`q1` or `q2`), and `item_id` in canonical
`system|lecture|goal|slot` form. Recovery supports SlideMate slots and rejects
duplicate or unknown slots. It never overwrites a previous run directory. Successful
second questions keep q2 when q1 fails; later provider failures preserve earlier
questions. Each goal prints progress, and incomplete generation exits nonzero.

`--repair-evidence` is an explicit supplemental schema-recovery intervention: it
requests one short verbatim textual evidence span rather than symbol-heavy quotes.
It does not modify returned text or weaken the evidence validator. The additional
instruction, its hash, and the generation budget are declared in the manifest.
Disclose the extra intervention and all prior attempts; do not label the combined
set a successful original-budget run. Raw response ledgers are private inputs.

## Freeze observed inputs

```sh
python tools/prepare_research_run.py --inventory PRIVATE_INVENTORY.json \
  --source-run results/ORIGINAL --source-run results/RECOVERY \
  --output results/NEW_FROZEN_BUNDLE
```

This checks source hashes, prompt/provider provenance, inventory revisions and
duplicate identities. Original content, source run IDs, and prior attempts remain
intact. Historical compressed question IDs are projected back to the original
content task index, with each change recorded separately. Acquisitions are bound
to their recorded generation units. Every candidate receives a mapping; automatic
generation-input mappings are explicitly not qualified human review.

All five planned systems remain in coverage. Missing Auto-Slides and NotebookLM
archives are not fabricated or silently removed. The controlled three-system
population has up to 180 candidates, 120 pairs and 480 judge/order assignments.
The original five-system target is up to 240 pairs and 960 assignments. An existing
one-lecture archive does not establish five-lecture coverage.

## Bound judging before a complete run

```sh
python tools/research_execution.py python tools/frozen_preference.py judge \
  results/NEW_FROZEN_BUNDLE/bundle.json results/NEW_FROZEN_BUNDLE/orders.jsonl \
  --config PRIVATE_JUDGE_CONFIG.json --judge primary --max-new-orders 2
```

Resume the same ledger without `--max-new-orders` only after verifying the saved
records and network access. The CLI stops after three consecutive failures by
default (`--stop-after-failures`). Unattempted assignments remain missing. The
executor preserves frozen retry limits, terminal failures and ambiguous-attempt
rules; invocation limits do not authorize replaying failed records. Retain failed
smoke runs separately and declare any later whole-run execution before its calls.

## Analyze and publish

Offline analysis uses the exact frozen bundle and saved order ledger. Incomplete
primary or secondary coverage is not evidence of comparative superiority. Report
generation recovery, missingness, per-lecture counts, order agreement and actual
valid denominators separately. Backend aliases do not establish immutable model
versions. Cost remains unknown unless supported by actual pricing/usage evidence.

Publish only authorized metadata, hashes, code and verified summaries. Do not
publish credentials, source lecture payloads, raw private prompts/responses, or
restricted PDFs. Update the manuscript after the evidence and publication checks;
successful local compilation is not proof of Overleaf synchronization.

## Prospective secondary-model amendment

The configured gateway's authenticated model list excludes `gpt-5.5`; official
SDK requests returned `model_not_found`. After researcher approval, a new frozen
bundle declares `gpt-5.4` before its first judge calls. Inventory, candidates,
mappings and pair IDs remain identical; the original primary bundle and records
are unchanged. `tools/analyze_judge_amendment.py` validates each role against its
own source bundle, rejects population changes, and joins only identical pair IDs.
It preserves both manifest hashes and never rewrites raw execution fingerprints.
Explicit HTTP client identification avoids this gateway's rejection of urllib's
default User-Agent. Server-side rate limits remain actual failed calls, not votes.
