#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_err_fun(double *nom_x, double *delta_x, double *out_8233646228713507314);
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_1723852899819419583);
void pose_H_mod_fun(double *state, double *out_3731178153962017074);
void pose_f_fun(double *state, double dt, double *out_5584401587717110786);
void pose_F_fun(double *state, double dt, double *out_4487614122787807773);
void pose_h_4(double *state, double *unused, double *out_8793255184674625162);
void pose_H_4(double *state, double *unused, double *out_2693122435359567622);
void pose_h_10(double *state, double *unused, double *out_4542053972533439801);
void pose_H_10(double *state, double *unused, double *out_2818872849739517391);
void pose_h_13(double *state, double *unused, double *out_8461574814076824545);
void pose_H_13(double *state, double *unused, double *out_8142990430033283065);
void pose_h_14(double *state, double *unused, double *out_855713336270856087);
void pose_H_14(double *state, double *unused, double *out_6656363291699052151);
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt);
}