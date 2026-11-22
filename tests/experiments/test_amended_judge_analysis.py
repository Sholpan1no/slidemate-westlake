import copy
import json
from pathlib import Path

import pytest

from slidemate.experiments.amended_judge_analysis import analyze_amended_judges
from slidemate.experiments.frozen_judging import execute
from slidemate.experiments.pairing import freeze,digest


def population():
    old=json.loads((Path(__file__).parents[1]/'fixtures/frozen_preference/bundle.json').read_text())
    protocol=copy.deepcopy(old['protocol']);protocol['judges']['secondary']='replacement-secondary'
    new=freeze(old['inventory'],old['candidates'],old['mappings'],protocol)
    return old,new


def test_join_keeps_original_records_and_uses_identical_pairs(tmp_path):
    old,new=population()
    call=lambda *args:{'preferred':'tie','rationale':'Synthetic fixture'}
    primary=execute(old,old['protocol']['judges'],tmp_path/'p.jsonl',call,selected_judges=['primary'])
    secondary=execute(new,new['protocol']['judges'],tmp_path/'s.jsonl',call,selected_judges=['secondary'])
    before=copy.deepcopy((primary,secondary))
    report=analyze_amended_judges(old,primary,new,secondary)
    assert (primary,secondary)==before
    assert report['records_rewritten'] is False
    assert report['agreement']['shared_n']==len(old['pairs'])
    assert report['agreement']['agreement']==1
    assert report['source_records']['primary'][0]['manifest_hash']==old['manifest_hash']
    assert report['source_records']['secondary'][0]['manifest_hash']==new['manifest_hash']


def test_changed_population_cannot_be_joined():
    old,new=population()
    candidates=copy.deepcopy(new['candidates']);candidates[0]['content']['question']+=' altered'
    candidates[0]['content_hash']=digest(candidates[0]['content'])
    changed=freeze(new['inventory'],candidates,new['mappings'],new['protocol'])
    with pytest.raises(ValueError,match='population differs'):
        analyze_amended_judges(old,[],changed,[])


def test_wrong_role_or_primary_change_is_rejected(tmp_path):
    old,new=population()
    record=execute(old,old['protocol']['judges'],tmp_path/'p.jsonl',lambda *a:{'preferred':'tie','rationale':'synthetic'},selected_judges=['primary'],max_new_orders=1)
    with pytest.raises(ValueError,match='secondary ledger'):
        analyze_amended_judges(old,[],new,record)
    protocol=copy.deepcopy(new['protocol']);protocol['judges']['primary']='different-primary'
    changed=freeze(new['inventory'],new['candidates'],new['mappings'],protocol)
    with pytest.raises(ValueError,match='Only the secondary'):
        analyze_amended_judges(old,[],changed,[])


def test_cli_hashes_the_bytes_actually_analyzed_when_source_ledger_grows(tmp_path,monkeypatch):
    import hashlib
    import importlib.util
    import sys
    old,new=population()
    call=lambda *args:{'preferred':'tie','rationale':'Synthetic fixture'}
    primary=tmp_path/'p.jsonl';secondary=tmp_path/'s.jsonl'
    execute(old,old['protocol']['judges'],primary,call,selected_judges=['primary'],max_new_orders=1)
    execute(new,new['protocol']['judges'],secondary,call,selected_judges=['secondary'],max_new_orders=1)
    p_bundle=tmp_path/'p.json';p_bundle.write_text(json.dumps(old))
    s_bundle=tmp_path/'s.json';s_bundle.write_text(json.dumps(new))
    before=secondary.read_bytes()
    path=Path(__file__).parents[2]/'tools/analyze_judge_amendment.py'
    spec=importlib.util.spec_from_file_location('amendment_cli',path)
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    original=cli.analyze_amended_judges
    def growing(*args):
        result=original(*args)
        secondary.write_bytes(before+before)
        return result
    monkeypatch.setattr(cli,'analyze_amended_judges',growing)
    output=tmp_path/'report.json'
    monkeypatch.setattr(sys,'argv',[str(path),'--primary-bundle',str(p_bundle),'--primary-records',str(primary),
                                   '--secondary-bundle',str(s_bundle),'--secondary-records',str(secondary),'--output',str(output)])
    cli.main()
    report=json.loads(output.read_text())
    assert report['input_sha256']['secondary_records']==hashlib.sha256(before).hexdigest()
    assert (tmp_path/'report.inputs/secondary_records.jsonl').read_bytes()==before
    assert secondary.read_bytes()!=before
