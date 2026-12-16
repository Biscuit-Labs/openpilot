#include "car.h"

namespace {
#define DIM 9
#define EDIM 9
#define MEDIM 9
typedef void (*Hfun)(double *, double *, double *);

double mass;

void set_mass(double x){ mass = x;}

double rotational_inertia;

void set_rotational_inertia(double x){ rotational_inertia = x;}

double center_to_front;

void set_center_to_front(double x){ center_to_front = x;}

double center_to_rear;

void set_center_to_rear(double x){ center_to_rear = x;}

double stiffness_front;

void set_stiffness_front(double x){ stiffness_front = x;}

double stiffness_rear;

void set_stiffness_rear(double x){ stiffness_rear = x;}
const static double MAHA_THRESH_25 = 3.8414588206941227;
const static double MAHA_THRESH_24 = 5.991464547107981;
const static double MAHA_THRESH_30 = 3.8414588206941227;
const static double MAHA_THRESH_26 = 3.8414588206941227;
const static double MAHA_THRESH_27 = 3.8414588206941227;
const static double MAHA_THRESH_29 = 3.8414588206941227;
const static double MAHA_THRESH_28 = 3.8414588206941227;
const static double MAHA_THRESH_31 = 3.8414588206941227;

/******************************************************************************
 *                      Code generated with SymPy 1.14.0                      *
 *                                                                            *
 *              See http://www.sympy.org/ for more information.               *
 *                                                                            *
 *                         This file is part of 'ekf'                         *
 ******************************************************************************/
void err_fun(double *nom_x, double *delta_x, double *out_6683838083640474803) {
   out_6683838083640474803[0] = delta_x[0] + nom_x[0];
   out_6683838083640474803[1] = delta_x[1] + nom_x[1];
   out_6683838083640474803[2] = delta_x[2] + nom_x[2];
   out_6683838083640474803[3] = delta_x[3] + nom_x[3];
   out_6683838083640474803[4] = delta_x[4] + nom_x[4];
   out_6683838083640474803[5] = delta_x[5] + nom_x[5];
   out_6683838083640474803[6] = delta_x[6] + nom_x[6];
   out_6683838083640474803[7] = delta_x[7] + nom_x[7];
   out_6683838083640474803[8] = delta_x[8] + nom_x[8];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_6856026880379033209) {
   out_6856026880379033209[0] = -nom_x[0] + true_x[0];
   out_6856026880379033209[1] = -nom_x[1] + true_x[1];
   out_6856026880379033209[2] = -nom_x[2] + true_x[2];
   out_6856026880379033209[3] = -nom_x[3] + true_x[3];
   out_6856026880379033209[4] = -nom_x[4] + true_x[4];
   out_6856026880379033209[5] = -nom_x[5] + true_x[5];
   out_6856026880379033209[6] = -nom_x[6] + true_x[6];
   out_6856026880379033209[7] = -nom_x[7] + true_x[7];
   out_6856026880379033209[8] = -nom_x[8] + true_x[8];
}
void H_mod_fun(double *state, double *out_4026143580056174199) {
   out_4026143580056174199[0] = 1.0;
   out_4026143580056174199[1] = 0.0;
   out_4026143580056174199[2] = 0.0;
   out_4026143580056174199[3] = 0.0;
   out_4026143580056174199[4] = 0.0;
   out_4026143580056174199[5] = 0.0;
   out_4026143580056174199[6] = 0.0;
   out_4026143580056174199[7] = 0.0;
   out_4026143580056174199[8] = 0.0;
   out_4026143580056174199[9] = 0.0;
   out_4026143580056174199[10] = 1.0;
   out_4026143580056174199[11] = 0.0;
   out_4026143580056174199[12] = 0.0;
   out_4026143580056174199[13] = 0.0;
   out_4026143580056174199[14] = 0.0;
   out_4026143580056174199[15] = 0.0;
   out_4026143580056174199[16] = 0.0;
   out_4026143580056174199[17] = 0.0;
   out_4026143580056174199[18] = 0.0;
   out_4026143580056174199[19] = 0.0;
   out_4026143580056174199[20] = 1.0;
   out_4026143580056174199[21] = 0.0;
   out_4026143580056174199[22] = 0.0;
   out_4026143580056174199[23] = 0.0;
   out_4026143580056174199[24] = 0.0;
   out_4026143580056174199[25] = 0.0;
   out_4026143580056174199[26] = 0.0;
   out_4026143580056174199[27] = 0.0;
   out_4026143580056174199[28] = 0.0;
   out_4026143580056174199[29] = 0.0;
   out_4026143580056174199[30] = 1.0;
   out_4026143580056174199[31] = 0.0;
   out_4026143580056174199[32] = 0.0;
   out_4026143580056174199[33] = 0.0;
   out_4026143580056174199[34] = 0.0;
   out_4026143580056174199[35] = 0.0;
   out_4026143580056174199[36] = 0.0;
   out_4026143580056174199[37] = 0.0;
   out_4026143580056174199[38] = 0.0;
   out_4026143580056174199[39] = 0.0;
   out_4026143580056174199[40] = 1.0;
   out_4026143580056174199[41] = 0.0;
   out_4026143580056174199[42] = 0.0;
   out_4026143580056174199[43] = 0.0;
   out_4026143580056174199[44] = 0.0;
   out_4026143580056174199[45] = 0.0;
   out_4026143580056174199[46] = 0.0;
   out_4026143580056174199[47] = 0.0;
   out_4026143580056174199[48] = 0.0;
   out_4026143580056174199[49] = 0.0;
   out_4026143580056174199[50] = 1.0;
   out_4026143580056174199[51] = 0.0;
   out_4026143580056174199[52] = 0.0;
   out_4026143580056174199[53] = 0.0;
   out_4026143580056174199[54] = 0.0;
   out_4026143580056174199[55] = 0.0;
   out_4026143580056174199[56] = 0.0;
   out_4026143580056174199[57] = 0.0;
   out_4026143580056174199[58] = 0.0;
   out_4026143580056174199[59] = 0.0;
   out_4026143580056174199[60] = 1.0;
   out_4026143580056174199[61] = 0.0;
   out_4026143580056174199[62] = 0.0;
   out_4026143580056174199[63] = 0.0;
   out_4026143580056174199[64] = 0.0;
   out_4026143580056174199[65] = 0.0;
   out_4026143580056174199[66] = 0.0;
   out_4026143580056174199[67] = 0.0;
   out_4026143580056174199[68] = 0.0;
   out_4026143580056174199[69] = 0.0;
   out_4026143580056174199[70] = 1.0;
   out_4026143580056174199[71] = 0.0;
   out_4026143580056174199[72] = 0.0;
   out_4026143580056174199[73] = 0.0;
   out_4026143580056174199[74] = 0.0;
   out_4026143580056174199[75] = 0.0;
   out_4026143580056174199[76] = 0.0;
   out_4026143580056174199[77] = 0.0;
   out_4026143580056174199[78] = 0.0;
   out_4026143580056174199[79] = 0.0;
   out_4026143580056174199[80] = 1.0;
}
void f_fun(double *state, double dt, double *out_3373078638913228598) {
   out_3373078638913228598[0] = state[0];
   out_3373078638913228598[1] = state[1];
   out_3373078638913228598[2] = state[2];
   out_3373078638913228598[3] = state[3];
   out_3373078638913228598[4] = state[4];
   out_3373078638913228598[5] = dt*((-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]))*state[6] - 9.8100000000000005*state[8] + stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*state[1]) + (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*state[4])) + state[5];
   out_3373078638913228598[6] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*state[4])) + state[6];
   out_3373078638913228598[7] = state[7];
   out_3373078638913228598[8] = state[8];
}
void F_fun(double *state, double dt, double *out_6092522936972867034) {
   out_6092522936972867034[0] = 1;
   out_6092522936972867034[1] = 0;
   out_6092522936972867034[2] = 0;
   out_6092522936972867034[3] = 0;
   out_6092522936972867034[4] = 0;
   out_6092522936972867034[5] = 0;
   out_6092522936972867034[6] = 0;
   out_6092522936972867034[7] = 0;
   out_6092522936972867034[8] = 0;
   out_6092522936972867034[9] = 0;
   out_6092522936972867034[10] = 1;
   out_6092522936972867034[11] = 0;
   out_6092522936972867034[12] = 0;
   out_6092522936972867034[13] = 0;
   out_6092522936972867034[14] = 0;
   out_6092522936972867034[15] = 0;
   out_6092522936972867034[16] = 0;
   out_6092522936972867034[17] = 0;
   out_6092522936972867034[18] = 0;
   out_6092522936972867034[19] = 0;
   out_6092522936972867034[20] = 1;
   out_6092522936972867034[21] = 0;
   out_6092522936972867034[22] = 0;
   out_6092522936972867034[23] = 0;
   out_6092522936972867034[24] = 0;
   out_6092522936972867034[25] = 0;
   out_6092522936972867034[26] = 0;
   out_6092522936972867034[27] = 0;
   out_6092522936972867034[28] = 0;
   out_6092522936972867034[29] = 0;
   out_6092522936972867034[30] = 1;
   out_6092522936972867034[31] = 0;
   out_6092522936972867034[32] = 0;
   out_6092522936972867034[33] = 0;
   out_6092522936972867034[34] = 0;
   out_6092522936972867034[35] = 0;
   out_6092522936972867034[36] = 0;
   out_6092522936972867034[37] = 0;
   out_6092522936972867034[38] = 0;
   out_6092522936972867034[39] = 0;
   out_6092522936972867034[40] = 1;
   out_6092522936972867034[41] = 0;
   out_6092522936972867034[42] = 0;
   out_6092522936972867034[43] = 0;
   out_6092522936972867034[44] = 0;
   out_6092522936972867034[45] = dt*(stiffness_front*(-state[2] - state[3] + state[7])/(mass*state[1]) + (-stiffness_front - stiffness_rear)*state[5]/(mass*state[4]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[6]/(mass*state[4]));
   out_6092522936972867034[46] = -dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*pow(state[1], 2));
   out_6092522936972867034[47] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_6092522936972867034[48] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_6092522936972867034[49] = dt*((-1 - (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*pow(state[4], 2)))*state[6] - (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*pow(state[4], 2)));
   out_6092522936972867034[50] = dt*(-stiffness_front*state[0] - stiffness_rear*state[0])/(mass*state[4]) + 1;
   out_6092522936972867034[51] = dt*(-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]));
   out_6092522936972867034[52] = dt*stiffness_front*state[0]/(mass*state[1]);
   out_6092522936972867034[53] = -9.8100000000000005*dt;
   out_6092522936972867034[54] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front - pow(center_to_rear, 2)*stiffness_rear)*state[6]/(rotational_inertia*state[4]));
   out_6092522936972867034[55] = -center_to_front*dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*pow(state[1], 2));
   out_6092522936972867034[56] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6092522936972867034[57] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6092522936972867034[58] = dt*(-(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*pow(state[4], 2)) - (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*pow(state[4], 2)));
   out_6092522936972867034[59] = dt*(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(rotational_inertia*state[4]);
   out_6092522936972867034[60] = dt*(-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])/(rotational_inertia*state[4]) + 1;
   out_6092522936972867034[61] = center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6092522936972867034[62] = 0;
   out_6092522936972867034[63] = 0;
   out_6092522936972867034[64] = 0;
   out_6092522936972867034[65] = 0;
   out_6092522936972867034[66] = 0;
   out_6092522936972867034[67] = 0;
   out_6092522936972867034[68] = 0;
   out_6092522936972867034[69] = 0;
   out_6092522936972867034[70] = 1;
   out_6092522936972867034[71] = 0;
   out_6092522936972867034[72] = 0;
   out_6092522936972867034[73] = 0;
   out_6092522936972867034[74] = 0;
   out_6092522936972867034[75] = 0;
   out_6092522936972867034[76] = 0;
   out_6092522936972867034[77] = 0;
   out_6092522936972867034[78] = 0;
   out_6092522936972867034[79] = 0;
   out_6092522936972867034[80] = 1;
}
void h_25(double *state, double *unused, double *out_1309676816367692850) {
   out_1309676816367692850[0] = state[6];
}
void H_25(double *state, double *unused, double *out_5227412267741140180) {
   out_5227412267741140180[0] = 0;
   out_5227412267741140180[1] = 0;
   out_5227412267741140180[2] = 0;
   out_5227412267741140180[3] = 0;
   out_5227412267741140180[4] = 0;
   out_5227412267741140180[5] = 0;
   out_5227412267741140180[6] = 1;
   out_5227412267741140180[7] = 0;
   out_5227412267741140180[8] = 0;
}
void h_24(double *state, double *unused, double *out_4423511646179746228) {
   out_4423511646179746228[0] = state[4];
   out_4423511646179746228[1] = state[5];
}
void H_24(double *state, double *unused, double *out_3054762668735640614) {
   out_3054762668735640614[0] = 0;
   out_3054762668735640614[1] = 0;
   out_3054762668735640614[2] = 0;
   out_3054762668735640614[3] = 0;
   out_3054762668735640614[4] = 1;
   out_3054762668735640614[5] = 0;
   out_3054762668735640614[6] = 0;
   out_3054762668735640614[7] = 0;
   out_3054762668735640614[8] = 0;
   out_3054762668735640614[9] = 0;
   out_3054762668735640614[10] = 0;
   out_3054762668735640614[11] = 0;
   out_3054762668735640614[12] = 0;
   out_3054762668735640614[13] = 0;
   out_3054762668735640614[14] = 1;
   out_3054762668735640614[15] = 0;
   out_3054762668735640614[16] = 0;
   out_3054762668735640614[17] = 0;
}
void h_30(double *state, double *unused, double *out_1584870878652198739) {
   out_1584870878652198739[0] = state[4];
}
void H_30(double *state, double *unused, double *out_6302641464476794681) {
   out_6302641464476794681[0] = 0;
   out_6302641464476794681[1] = 0;
   out_6302641464476794681[2] = 0;
   out_6302641464476794681[3] = 0;
   out_6302641464476794681[4] = 1;
   out_6302641464476794681[5] = 0;
   out_6302641464476794681[6] = 0;
   out_6302641464476794681[7] = 0;
   out_6302641464476794681[8] = 0;
}
void h_26(double *state, double *unused, double *out_7567794717958340492) {
   out_7567794717958340492[0] = state[7];
}
void H_26(double *state, double *unused, double *out_8531938237501940781) {
   out_8531938237501940781[0] = 0;
   out_8531938237501940781[1] = 0;
   out_8531938237501940781[2] = 0;
   out_8531938237501940781[3] = 0;
   out_8531938237501940781[4] = 0;
   out_8531938237501940781[5] = 0;
   out_8531938237501940781[6] = 0;
   out_8531938237501940781[7] = 1;
   out_8531938237501940781[8] = 0;
}
void h_27(double *state, double *unused, double *out_4448308097626045106) {
   out_4448308097626045106[0] = state[3];
}
void H_27(double *state, double *unused, double *out_8477404776277219592) {
   out_8477404776277219592[0] = 0;
   out_8477404776277219592[1] = 0;
   out_8477404776277219592[2] = 0;
   out_8477404776277219592[3] = 1;
   out_8477404776277219592[4] = 0;
   out_8477404776277219592[5] = 0;
   out_8477404776277219592[6] = 0;
   out_8477404776277219592[7] = 0;
   out_8477404776277219592[8] = 0;
}
void h_29(double *state, double *unused, double *out_1451915172792133946) {
   out_1451915172792133946[0] = state[1];
}
void H_29(double *state, double *unused, double *out_8255976570562780991) {
   out_8255976570562780991[0] = 0;
   out_8255976570562780991[1] = 1;
   out_8255976570562780991[2] = 0;
   out_8255976570562780991[3] = 0;
   out_8255976570562780991[4] = 0;
   out_8255976570562780991[5] = 0;
   out_8255976570562780991[6] = 0;
   out_8255976570562780991[7] = 0;
   out_8255976570562780991[8] = 0;
}
void h_28(double *state, double *unused, double *out_553365170034800539) {
   out_553365170034800539[0] = state[0];
}
void H_28(double *state, double *unused, double *out_3173577553493250417) {
   out_3173577553493250417[0] = 1;
   out_3173577553493250417[1] = 0;
   out_3173577553493250417[2] = 0;
   out_3173577553493250417[3] = 0;
   out_3173577553493250417[4] = 0;
   out_3173577553493250417[5] = 0;
   out_3173577553493250417[6] = 0;
   out_3173577553493250417[7] = 0;
   out_3173577553493250417[8] = 0;
}
void h_31(double *state, double *unused, double *out_7999349972658007584) {
   out_7999349972658007584[0] = state[8];
}
void H_31(double *state, double *unused, double *out_6142656555456594183) {
   out_6142656555456594183[0] = 0;
   out_6142656555456594183[1] = 0;
   out_6142656555456594183[2] = 0;
   out_6142656555456594183[3] = 0;
   out_6142656555456594183[4] = 0;
   out_6142656555456594183[5] = 0;
   out_6142656555456594183[6] = 0;
   out_6142656555456594183[7] = 0;
   out_6142656555456594183[8] = 1;
}
#include <eigen3/Eigen/Dense>
#include <iostream>

