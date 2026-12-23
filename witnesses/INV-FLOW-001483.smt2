; ct-verify formal proof-carrying counterexample for NCT04347239
; unsat_core: obs_max_reason_p0_FG002, bnd_drop_le_nc_p0_FG002, obs_nc_p0_FG002
(set-option :produce-unsat-cores true)
(set-logic QF_LIA)
(declare-const nc_p0_FG002 Int)
(declare-const rmax_p0_FG002 Int)
(assert (! (<= rmax_p0_FG002 nc_p0_FG002) :named bnd_drop_le_nc_p0_FG002))
(assert (! (= nc_p0_FG002 0) :named obs_nc_p0_FG002))
(assert (! (= rmax_p0_FG002 4) :named obs_max_reason_p0_FG002))
(check-sat)
(get-unsat-core)
