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
void err_fun(double *nom_x, double *delta_x, double *out_6551103259703775122) {
   out_6551103259703775122[0] = delta_x[0] + nom_x[0];
   out_6551103259703775122[1] = delta_x[1] + nom_x[1];
   out_6551103259703775122[2] = delta_x[2] + nom_x[2];
   out_6551103259703775122[3] = delta_x[3] + nom_x[3];
   out_6551103259703775122[4] = delta_x[4] + nom_x[4];
   out_6551103259703775122[5] = delta_x[5] + nom_x[5];
   out_6551103259703775122[6] = delta_x[6] + nom_x[6];
   out_6551103259703775122[7] = delta_x[7] + nom_x[7];
   out_6551103259703775122[8] = delta_x[8] + nom_x[8];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_2415754531007523420) {
   out_2415754531007523420[0] = -nom_x[0] + true_x[0];
   out_2415754531007523420[1] = -nom_x[1] + true_x[1];
   out_2415754531007523420[2] = -nom_x[2] + true_x[2];
   out_2415754531007523420[3] = -nom_x[3] + true_x[3];
   out_2415754531007523420[4] = -nom_x[4] + true_x[4];
   out_2415754531007523420[5] = -nom_x[5] + true_x[5];
   out_2415754531007523420[6] = -nom_x[6] + true_x[6];
   out_2415754531007523420[7] = -nom_x[7] + true_x[7];
   out_2415754531007523420[8] = -nom_x[8] + true_x[8];
}
void H_mod_fun(double *state, double *out_41438823082055976) {
   out_41438823082055976[0] = 1.0;
   out_41438823082055976[1] = 0.0;
   out_41438823082055976[2] = 0.0;
   out_41438823082055976[3] = 0.0;
   out_41438823082055976[4] = 0.0;
   out_41438823082055976[5] = 0.0;
   out_41438823082055976[6] = 0.0;
   out_41438823082055976[7] = 0.0;
   out_41438823082055976[8] = 0.0;
   out_41438823082055976[9] = 0.0;
   out_41438823082055976[10] = 1.0;
   out_41438823082055976[11] = 0.0;
   out_41438823082055976[12] = 0.0;
   out_41438823082055976[13] = 0.0;
   out_41438823082055976[14] = 0.0;
   out_41438823082055976[15] = 0.0;
   out_41438823082055976[16] = 0.0;
   out_41438823082055976[17] = 0.0;
   out_41438823082055976[18] = 0.0;
   out_41438823082055976[19] = 0.0;
   out_41438823082055976[20] = 1.0;
   out_41438823082055976[21] = 0.0;
   out_41438823082055976[22] = 0.0;
   out_41438823082055976[23] = 0.0;
   out_41438823082055976[24] = 0.0;
   out_41438823082055976[25] = 0.0;
   out_41438823082055976[26] = 0.0;
   out_41438823082055976[27] = 0.0;
   out_41438823082055976[28] = 0.0;
   out_41438823082055976[29] = 0.0;
   out_41438823082055976[30] = 1.0;
   out_41438823082055976[31] = 0.0;
   out_41438823082055976[32] = 0.0;
   out_41438823082055976[33] = 0.0;
   out_41438823082055976[34] = 0.0;
   out_41438823082055976[35] = 0.0;
   out_41438823082055976[36] = 0.0;
   out_41438823082055976[37] = 0.0;
   out_41438823082055976[38] = 0.0;
   out_41438823082055976[39] = 0.0;
   out_41438823082055976[40] = 1.0;
   out_41438823082055976[41] = 0.0;
   out_41438823082055976[42] = 0.0;
   out_41438823082055976[43] = 0.0;
   out_41438823082055976[44] = 0.0;
   out_41438823082055976[45] = 0.0;
   out_41438823082055976[46] = 0.0;
   out_41438823082055976[47] = 0.0;
   out_41438823082055976[48] = 0.0;
   out_41438823082055976[49] = 0.0;
   out_41438823082055976[50] = 1.0;
   out_41438823082055976[51] = 0.0;
   out_41438823082055976[52] = 0.0;
   out_41438823082055976[53] = 0.0;
   out_41438823082055976[54] = 0.0;
   out_41438823082055976[55] = 0.0;
   out_41438823082055976[56] = 0.0;
   out_41438823082055976[57] = 0.0;
   out_41438823082055976[58] = 0.0;
   out_41438823082055976[59] = 0.0;
   out_41438823082055976[60] = 1.0;
   out_41438823082055976[61] = 0.0;
   out_41438823082055976[62] = 0.0;
   out_41438823082055976[63] = 0.0;
   out_41438823082055976[64] = 0.0;
   out_41438823082055976[65] = 0.0;
   out_41438823082055976[66] = 0.0;
   out_41438823082055976[67] = 0.0;
   out_41438823082055976[68] = 0.0;
   out_41438823082055976[69] = 0.0;
   out_41438823082055976[70] = 1.0;
   out_41438823082055976[71] = 0.0;
   out_41438823082055976[72] = 0.0;
   out_41438823082055976[73] = 0.0;
   out_41438823082055976[74] = 0.0;
   out_41438823082055976[75] = 0.0;
   out_41438823082055976[76] = 0.0;
   out_41438823082055976[77] = 0.0;
   out_41438823082055976[78] = 0.0;
   out_41438823082055976[79] = 0.0;
   out_41438823082055976[80] = 1.0;
}
void f_fun(double *state, double dt, double *out_5013205576626414563) {
   out_5013205576626414563[0] = state[0];
   out_5013205576626414563[1] = state[1];
   out_5013205576626414563[2] = state[2];
   out_5013205576626414563[3] = state[3];
   out_5013205576626414563[4] = state[4];
   out_5013205576626414563[5] = dt*((-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]))*state[6] - 9.8100000000000005*state[8] + stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*state[1]) + (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*state[4])) + state[5];
   out_5013205576626414563[6] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*state[4])) + state[6];
   out_5013205576626414563[7] = state[7];
   out_5013205576626414563[8] = state[8];
}
void F_fun(double *state, double dt, double *out_7245822136516341571) {
   out_7245822136516341571[0] = 1;
   out_7245822136516341571[1] = 0;
   out_7245822136516341571[2] = 0;
   out_7245822136516341571[3] = 0;
   out_7245822136516341571[4] = 0;
   out_7245822136516341571[5] = 0;
   out_7245822136516341571[6] = 0;
   out_7245822136516341571[7] = 0;
   out_7245822136516341571[8] = 0;
   out_7245822136516341571[9] = 0;
   out_7245822136516341571[10] = 1;
   out_7245822136516341571[11] = 0;
   out_7245822136516341571[12] = 0;
   out_7245822136516341571[13] = 0;
   out_7245822136516341571[14] = 0;
   out_7245822136516341571[15] = 0;
   out_7245822136516341571[16] = 0;
   out_7245822136516341571[17] = 0;
   out_7245822136516341571[18] = 0;
   out_7245822136516341571[19] = 0;
   out_7245822136516341571[20] = 1;
   out_7245822136516341571[21] = 0;
   out_7245822136516341571[22] = 0;
   out_7245822136516341571[23] = 0;
   out_7245822136516341571[24] = 0;
   out_7245822136516341571[25] = 0;
   out_7245822136516341571[26] = 0;
   out_7245822136516341571[27] = 0;
   out_7245822136516341571[28] = 0;
   out_7245822136516341571[29] = 0;
   out_7245822136516341571[30] = 1;
   out_7245822136516341571[31] = 0;
   out_7245822136516341571[32] = 0;
   out_7245822136516341571[33] = 0;
   out_7245822136516341571[34] = 0;
   out_7245822136516341571[35] = 0;
   out_7245822136516341571[36] = 0;
   out_7245822136516341571[37] = 0;
   out_7245822136516341571[38] = 0;
   out_7245822136516341571[39] = 0;
   out_7245822136516341571[40] = 1;
   out_7245822136516341571[41] = 0;
   out_7245822136516341571[42] = 0;
   out_7245822136516341571[43] = 0;
   out_7245822136516341571[44] = 0;
   out_7245822136516341571[45] = dt*(stiffness_front*(-state[2] - state[3] + state[7])/(mass*state[1]) + (-stiffness_front - stiffness_rear)*state[5]/(mass*state[4]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[6]/(mass*state[4]));
   out_7245822136516341571[46] = -dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*pow(state[1], 2));
   out_7245822136516341571[47] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_7245822136516341571[48] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_7245822136516341571[49] = dt*((-1 - (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*pow(state[4], 2)))*state[6] - (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*pow(state[4], 2)));
   out_7245822136516341571[50] = dt*(-stiffness_front*state[0] - stiffness_rear*state[0])/(mass*state[4]) + 1;
   out_7245822136516341571[51] = dt*(-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]));
   out_7245822136516341571[52] = dt*stiffness_front*state[0]/(mass*state[1]);
   out_7245822136516341571[53] = -9.8100000000000005*dt;
   out_7245822136516341571[54] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front - pow(center_to_rear, 2)*stiffness_rear)*state[6]/(rotational_inertia*state[4]));
   out_7245822136516341571[55] = -center_to_front*dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*pow(state[1], 2));
   out_7245822136516341571[56] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_7245822136516341571[57] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_7245822136516341571[58] = dt*(-(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*pow(state[4], 2)) - (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*pow(state[4], 2)));
   out_7245822136516341571[59] = dt*(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(rotational_inertia*state[4]);
   out_7245822136516341571[60] = dt*(-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])/(rotational_inertia*state[4]) + 1;
   out_7245822136516341571[61] = center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_7245822136516341571[62] = 0;
   out_7245822136516341571[63] = 0;
   out_7245822136516341571[64] = 0;
   out_7245822136516341571[65] = 0;
   out_7245822136516341571[66] = 0;
   out_7245822136516341571[67] = 0;
   out_7245822136516341571[68] = 0;
   out_7245822136516341571[69] = 0;
   out_7245822136516341571[70] = 1;
   out_7245822136516341571[71] = 0;
   out_7245822136516341571[72] = 0;
   out_7245822136516341571[73] = 0;
   out_7245822136516341571[74] = 0;
   out_7245822136516341571[75] = 0;
   out_7245822136516341571[76] = 0;
   out_7245822136516341571[77] = 0;
   out_7245822136516341571[78] = 0;
   out_7245822136516341571[79] = 0;
   out_7245822136516341571[80] = 1;
}
void h_25(double *state, double *unused, double *out_7104640704156953578) {
   out_7104640704156953578[0] = state[6];
}
void H_25(double *state, double *unused, double *out_3910572192760404341) {
   out_3910572192760404341[0] = 0;
   out_3910572192760404341[1] = 0;
   out_3910572192760404341[2] = 0;
   out_3910572192760404341[3] = 0;
   out_3910572192760404341[4] = 0;
   out_3910572192760404341[5] = 0;
   out_3910572192760404341[6] = 1;
   out_3910572192760404341[7] = 0;
   out_3910572192760404341[8] = 0;
}
void h_24(double *state, double *unused, double *out_5629923533973327994) {
   out_5629923533973327994[0] = state[4];
   out_5629923533973327994[1] = state[5];
}
void H_24(double *state, double *unused, double *out_6083221791765903907) {
   out_6083221791765903907[0] = 0;
   out_6083221791765903907[1] = 0;
   out_6083221791765903907[2] = 0;
   out_6083221791765903907[3] = 0;
   out_6083221791765903907[4] = 1;
   out_6083221791765903907[5] = 0;
   out_6083221791765903907[6] = 0;
   out_6083221791765903907[7] = 0;
   out_6083221791765903907[8] = 0;
   out_6083221791765903907[9] = 0;
   out_6083221791765903907[10] = 0;
   out_6083221791765903907[11] = 0;
   out_6083221791765903907[12] = 0;
   out_6083221791765903907[13] = 0;
   out_6083221791765903907[14] = 1;
   out_6083221791765903907[15] = 0;
   out_6083221791765903907[16] = 0;
   out_6083221791765903907[17] = 0;
}
void h_30(double *state, double *unused, double *out_3467191175902931228) {
   out_3467191175902931228[0] = state[4];
}
void H_30(double *state, double *unused, double *out_1392239234253155714) {
   out_1392239234253155714[0] = 0;
   out_1392239234253155714[1] = 0;
   out_1392239234253155714[2] = 0;
   out_1392239234253155714[3] = 0;
   out_1392239234253155714[4] = 1;
   out_1392239234253155714[5] = 0;
   out_1392239234253155714[6] = 0;
   out_1392239234253155714[7] = 0;
   out_1392239234253155714[8] = 0;
}
void h_26(double *state, double *unused, double *out_4449275269238229340) {
   out_4449275269238229340[0] = state[7];
}
void H_26(double *state, double *unused, double *out_606046222999603740) {
   out_606046222999603740[0] = 0;
   out_606046222999603740[1] = 0;
   out_606046222999603740[2] = 0;
   out_606046222999603740[3] = 0;
   out_606046222999603740[4] = 0;
   out_606046222999603740[5] = 0;
   out_606046222999603740[6] = 0;
   out_606046222999603740[7] = 1;
   out_606046222999603740[8] = 0;
}
void h_27(double *state, double *unused, double *out_6501324819480476061) {
   out_6501324819480476061[0] = state[3];
}
void H_27(double *state, double *unused, double *out_3567002546053580625) {
   out_3567002546053580625[0] = 0;
   out_3567002546053580625[1] = 0;
   out_3567002546053580625[2] = 0;
   out_3567002546053580625[3] = 1;
   out_3567002546053580625[4] = 0;
   out_3567002546053580625[5] = 0;
   out_3567002546053580625[6] = 0;
   out_3567002546053580625[7] = 0;
   out_3567002546053580625[8] = 0;
}
void h_29(double *state, double *unused, double *out_2863875291226453711) {
   out_2863875291226453711[0] = state[1];
}
void H_29(double *state, double *unused, double *out_882007889938763530) {
   out_882007889938763530[0] = 0;
   out_882007889938763530[1] = 1;
   out_882007889938763530[2] = 0;
   out_882007889938763530[3] = 0;
   out_882007889938763530[4] = 0;
   out_882007889938763530[5] = 0;
   out_882007889938763530[6] = 0;
   out_882007889938763530[7] = 0;
   out_882007889938763530[8] = 0;
}
void h_28(double *state, double *unused, double *out_5743474674319657251) {
   out_5743474674319657251[0] = state[0];
}
void H_28(double *state, double *unused, double *out_5964406907008294104) {
   out_5964406907008294104[0] = 1;
   out_5964406907008294104[1] = 0;
   out_5964406907008294104[2] = 0;
   out_5964406907008294104[3] = 0;
   out_5964406907008294104[4] = 0;
   out_5964406907008294104[5] = 0;
   out_5964406907008294104[6] = 0;
   out_5964406907008294104[7] = 0;
   out_5964406907008294104[8] = 0;
}
void h_31(double *state, double *unused, double *out_355918060091934747) {
   out_355918060091934747[0] = state[8];
}
void H_31(double *state, double *unused, double *out_1232254325232955216) {
   out_1232254325232955216[0] = 0;
   out_1232254325232955216[1] = 0;
   out_1232254325232955216[2] = 0;
   out_1232254325232955216[3] = 0;
   out_1232254325232955216[4] = 0;
   out_1232254325232955216[5] = 0;
   out_1232254325232955216[6] = 0;
   out_1232254325232955216[7] = 0;
   out_1232254325232955216[8] = 1;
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
void car_err_fun(double *nom_x, double *delta_x, double *out_6551103259703775122) {
  err_fun(nom_x, delta_x, out_6551103259703775122);
}
void car_inv_err_fun(double *nom_x, double *true_x, double *out_2415754531007523420) {
  inv_err_fun(nom_x, true_x, out_2415754531007523420);
}
void car_H_mod_fun(double *state, double *out_41438823082055976) {
  H_mod_fun(state, out_41438823082055976);
}
void car_f_fun(double *state, double dt, double *out_5013205576626414563) {
  f_fun(state,  dt, out_5013205576626414563);
}
void car_F_fun(double *state, double dt, double *out_7245822136516341571) {
  F_fun(state,  dt, out_7245822136516341571);
}
void car_h_25(double *state, double *unused, double *out_7104640704156953578) {
  h_25(state, unused, out_7104640704156953578);
}
void car_H_25(double *state, double *unused, double *out_3910572192760404341) {
  H_25(state, unused, out_3910572192760404341);
}
void car_h_24(double *state, double *unused, double *out_5629923533973327994) {
  h_24(state, unused, out_5629923533973327994);
}
void car_H_24(double *state, double *unused, double *out_6083221791765903907) {
  H_24(state, unused, out_6083221791765903907);
}
void car_h_30(double *state, double *unused, double *out_3467191175902931228) {
  h_30(state, unused, out_3467191175902931228);
}
void car_H_30(double *state, double *unused, double *out_1392239234253155714) {
  H_30(state, unused, out_1392239234253155714);
}
void car_h_26(double *state, double *unused, double *out_4449275269238229340) {
  h_26(state, unused, out_4449275269238229340);
}
void car_H_26(double *state, double *unused, double *out_606046222999603740) {
  H_26(state, unused, out_606046222999603740);
}
void car_h_27(double *state, double *unused, double *out_6501324819480476061) {
  h_27(state, unused, out_6501324819480476061);
}
void car_H_27(double *state, double *unused, double *out_3567002546053580625) {
  H_27(state, unused, out_3567002546053580625);
}
void car_h_29(double *state, double *unused, double *out_2863875291226453711) {
  h_29(state, unused, out_2863875291226453711);
}
void car_H_29(double *state, double *unused, double *out_882007889938763530) {
  H_29(state, unused, out_882007889938763530);
}
void car_h_28(double *state, double *unused, double *out_5743474674319657251) {
  h_28(state, unused, out_5743474674319657251);
}
void car_H_28(double *state, double *unused, double *out_5964406907008294104) {
  H_28(state, unused, out_5964406907008294104);
}
void car_h_31(double *state, double *unused, double *out_355918060091934747) {
  h_31(state, unused, out_355918060091934747);
}
void car_H_31(double *state, double *unused, double *out_1232254325232955216) {
  H_31(state, unused, out_1232254325232955216);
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
