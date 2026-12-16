#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_err_fun(double *nom_x, double *delta_x, double *out_8412513194272881281);
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_3946179511594589385);
void pose_H_mod_fun(double *state, double *out_8616513967181011319);
void pose_f_fun(double *state, double dt, double *out_1245450527759544491);
void pose_F_fun(double *state, double dt, double *out_6754680101369027090);
void pose_h_4(double *state, double *unused, double *out_280880717713528611);
void pose_H_4(double *state, double *unused, double *out_1830426219035632892);
void pose_h_10(double *state, double *unused, double *out_6589573772009274098);
void pose_H_10(double *state, double *unused, double *out_1910942095841895185);
void pose_h_13(double *state, double *unused, double *out_7403875980705247685);
void pose_H_13(double *state, double *unused, double *out_5042700044367965693);
void pose_h_14(double *state, double *unused, double *out_8568439189455648758);
void pose_H_14(double *state, double *unused, double *out_1252362213259739404);
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt);
}