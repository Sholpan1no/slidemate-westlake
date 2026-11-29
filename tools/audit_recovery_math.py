#!/usr/bin/env python3
"""Reproducible A2 audit: symbolic witnesses + explicitly scoped human formula inventory.

This is not a universal natural-language mathematical proof system. The frozen review
is bound to question/answer/stimulus hashes; changed questions require new review.
Every slot is inventoried, including those without mathematical derivations.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sympy as s

BASE = Path('artifacts/beijing_normal_uni_104_slidemate_recovery_01/items.json')
OUT = Path('artifacts/beijing_normal_uni_104_slidemate_recovery_02/audit')
SOURCE = 'artifacts/beijing_normal_uni_104_slidemate_04/beijing_normal_uni/inputs/deck.json'

def symbolic_checks():
    x,K,chi,S,b,q,a,c,T,mu=s.symbols('x K chi S b q a c T mu', real=True, nonzero=True)
    theta=s.Function('theta')(x)
    f=K*s.diff(theta,x)**2/2+S**2/(2*chi)-S*b
    variational=-s.diff(s.diff(f,s.diff(theta,x)),x)
    j=-K*s.diff(theta,x)
    g=s.Matrix(s.symbols('gx gy gz',real=True)); norm=g.dot(g)
    quartic=K*norm/2+c*norm**2
    grad=s.Matrix([s.diff(quartic,z) for z in g])
    d1,d2=s.symbols('d1 d2',real=True)
    phi=s.symbols('phi',real=True)
    rho,rs,rn,bulk,entropy,heat=s.symbols('rho rho_s rho_n K s C',positive=True)
    # Dimensions as exponent vectors (M,L,time,temperature).
    M=s.Matrix([1,0,0,0]); L=s.Matrix([0,1,0,0]); tm=s.Matrix([0,0,1,0]); temp=s.Matrix([0,0,0,1])
    specific=2*L-2*tm-temp; density=M-3*L; volumetric=specific+density
    def row(name,expression,expected=None,**extra):
        result={'name':name,'result':str(s.simplify(expression)),**extra}
        if expected is not None: result['expected']=str(expected);result['passed']=bool(s.simplify(expression-expected).is_zero_matrix) if isinstance(expression,s.MatrixBase) else bool(s.simplify(expression-expected)==0)
        return result
    rows=[
      row('functional_derivative',variational,-K*s.diff(theta,x,2),source_pages=[6]),
      row('continuity_sign',-variational+s.diff(j,x),0),
      row('c3_q3_false_equality_residual',variational-(-s.diff(j,x)),-2*K*s.diff(theta,x,2)),
      row('phase_derivative',s.diff(f,S),S/chi-b),
      row('linear_phase_current',j.subs(theta,a*x).doit(),-K*a),
      row('linear_phase_divergence',s.diff(j.subs(theta,a*x).doit(),x),0),
      row('c3_q6_current',(-K*a).subs({K:2,a:3}),-6),
      row('c3_q10_functional_vs_gradient_derivative',variational.subs(theta,a*x).doit(),0,explanation='Functional derivative is scalar and zero here; current is vector -K alpha, generally nonzero.'),
      row('canonical_energy_rate',s.Symbol('F_Theta')*(-s.Symbol('F_S'))+s.Symbol('F_S')*s.Symbol('F_Theta'),0,explanation='Hamiltonian flow conserves F, up to boundary flux; it is not gradient descent.'),
      row('larmor',((S-chi*b)/chi).subs({S:chi*s.Symbol('b0'),b:s.Symbol('b0')+s.Symbol('gamma')*s.Symbol('B1')}),-s.Symbol('gamma')*s.Symbol('B1')),
      row('quadratic_gradient',s.Matrix([s.diff(K*norm/2,z) for z in g]),K*g),
      row('isotropic_quartic_gradient',grad,(K+4*c*norm)*g),
      row('quartic_componentwise_counterexample',grad.subs({g[0]:1,g[1]:2,g[2]:0,K:0,c:1})-s.Matrix([4,32,0]),s.Matrix([16,8,0])),
      row('legendre_differential',s.Symbol('Tds')+s.Symbol('mu_dsz')+s.Symbol('Phi_dg')-s.Symbol('Tds')-s.Symbol('s_dT'),s.Symbol('mu_dsz')+s.Symbol('Phi_dg')-s.Symbol('s_dT')),
      row('entropy_current',((mu*(-s.Symbol('Phi'))-mu*(-s.Symbol('Phi')))/T),0),
      row('entropy_production_orthogonality',-s.Matrix([1,0,0]).dot(s.Matrix([0,1,0])),0),
      row('order_parameter_modulus',s.exp(s.I*phi)*s.exp(-s.I*phi),1),
      row('mass_particle_conversion',s.Symbol('m')*s.Symbol('ns')*s.Symbol('hbar')/s.Symbol('m'),s.Symbol('ns')*s.Symbol('hbar')),
      row('c8_q2_velocity',s.Rational('6.63e-34')/(s.Rational('6.6e-27')*s.Rational('2e-6')),s.Rational(221,4400)),
      row('c8_q4_mass_current',s.Rational('1.5e-4')*s.Rational('6.63e-34')/s.Rational('6.6e-27')*2/s.Rational('4e-6'),s.Rational(663,88000000)),
      row('c8_q6_mass_current',s.Rational('2e-4')*s.Rational('6.63e-34')/(2*s.pi*s.Rational('6.6e-27'))*s.Rational('5e5'),numeric=True),
      row('c8_q8_velocity',3*s.Rational('6.63e-34')/(s.Rational('6.6e-27')*s.Rational('1e-5')),numeric=True),
      row('c8_q10_mass_current',s.Rational('3e-4')*s.Rational('6.63e-34')/s.Rational('6.6e-27')*2/s.Rational('5e-6'),numeric=True),
      row('josephson_energy_derivative',s.diff(-s.Symbol('Jc')*s.cos(d2-d1),d2),s.Symbol('Jc')*s.sin(d2-d1)),
      row('josephson_current_dimensions_residual',(M+2*L-2*tm)-(-tm),M+2*L-tm,explanation='dE/dTheta has energy dimensions; dN/dt requires division by hbar.'),
      row('sum_to_product',s.trigsimp(s.sin(d1)+s.sin(d2)-2*s.sin((d1+d2)/2)*s.cos((d1-d2)/2)),0),
      row('wrong_squid_counterexample',(s.sin(d1)+s.sin(d2)-2*s.sin((d1+d2)/2)*s.sin((d1-d2)/2)).subs({d1:s.pi/2,d2:s.pi/2}),2),
      row('c9_q4_constraint_residual',(d1-d2-2*s.pi*phi).subs({d1:s.pi/2,d2:s.pi/2,phi:s.Rational(1,2)}),-s.pi),
      row('c9_q10_constraint_residual',(d1-d2-2*s.pi*phi).subs({d1:s.pi/2,d2:0,phi:s.Rational(1,4)}),0),
      row('c9_q10_sum_current',(s.sin(d1)+s.sin(d2)).subs({d1:s.pi/2,d2:0}),1),
      row('sinc_half_flux',s.sin(s.pi/2)/(s.pi/2),2/s.pi),
      row('sinc_zero_limit',s.limit(s.sin(x)/x,x,0),1),
      row('sinc_not_periodic',(s.sin(x+s.pi)/(x+s.pi)-s.sin(x)/x).subs(x,s.pi/2),-8/(3*s.pi)),
      row('specific_second_sound_dimensions',2*specific+temp-density-specific,5*L-2*tm-M),
      row('volumetric_second_sound_dimensions',2*volumetric+temp-density-volumetric,2*L-2*tm),
      row('c10_q3_first_sound',s.sqrt(s.Rational(100000,145)),numeric=True),
      row('c10_q3_fourth_sound',s.sqrt(s.Rational(2,5)*s.Rational(100000,145)),numeric=True),
      row('c10_q6_given_arithmetic',s.sqrt(s.Rational(1,3)*1000**2*2/(145*1000)),numeric=True,explanation='Arithmetic matches 2.14, but dimensions fail for specific s,C.'),
      row('c10_q6_specific_corrected',s.sqrt(s.Rational(1,3)*1000**2*2/1000),numeric=True),
      row('fourth_sound_negative_compressibility_omega_squared',-rs*bulk*s.Symbol('k')**2/rho**2,-rs*bulk*s.Symbol('k')**2/rho**2,explanation='Negative for positive densities and bulk modulus: exponential modes, not real sound.'),
      row('fourth_sound_limit',s.sqrt(rs*bulk/rho**2).subs(rs,rho),s.sqrt(bulk/rho)),
      row('timeline_gap',s.Integer(1957)-1911,46),row('timeline_span',s.Integer(1995)-1908,87),
      row('omitted_timeline_entries',s.Integer(len([1933,1938,1955,1956])),4),
    ]
    for r in rows:
        if r.get('numeric'): r['decimal']=str(s.N(s.sympify(r['result']),12))
    assert all(r.get('passed',True) for r in rows),[r for r in rows if r.get('passed') is False]
    return rows

# Each finding is a semantic review tied to the frozen text, supported by the named computation.
FINDINGS=[
('c2-q5','средний','Ответ объявляет три пропуска, но перечисляет четыре (1933, 1938, 1955, 1956).','internal_consistency','Исправить число и проверить полную хронологию.','omitted_timeline_entries'),
('c3-q3','крупный','Ложное равенство −K∇²Θ = −∇·(−K∇Θ): правая часть имеет противоположный знак.','Corr.','Вывести δF/δΘ=−K∇²Θ=∇·j; затем Ṡz=−δF/δΘ.','c3_q3_false_equality_residual'),
('c3-q5','средний','Гамильтонова динамика ошибочно объяснена как снижение F/сглаживание градиента.','Corr.','Объяснить знак через канонические уравнения и непрерывность; не заявлять диссипативную минимизацию F.','canonical_energy_rate'),
('c3-q7','малый','Оговорка up to sign у точно вычисленного функционального производного скрывает фиксированный знак.','Corr.','Указать точный знак при заданной конвенции и граничных условиях.','functional_derivative'),
('c3-q8','средний','Вывод not steady не содержит исключения S0=0; ненулевой S0 не задан.','Corr.','Разобрать оба случая S0=0 и S0≠0; χ должен быть ненулевым.','phase_derivative'),
('c3-q10','крупный','Ответ называет функциональную производную δF/δΘ вектором −K∇Θ; на самом деле это скаляр −K∇²Θ.','Corr.','Различить δF/δΘ, ∂f/∂(∇Θ) и j=−∂f/∂(∇Θ).','c3_q10_functional_vs_gradient_derivative'),
('c5-q4','крупный','Четвёртая и третья степени вектора ∇Θ не определены; компонентное кубирование не даёт изотропного градиента.','Corr.; Ans.','Задать ε=K|g|²/2+c(g·g)², g=∇Θ; вывести Φ=(K+4c|g|²)g.','isotropic_quartic_gradient'),
('c9-q1','крупный','I=dN2/dt=dE/dΘ2 смешивает размерности 1/time и energy; источник пропускает 1/ℏ.','Corr.','Явно отличить нормированную конвенцию с ℏ=1 от физических единиц; использовать I=(1/ℏ)∂E/∂Θ2.','josephson_current_dimensions_residual'),
('c9-q2','малый','Обозначение Ic(B) для безразмерного sinc неоднозначно; ответ фактически уточняет нормировку через долю zero-field value. Нет явного предела при нуле.','Corr.; Ans.','Обозначить I_c(B)/I_c(0)=|sinc| с продолжением в нуле; вычислять нормированный максимум.','sinc_zero_limit'),
('c9-q3','крупный','Сумма двух синусов преобразована в sin разности вместо cos: ошибка исходной лекции воспроизведена как верный вывод.','Corr.','Вывести правильную сумму 2 sin(mean) cos(half-difference); явно отметить конфликт с PDF.','wrong_squid_counterexample'),
('c9-q4','крупный','φ=φ0/2 несовместимо с δ1=δ2 по ограничению петли; кроме того неверная SQUID-формула.','Corr.; Ans.','Предложить проверить несовместимость и исправить формулу по сумме синусов, без изменения цитаты.','c9_q4_constraint_residual'),
('c9-q5','средний','Безразмерный sinc отождествляется с физическим током I_c без масштаба I_c(0).','Corr.','Ввести нормировку и абсолютное значение для максимума; интегрировать ток с указанной геометрией.','sinc_zero_limit'),
('c9-q8','крупный','sinc назван периодическим с периодом φ0; это функция с убывающей огибающей, не периодическая.','Corr.','Показать различие между равноотстоящими нулями и периодичностью, указать нормированный модуль.','sinc_not_periodic'),
('c9-q9','крупный','Неверная sin-модуляция SQUID наследует ошибку p68; максимум должен быть неотрицателен.','Corr.','Вывести 2Jc|cos(πφ/φ0)| и оговорить рабочую точку чувствительности.','wrong_squid_counterexample'),
('c9-q10','средний','Неверная общая SQUID-формула случайно даёт верное число при φ0/4, где sin=cos.','Corr.','Проверить общую формулу из суммы токов и использовать точку, различающую sin и cos.','c9_q10_sum_current'),
('c9-q11','крупный','Пропущены 1/ℏ для производной энергии и масштаб I_c(0) для sinc.','Corr.','Разделить энергию связи, ток и нормированную огибающую с корректными единицами.','josephson_current_dimensions_residual'),
('c10-q3','средний','Правильные числа объяснены неверным уменьшением инерции: из c4²=ρsK/ρ² уменьшение ρs снижает перенос/подвижность.','Corr.','Вывести скорость из непрерывности и ρ v̇s=−∇P, не утверждать уменьшение инерции как причину замедления.','c10_q3_fourth_sound'),
('c10-q6','крупный','Удельные s,C подставлены в формулу для объёмных s,C; результат имеет размерность L^(5/2)/(sqrt(M)time), не скорости.','Corr.; Ans.','Либо задать объёмные s,C, либо использовать удельную формулу c2²=(ρs/ρn)s_specific²T/C_specific; заново оценить c2≪c1.','specific_second_sound_dimensions'),
('c10-q10','крупный','δP=−Kδρ/ρ при K>0 несовместимо с реальной скоростью четвёртого звука; ошибка PDF.','Corr.','Вывести знак через сжимаемость и указать опечатку источника, не подгонять цитату.','fourth_sound_negative_compressibility_omega_squared'),
('c10-q11','средний','Равенство скоростей при ρn=0 ошибочно объявлено тождеством мод и восстановлением сохранения импульса в пористой среде.','Corr.','Ограничить вывод равенством формул скоростей; пористая среда по-прежнему нарушает сохранение импульса.','fourth_sound_limit'),
]
FAMILY_CHECKS={
'c1':[], 'c2':['timeline_gap','timeline_span','omitted_timeline_entries'],
'c3':['functional_derivative','continuity_sign','phase_derivative','linear_phase_current','linear_phase_divergence'],
'c4':['larmor'], 'c5':['quadratic_gradient','isotropic_quartic_gradient','legendre_differential'],
'c6':['entropy_current','entropy_production_orthogonality'],
'c7':['order_parameter_modulus'], 'c8':['mass_particle_conversion','c8_q2_velocity','c8_q4_mass_current','c8_q6_mass_current','c8_q8_velocity','c8_q10_mass_current'],
'c9':['josephson_energy_derivative','sum_to_product','sinc_zero_limit','sinc_not_periodic'],
'c10':['volumetric_second_sound_dimensions','c10_q3_first_sound','c10_q3_fourth_sound','fourth_sound_limit']}

def fingerprint(task):
    return hashlib.sha256(json.dumps({k:task.get(k) for k in ['question','reference_answer','stimulus','rubric']},sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def audit(items_path=BASE,output=OUT):
    original=json.loads(BASE.read_text()); frozen={x['task']['id']:fingerprint(x['task']) for x in original}
    items=json.loads(Path(items_path).read_text()); output=Path(output);output.mkdir(parents=True,exist_ok=True)
    proofs=symbolic_checks(); (output/'a2_symbolic_checks.json').write_text(json.dumps(proofs,ensure_ascii=False,indent=2))
    defects=[];coverage=[]
    for number,item in enumerate(items,1):
        t=item['task'];id=t['id'];same=frozen.get(id)==fingerprint(t); findings=[f for f in FINDINGS if f[0]==id] if same else []
        for _,severity,defect,criterion,fix,witness in findings:
            defects.append({'ID':id,'№':number,'дефект':defect,'критерий':criterion,'серьёзность':severity,'предложенное исправление':fix,'witness':witness,'source':SOURCE,'task_sha256':fingerprint(t)})
        coverage.append({'ID':id,'№':number,'task_sha256':fingerprint(t),'status':'requires_new_semantic_review' if not same else ('defect' if findings else 'reviewed_no_math_defect_found'),'formula_family':t['concept_id'],'symbolic_checks':';'.join(FAMILY_CHECKS.get(t['concept_id'],[])),'internal_consistency':'count_mismatch' if id=='c2-q5' and same else ('reviewed' if same else 'pending'),'scope':'Human transcription and dimensional/type review plus family symbolic checks; not automatic proof of all natural-language claims.'})
    for name,rows in [('a2_defect_register.csv',defects),('a2_coverage.csv',coverage)]:
        with (output/name).open('w',newline='') as f:
            fields=list(rows[0]) if rows else ['ID'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    summary={'items':len(items),'defects':len(defects),'symbolic_witnesses':len(proofs),'symbolic_assertions_passed':all(x.get('passed',True) for x in proofs),'scope':'Frozen full 104-slot human mathematical review with reproducible symbolic witnesses; changed items explicitly pending. Counts are not Table 1 estimands.','source':SOURCE}
    (output/'a2_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--items',default=str(BASE));p.add_argument('--output',default=str(OUT));args=p.parse_args();audit(args.items,args.output)
