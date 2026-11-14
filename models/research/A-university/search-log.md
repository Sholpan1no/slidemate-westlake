# A — university search log

Pass opened 2026-11-15, Asia/Shanghai. Reuse is explicitly distinguished from fresh source retrieval. No model calls, endpoint probes, credential changes, staff contact, or private-file access.

## Reused evidence

- `C1-campus-catalog-crop`: first inspection 2026-11-14; hash-associated reinspection 2026-11-15. SHA-256 and safe description are reused unchanged from `models/candidates.pilot.yaml`; no image or local path is copied. Source type: `campus_catalog_claim`. Live catalog URL and capture date remain unknown.
- Previous official-documentation investigation is in `models/format-pilot.md`; previous failures are history, not proof of current availability.

## Fresh searches and opened sources

Research in progress; entries below are appended only after inspection.

### Batch A1 — 2026-11-15 (Asia/Shanghai)

Queries: `site:hpc.westlake.edu.cn deepseek API`; `site:westlake.edu.cn "deepseek-flash"`; `site:westlake.edu.cn "高性能计算中心" "大模型"`.

Opened:

- https://facilities.westlake.edu.cn/bmjs/kypt.htm — retrieved 2026-11-15; `campus_catalog_claim`; official university facilities directory. Included as center/site discovery evidence only; cannot resolve the model's snapshot.
- https://hpc.westlake.edu.cn/ — attempted 2026-11-15, retrieval unknown; content source type unknown. Web tool: “URL ... is not accessible via this tool.” Included as an exact documentation blocker; no inference that VPN/authentication is the cause.
- https://hpc.westlake.edu.cn/document/science/soft/more/ai.html — attempted 2026-11-15, retrieval unknown; content source type unknown. Web tool: “URL ... is not accessible via this tool.” Exact known guide route from repository adapter, not a guessed path. No fresh catalog/version/access facts extracted.

Search discovery leads (not yet treated as opened evidence): official university training report https://iscps.westlake.edu.cn/info/1133/2400.htm; official equipment listing https://share.westlake.edu.cn/genee/equipment/1156?cat=2879. Training report may corroborate family-level deployment history, not exact current model IDs. Equipment listing is not model capability evidence. Both need direct inspection before factual extraction.

### Batch A2 — source follow-up, 2026-11-15 (Asia/Shanghai)

- Opened https://iscps.westlake.edu.cn/info/1133/2400.htm — retrieved 2026-11-15; `campus_catalog_claim`. Main article at rendered lines 575–595 was inspected after navigation-heavy extraction. Article date: 2026-04-22. Included as family-level institutional-use history: school-deployed GLM, MiniMax, and Gemma are mentioned in an OpenCode training report. No exact versions, API aliases, pricing, quotas, or current access are established by this article.
- Opened https://share.westlake.edu.cn/genee/equipment/1156?cat=2879 — attempted 2026-11-15; retrieval unknown, content source type unknown. Fetch failed “Cache miss.” No facts extracted from the search snippet; excluded from candidate evidence because an equipment listing does not identify a served model revision.
- Inspected `hpc` link on https://facilities.westlake.edu.cn/bmjs/kypt.htm — retrieved 2026-11-15; `campus_catalog_claim`; official link points to https://hpc.westlake.edu.cn/. Following the link produced “Failed to fetch ... (502) Bad Gateway.” This supplements the direct-open inaccessible-tool failure in A1; it is not a successful retrieval of the catalog.

## Contradictions and unresolved questions

No directly inspected source contradicts C1's alias or modality wording. Absence of a readable live catalog prevents confirming whether it remains current. The training report is older family-level institutional history and cannot corroborate C1's exact version. The equipment search result is not extracted evidence. OpenAI/Claude labels in C1 remain API-format labels, not publisher lineage.

Questions: What original live catalog URL produced C1? What exact served revision, update/pinning policy and response metadata apply? Which account/network permissions are needed? What quotas, concurrency limits, prices and retention/training/submission terms apply? No answer is inferred from publisher documentation or another university's service.

## Bounded stopping note

Stopped after three targeted queries, five distinct URL attempts (two successful public sources and three failed documentation/equipment routes), plus the official HPC link follow-up. More repeated fetches in this environment would not establish model identity or access. This is a bounded documentation pass, not an exhaustive search or a source-based selection decision. Coordinator owns validation and any later resumption.
