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
void car_err_fun(double *nom_x, double *delta_x, double *out_1465976279491731869);
void car_inv_err_fun(double *nom_x, double *true_x, double *out_2209791387956073309);
void car_H_mod_fun(double *state, double *out_4117822312630233137);
void car_f_fun(double *state, double dt, double *out_1720497148204080986);
void car_F_fun(double *state, double dt, double *out_5995653134211692192);
void car_h_25(double *state, double *unused, double *out_5225354374348448257);
void car_H_25(double *state, double *unused, double *out_7649225641243013568);
void car_h_24(double *state, double *unused, double *out_8280461637360436747);
void car_H_24(double *state, double *unused, double *out_8624868833461038482);
void car_h_30(double *state, double *unused, double *out_2656396592651783891);
void car_H_30(double *state, double *unused, double *out_5130892682735764941);
void car_h_26(double *state, double *unused, double *out_7658069860312629536);
void car_H_26(double *state, double *unused, double *out_7056015113592481824);
void car_h_27(double *state, double *unused, double *out_2423990798962886085);
void car_H_27(double *state, double *unused, double *out_7305655994536189852);
void car_h_29(double *state, double *unused, double *out_4346844427387464851);
void car_H_29(double *state, double *unused, double *out_4620661338421372757);
void car_h_28(double *state, double *unused, double *out_1256246997886744348);
void car_H_28(double *state, double *unused, double *out_8743683718218648285);
void car_h_31(double *state, double *unused, double *out_8862803902602470607);
void car_H_31(double *state, double *unused, double *out_6429807011359130348);
void car_predict(double *in_x, double *in_P, double *in_Q, double dt);
void car_set_mass(double x);
void car_set_rotational_inertia(double x);
void car_set_center_to_front(double x);
void car_set_center_to_rear(double x);
void car_set_stiffness_front(double x);
void car_set_stiffness_rear(double x);
}