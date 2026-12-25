#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_err_fun(double *nom_x, double *delta_x, double *out_472421696317469532);
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_3769963871936104850);
void pose_H_mod_fun(double *state, double *out_425372833815736684);
void pose_f_fun(double *state, double dt, double *out_2657295204137997512);
void pose_F_fun(double *state, double dt, double *out_2527122498427296082);
void pose_h_4(double *state, double *unused, double *out_5410294465536261857);
void pose_H_4(double *state, double *unused, double *out_9077009573835993590);
void pose_h_10(double *state, double *unused, double *out_1086369450706051152);
void pose_H_10(double *state, double *unused, double *out_672010790822280311);
void pose_h_13(double *state, double *unused, double *out_1669075751420780294);
void pose_H_13(double *state, double *unused, double *out_1759103291556857097);
void pose_h_14(double *state, double *unused, double *out_7935826993664838154);
void pose_H_14(double *state, double *unused, double *out_5994221141540621294);
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt);
}