typedef Eigen::Matrix<double, DIM, DIM, Eigen::RowMajor> DDM;
typedef Eigen::Matrix<double, EDIM, EDIM, Eigen::RowMajor> EEM;
typedef Eigen::Matrix<double, DIM, EDIM, Eigen::RowMajor> DEM;

void predict(double *in_x, double *in_P, double *in_Q, double dt) {
  typedef Eigen::Matrix<double, MEDIM, MEDIM, Eigen::RowMajor> RRM;

  double nx[DIM] = {0};
  double in_F[EDIM*EDIM] = {0};

  // functions from sympy
  f_fun(in_x, dt, nx);
  F_fun(in_x, dt, in_F);


  EEM F(in_F);
  EEM P(in_P);
  EEM Q(in_Q);

  RRM F_main = F.topLeftCorner(MEDIM, MEDIM);
  P.topLeftCorner(MEDIM, MEDIM) = (F_main * P.topLeftCorner(MEDIM, MEDIM)) * F_main.transpose();
  P.topRightCorner(MEDIM, EDIM - MEDIM) = F_main * P.topRightCorner(MEDIM, EDIM - MEDIM);
  P.bottomLeftCorner(EDIM - MEDIM, MEDIM) = P.bottomLeftCorner(EDIM - MEDIM, MEDIM) * F_main.transpose();

  P = P + dt*Q;

  // copy out state
  memcpy(in_x, nx, DIM * sizeof(double));
  memcpy(in_P, P.data(), EDIM * EDIM * sizeof(double));
}

