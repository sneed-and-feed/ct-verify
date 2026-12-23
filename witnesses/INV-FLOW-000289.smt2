; ct-verify formal proof-carrying counterexample for NCT00621621
; unsat_core: obs_started_p0_FG001, obs_started_p0_FG000, obs_enrollment_actual, bnd_sum_started_le_enrollment
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const s_p0_FG000 Int)
(declare-const s_p0_FG001 Int)
(declare-const enrollment_actual Int)
(assert (! (<= (+ s_p0_FG000 s_p0_FG001) enrollment_actual) :named bnd_sum_started_le_enrollment))
(assert (! (= enrollment_actual 105) :named obs_enrollment_actual))
(assert (! (= s_p0_FG000 105) :named obs_started_p0_FG000))
(assert (! (= s_p0_FG001 705) :named obs_started_p0_FG001))
(check-sat)
(get-unsat-core)
