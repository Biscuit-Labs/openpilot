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
void car_err_fun(double *nom_x, double *delta_x, double *out_4976335546195242542);
void car_inv_err_fun(double *nom_x, double *true_x, double *out_3028251843549455335);
void car_H_mod_fun(double *state, double *out_3814143250304649731);
void car_f_fun(double *state, double dt, double *out_8198544243191480035);
void car_F_fun(double *state, double dt, double *out_3044243365359523013);
void car_h_25(double *state, double *unused, double *out_7894997937699244761);
void car_H_25(double *state, double *unused, double *out_4319477692504946443);
void car_h_24(double *state, double *unused, double *out_8562492607464927535);
void car_H_24(double *state, double *unused, double *out_7551694574613087072);
void car_h_30(double *state, double *unused, double *out_8170191999983750650);
void car_H_30(double *state, double *unused, double *out_7210576039712988418);
void car_h_26(double *state, double *unused, double *out_3168518732322905005);
void car_H_26(double *state, double *unused, double *out_7624003662265747044);
void car_h_27(double *state, double *unused, double *out_2137013023705506805);
void car_H_27(double *state, double *unused, double *out_9061404722196138287);
void car_h_29(double *state, double *unused, double *out_5133405948539417965);
void car_H_29(double *state, double *unused, double *out_6700344695398596234);
void car_h_28(double *state, double *unused, double *out_51274618995483453);
void car_H_28(double *state, double *unused, double *out_2265642978257056680);
void car_h_31(double *state, double *unused, double *out_1414028851326455673);
void car_H_31(double *state, double *unused, double *out_7050591130692787920);
void car_predict(double *in_x, double *in_P, double *in_Q, double dt);
void car_set_mass(double x);
void car_set_rotational_inertia(double x);
void car_set_center_to_front(double x);
void car_set_center_to_rear(double x);
void car_set_stiffness_front(double x);
void car_set_stiffness_rear(double x);
}