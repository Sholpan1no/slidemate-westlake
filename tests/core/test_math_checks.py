"""Mathematical regressions: bad assertions, corrected controls, and trust boundary."""
import unittest
from unittest.mock import patch
from slidemate.core.math_checks import check_task, check_math_certificate


def task(answer, question='Explain the result.', **extra):
    return {'question':question,'reference_answer':answer,**extra}


class MathChecksTests(unittest.TestCase):
    def assert_failure(self, item, code):
        result=check_task(item)
        self.assertIn(code,[f['code'] for f in result['failures']],result)
        self.assertEqual(result['status'],'fail')

    def test_counted_entries_and_corrected_control(self):
        bad='It omits three dated entries: 1933 Meissner, 1938 London, 1955 vortices, plus 1956 ODLRO.'
        self.assert_failure(task(bad),'enumerated_count')
        self.assertFalse(check_task(task(bad.replace('three','four')))['failures'])

    def test_sign_and_functional_vector_derivative(self):
        self.assert_failure(task('δF/δΘ = −K∇²Θ = −∇·(−K∇Θ).'),'variational_sign')
        self.assert_failure(task('The functional derivative with respect to Θ gives −K∇Θ.'),'scalar_vector_derivative')
        self.assertFalse(check_task(task('δF/δΘ = −K∇²Θ = ∇·j. The vector current is j=−K∇Θ.'))['failures'])

    def test_hamiltonian_is_not_gradient_descent(self):
        self.assert_failure(task('The gradient term lowers F by smoothing phase variations.'),'hamiltonian_dissipation')
        self.assertFalse(check_task(task('Hamiltonian dynamics conserves F in a closed domain.'))['failures'])

    def test_zero_case_not_excluded_by_nonzero_gradient(self):
        self.assert_failure(task('Θ̇=S0/χ, so this phase profile is not steady.','Let Θ=αx and Sz=S0.'),'missing_zero_case')
        self.assertFalse(check_task(task('Θ̇=S0/χ. It is static if S0=0 and not steady if S0≠0.'))['failures'])

    def test_vector_quartic_requires_contraction(self):
        self.assert_failure(task('Φ=K∇Θ + 4c(∇Θ)³.','Use ε=K(∇Θ)²/2+c(∇Θ)⁴.'),'undefined_vector_power')
        self.assertFalse(check_task(task('With g=∇Θ and |g|²=g·g, Φ=(K+4c|g|²)g.'))['failures'])
        self.assertFalse(check_task(task('In d=1, Φ=K∇Θ + 4c(∇Θ)³.'))['failures'])

    def test_squid_identity_and_false_operating_point(self):
        self.assert_failure(task('I=2Jc sin(πφ/φ0) sin(mean).'),'squid_sum_identity')
        self.assert_failure(task('The current is 2Jc.','Use φ=φ0/2 and δΘ1=δΘ2=π/2.'),'incompatible_loop_constraint')
        self.assertFalse(check_task(task('The flux constraint is inconsistent: 0 is not π.'))['failures'])
        self.assertFalse(check_task(task('I=2Jc cos(πφ/φ0) sin(mean).'))['failures'])

    def test_accidentally_correct_squid_number_does_not_validate_formula(self):
        self.assert_failure(task('The chosen numbers give I=Jc.','Use I = 2Jc sin(πφ/φ0) sin(mean) at φ0/4.'),'squid_sum_identity')

    def test_sinc_is_not_periodic(self):
        self.assert_failure(task('The critical current is modulated periodically in flux with period φ0.','The envelope is sin(x)/x.'),'sinc_not_periodic')
        self.assertFalse(check_task(task('The sinc is not periodic; its equally spaced zeros do not imply periodicity.'))['failures'])

    def test_units_not_just_numeric_agreement(self):
        self.assert_failure(task('I=dN2/dt and I=dE/dΘ2.'),'josephson_units')
        self.assertFalse(check_task(task('I=(1/ℏ)dE/dΘ2 is a particle rate.'))['failures'])
        self.assert_failure(task('Ic(B) = sin(πφ/φ0)/(πφ/φ0).'),'sinc_current_units')
        self.assertFalse(check_task(task('The dimensionless normalized ratio Ic(B)/Ic(0)=|sin(x)/x|.'))['failures'])
        self.assert_failure(task('c2 = sqrt(s²T/(ρC)) = 2.14 m/s.','Take entropy per unit mass s and specific C.'),'second_sound_dimensions')
        self.assertFalse(check_task(task('With volumetric entropy s and volumetric C, c2²=(ρs/ρn)s²T/(ρC).'))['failures'])

    def test_fourth_sound_sign_and_interpretation(self):
        self.assert_failure(task('δP = −Kδρ/ρ gives a propagating wave.'),'negative_compressibility')
        self.assert_failure(task('The speed is lower because the effective inertia is reduced.'),'fourth_sound_inertia')
        self.assert_failure(task('In a porous medium it is indistinguishable from first sound.'),'equal_speed_not_same_dynamics')
        self.assertFalse(check_task(task('δP=Kδρ/ρ gives c4²=ρsK/ρ². Equal limiting speeds do not imply momentum conservation in the porous medium.'))['failures'])

    def test_explicit_source_error_and_diagnose_stimulus_not_affirmed(self):
        wrong='δP = −Kδρ/ρ gives a propagating wave.'
        result=check_task(task('The source has a typo: δP = −Kδρ/ρ is incorrect; positive K requires δP=Kδρ/ρ.'))
        self.assertFalse(result['failures']);self.assertEqual(result['status'],'unverified')
        result=check_task(task('Use δP=Kδρ/ρ for positive compressibility.',stimulus=wrong,evidence=[{'quote':wrong}]))
        self.assertFalse(result['failures'])

    def test_unknown_formula_is_not_passed(self):
        result=check_task(task('A = mysterious(B).'))
        self.assertFalse(result['passed']);self.assertEqual(result['status'],'unverified')

    def test_missing_sympy_is_explicit_unverified(self):
        with patch('slidemate.core.math_checks._sympy',return_value=None):
            result=check_task(task('x=2.'))
            self.assertFalse(result['passed']);self.assertIn('SymPy unavailable',' '.join(result['limitations']))