// note: extra_args dim only correct when null space projecting
// otherwise 1
template <int ZDIM, int EADIM, bool MAHA_TEST>
void update(double *in_x, double *in_P, Hfun h_fun, Hfun H_fun, Hfun Hea_fun, double *in_z, double *in_R, double *in_ea, double MAHA_THRESHOLD) {
  typedef Eigen::Matrix<double, ZDIM, ZDIM, Eigen::RowMajor> ZZM;
  typedef Eigen::Matrix<double, ZDIM, DIM, Eigen::RowMajor> ZDM;
  typedef Eigen::Matrix<double, Eigen::Dynamic, EDIM, Eigen::RowMajor> XEM;
  //typedef Eigen::Matrix<double, EDIM, ZDIM, Eigen::RowMajor> EZM;
  typedef Eigen::Matrix<double, Eigen::Dynamic, 1> X1M;
  typedef Eigen::Matrix<double, Eigen::Dynamic, Eigen::Dynamic, Eigen::RowMajor> XXM;

  double in_hx[ZDIM] = {0};
  double in_H[ZDIM * DIM] = {0};
  double in_H_mod[EDIM * DIM] = {0};
  double delta_x[EDIM] = {0};
  double x_new[DIM] = {0};


  // state x, P
  Eigen::Matrix<double, ZDIM, 1> z(in_z);
  EEM P(in_P);
  ZZM pre_R(in_R);

  // functions from sympy
  h_fun(in_x, in_ea, in_hx);
  H_fun(in_x, in_ea, in_H);
  ZDM pre_H(in_H);

  // get y (y = z - hx)
  Eigen::Matrix<double, ZDIM, 1> pre_y(in_hx); pre_y = z - pre_y;
  X1M y; XXM H; XXM R;
  if (Hea_fun){
    typedef Eigen::Matrix<double, ZDIM, EADIM, Eigen::RowMajor> ZAM;
    double in_Hea[ZDIM * EADIM] = {0};
    Hea_fun(in_x, in_ea, in_Hea);
    ZAM Hea(in_Hea);
    XXM A = Hea.transpose().fullPivLu().kernel();


    y = A.transpose() * pre_y;
    H = A.transpose() * pre_H;
    R = A.transpose() * pre_R * A;
  } else {
    y = pre_y;
    H = pre_H;
    R = pre_R;
  }
  // get modified H
  H_mod_fun(in_x, in_H_mod);
  DEM H_mod(in_H_mod);
  XEM H_err = H * H_mod;

  // Do mahalobis distance test
  if (MAHA_TEST){
    XXM a = (H_err * P * H_err.transpose() + R).inverse();
    double maha_dist = y.transpose() * a * y;
    if (maha_dist > MAHA_THRESHOLD){
      R = 1.0e16 * R;
    }
  }

  // Outlier resilient weighting
  double weight = 1;//(1.5)/(1 + y.squaredNorm()/R.sum());

  // kalman gains and I_KH
  XXM S = ((H_err * P) * H_err.transpose()) + R/weight;
  XEM KT = S.fullPivLu().solve(H_err * P.transpose());
  //EZM K = KT.transpose(); TODO: WHY DOES THIS NOT COMPILE?
  //EZM K = S.fullPivLu().solve(H_err * P.transpose()).transpose();
  //std::cout << "Here is the matrix rot:\n" << K << std::endl;
  EEM I_KH = Eigen::Matrix<double, EDIM, EDIM>::Identity() - (KT.transpose() * H_err);

  // update state by injecting dx
  Eigen::Matrix<double, EDIM, 1> dx(delta_x);
  dx  = (KT.transpose() * y);
  memcpy(delta_x, dx.data(), EDIM * sizeof(double));
  err_fun(in_x, delta_x, x_new);
  Eigen::Matrix<double, DIM, 1> x(x_new);

  // update cov
  P = ((I_KH * P) * I_KH.transpose()) + ((KT.transpose() * R) * KT);

  // copy out state
  memcpy(in_x, x.data(), DIM * sizeof(double));
  memcpy(in_P, P.data(), EDIM * EDIM * sizeof(double));
  memcpy(in_z, y.data(), y.rows() * sizeof(double));
}




}
extern "C" {

void car_update_25(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_25, H_25, NULL, in_z, in_R, in_ea, MAHA_THRESH_25);
}
void car_update_24(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<2, 3, 0>(in_x, in_P, h_24, H_24, NULL, in_z, in_R, in_ea, MAHA_THRESH_24);
}
void car_update_30(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_30, H_30, NULL, in_z, in_R, in_ea, MAHA_THRESH_30);
}
void car_update_26(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_26, H_26, NULL, in_z, in_R, in_ea, MAHA_THRESH_26);
}
void car_update_27(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_27, H_27, NULL, in_z, in_R, in_ea, MAHA_THRESH_27);
}
void car_update_29(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_29, H_29, NULL, in_z, in_R, in_ea, MAHA_THRESH_29);
}
void car_update_28(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_28, H_28, NULL, in_z, in_R, in_ea, MAHA_THRESH_28);
}
void car_update_31(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<1, 3, 0>(in_x, in_P, h_31, H_31, NULL, in_z, in_R, in_ea, MAHA_THRESH_31);
}
void car_err_fun(double *nom_x, double *delta_x, double *out_6683838083640474803) {
  err_fun(nom_x, delta_x, out_6683838083640474803);
}
void car_inv_err_fun(double *nom_x, double *true_x, double *out_6856026880379033209) {
  inv_err_fun(nom_x, true_x, out_6856026880379033209);
}
void car_H_mod_fun(double *state, double *out_4026143580056174199) {
  H_mod_fun(state, out_4026143580056174199);
}
void car_f_fun(double *state, double dt, double *out_3373078638913228598) {
  f_fun(state,  dt, out_3373078638913228598);
}
void car_F_fun(double *state, double dt, double *out_6092522936972867034) {
  F_fun(state,  dt, out_6092522936972867034);
}
void car_h_25(double *state, double *unused, double *out_1309676816367692850) {
  h_25(state, unused, out_1309676816367692850);
}
void car_H_25(double *state, double *unused, double *out_5227412267741140180) {
  H_25(state, unused, out_5227412267741140180);
}
void car_h_24(double *state, double *unused, double *out_4423511646179746228) {
  h_24(state, unused, out_4423511646179746228);
}
void car_H_24(double *state, double *unused, double *out_3054762668735640614) {
  H_24(state, unused, out_3054762668735640614);
}
void car_h_30(double *state, double *unused, double *out_1584870878652198739) {
  h_30(state, unused, out_1584870878652198739);
}
void car_H_30(double *state, double *unused, double *out_6302641464476794681) {
  H_30(state, unused, out_6302641464476794681);
}
void car_h_26(double *state, double *unused, double *out_7567794717958340492) {
  h_26(state, unused, out_7567794717958340492);
}
void car_H_26(double *state, double *unused, double *out_8531938237501940781) {
  H_26(state, unused, out_8531938237501940781);
}
void car_h_27(double *state, double *unused, double *out_4448308097626045106) {
  h_27(state, unused, out_4448308097626045106);
}
void car_H_27(double *state, double *unused, double *out_8477404776277219592) {
  H_27(state, unused, out_8477404776277219592);
}
void car_h_29(double *state, double *unused, double *out_1451915172792133946) {
  h_29(state, unused, out_1451915172792133946);
}
void car_H_29(double *state, double *unused, double *out_8255976570562780991) {
  H_29(state, unused, out_8255976570562780991);
}
void car_h_28(double *state, double *unused, double *out_553365170034800539) {
  h_28(state, unused, out_553365170034800539);
}
void car_H_28(double *state, double *unused, double *out_3173577553493250417) {
  H_28(state, unused, out_3173577553493250417);
}
void car_h_31(double *state, double *unused, double *out_7999349972658007584) {
  h_31(state, unused, out_7999349972658007584);
}
void car_H_31(double *state, double *unused, double *out_6142656555456594183) {
  H_31(state, unused, out_6142656555456594183);
}
void car_predict(double *in_x, double *in_P, double *in_Q, double dt) {
  predict(in_x, in_P, in_Q, dt);
}
void car_set_mass(double x) {
  set_mass(x);
}
void car_set_rotational_inertia(double x) {
  set_rotational_inertia(x);
}
void car_set_center_to_front(double x) {
  set_center_to_front(x);
}
void car_set_center_to_rear(double x) {
  set_center_to_rear(x);
}
void car_set_stiffness_front(double x) {
  set_stiffness_front(x);
}
void car_set_stiffness_rear(double x) {
  set_stiffness_rear(x);
}
}

