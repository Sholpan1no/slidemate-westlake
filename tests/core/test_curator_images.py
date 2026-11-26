from dataclasses import replace
import json
import unittest
from slidemate.core.agents import curator, questioner, critic
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import Deck, Slide, ImageRef
from .support import CURATOR_OK, task

class CuratorImageInputTests(unittest.TestCase):
    def test_explicit_visual_profile_sends_every_ordered_page_to_curator(self):
        slides=tuple(Slide(i,'page','sends its perpendicular direction to zero',image=ImageRef.from_bytes(bytes([i]),'image/png')) for i in range(1,5))
        deck=Deck('d','r','Test deck','en',slides=slides)
        default=curator.build_request(deck,AuthoringPolicy(),prompts=DEFAULT_PROMPTS)
        self.assertFalse(default.has_images())
        visual=curator.build_request(deck,AuthoringPolicy(use_images=True,max_images=200),prompts=DEFAULT_PROMPTS)
        self.assertEqual(visual.image_shas(),[s.image.sha256 for s in slides])
        self.assertEqual([s['page'] for s in json.loads(visual.messages[0].text)['slides']],[1,2,3,4])

if __name__=='__main__':unittest.main()
