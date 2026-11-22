#!/usr/bin/env python3
"""Execute pinned Auto-Slides using its verified, unchanged local extraction output.

The original preparation package and extraction are immutable. A new operational
package declares the lecture, shared decoding settings and exact cache reuse.
Native enhancement, planning, verification, repair and final-TEX stages still run.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from slidemate.experiments.config import ExperimentConfig


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def normalize_sdk_token_limit(body):
    """Normalize the SDK's renamed field; the recorder still applies its cap."""
    data = json.loads(body)
    if 'max_completion_tokens' not in data:
        return body, False
    if 'max_tokens' in data and data['max_tokens'] != data['max_completion_tokens']:
        raise ValueError('Conflicting SDK token-limit fields')
    data['max_tokens'] = data.pop('max_completion_tokens')
    return json.dumps(data,ensure_ascii=False).encode(), True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--upstream-package',type=Path,required=True)
    ap.add_argument('--lecture-package',type=Path,required=True)
    ap.add_argument('--extraction',type=Path,required=True)
    ap.add_argument('--model-verification',type=Path,required=True)
    ap.add_argument('--generation-config',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--execute',action='store_true')
    args = ap.parse_args()
    if not args.execute:
        raise SystemExit('Live native stages require --execute')
    token = os.environ.get('SLIDEMATE_API_KEY')
    if not token:
        raise SystemExit('Private HPC credential is missing')
    source = args.upstream_package.resolve()
    extraction = args.extraction.resolve()
    out = args.output.resolve()
    if out.exists():
        raise SystemExit('Output already exists; do not overwrite an acquisition')
    from research_provenance import published_source
    provenance = published_source(ROOT)
    if not args.run_id.replace('-','').replace('_','').isalnum():
        raise SystemExit('Use a simple run ID')
    lecture = json.loads((args.lecture_package/'source-manifest.json').read_text())
    source_pdf = Path(lecture['source_path'])
    cached_manifest = json.loads((extraction/'extraction-manifest.json').read_text())
    if cached_manifest['status']!='extracted_pending_upstream_slide_generation' or cached_manifest['source_pdf_sha256']!=lecture['sha256'] or sha(source_pdf)!=lecture['sha256']:
        raise SystemExit('Extraction/lecture identity mismatch')
    for relative,expected in cached_manifest['output_sha256'].items():
        if sha(extraction/relative)!=expected:
            raise SystemExit('Extraction cache changed')
    cached = json.loads((extraction/'extraction-result.json').read_text())
    images = Path(cached['image_directory'])
    if images.is_absolute() or '..' in images.parts or images.parts[:2]!=('output','images'):
        raise SystemExit('Unexpected native image path')
    models = json.loads(args.model_verification.read_text())
    if models.get('status')!='verified':
        raise SystemExit('Verified model manifest required')
    config = ExperimentConfig.from_file(args.generation_config,env=os.environ)
    params = config.generation_params().to_dict()
    shared = {k:params[k] for k in ('temperature','top_p','seed','max_tokens') if params[k] is not None}
    shutil.copytree(source,out,ignore=shutil.ignore_patterns('manual-runs','__pycache__','*.pyc'))
    cfg_path = out/'config.json'
    cfg_path.chmod(0o600)
    cfg = json.loads(cfg_path.read_text())
    cfg['input'].update(pdf_path=str(source_pdf),sha256=lecture['sha256'],pages=lecture['pages'],language=lecture['language'])
    cfg['upstream']['operational_transport_override'] = {'shared_generation_params':shared,'native_prompts_unchanged':True,'transport_attempts':1}
    cfg_path.write_text(json.dumps(cfg,indent=2)+'\n')
    package_manifest_path = out/'manifest.json'
    package_manifest_path.chmod(0o600)
    package_manifest = json.loads(package_manifest_path.read_text())
    package_manifest['files']['config.json'] = sha(cfg_path)
    package_manifest['status'] = 'adapted_lecture_and_shared_decoding_declared_before_execution'
    package_manifest_path.write_text(json.dumps(package_manifest,indent=2)+'\n')
    declaration = {'status':'declared_before_execution','utc':datetime.now(timezone.utc).isoformat(),
                   'lecture_id':args.lecture_package.name,'input_pdf_sha256':lecture['sha256'],
                   'native_source_commit':cfg['upstream_commit'],'native_source_patch':None,
                   'operational_helper_sha256':sha(Path(__file__)), 'code_provenance':provenance,
                   'extraction_manifest_sha256':sha(extraction/'extraction-manifest.json'),
                   'cache_policy':'reuse unchanged official extraction and byte-identical image files for the same PDF; all native model stages remain',
                   'effective_generation_params':shared,'provider_call_cap':20,'provider_transport_attempts':1,
                   'raw_acquisition_directory':f'manual-runs/{args.run_id}',
                   'resume':'forbidden; retain failures and inspect before any new acquisition'}
    declaration['sdk_transport_normalization'] = 'max_completion_tokens -> max_tokens, before applying the declared wire cap; raw SDK bodies retained in a private side ledger'
    (out/'execution-declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
    sys.path.insert(0,str(out))
    import run_manual as native
    import recording_transport
    recording_transport.PARAMS.update(shared)
    OriginalRecorder = native.Recorder

    class SDKCompatibleRecorder(OriginalRecorder):
        def submit(self, url, body, stage):
            normalized, changed = normalize_sdk_token_limit(body)
            if changed:
                entry = {'stage':stage,'original_sdk_body':json.loads(body),
                         'original_sdk_sha256':hashlib.sha256(body).hexdigest(),
                         'normalized_sdk_sha256':hashlib.sha256(normalized).hexdigest()}
                if recording_transport.contains_credential(entry,self.token):
                    raise ValueError('Credential in SDK payload; refusing persistence')
                with (self.directory/'sdk-token-normalization.private.jsonl').open('a') as stream:
                    stream.write(json.dumps(entry,ensure_ascii=False)+'\n')
            return super().submit(url,normalized,stage)

    native.Recorder = SDKCompatibleRecorder
    native.getpass.getpass = lambda prompt='': token
    original_copy = native.build_working_copy

    def with_images(destination):
        hashes = original_copy(destination)
        shutil.copytree(extraction/'working'/images,destination/images)
        return hashes

    native.build_working_copy = with_images
    sys.path.insert(0,str(out/'source'))
    from modules import lightweight_extractor

    def unchanged_extraction(pdf_path,output_dir='output',cleanup_temp=False):
        if Path(pdf_path).resolve()!=source_pdf.resolve() or cleanup_temp:
            raise ValueError('Unexpected extraction cache request')
        return copy.deepcopy(cached['content']),cached['raw_content_path'],cached['image_directory']

    lightweight_extractor.extract_lightweight_content = unchanged_extraction
    success = native.execute(SimpleNamespace(models_dir=Path(models['model_directory']),run_id=args.run_id))
    print(json.dumps({'status':'completed' if success else 'failed','lecture_id':args.lecture_package.name,'output':str(out)}))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