const EKF car = {
  .name = "car",
  .kinds = { 25, 24, 30, 26, 27, 29, 28, 31 },
  .feature_kinds = {  },
  .f_fun = car_f_fun,
  .F_fun = car_F_fun,
  .err_fun = car_err_fun,
  .inv_err_fun = car_inv_err_fun,
  .H_mod_fun = car_H_mod_fun,
  .predict = car_predict,
  .hs = {
    { 25, car_h_25 },
    { 24, car_h_24 },
    { 30, car_h_30 },
    { 26, car_h_26 },
    { 27, car_h_27 },
    { 29, car_h_29 },
    { 28, car_h_28 },
    { 31, car_h_31 },
  },
  .Hs = {
    { 25, car_H_25 },
    { 24, car_H_24 },
    { 30, car_H_30 },
    { 26, car_H_26 },
    { 27, car_H_27 },
    { 29, car_H_29 },
    { 28, car_H_28 },
    { 31, car_H_31 },
  },
  .updates = {
    { 25, car_update_25 },
    { 24, car_update_24 },
    { 30, car_update_30 },
    { 26, car_update_26 },
    { 27, car_update_27 },
    { 29, car_update_29 },
    { 28, car_update_28 },
    { 31, car_update_31 },
  },
  .Hes = {
  },
  .sets = {
    { "mass", car_set_mass },
    { "rotational_inertia", car_set_rotational_inertia },
    { "center_to_front", car_set_center_to_front },
    { "center_to_rear", car_set_center_to_rear },
    { "stiffness_front", car_set_stiffness_front },
    { "stiffness_rear", car_set_stiffness_rear },
  },
  .extra_routines = {
  },
};

ekf_lib_init(car)
