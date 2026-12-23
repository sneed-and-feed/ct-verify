; ct-verify formal proof-carrying counterexample for NCT01669577
; unsat_core: obs_enrollment_actual, bnd_sum_started_le_enrollment, obs_started_p0_FG000
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const s_p0_FG000 Int)
(declare-const enrollment_actual Int)
(assert (! (<= (+ s_p0_FG000) enrollment_actual) :named bnd_sum_started_le_enrollment))
(assert (! (= enrollment_actual 200) :named obs_enrollment_actual))
(assert (! (= s_p0_FG000 334) :named obs_started_p0_FG000))
(check-sat)
(get-unsat-core)
