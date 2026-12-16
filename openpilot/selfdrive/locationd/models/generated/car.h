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
void car_err_fun(double *nom_x, double *delta_x, double *out_6683838083640474803);
void car_inv_err_fun(double *nom_x, double *true_x, double *out_6856026880379033209);
void car_H_mod_fun(double *state, double *out_4026143580056174199);
void car_f_fun(double *state, double dt, double *out_3373078638913228598);
void car_F_fun(double *state, double dt, double *out_6092522936972867034);
void car_h_25(double *state, double *unused, double *out_1309676816367692850);
void car_H_25(double *state, double *unused, double *out_5227412267741140180);
void car_h_24(double *state, double *unused, double *out_4423511646179746228);
void car_H_24(double *state, double *unused, double *out_3054762668735640614);
void car_h_30(double *state, double *unused, double *out_1584870878652198739);
void car_H_30(double *state, double *unused, double *out_6302641464476794681);
void car_h_26(double *state, double *unused, double *out_7567794717958340492);
void car_H_26(double *state, double *unused, double *out_8531938237501940781);
void car_h_27(double *state, double *unused, double *out_4448308097626045106);
void car_H_27(double *state, double *unused, double *out_8477404776277219592);
void car_h_29(double *state, double *unused, double *out_1451915172792133946);
void car_H_29(double *state, double *unused, double *out_8255976570562780991);
void car_h_28(double *state, double *unused, double *out_553365170034800539);
void car_H_28(double *state, double *unused, double *out_3173577553493250417);
void car_h_31(double *state, double *unused, double *out_7999349972658007584);
void car_H_31(double *state, double *unused, double *out_6142656555456594183);
void car_predict(double *in_x, double *in_P, double *in_Q, double dt);
void car_set_mass(double x);
void car_set_rotational_inertia(double x);
void car_set_center_to_front(double x);
void car_set_center_to_rear(double x);
void car_set_stiffness_front(double x);
void car_set_stiffness_rear(double x);
}