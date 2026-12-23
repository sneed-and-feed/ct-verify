; ct-verify formal proof-carrying counterexample for NCT04746794
; unsat_core: obs_enrollment_actual, obs_started_p0_FG001, obs_started_p0_FG000, bnd_sum_started_le_enrollment
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const s_p0_FG000 Int)
(declare-const s_p0_FG001 Int)
(declare-const enrollment_actual Int)
(assert (! (<= (+ s_p0_FG000 s_p0_FG001) enrollment_actual) :named bnd_sum_started_le_enrollment))
(assert (! (= enrollment_actual 20184) :named obs_enrollment_actual))
(assert (! (= s_p0_FG000 63820) :named obs_started_p0_FG000))
(assert (! (= s_p0_FG001 51664) :named obs_started_p0_FG001))
(check-sat)
(get-unsat-core)
