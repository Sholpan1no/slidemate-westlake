# User guide

[Project overview](../README.md) · [中文](user-guide.zh-CN.md)

## Start

Install with `python -m pip install -e .`, then run `slidemate demo workspace`. Open [http://127.0.0.1:8784/student.html](http://127.0.0.1:8784/student.html). The local student ID and password are both `DEMO2026`. Teacher ID is `202400000`; read its generated password locally from `~/.local/share/slidemate-demo/demo-access.json`. Do not publish that file. A reused data directory preserves edits and accounts. Use `--port` if the port is occupied, `--data-dir` for a new isolated demo. Stop with Ctrl+C.

## Guided practice

Configure the demo provider once with `python -m slidemate configure-provider --config ~/.local/share/slidemate-demo/provider.json`. The key prompt is hidden. The teacher extracts concepts, drafts questions, reviews them and publishes selected questions in Guided practice. Students then use Practice beside the lecture. See [the full workflow](guided-pipeline.md). AI availability and real-model behavior must be checked before presenting.

## Student

For the local 20-lecture research corpus, run `python tools/import_demo_corpus.py --manifest artifacts/plain-llm-list-20261127/manifest.json` from the repository after creating the demo workspace. This verifies the original PDF hashes and imports slides into the private demo database. Repeated imports skip existing lectures; the bundled examples remain available. The manifest and original PDFs must be present locally. Imported slides need instructor-reviewed question banks before guided practice is available.

1. Sign in, search/filter a course, select a lecture. Four courses/seven HTML examples are bundled. Interface EN/中文 does not translate content.
2. Navigate slides, open contents, use notes/highlights or presenter view. Browser annotations remain local and do not modify the source file.
3. Open Xiaoxi. For real campus text inference, explicitly connect your own Private Token and choose an available alias. Never enter campus login passwords. Connecting probes the provider and may consume quota; it does not send your question draft automatically. Send explicitly, or disconnect to delete the in-memory connection.
4. My progress and local discussions represent browser activity, not grades, institutional records or cross-device synchronization. Shared profiles retain records after sign-out.

## Teacher

1. Sign in as the generated teacher. Open Courses, manage an example course or create a new one.
2. Upload a permitted PDF; PPTX additionally requires LibreOffice. Default 40 MiB, at most 200 pages. Processing is synchronous; retry the file on failure. No OCR; image-only PDF text can be empty.
3. Review the Draft, extracted text and rendering. Publish explicitly. Hide/Unpublish removes student access. Scheduled publication takes effect on the next catalog/resource request.
4. Inspect per-slide questions/answers, save notes, flag answers. Unsaved note drafts survive reader loading and slide switches within the open lecture; reload/navigation away can discard unsaved drafts. Default anonymization hides IDs in teacher responses, but question/answer text remains stored in SQLite without automatic expiry.
5. Replacement creates a new Draft and archives the prior version. Deletion removes the lecture, its activity and unshared uploaded versions; unrelated/shared files remain. Back up the private database and `lecture-files/` together before destructive operations. No version restoration UI is provided.

## Practice

The separate `slidemate demo eigen --output /tmp/slidemate-eigen --port 8782` demonstration has five reviewed concepts with uncertain offline assessment. Written attempts unlock staged assistance. It is not model evaluation. The visual Practice action in a vision-enabled standalone operator deck uses a separate stricter two-attempt/revision gate; university mode disables it. Source lecture content remains visible, so assistance gates are not exam access control. See the [research audit](research.md) for paper differences. The optional `slidemate demo determinants --output /tmp/slidemate-determinants --mock --port 8781` flow is scripted. Each output directory must be empty; standalone demos use the local classroom password `local-demo`, separate from workspace accounts. Stop each server with Ctrl+C.

## Add an explanation inside a lecture

1. Open a lecture and select an original slide. Choose **Add explanation** in the reader header. Choose Explain, Simplify, Derive, Example, Diagram or Compare, or type a custom instruction. Optionally specify the learning objective; your account role supplies the audience.
2. Choose an original anchor and Before/After. The insertion indicator names the gap. Connect through **AI connection**, which opens the reader's existing assistant settings. Requests use the server's existing AI mode. Explicitly consent to sending lecture text and notes.
3. Select **Generate one slide**. Generation checks source references and separately reviews the explanation. Errors preserve saved additions and the request. Inspect the one-slide preview and source quotes; **Confirm insertion** is required. Discard leaves the lecture unchanged.
4. Select an AI addition (clearly labeled in the slide and contents) and choose **Edit AI addition**. Edit its title and existing points; expand **Formula and speaker notes** for LaTeX or notes, then **Save changes**. References stay attached; manual edits need review. Expand **Regenerate with AI** for a new structure/example/diagram. A regenerated preview replaces only this addition after confirmation.
5. Expand **Move this addition** to move it before/after any original anchor or order it before another addition in that slot. Delete, undo and redo affect additions only. Saved additions and 20-step history reopen with your account on the same lecture; other accounts do not see them. Original slide IDs/content/order and uploaded files stay unchanged. Existing personal browser edits are separate from these server-saved additions.

Use the existing reader/presenter controls to present the augmented lecture. No standalone studio, whole-deck generator or generated-deck export is provided. The [feature guide](slide-generation.md) explains source limits, changed-source handling and model-verification limits.

## Region questions

In the standalone presentation, select an area before choosing a question. Closing the assistant does not cancel the selection; a real viewport resize does, to avoid stale capture coordinates. A local crop preview is not proof of image understanding. Real image questions require explicitly submitted pixels and a compatible operator provider; university mode is text-only.

## Troubleshooting

- `Address already in use`: choose another port; leave the original demo running.
- AI disconnected: check server campus/VPN connectivity, quota and token; no maintainer-key fallback exists. Do not post tokens or provider response bodies to issues.
- PPTX unavailable: install `soffice` or set `LIBREOFFICE_BIN`, restart; direct PDF upload remains available.
- Empty extracted text: scanned documents have no OCR; text-only AI lacks visual understanding.
- Browser history seems shared across accounts: local records are origin-scoped; use separate browser profiles for isolation.
- Missing Node/browser: install test dependencies with `npm ci` and `npx playwright install chromium`; Node is not needed for normal serving.

On macOS with Python 3.14, if an editable install succeeds but the module cannot be imported, check whether the generated `.pth` file is marked hidden. Python skips such files. Clear that local file flag with `chflags nohidden .venv/lib/python*/site-packages/__editable__*.pth`, or use `python run.py` from the checkout. This changes only the generated environment; never commit it.
