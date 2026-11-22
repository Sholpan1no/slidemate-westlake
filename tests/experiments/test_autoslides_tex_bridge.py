import importlib.util
from pathlib import Path

import pytest

spec=importlib.util.spec_from_file_location('autoslides_tex_bridge',Path(__file__).parents[2]/'tools/autoslides_tex_bridge.py')
bridge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def test_mixed_native_frames_preserve_order_and_literal_bodies():
    source=r'\frame{\titlepage}'+'\n'+r'\frame{\frametitle{Outline}\tableofcontents}'+'\n'+r'\begin{frame}[t]{Example}Text $x_{1}$\end{frame}'
    rows=bridge.extract_frames(source)
    assert [r['page'] for r in rows]==[1,2,3]
    assert rows[0]['text']==r'\titlepage'
    assert rows[1]['title']=='Outline'
    assert rows[2]=={'page':3,'title':'Example','text':r'Text $x_{1}$'}


def test_comments_do_not_change_offsets_or_create_fake_frames():
    source='% '+r'\frame{not real}'+'\n'+r'\begin{frame}Keep \{literal\} braces\end{frame}'
    assert bridge.extract_frames(source)[0]['text']==r'Keep \{literal\} braces'


@pytest.mark.parametrize('source',[r'\input{external}',r'\frame{\frame{nested}}',r'\begin{frame}oops',r'\frame<2>{overlay}'])
def test_unsafe_or_ambiguous_forms_are_rejected(source):
    with pytest.raises(ValueError):bridge.extract_frames(source)
