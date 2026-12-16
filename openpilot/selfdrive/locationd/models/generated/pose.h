#pragma once
#include "rednose/helpers/ekf.h"
extern "C" {
void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea);
void pose_err_fun(double *nom_x, double *delta_x, double *out_5550043248608186034);
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_8624949346980608428);
void pose_H_mod_fun(double *state, double *out_4668861676907935018);
void pose_f_fun(double *state, double dt, double *out_9119730628057054365);
void pose_F_fun(double *state, double dt, double *out_3551748981357857983);
void pose_h_4(double *state, double *unused, double *out_7506652880994462509);
void pose_H_4(double *state, double *unused, double *out_7943083755698884271);
void pose_h_10(double *state, double *unused, double *out_4658245216797796024);
void pose_H_10(double *state, double *unused, double *out_6009126101347816176);
void pose_h_13(double *state, double *unused, double *out_8785340362620176395);
void pose_H_13(double *state, double *unused, double *out_4730809930366551470);
void pose_h_14(double *state, double *unused, double *out_4743955251469728497);
void pose_H_14(double *state, double *unused, double *out_3979842899359399742);
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt);
}