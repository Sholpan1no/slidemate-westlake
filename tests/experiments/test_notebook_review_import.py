import copy
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('notebook_review', Path(__file__).parents[2]/'tools/import_notebooklm_review.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReviewImportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.capture = Path(self.directory.name)/'capture.png'
        self.ocr = Path(self.directory.name)/'ocr.json'
        self.capture.write_bytes(b'fixture pixels')
        self.ocr.write_bytes(b'fixture OCR')
        self.sha = hashlib.sha256(self.capture.read_bytes()).hexdigest()
        self.evidence = {'evidence':[{'capture_path':str(self.capture),'sha256':self.sha,
            'ocr_path':str(self.ocr),'ocr_sha256':hashlib.sha256(self.ocr.read_bytes()).hexdigest()}]}
        self.review = {'visual_reviewed':True,'reviewer':'agent','evidence_sha256':[self.sha],
            'kind':'open','question':'Explain this.','reference_answer':None,'reference_origin':'missing_product_reference'}

    def test_absent_product_answer_is_preserved(self):
        module.validate_review(self.review,self.evidence)
        self.assertIsNone(self.review['reference_answer'])

    def test_user_answer_cannot_become_reference(self):
        self.review.update(reference_answer='A user answer',reference_origin='user_answer')
        with self.assertRaisesRegex(ValueError,'User answers'):
            module.validate_review(self.review,self.evidence)

    def test_changed_pixels_reject_old_review(self):
        self.capture.write_bytes(b'changed pixels')
        with self.assertRaisesRegex(ValueError,'Capture changed'):
            module.validate_review(self.review,self.evidence)

    def test_multiselect_reference_must_include_every_product_correct_option(self):
        self.review.update(kind='multiple_select',options=[{'id':'1','text':'First','correct':True},
            {'id':'2','text':'Second','correct':True}],reference_answer='First',reference_origin='marked_correct_options')
        with self.assertRaisesRegex(ValueError,'preserve product'):
            module.validate_review(self.review,self.evidence)
        self.review['reference_answer']='First\nSecond'
        module.validate_review(self.review,self.evidence)


if __name__ == '__main__':
    unittest.main()