class CertificateTests(unittest.TestCase):
    def cert(self,claims,symbols=None):
        return {'symbols':symbols or {},'claims':[dict(source_field='reference_answer',source_text='formula',**c) for c in claims]}

    def test_derivative_numeric_and_units(self):
        cert=self.cert([
            {'kind':'derivative','expression':'K*g**2/2','variable':'g','result':'K*g'},
            {'kind':'numeric','expression':'sqrt(100000/145)','result':'26.26','tolerance':0.01},
            {'kind':'dimensions','actual':[0,1,-1,0],'expected':[0,1,-1,0]},
        ],{'K':{'positive':True},'g':{'real':True}})
        self.assertTrue(check_math_certificate(cert)['passed'])
        result=check_task(task('formula',math_certificate=cert))
        self.assertTrue(result['passed']);self.assertEqual(result['scope'],'certificate_only')
        self.assertTrue(result['limitations'])

    def test_false_sign_fails_symbolically(self):
        cert=self.cert([{'kind':'equality','lhs':'-K*g','rhs':'K*g'}],{'K':{'positive':True},'g':{'nonzero':True}})
        self.assertFalse(check_math_certificate(cert)['passed'])

    def test_sum_to_product_is_actually_symbolic(self):
        symbols={'a':{'real':True},'b':{'real':True}}
        good={'kind':'equality','lhs':'sin(a)+sin(b)','rhs':'2*sin((a+b)/2)*cos((a-b)/2)'}
        self.assertTrue(check_math_certificate(self.cert([good],symbols))['passed'])
        bad={**good,'rhs':'2*sin((a+b)/2)*sin((a-b)/2)'}
        self.assertFalse(check_math_certificate(self.cert([bad],symbols))['passed'])

    def test_quartic_component_derivative_cross_terms(self):
        symbols={'x':{'real':True},'y':{'real':True}}
        good={'kind':'derivative','expression':'(x*x+y*y)**2','variable':'x','result':'4*x*(x*x+y*y)'}
        self.assertTrue(check_math_certificate(self.cert([good],symbols))['passed'])
        self.assertFalse(check_math_certificate(self.cert([{**good,'result':'4*x**3'}],symbols))['passed'])

    def test_dimensions_reject_same_arithmetic_wrong_units(self):
        cert=self.cert([{'kind':'dimensions','actual':[-1,5,-2,0],'expected':[0,2,-2,0]}])
        self.assertFalse(check_math_certificate(cert)['passed'])

    def test_vacuous_certificate_is_not_sufficient(self):
        for claim in [
            {'kind':'equality','lhs':'x','rhs':'x'},
            {'kind':'dimensions','actual':[0,1,-1,0],'expected':[0,1,-1,0]},
            {'kind':'numeric','expression':'1','result':'1'},
        ]:
            result=check_math_certificate(self.cert([claim],{'x':{'real':True}}))
            self.assertFalse(result['passed'])
            self.assertIn('vacuous_certificate',[f['code'] for f in result['failures']])

    def test_certificate_binding_empty_and_untrusted_syntax(self):
        cert=self.cert([{'kind':'equality','lhs':'1','rhs':'1'}])
        result=check_task(task('other text',math_certificate=cert))
        self.assertIn('unbound_certificate',[x['code'] for x in result['failures']])
        self.assertFalse(check_math_certificate({'claims':[]})['passed'])
        for expr in ["__import__('os').system('false')",'x.__class__','[x for x in [1]]','10**1000000','1/0']:
            with self.subTest(expr=expr):
                self.assertFalse(check_math_certificate(self.cert([{'kind':'equality','lhs':expr,'rhs':'1'}]))['passed'])

if __name__=='__main__':unittest.main()
