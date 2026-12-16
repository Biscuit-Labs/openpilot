#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void car_update_25(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_24(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_30(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_26(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_27(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_29(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_28(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_update_31(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void car_err_fun(double *nom_x, double *delta_x, double *out_5782437437922017696);
void car_inv_err_fun(double *nom_x, double *true_x, double *out_3069345515207192424);
void car_H_mod_fun(double *state, double *out_3546039593909686268);
void car_f_fun(double *state, double dt, double *out_6892514724228758730);
void car_F_fun(double *state, double dt, double *out_6959612356761705790);
void car_h_25(double *state, double *unused, double *out_7783703630906332770);
void car_H_25(double *state, double *unused, double *out_4051374036109982980);
void car_h_24(double *state, double *unused, double *out_1230515901460107290);
void car_H_24(double *state, double *unused, double *out_2149658643741178446);
void car_h_30(double *state, double *unused, double *out_8058897693190838659);
void car_H_30(double *state, double *unused, double *out_3922035088966742910);
void car_h_26(double *state, double *unused, double *out_9220102579442571220);
void car_H_26(double *state, double *unused, double *out_4708228100220294884);
void car_h_27(double *state, double *unused, double *out_2298619599565500315);
void car_H_27(double *state, double *unused, double *out_1747271777166317999);
void car_h_29(double *state, double *unused, double *out_5246345589920985276);
void car_H_29(double *state, double *unused, double *out_4432266433281135094);
void car_h_28(double *state, double *unused, double *out_305785721243197336);
void car_H_28(double *state, double *unused, double *out_6395896704846461345);
void car_h_31(double *state, double *unused, double *out_4146254102652310420);
void car_H_31(double *state, double *unused, double *out_4082019997986943408);
void car_predict(double *in_x, double *in_P, double *in_Q, double dt);
void car_set_mass(double x);
void car_set_rotational_inertia(double x);
void car_set_center_to_front(double x);
void car_set_center_to_rear(double x);
void car_set_stiffness_front(double x);
void car_set_stiffness_rear(double x);
}