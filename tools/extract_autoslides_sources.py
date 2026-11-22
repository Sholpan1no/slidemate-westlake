#!/usr/bin/env python3
"""Run the verified upstream Auto-Slides PDF extraction stage with local weights.

This produces preprocessing evidence, not final slides or a completed baseline.
No model/provider network calls are allowed during extraction.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--upstream-package', type=Path, required=True)
    ap.add_argument('--lecture-package', type=Path, required=True)
    ap.add_argument('--model-verification', type=Path, required=True)
    ap.add_argument('--auxiliary-verification', type=Path)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--recognition-batch-size', type=int, default=1, help='Memory-bounded Marker OCR batch; no model or token-limit change')
    args = ap.parse_args()
    if args.recognition_batch_size < 1:
        raise SystemExit('recognition batch size must be positive')
    package = args.upstream_package.resolve()
    lecture = args.lecture_package.resolve()
    out = args.output.resolve()
    if out.exists():
        raise SystemExit('Output exists; preserve it and use a new directory')
    from research_provenance import published_source
    provenance = published_source(Path(__file__).resolve().parents[1])
    sys.path.insert(0, str(package))
    sys.dont_write_bytecode = True
    from plan_run import verify_source
    verify_source()
    source = json.loads((lecture/'source-manifest.json').read_text())
    pdf = Path(source['source_path'])
    if sha(pdf) != source['sha256']:
        raise SystemExit('Lecture PDF hash mismatch')
    weights = json.loads(args.model_verification.read_text())
    if weights.get('status') != 'verified':
        raise SystemExit('Verified local checkpoint manifest required')
    models = Path(weights['model_directory'])
    for entry in weights['files']:
        if sha(models/entry['path']) != entry['sha256']:
            raise SystemExit('Local checkpoint hash mismatch')
    if args.auxiliary_verification:
        assets = json.loads(args.auxiliary_verification.read_text())
        for entry in assets['assets']:
            if sha(Path(entry['path'])) != entry['sha256']:
                raise SystemExit('Auxiliary runtime asset hash mismatch')
    out.mkdir(parents=True, mode=0o700)
    work = out/'working';work.mkdir()
    (work/'models').symlink_to(models.resolve(), target_is_directory=True)
    manifest = {'status':'running','stage':'official_upstream_pdf_extraction_only',
                'lecture_id':lecture.name,'source_pdf_sha256':source['sha256'],
                'source_manifest_sha256':sha(package/'source-evidence/source-manifest.json'),
                'model_verification_sha256':sha(args.model_verification),
                'started_at_utc':datetime.now(timezone.utc).isoformat(),
                'upstream_source_modified':False,'provider_calls':0,
                'final_slides_generated':False,'baseline_questions_generated':False,
                'code_provenance':provenance, 'torch_device':os.environ.get('TORCH_DEVICE', 'auto')}
    if args.auxiliary_verification:
        manifest['auxiliary_assets_sha256'] = sha(args.auxiliary_verification)
    def save():
        (out/'extraction-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    manifest['recognition_batch_size'] = args.recognition_batch_size
    save()
    os.environ['RECOGNITION_BATCH_SIZE'] = str(args.recognition_batch_size)
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.chdir(work)
    sys.path.insert(0, str(package/'source'))
    try:
        with (out/'extraction.log').open('w') as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            print('Importing verified upstream extractor', flush=True)
            from modules import lightweight_extractor
            # Marker passes an explicit batch size to Surya, overriding its
            # environment setting. Configure Marker itself before construction.
            from functools import partial
            lightweight_extractor.PdfConverter = partial(lightweight_extractor.PdfConverter,
                config={'recognition_batch_size': args.recognition_batch_size,
                        'layout_batch_size': 1, 'detection_batch_size': 1,
                        'ocr_error_batch_size': 1, 'equation_batch_size': 1})
            manifest['marker_config'] = {'recognition_batch_size':args.recognition_batch_size,
                'layout_batch_size':1,'detection_batch_size':1,'ocr_error_batch_size':1,'equation_batch_size':1}
            save()
            from recording_transport import install_network_guard
            install_network_guard()
            print('Starting local extraction with network disabled', flush=True)
            content, raw_path, image_dir = lightweight_extractor.extract_lightweight_content(str(pdf), output_dir=str(work/'output'))
            if not isinstance(content, dict) or not content.get('full_text', '').strip():
                raise RuntimeError('Upstream extraction returned no content; inspect extraction.log')
            result = {'content':content,'raw_content_path':raw_path,'image_directory':image_dir}
            (out/'extraction-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        manifest['status'] = 'extracted_pending_upstream_slide_generation'
        manifest['output_sha256'] = {str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and p.name!='extraction-manifest.json'}
    except Exception as exc:
        manifest.update(status='failed',error_type=type(exc).__name__)
        (out/'failure-traceback.txt').write_text(traceback.format_exc())
    finally:
        manifest['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        save()
    print(json.dumps({k:manifest[k] for k in ('status','stage','lecture_id','provider_calls')}))
    return 0 if manifest['status'].startswith('extracted') else 1


if __name__ == '__main__':
    raise SystemExit(main())
