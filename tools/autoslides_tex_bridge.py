"""Literal Beamer frame extraction; never execute TEX or invent expanded content."""
import re


def active_text(text):
    return re.sub(r'(?<!\\)%[^\n]*',lambda m:' '*len(m.group()),text)


def balanced(text,start,opening='{',closing='}'):
    if start>=len(text) or text[start]!=opening:
        raise ValueError('Expected balanced group')
    depth=0
    for pos in range(start,len(text)):
        preceding=len(text[:pos])-len(text[:pos].rstrip('\\'))
        if preceding%2:
            continue
        if text[pos]==opening:
            depth+=1
        elif text[pos]==closing:
            depth-=1
            if depth==0:
                return text[start+1:pos],pos+1
    raise ValueError('Unbalanced TEX group')


def extract_frames(tex):
    active=active_text(tex)
    if re.search(r'\\(?:input|include)\s*\{',active):
        raise ValueError('External TEX inputs require explicit review')
    if any(command in active for command in ('\\newcommand','\\def','\\againframe')):
        raise ValueError('User macros or replayed frames require explicit review')
    tokens=list(re.finditer(r'\\(?:(begin|end)\s*\{frame\}|frame(?![A-Za-z]))',active))
    rows=[];index=0
    while index<len(tokens):
        token=tokens[index]
        if token.group(1)=='end':
            raise ValueError('Unbalanced frame environment')
        cursor=token.end()
        while cursor<len(active) and active[cursor].isspace():cursor+=1
        if cursor<len(active) and active[cursor]=='<':
            raise ValueError('Frame overlays require explicit review')
        if cursor<len(active) and active[cursor]=='[':
            _,cursor=balanced(active,cursor,'[',']')
        while cursor<len(active) and active[cursor].isspace():cursor+=1
        title=''
        if token.group(1)=='begin':
            if index+1>=len(tokens) or tokens[index+1].group(1)!='end':
                raise ValueError('Nested or unbalanced frame environments')
            end=tokens[index+1].start()
            if cursor<end and active[cursor]=='{':
                _,after=balanced(active,cursor)
                title=tex[cursor+1:after-1];cursor=after
            body=tex[cursor:end].strip();index+=2
        else:
            if cursor>=len(active) or active[cursor]!='{':
                raise ValueError('Shorthand frame body is not a balanced group')
            _,after=balanced(active,cursor)
            if index+1<len(tokens) and tokens[index+1].start()<after:
                raise ValueError('Nested shorthand frame')
            body=tex[cursor+1:after-1].strip();index+=1
        if not body:
            raise ValueError('Empty frame')
        match=re.search(r'\\frametitle\s*\{',active_text(body))
        if match:
            explicit,_=balanced(body,match.end()-1)
            if title and explicit!=title:
                raise ValueError('Conflicting frame titles')
            title=explicit
        rows.append({'page':len(rows)+1,'title':title,'text':body})
    if not rows:
        raise ValueError('No supported frame bodies')
    return rows
