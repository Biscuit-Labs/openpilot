#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_err_fun(double *nom_x, double *delta_x, double *out_5760325400714360887);
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_6140023061651157150);
void pose_H_mod_fun(double *state, double *out_9174586536799644066);
void pose_f_fun(double *state, double dt, double *out_3822537418970230960);
void pose_F_fun(double *state, double dt, double *out_802813086483449947);
void pose_h_4(double *state, double *unused, double *out_5095741253750817278);
void pose_H_4(double *state, double *unused, double *out_4022068151760563331);
void pose_h_10(double *state, double *unused, double *out_8269634372328558986);
void pose_H_10(double *state, double *unused, double *out_4781556368020837190);
void pose_h_13(double *state, double *unused, double *out_8743917211913604999);
void pose_H_13(double *state, double *unused, double *out_7855823615063087355);
void pose_h_14(double *state, double *unused, double *out_5698403430880295442);
void pose_H_14(double *state, double *unused, double *out_7104856584055935627);
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt);
}