; ct-verify formal proof-carrying counterexample for NCT03518658
; unsat_core: obs_started_p0_FG000, obs_started_p0_FG001, bnd_sum_started_le_enrollment, obs_enrollment_actual
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const s_p0_FG000 Int)
(declare-const s_p0_FG001 Int)
(declare-const enrollment_actual Int)
(assert (! (<= (+ s_p0_FG000 s_p0_FG001) enrollment_actual) :named bnd_sum_started_le_enrollment))
(assert (! (= enrollment_actual 257) :named obs_enrollment_actual))
(assert (! (= s_p0_FG000 257) :named obs_started_p0_FG000))
(assert (! (= s_p0_FG001 128607) :named obs_started_p0_FG001))
(check-sat)
(get-unsat-core)
