; ct-verify formal proof-carrying counterexample for NCT04347239
; unsat_core: obs_nc_p0_FG000, obs_max_reason_p0_FG000, bnd_drop_le_nc_p0_FG000
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const nc_p0_FG000 Int)
(declare-const rmax_p0_FG000 Int)
(assert (! (<= rmax_p0_FG000 nc_p0_FG000) :named bnd_drop_le_nc_p0_FG000))
(assert (! (= nc_p0_FG000 4) :named obs_nc_p0_FG000))
(assert (! (= rmax_p0_FG000 6) :named obs_max_reason_p0_FG000))
(check-sat)
(get-unsat-core)
