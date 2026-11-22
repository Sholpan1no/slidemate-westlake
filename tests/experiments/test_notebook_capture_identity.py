import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location('capture_inventory',Path(__file__).parents[2]/'tools/inventory_notebooklm_captures.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_visible_counter_takes_precedence_over_mislabeled_filename():
    result=module.identify_capture('q01-ml.png','Neural Networks Quiz\n2/15\nWhich question?')
    assert result['ordinal']==2
    assert result['counter_filename_conflict']


def test_supplement_without_visible_counter_is_explicitly_unverified():
    result=module.identify_capture('q01-corrected_ml.png','Question text and answer')
    assert result['ordinal']==1
    assert result['identity_basis']=='filename_requires_review'
    assert result['visible_counter'] is None
