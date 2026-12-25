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
void err_fun(double *nom_x, double *delta_x, double *out_4976335546195242542) {
   out_4976335546195242542[0] = delta_x[0] + nom_x[0];
   out_4976335546195242542[1] = delta_x[1] + nom_x[1];
   out_4976335546195242542[2] = delta_x[2] + nom_x[2];
   out_4976335546195242542[3] = delta_x[3] + nom_x[3];
   out_4976335546195242542[4] = delta_x[4] + nom_x[4];
   out_4976335546195242542[5] = delta_x[5] + nom_x[5];
   out_4976335546195242542[6] = delta_x[6] + nom_x[6];
   out_4976335546195242542[7] = delta_x[7] + nom_x[7];
   out_4976335546195242542[8] = delta_x[8] + nom_x[8];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_3028251843549455335) {
   out_3028251843549455335[0] = -nom_x[0] + true_x[0];
   out_3028251843549455335[1] = -nom_x[1] + true_x[1];
   out_3028251843549455335[2] = -nom_x[2] + true_x[2];
   out_3028251843549455335[3] = -nom_x[3] + true_x[3];
   out_3028251843549455335[4] = -nom_x[4] + true_x[4];
   out_3028251843549455335[5] = -nom_x[5] + true_x[5];
   out_3028251843549455335[6] = -nom_x[6] + true_x[6];
   out_3028251843549455335[7] = -nom_x[7] + true_x[7];
   out_3028251843549455335[8] = -nom_x[8] + true_x[8];
}
void H_mod_fun(double *state, double *out_3814143250304649731) {
   out_3814143250304649731[0] = 1.0;
   out_3814143250304649731[1] = 0.0;
   out_3814143250304649731[2] = 0.0;
   out_3814143250304649731[3] = 0.0;
   out_3814143250304649731[4] = 0.0;
   out_3814143250304649731[5] = 0.0;
   out_3814143250304649731[6] = 0.0;
   out_3814143250304649731[7] = 0.0;
   out_3814143250304649731[8] = 0.0;
   out_3814143250304649731[9] = 0.0;
   out_3814143250304649731[10] = 1.0;
   out_3814143250304649731[11] = 0.0;
   out_3814143250304649731[12] = 0.0;
   out_3814143250304649731[13] = 0.0;
   out_3814143250304649731[14] = 0.0;
   out_3814143250304649731[15] = 0.0;
   out_3814143250304649731[16] = 0.0;
   out_3814143250304649731[17] = 0.0;
   out_3814143250304649731[18] = 0.0;
   out_3814143250304649731[19] = 0.0;
   out_3814143250304649731[20] = 1.0;
   out_3814143250304649731[21] = 0.0;
   out_3814143250304649731[22] = 0.0;
   out_3814143250304649731[23] = 0.0;
   out_3814143250304649731[24] = 0.0;
   out_3814143250304649731[25] = 0.0;
   out_3814143250304649731[26] = 0.0;
   out_3814143250304649731[27] = 0.0;
   out_3814143250304649731[28] = 0.0;
   out_3814143250304649731[29] = 0.0;
   out_3814143250304649731[30] = 1.0;
   out_3814143250304649731[31] = 0.0;
   out_3814143250304649731[32] = 0.0;
   out_3814143250304649731[33] = 0.0;
   out_3814143250304649731[34] = 0.0;
   out_3814143250304649731[35] = 0.0;
   out_3814143250304649731[36] = 0.0;
   out_3814143250304649731[37] = 0.0;
   out_3814143250304649731[38] = 0.0;
   out_3814143250304649731[39] = 0.0;
   out_3814143250304649731[40] = 1.0;
   out_3814143250304649731[41] = 0.0;
   out_3814143250304649731[42] = 0.0;
   out_3814143250304649731[43] = 0.0;
   out_3814143250304649731[44] = 0.0;
   out_3814143250304649731[45] = 0.0;
   out_3814143250304649731[46] = 0.0;
   out_3814143250304649731[47] = 0.0;
   out_3814143250304649731[48] = 0.0;
   out_3814143250304649731[49] = 0.0;
   out_3814143250304649731[50] = 1.0;
   out_3814143250304649731[51] = 0.0;
   out_3814143250304649731[52] = 0.0;
   out_3814143250304649731[53] = 0.0;
   out_3814143250304649731[54] = 0.0;
   out_3814143250304649731[55] = 0.0;
   out_3814143250304649731[56] = 0.0;
   out_3814143250304649731[57] = 0.0;
   out_3814143250304649731[58] = 0.0;
   out_3814143250304649731[59] = 0.0;
   out_3814143250304649731[60] = 1.0;
   out_3814143250304649731[61] = 0.0;
   out_3814143250304649731[62] = 0.0;
   out_3814143250304649731[63] = 0.0;
   out_3814143250304649731[64] = 0.0;
   out_3814143250304649731[65] = 0.0;
   out_3814143250304649731[66] = 0.0;
   out_3814143250304649731[67] = 0.0;
   out_3814143250304649731[68] = 0.0;
   out_3814143250304649731[69] = 0.0;
   out_3814143250304649731[70] = 1.0;
   out_3814143250304649731[71] = 0.0;
   out_3814143250304649731[72] = 0.0;
   out_3814143250304649731[73] = 0.0;
   out_3814143250304649731[74] = 0.0;
   out_3814143250304649731[75] = 0.0;
   out_3814143250304649731[76] = 0.0;
   out_3814143250304649731[77] = 0.0;
   out_3814143250304649731[78] = 0.0;
   out_3814143250304649731[79] = 0.0;
   out_3814143250304649731[80] = 1.0;
}
void f_fun(double *state, double dt, double *out_8198544243191480035) {
   out_8198544243191480035[0] = state[0];
   out_8198544243191480035[1] = state[1];
   out_8198544243191480035[2] = state[2];
   out_8198544243191480035[3] = state[3];
   out_8198544243191480035[4] = state[4];
   out_8198544243191480035[5] = dt*((-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]))*state[6] - 9.8100000000000005*state[8] + stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*state[1]) + (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*state[4])) + state[5];
   out_8198544243191480035[6] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*state[4])) + state[6];
   out_8198544243191480035[7] = state[7];
   out_8198544243191480035[8] = state[8];
}
void F_fun(double *state, double dt, double *out_3044243365359523013) {
   out_3044243365359523013[0] = 1;
   out_3044243365359523013[1] = 0;
   out_3044243365359523013[2] = 0;
   out_3044243365359523013[3] = 0;
   out_3044243365359523013[4] = 0;
   out_3044243365359523013[5] = 0;
   out_3044243365359523013[6] = 0;
   out_3044243365359523013[7] = 0;
   out_3044243365359523013[8] = 0;
   out_3044243365359523013[9] = 0;
   out_3044243365359523013[10] = 1;
   out_3044243365359523013[11] = 0;
   out_3044243365359523013[12] = 0;
   out_3044243365359523013[13] = 0;
   out_3044243365359523013[14] = 0;
   out_3044243365359523013[15] = 0;
   out_3044243365359523013[16] = 0;
   out_3044243365359523013[17] = 0;
   out_3044243365359523013[18] = 0;
   out_3044243365359523013[19] = 0;
   out_3044243365359523013[20] = 1;
   out_3044243365359523013[21] = 0;
   out_3044243365359523013[22] = 0;
   out_3044243365359523013[23] = 0;
   out_3044243365359523013[24] = 0;
   out_3044243365359523013[25] = 0;
   out_3044243365359523013[26] = 0;
   out_3044243365359523013[27] = 0;
   out_3044243365359523013[28] = 0;
   out_3044243365359523013[29] = 0;
   out_3044243365359523013[30] = 1;
   out_3044243365359523013[31] = 0;
   out_3044243365359523013[32] = 0;
   out_3044243365359523013[33] = 0;
   out_3044243365359523013[34] = 0;
   out_3044243365359523013[35] = 0;
   out_3044243365359523013[36] = 0;
   out_3044243365359523013[37] = 0;
   out_3044243365359523013[38] = 0;
   out_3044243365359523013[39] = 0;
   out_3044243365359523013[40] = 1;
   out_3044243365359523013[41] = 0;
   out_3044243365359523013[42] = 0;
   out_3044243365359523013[43] = 0;
   out_3044243365359523013[44] = 0;
   out_3044243365359523013[45] = dt*(stiffness_front*(-state[2] - state[3] + state[7])/(mass*state[1]) + (-stiffness_front - stiffness_rear)*state[5]/(mass*state[4]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[6]/(mass*state[4]));
   out_3044243365359523013[46] = -dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*pow(state[1], 2));
   out_3044243365359523013[47] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_3044243365359523013[48] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_3044243365359523013[49] = dt*((-1 - (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*pow(state[4], 2)))*state[6] - (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*pow(state[4], 2)));
   out_3044243365359523013[50] = dt*(-stiffness_front*state[0] - stiffness_rear*state[0])/(mass*state[4]) + 1;
   out_3044243365359523013[51] = dt*(-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]));
   out_3044243365359523013[52] = dt*stiffness_front*state[0]/(mass*state[1]);
   out_3044243365359523013[53] = -9.8100000000000005*dt;
   out_3044243365359523013[54] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front - pow(center_to_rear, 2)*stiffness_rear)*state[6]/(rotational_inertia*state[4]));
   out_3044243365359523013[55] = -center_to_front*dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*pow(state[1], 2));
   out_3044243365359523013[56] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_3044243365359523013[57] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_3044243365359523013[58] = dt*(-(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*pow(state[4], 2)) - (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*pow(state[4], 2)));
   out_3044243365359523013[59] = dt*(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(rotational_inertia*state[4]);
   out_3044243365359523013[60] = dt*(-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])/(rotational_inertia*state[4]) + 1;
   out_3044243365359523013[61] = center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_3044243365359523013[62] = 0;
   out_3044243365359523013[63] = 0;
   out_3044243365359523013[64] = 0;
   out_3044243365359523013[65] = 0;
   out_3044243365359523013[66] = 0;
   out_3044243365359523013[67] = 0;
   out_3044243365359523013[68] = 0;
   out_3044243365359523013[69] = 0;
   out_3044243365359523013[70] = 1;
   out_3044243365359523013[71] = 0;
   out_3044243365359523013[72] = 0;
   out_3044243365359523013[73] = 0;
   out_3044243365359523013[74] = 0;
   out_3044243365359523013[75] = 0;
   out_3044243365359523013[76] = 0;
   out_3044243365359523013[77] = 0;
   out_3044243365359523013[78] = 0;
   out_3044243365359523013[79] = 0;
   out_3044243365359523013[80] = 1;
}
void h_25(double *state, double *unused, double *out_7894997937699244761) {
   out_7894997937699244761[0] = state[6];
}
void H_25(double *state, double *unused, double *out_4319477692504946443) {
   out_4319477692504946443[0] = 0;
   out_4319477692504946443[1] = 0;
   out_4319477692504946443[2] = 0;
   out_4319477692504946443[3] = 0;
   out_4319477692504946443[4] = 0;
   out_4319477692504946443[5] = 0;
   out_4319477692504946443[6] = 1;
   out_4319477692504946443[7] = 0;
   out_4319477692504946443[8] = 0;
}
void h_24(double *state, double *unused, double *out_8562492607464927535) {
   out_8562492607464927535[0] = state[4];
   out_8562492607464927535[1] = state[5];
}
void H_24(double *state, double *unused, double *out_7551694574613087072) {
   out_7551694574613087072[0] = 0;
   out_7551694574613087072[1] = 0;
   out_7551694574613087072[2] = 0;
   out_7551694574613087072[3] = 0;
   out_7551694574613087072[4] = 1;
   out_7551694574613087072[5] = 0;
   out_7551694574613087072[6] = 0;
   out_7551694574613087072[7] = 0;
   out_7551694574613087072[8] = 0;
   out_7551694574613087072[9] = 0;
   out_7551694574613087072[10] = 0;
   out_7551694574613087072[11] = 0;
   out_7551694574613087072[12] = 0;
   out_7551694574613087072[13] = 0;
   out_7551694574613087072[14] = 1;
   out_7551694574613087072[15] = 0;
   out_7551694574613087072[16] = 0;
   out_7551694574613087072[17] = 0;
}
void h_30(double *state, double *unused, double *out_8170191999983750650) {
   out_8170191999983750650[0] = state[4];
}
void H_30(double *state, double *unused, double *out_7210576039712988418) {
   out_7210576039712988418[0] = 0;
   out_7210576039712988418[1] = 0;
   out_7210576039712988418[2] = 0;
   out_7210576039712988418[3] = 0;
   out_7210576039712988418[4] = 1;
   out_7210576039712988418[5] = 0;
   out_7210576039712988418[6] = 0;
   out_7210576039712988418[7] = 0;
   out_7210576039712988418[8] = 0;
}
void h_26(double *state, double *unused, double *out_3168518732322905005) {
   out_3168518732322905005[0] = state[7];
}
void H_26(double *state, double *unused, double *out_7624003662265747044) {
   out_7624003662265747044[0] = 0;
   out_7624003662265747044[1] = 0;
   out_7624003662265747044[2] = 0;
   out_7624003662265747044[3] = 0;
   out_7624003662265747044[4] = 0;
   out_7624003662265747044[5] = 0;
   out_7624003662265747044[6] = 0;
   out_7624003662265747044[7] = 1;
   out_7624003662265747044[8] = 0;
}
void h_27(double *state, double *unused, double *out_2137013023705506805) {
   out_2137013023705506805[0] = state[3];
}
void H_27(double *state, double *unused, double *out_9061404722196138287) {
   out_9061404722196138287[0] = 0;
   out_9061404722196138287[1] = 0;
   out_9061404722196138287[2] = 0;
   out_9061404722196138287[3] = 1;
   out_9061404722196138287[4] = 0;
   out_9061404722196138287[5] = 0;
   out_9061404722196138287[6] = 0;
   out_9061404722196138287[7] = 0;
   out_9061404722196138287[8] = 0;
}
void h_29(double *state, double *unused, double *out_5133405948539417965) {
   out_5133405948539417965[0] = state[1];
}
void H_29(double *state, double *unused, double *out_6700344695398596234) {
   out_6700344695398596234[0] = 0;
   out_6700344695398596234[1] = 1;
   out_6700344695398596234[2] = 0;
   out_6700344695398596234[3] = 0;
   out_6700344695398596234[4] = 0;
   out_6700344695398596234[5] = 0;
   out_6700344695398596234[6] = 0;
   out_6700344695398596234[7] = 0;
   out_6700344695398596234[8] = 0;
}
void h_28(double *state, double *unused, double *out_51274618995483453) {
   out_51274618995483453[0] = state[0];
}
void H_28(double *state, double *unused, double *out_2265642978257056680) {
   out_2265642978257056680[0] = 1;
   out_2265642978257056680[1] = 0;
   out_2265642978257056680[2] = 0;
   out_2265642978257056680[3] = 0;
   out_2265642978257056680[4] = 0;
   out_2265642978257056680[5] = 0;
   out_2265642978257056680[6] = 0;
   out_2265642978257056680[7] = 0;
   out_2265642978257056680[8] = 0;
}
void h_31(double *state, double *unused, double *out_1414028851326455673) {
   out_1414028851326455673[0] = state[8];
}
void H_31(double *state, double *unused, double *out_7050591130692787920) {
   out_7050591130692787920[0] = 0;
   out_7050591130692787920[1] = 0;
   out_7050591130692787920[2] = 0;
   out_7050591130692787920[3] = 0;
   out_7050591130692787920[4] = 0;
   out_7050591130692787920[5] = 0;
   out_7050591130692787920[6] = 0;
   out_7050591130692787920[7] = 0;
   out_7050591130692787920[8] = 1;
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
void car_err_fun(double *nom_x, double *delta_x, double *out_4976335546195242542) {
  err_fun(nom_x, delta_x, out_4976335546195242542);
}
void car_inv_err_fun(double *nom_x, double *true_x, double *out_3028251843549455335) {
  inv_err_fun(nom_x, true_x, out_3028251843549455335);
}
void car_H_mod_fun(double *state, double *out_3814143250304649731) {
  H_mod_fun(state, out_3814143250304649731);
}
void car_f_fun(double *state, double dt, double *out_8198544243191480035) {
  f_fun(state,  dt, out_8198544243191480035);
}
void car_F_fun(double *state, double dt, double *out_3044243365359523013) {
  F_fun(state,  dt, out_3044243365359523013);
}
void car_h_25(double *state, double *unused, double *out_7894997937699244761) {
  h_25(state, unused, out_7894997937699244761);
}
void car_H_25(double *state, double *unused, double *out_4319477692504946443) {
  H_25(state, unused, out_4319477692504946443);
}
void car_h_24(double *state, double *unused, double *out_8562492607464927535) {
  h_24(state, unused, out_8562492607464927535);
}
void car_H_24(double *state, double *unused, double *out_7551694574613087072) {
  H_24(state, unused, out_7551694574613087072);
}
void car_h_30(double *state, double *unused, double *out_8170191999983750650) {
  h_30(state, unused, out_8170191999983750650);
}
void car_H_30(double *state, double *unused, double *out_7210576039712988418) {
  H_30(state, unused, out_7210576039712988418);
}
void car_h_26(double *state, double *unused, double *out_3168518732322905005) {
  h_26(state, unused, out_3168518732322905005);
}
void car_H_26(double *state, double *unused, double *out_7624003662265747044) {
  H_26(state, unused, out_7624003662265747044);
}
void car_h_27(double *state, double *unused, double *out_2137013023705506805) {
  h_27(state, unused, out_2137013023705506805);
}
void car_H_27(double *state, double *unused, double *out_9061404722196138287) {
  H_27(state, unused, out_9061404722196138287);
}
void car_h_29(double *state, double *unused, double *out_5133405948539417965) {
  h_29(state, unused, out_5133405948539417965);
}
void car_H_29(double *state, double *unused, double *out_6700344695398596234) {
  H_29(state, unused, out_6700344695398596234);
}
void car_h_28(double *state, double *unused, double *out_51274618995483453) {
  h_28(state, unused, out_51274618995483453);
}
void car_H_28(double *state, double *unused, double *out_2265642978257056680) {
  H_28(state, unused, out_2265642978257056680);
}
void car_h_31(double *state, double *unused, double *out_1414028851326455673) {
  h_31(state, unused, out_1414028851326455673);
}
void car_H_31(double *state, double *unused, double *out_7050591130692787920) {
  H_31(state, unused, out_7050591130692787920);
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
