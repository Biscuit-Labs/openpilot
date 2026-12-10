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
void car_err_fun(double *nom_x, double *delta_x, double *out_6551103259703775122);
void car_inv_err_fun(double *nom_x, double *true_x, double *out_2415754531007523420);
void car_H_mod_fun(double *state, double *out_41438823082055976);
void car_f_fun(double *state, double dt, double *out_5013205576626414563);
void car_F_fun(double *state, double dt, double *out_7245822136516341571);
void car_h_25(double *state, double *unused, double *out_7104640704156953578);
void car_H_25(double *state, double *unused, double *out_3910572192760404341);
void car_h_24(double *state, double *unused, double *out_5629923533973327994);
void car_H_24(double *state, double *unused, double *out_6083221791765903907);
void car_h_30(double *state, double *unused, double *out_3467191175902931228);
void car_H_30(double *state, double *unused, double *out_1392239234253155714);
void car_h_26(double *state, double *unused, double *out_4449275269238229340);
void car_H_26(double *state, double *unused, double *out_606046222999603740);
void car_h_27(double *state, double *unused, double *out_6501324819480476061);
void car_H_27(double *state, double *unused, double *out_3567002546053580625);
void car_h_29(double *state, double *unused, double *out_2863875291226453711);
void car_H_29(double *state, double *unused, double *out_882007889938763530);
void car_h_28(double *state, double *unused, double *out_5743474674319657251);
void car_H_28(double *state, double *unused, double *out_5964406907008294104);
void car_h_31(double *state, double *unused, double *out_355918060091934747);
void car_H_31(double *state, double *unused, double *out_1232254325232955216);
void car_predict(double *in_x, double *in_P, double *in_Q, double dt);
void car_set_mass(double x);
void car_set_rotational_inertia(double x);
void car_set_center_to_front(double x);
void car_set_center_to_rear(double x);
void car_set_stiffness_front(double x);
void car_set_stiffness_rear(double x);
}