"""Deterministic mathematical witnesses for authoring; never a prose truth oracle.

A failed witness rejects a draft. Absence of a detected defect is *unverified*,
not proof of mathematical correctness. Certificates are checked independently but
must be matched to the complete question by a separate reviewer. No task IDs or
frozen answers are used by these runtime checks. SymPy is an optional research
extra; absence is explicitly reported, never treated as a successful proof.
"""
from __future__ import annotations

import ast
from dataclasses import asdict, is_dataclass
import re
from typing import Any


def _sympy():
    try:
        import sympy
        return sympy
    except ImportError:
        return None


def _task_dict(task):
    if isinstance(task, dict):
        return task
    if is_dataclass(task):
        return asdict(task)
    if hasattr(task, 'model_dump'):
        return task.model_dump()
    raise TypeError('task must be a dict or dataclass')


def _expression(text, symbols, sp):
    """Tiny AST whitelist, not sympify/eval on model-supplied strings."""
    if not isinstance(text, str) or len(text) > 1000:
        raise ValueError('expression must be a string of at most 1000 characters')
    tree = ast.parse(text, mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 150:
        raise ValueError('expression exceeds complexity limit')
    funcs = {'sin': sp.sin, 'cos': sp.cos, 'sqrt': sp.sqrt, 'exp': sp.exp,
             'log': sp.log, 'abs': sp.Abs}
    def visit(n):
        if isinstance(n, ast.Expression): return visit(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            if abs(n.value) > 1e100: raise ValueError('constant too large')
            return sp.Rational(str(n.value))
        if isinstance(n, ast.Name):
            if n.id == 'pi': return sp.pi
            if n.id not in symbols: raise ValueError(f'undeclared symbol {n.id}')
            return symbols[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -visit(n.operand) if isinstance(n.op, ast.USub) else visit(n.operand)
        if isinstance(n, ast.BinOp):
            a,b = visit(n.left),visit(n.right)
            if isinstance(n.op, ast.Add): return a+b
            if isinstance(n.op, ast.Sub): return a-b
            if isinstance(n.op, ast.Mult): return a*b
            if isinstance(n.op, ast.Div):
                if b == 0: raise ValueError('division by zero')
                return a/b
            if isinstance(n.op, ast.Pow):
                if b.is_number and abs(b)>20: raise ValueError('exponent too large')
                return a**b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in funcs and len(n.args)==1 and not n.keywords:
            return funcs[n.func.id](visit(n.args[0]))
        raise ValueError('unsupported expression syntax')
    return visit(tree)


def check_math_certificate(certificate: dict[str, Any]) -> dict[str, Any]:
    """Check explicit equalities, derivatives, numeric results, and dimensions.

    symbols: {name: {real: true, positive: true, ...}}; claims list:
    {kind: equality, lhs, rhs}; {kind: derivative, expression, variable, result};
    {kind: numeric, expression, result, tolerance};
    {kind: dimensions, actual: [M,L,t,T], expected: [M,L,t,T]}.
    Each claim needs source_field and source_text, for a caller to bind to a draft.
    A certificate alone cannot establish completeness or correct transcription.
    """
    sp = _sympy()
    if sp is None:
        return {'passed':False, 'status':'unverified', 'checks':[], 'failures':[], 'limitations':['SymPy unavailable; install slidemate-westlake[math].']}
    checks=[];failures=[]
    try:
        raw_symbols=certificate.get('symbols',{})
        if len(raw_symbols)>40: raise ValueError('too many symbols')
        symbols={}
        for name,assumptions in raw_symbols.items():
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',name) or name in {'pi','sin','cos','sqrt','exp','log','abs'}:
                raise ValueError('invalid or reserved symbol name')
            if not isinstance(assumptions,dict) or set(assumptions)-{'real','positive','nonzero','integer','nonnegative'} or any(not isinstance(v,bool) for v in assumptions.values()):
                raise ValueError('unsupported symbol assumptions')
            symbols[name]=sp.Symbol(name,**assumptions)
        claims=certificate.get('claims',[])
        if not claims or len(claims)>50: raise ValueError('certificate needs 1–50 claims')
        for index,claim in enumerate(claims):
            kind=claim.get('kind');passed=False;witness='';substantive=False
            if not claim.get('source_field') or not claim.get('source_text'):
                raise ValueError('every claim needs source_field and source_text')
            expr=lambda t:_expression(t,symbols,sp)
            if kind=='equality':
                residual=sp.simplify(expr(claim['lhs'])-expr(claim['rhs']))
                passed=residual==0;witness=f'lhs-rhs = {residual}'
                substantive=ast.dump(ast.parse(claim['lhs'],mode='eval'))!=ast.dump(ast.parse(claim['rhs'],mode='eval'))
            elif kind=='derivative':
                if claim['variable'] not in symbols: raise ValueError('undeclared derivative variable')
                actual=sp.diff(expr(claim['expression']),symbols[claim['variable']])
                residual=sp.simplify(actual-expr(claim['result']))
                passed=residual==0;witness=f'derivative = {actual}; residual = {residual}'
                substantive=symbols[claim['variable']] in expr(claim['expression']).free_symbols
            elif kind=='numeric':
                actual=expr(claim['expression']);wanted=expr(claim['result']);tol=float(claim.get('tolerance',0))
                if not 0<=tol<=0.01: raise ValueError('tolerance must lie in [0,0.01]')
                residual=sp.N(actual-wanted)
                substantive=not isinstance(ast.parse(claim['expression'],mode='eval').body,ast.Constant)
                passed=bool(residual.is_finite and abs(float(residual))<=tol);witness=f'residual = {residual}; absolute tolerance = {tol}'
            elif kind=='dimensions':
                aa=claim['actual'];bb=claim['expected']
                if len(aa)!=4 or len(bb)!=4 or any(type(v) not in (int,float) for v in aa+bb): raise ValueError('dimensions need four numeric exponents')
                residual=[a-b for a,b in zip(aa,bb)];passed=all(v==0 for v in residual);witness=f'exponent residual [M,L,time,temperature] = {residual}'
            else: raise ValueError('unsupported claim kind')
            check={'code':f'certificate_{index}','passed':bool(passed),'witness':witness,'substantive':substantive};checks.append(check)
            if not passed:failures.append({**check,'message':'Claim does not match programmatic derivation.'})
        if not any(c.get('substantive') and c['passed'] for c in checks):
            failures.append({'code':'vacuous_certificate','message':'At least one nontrivial derivation, equality, or numeric computation is required; copied dimension vectors or lhs=lhs do not certify the physical expression.','witness':''})
    except (ValueError,TypeError,KeyError,SyntaxError,OverflowError) as exc:
        failures.append({'code':'invalid_certificate','message':str(exc),'witness':''})
    return {'passed':not failures,'status':'pass' if not failures else 'fail','checks':checks,'failures':failures,'limitations':['Certificate correctness does not prove complete transcription, assumptions, or coverage of prose.']}


def _norm(t):
    return t.replace('−','-').replace('⁻¹','^-1').replace('²','^2').replace('³','^3').replace('⁴','^4').replace('·','*')


def check_task(task, *, certificate=None):
    """Return {passed,status,failures,checks,limitations} for one candidate.

    status=fail means a concrete defect; unverified means mathematical content
    needs complete, separately recorded review. `passed` is false for unverified.
    Intentional bad formulas in a diagnose stimulus are not checked as assertions.
    Explicit correction statements in the answer are treated conservatively.
    """
    data=_task_dict(task);q=str(data.get('question',''));answer=str(data.get('reference_answer',''))
    text=q+'\n'+answer; a=_norm(answer); compact=re.sub(r'\s+','',a);low=a.lower()
    sp=_sympy();failures=[];checks=[]
    def fail(code,message,witness):
        failures.append({'code':code,'message':message,'witness':str(witness)})
    def symbolic(code,expression,message):
        if sp is None: return
        witness=expression(sp)
        checks.append({'code':code,'passed':False,'witness':str(witness)})
        fail(code,message,witness)
    correction=bool(re.search(r'\b(?:incorrect|invalid|typo|typographical|wrong|not consistent|inconsistent)\b',low))
    # Counts: unique dated list members after a claimed cardinality, bounded by sentence.
    number_words={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
    for match in re.finditer(r'\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(?:dated\s+)?(?:entries|events|items|points)\s*:',answer,re.I):
        fragment=answer[match.end():].split('.')[0]
        years=re.findall(r'\b(?:18|19|20)\d{2}\b',fragment)
        enumerated=re.findall(r'(?:^|[;\n])\s*(?:\d+[.)]|\([ivx]+\))',fragment)
        actual=len(set(years)) if years else len(enumerated)
        stated=number_words.get(match.group(1).lower(),int(match.group(1)) if match.group(1).isdigit() else 0)
        if actual and actual!=stated: fail('enumerated_count',f'Declares {stated} entries but enumerates {actual}.',fragment)
    if not correction:
        if re.search(r'-K∇\^2Θ=-∇\*\(-K∇Θ\)',compact):
            symbolic('variational_sign',lambda s:-2*s.Symbol('K')*s.Symbol('laplacian_theta'),'Functional derivative and negative divergence have opposite signs.')
        if re.search(r'functional derivative with respect to Θ gives -K∇Θ',a):
            symbolic('scalar_vector_derivative',lambda s:s.diff(s.Symbol('K')*s.Symbol('g')**2/2,s.Symbol('g')),'δF/δΘ is scalar -K∇²Θ; ∂f/∂(∇Θ) is vector K∇Θ; current is its negative.')
        if '(∇Θ)^3' in compact or '(∇Θ)^4' in compact:
            if not re.search(r'(?:one.dimension|d\s*=\s*1|scalar|norm|dot product|\|∇Θ\|)',text,re.I):
                symbolic('undefined_vector_power',lambda s:[s.diff((s.Symbol('gx')**2+s.Symbol('gy')**2)**2,z) for z in (s.Symbol('gx'),s.Symbol('gy'))],'Unspecified vector powers: isotropic quartic derivative is 4|g|²g, not a componentwise cube.')
        if 'lowers F by smoothing' in answer or re.search(r'(?:hamilton|canonical).*?(?:decreases|dissipates) (?:the )?(?:energy|F)',answer,re.I):
            symbolic('hamiltonian_dissipation',lambda s:s.Symbol('Fq')*s.Symbol('Fp')-s.Symbol('Fp')*s.Symbol('Fq'),'Canonical evolution conserves F up to boundary flux, not dissipative smoothing.')
        if 'not steady' in low and 'S0' in text and not re.search(r'(?:unless|if|when|except).*?S0\s*(?:=|≠|!=|is zero)',answer):
            symbolic('missing_zero_case',lambda s:s.Integer(0)/s.Symbol('chi',nonzero=True),'S0=0 is allowed and gives a stationary phase; do not conclude unconditional nonstationarity.')
        if (('I=dE/dΘ2' in compact or 'I=dE/dΘ' in compact or 'I=dN2/dt' in compact) and ('dE/dΘ' in compact or 'dE/dΘ' in answer) or ('differentiating with respect to Θ2 gives the current' in answer and 'E = -Jc cos' in _norm(text))) and not re.search(r'(?:ℏ\s*=\s*1|hbar\s*=\s*1|1/ℏ|1/hbar|units|normaliz)',text,re.I):
            symbolic('josephson_units',lambda s:s.Matrix([1,2,-1,0]),'dE/dΘ has energy units; dN/dt requires a factor 1/ℏ (or explicit ℏ=1 convention).')
        squid_sin=bool(re.search(r'(?:2Jc|2\s*J_c)\s*(?:·|\*)?\s*sin\(πφ/φ0\)',text))
        if squid_sin:
            symbolic('squid_sum_identity',lambda s: (s.sin(s.pi/2)+s.sin(s.pi/2))-2*s.sin(0)*s.sin(s.pi/2),'sin(a)+sin(b)=2sin((a+b)/2)cos((a-b)/2); flux prefactor is cos, not sin.')
        if re.search(r'(?:φ\s*=\s*φ0/2)',q) and re.search(r'δΘ1\s*=\s*δΘ2\s*=\s*π/2',q):
            symbolic('incompatible_loop_constraint',lambda s:0-s.pi,'Equal phase offsets violate δ1−δ2=2πφ/φ0 at half flux.')
        if ('sin(x)/x' in text or 'sin(πφ/φ0)/(πφ/φ0)' in text) and re.search(r'modulated periodically|periodic(?:ally)? in flux',answer,re.I):
            symbolic('sinc_not_periodic',lambda s:-8/(3*s.pi),'The sinc envelope is not periodic; equally spaced zeros do not imply periodicity.')
        if re.search(r'I[cC]\(B\)\s*=\s*sin\(πφ/φ0\)/\(πφ/φ0\)',answer) and not re.search(r'normaliz|dimensionless|zero.field value|I[cC]\(0\)|ratio',text,re.I):
            symbolic('sinc_current_units',lambda s:s.Matrix([0,0,0,0]),'A dimensionless sinc requires an explicit current scale; maximum current also requires absolute value.')
        if ('entropy per unit mass' in q or 'J/(kg' in q) and 's²T/(ρC)' in text:
            symbolic('second_sound_dimensions',lambda s:s.Matrix([-1,5,-2,0]),'Specific s and C yield c² dimensions L^5/(M t²) in this density-based formula; use volumetric values or remove rho.')
        if re.search(r'δP\s*=\s*-K\s*δρ/ρ',a):
            symbolic('negative_compressibility',lambda s:-s.Symbol('rho_s',positive=True)*s.Symbol('K',positive=True)*s.Symbol('k',positive=True)**2/s.Symbol('rho',positive=True)**2,'This pressure sign yields negative omega², contradicting a real sound speed for positive K.')
        if 'effective inertia is reduced' in low and ('lower' in low or 'c4' in text):
            symbolic('fourth_sound_inertia',lambda s:s.diff(s.Symbol('rho_s')*s.Symbol('K')/s.Symbol('rho')**2,s.Symbol('rho_s')),'Reduced rho_s lowers transport in c4²=rho_s K/rho²; lower inertia alone would raise the speed.')
        if 'indistinguishable from first sound' in low and 'porous' in low:
            fail('equal_speed_not_same_dynamics','Equal limiting speeds do not restore momentum conservation in porous media.','The geometry assumption survives rho_n=0.')
    if certificate is None:
        certificate=data.get('math_certificate')
    cert=None
    if certificate is not None:
        cert=check_math_certificate(certificate)
        checks.extend(cert['checks']);failures.extend(cert['failures'])
        for claim in certificate.get('claims',[]):
            if str(claim.get('source_text','')) not in str(data.get(claim.get('source_field',''),'')):
                fail('unbound_certificate','Certificate source_text is absent from source_field.','No textual binding.')
    math_present=bool(re.search(r'[=∇∫ℏχρΘμ]|\b(?:sqrt|derivative|equation|formula|compute|calculate)\b',text,re.I))
    status='fail' if failures else ('pass' if cert and cert['passed'] else ('unverified' if math_present else 'not_applicable'))
    limitations=[] if status=='not_applicable' else ['Pattern checks and certificates are partial witnesses; mathematical prose, assumptions, and completeness require independent review. Unknown expressions are not declared verified.']
    if sp is None and math_present:limitations.append('SymPy unavailable; symbolic checks did not run. Install slidemate-westlake[math].')
    return {'passed':status in {'pass','not_applicable'},'status':status,'scope':'certificate_only' if status=='pass' else 'partial_detection','failures':failures,'checks':checks,'limitations':limitations}
