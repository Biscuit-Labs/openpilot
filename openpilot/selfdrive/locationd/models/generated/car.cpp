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
void err_fun(double *nom_x, double *delta_x, double *out_5782437437922017696) {
   out_5782437437922017696[0] = delta_x[0] + nom_x[0];
   out_5782437437922017696[1] = delta_x[1] + nom_x[1];
   out_5782437437922017696[2] = delta_x[2] + nom_x[2];
   out_5782437437922017696[3] = delta_x[3] + nom_x[3];
   out_5782437437922017696[4] = delta_x[4] + nom_x[4];
   out_5782437437922017696[5] = delta_x[5] + nom_x[5];
   out_5782437437922017696[6] = delta_x[6] + nom_x[6];
   out_5782437437922017696[7] = delta_x[7] + nom_x[7];
   out_5782437437922017696[8] = delta_x[8] + nom_x[8];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_3069345515207192424) {
   out_3069345515207192424[0] = -nom_x[0] + true_x[0];
   out_3069345515207192424[1] = -nom_x[1] + true_x[1];
   out_3069345515207192424[2] = -nom_x[2] + true_x[2];
   out_3069345515207192424[3] = -nom_x[3] + true_x[3];
   out_3069345515207192424[4] = -nom_x[4] + true_x[4];
   out_3069345515207192424[5] = -nom_x[5] + true_x[5];
   out_3069345515207192424[6] = -nom_x[6] + true_x[6];
   out_3069345515207192424[7] = -nom_x[7] + true_x[7];
   out_3069345515207192424[8] = -nom_x[8] + true_x[8];
}
void H_mod_fun(double *state, double *out_3546039593909686268) {
   out_3546039593909686268[0] = 1.0;
   out_3546039593909686268[1] = 0.0;
   out_3546039593909686268[2] = 0.0;
   out_3546039593909686268[3] = 0.0;
   out_3546039593909686268[4] = 0.0;
   out_3546039593909686268[5] = 0.0;
   out_3546039593909686268[6] = 0.0;
   out_3546039593909686268[7] = 0.0;
   out_3546039593909686268[8] = 0.0;
   out_3546039593909686268[9] = 0.0;
   out_3546039593909686268[10] = 1.0;
   out_3546039593909686268[11] = 0.0;
   out_3546039593909686268[12] = 0.0;
   out_3546039593909686268[13] = 0.0;
   out_3546039593909686268[14] = 0.0;
   out_3546039593909686268[15] = 0.0;
   out_3546039593909686268[16] = 0.0;
   out_3546039593909686268[17] = 0.0;
   out_3546039593909686268[18] = 0.0;
   out_3546039593909686268[19] = 0.0;
   out_3546039593909686268[20] = 1.0;
   out_3546039593909686268[21] = 0.0;
   out_3546039593909686268[22] = 0.0;
   out_3546039593909686268[23] = 0.0;
   out_3546039593909686268[24] = 0.0;
   out_3546039593909686268[25] = 0.0;
   out_3546039593909686268[26] = 0.0;
   out_3546039593909686268[27] = 0.0;
   out_3546039593909686268[28] = 0.0;
   out_3546039593909686268[29] = 0.0;
   out_3546039593909686268[30] = 1.0;
   out_3546039593909686268[31] = 0.0;
   out_3546039593909686268[32] = 0.0;
   out_3546039593909686268[33] = 0.0;
   out_3546039593909686268[34] = 0.0;
   out_3546039593909686268[35] = 0.0;
   out_3546039593909686268[36] = 0.0;
   out_3546039593909686268[37] = 0.0;
   out_3546039593909686268[38] = 0.0;
   out_3546039593909686268[39] = 0.0;
   out_3546039593909686268[40] = 1.0;
   out_3546039593909686268[41] = 0.0;
   out_3546039593909686268[42] = 0.0;
   out_3546039593909686268[43] = 0.0;
   out_3546039593909686268[44] = 0.0;
   out_3546039593909686268[45] = 0.0;
   out_3546039593909686268[46] = 0.0;
   out_3546039593909686268[47] = 0.0;
   out_3546039593909686268[48] = 0.0;
   out_3546039593909686268[49] = 0.0;
   out_3546039593909686268[50] = 1.0;
   out_3546039593909686268[51] = 0.0;
   out_3546039593909686268[52] = 0.0;
   out_3546039593909686268[53] = 0.0;
   out_3546039593909686268[54] = 0.0;
   out_3546039593909686268[55] = 0.0;
   out_3546039593909686268[56] = 0.0;
   out_3546039593909686268[57] = 0.0;
   out_3546039593909686268[58] = 0.0;
   out_3546039593909686268[59] = 0.0;
   out_3546039593909686268[60] = 1.0;
   out_3546039593909686268[61] = 0.0;
   out_3546039593909686268[62] = 0.0;
   out_3546039593909686268[63] = 0.0;
   out_3546039593909686268[64] = 0.0;
   out_3546039593909686268[65] = 0.0;
   out_3546039593909686268[66] = 0.0;
   out_3546039593909686268[67] = 0.0;
   out_3546039593909686268[68] = 0.0;
   out_3546039593909686268[69] = 0.0;
   out_3546039593909686268[70] = 1.0;
   out_3546039593909686268[71] = 0.0;
   out_3546039593909686268[72] = 0.0;
   out_3546039593909686268[73] = 0.0;
   out_3546039593909686268[74] = 0.0;
   out_3546039593909686268[75] = 0.0;
   out_3546039593909686268[76] = 0.0;
   out_3546039593909686268[77] = 0.0;
   out_3546039593909686268[78] = 0.0;
   out_3546039593909686268[79] = 0.0;
   out_3546039593909686268[80] = 1.0;
}
void f_fun(double *state, double dt, double *out_6892514724228758730) {
   out_6892514724228758730[0] = state[0];
   out_6892514724228758730[1] = state[1];
   out_6892514724228758730[2] = state[2];
   out_6892514724228758730[3] = state[3];
   out_6892514724228758730[4] = state[4];
   out_6892514724228758730[5] = dt*((-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]))*state[6] - 9.8100000000000005*state[8] + stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*state[1]) + (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*state[4])) + state[5];
   out_6892514724228758730[6] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*state[4])) + state[6];
   out_6892514724228758730[7] = state[7];
   out_6892514724228758730[8] = state[8];
}
void F_fun(double *state, double dt, double *out_6959612356761705790) {
   out_6959612356761705790[0] = 1;
   out_6959612356761705790[1] = 0;
   out_6959612356761705790[2] = 0;
   out_6959612356761705790[3] = 0;
   out_6959612356761705790[4] = 0;
   out_6959612356761705790[5] = 0;
   out_6959612356761705790[6] = 0;
   out_6959612356761705790[7] = 0;
   out_6959612356761705790[8] = 0;
   out_6959612356761705790[9] = 0;
   out_6959612356761705790[10] = 1;
   out_6959612356761705790[11] = 0;
   out_6959612356761705790[12] = 0;
   out_6959612356761705790[13] = 0;
   out_6959612356761705790[14] = 0;
   out_6959612356761705790[15] = 0;
   out_6959612356761705790[16] = 0;
   out_6959612356761705790[17] = 0;
   out_6959612356761705790[18] = 0;
   out_6959612356761705790[19] = 0;
   out_6959612356761705790[20] = 1;
   out_6959612356761705790[21] = 0;
   out_6959612356761705790[22] = 0;
   out_6959612356761705790[23] = 0;
   out_6959612356761705790[24] = 0;
   out_6959612356761705790[25] = 0;
   out_6959612356761705790[26] = 0;
   out_6959612356761705790[27] = 0;
   out_6959612356761705790[28] = 0;
   out_6959612356761705790[29] = 0;
   out_6959612356761705790[30] = 1;
   out_6959612356761705790[31] = 0;
   out_6959612356761705790[32] = 0;
   out_6959612356761705790[33] = 0;
   out_6959612356761705790[34] = 0;
   out_6959612356761705790[35] = 0;
   out_6959612356761705790[36] = 0;
   out_6959612356761705790[37] = 0;
   out_6959612356761705790[38] = 0;
   out_6959612356761705790[39] = 0;
   out_6959612356761705790[40] = 1;
   out_6959612356761705790[41] = 0;
   out_6959612356761705790[42] = 0;
   out_6959612356761705790[43] = 0;
   out_6959612356761705790[44] = 0;
   out_6959612356761705790[45] = dt*(stiffness_front*(-state[2] - state[3] + state[7])/(mass*state[1]) + (-stiffness_front - stiffness_rear)*state[5]/(mass*state[4]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[6]/(mass*state[4]));
   out_6959612356761705790[46] = -dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*pow(state[1], 2));
   out_6959612356761705790[47] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_6959612356761705790[48] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_6959612356761705790[49] = dt*((-1 - (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*pow(state[4], 2)))*state[6] - (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*pow(state[4], 2)));
   out_6959612356761705790[50] = dt*(-stiffness_front*state[0] - stiffness_rear*state[0])/(mass*state[4]) + 1;
   out_6959612356761705790[51] = dt*(-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]));
   out_6959612356761705790[52] = dt*stiffness_front*state[0]/(mass*state[1]);
   out_6959612356761705790[53] = -9.8100000000000005*dt;
   out_6959612356761705790[54] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front - pow(center_to_rear, 2)*stiffness_rear)*state[6]/(rotational_inertia*state[4]));
   out_6959612356761705790[55] = -center_to_front*dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*pow(state[1], 2));
   out_6959612356761705790[56] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6959612356761705790[57] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6959612356761705790[58] = dt*(-(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*pow(state[4], 2)) - (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*pow(state[4], 2)));
   out_6959612356761705790[59] = dt*(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(rotational_inertia*state[4]);
   out_6959612356761705790[60] = dt*(-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])/(rotational_inertia*state[4]) + 1;
   out_6959612356761705790[61] = center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_6959612356761705790[62] = 0;
   out_6959612356761705790[63] = 0;
   out_6959612356761705790[64] = 0;
   out_6959612356761705790[65] = 0;
   out_6959612356761705790[66] = 0;
   out_6959612356761705790[67] = 0;
   out_6959612356761705790[68] = 0;
   out_6959612356761705790[69] = 0;
   out_6959612356761705790[70] = 1;
   out_6959612356761705790[71] = 0;
   out_6959612356761705790[72] = 0;
   out_6959612356761705790[73] = 0;
   out_6959612356761705790[74] = 0;
   out_6959612356761705790[75] = 0;
   out_6959612356761705790[76] = 0;
   out_6959612356761705790[77] = 0;
   out_6959612356761705790[78] = 0;
   out_6959612356761705790[79] = 0;
   out_6959612356761705790[80] = 1;
}
void h_25(double *state, double *unused, double *out_7783703630906332770) {
   out_7783703630906332770[0] = state[6];
}
void H_25(double *state, double *unused, double *out_4051374036109982980) {
   out_4051374036109982980[0] = 0;
   out_4051374036109982980[1] = 0;
   out_4051374036109982980[2] = 0;
   out_4051374036109982980[3] = 0;
   out_4051374036109982980[4] = 0;
   out_4051374036109982980[5] = 0;
   out_4051374036109982980[6] = 1;
   out_4051374036109982980[7] = 0;
   out_4051374036109982980[8] = 0;
}
void h_24(double *state, double *unused, double *out_1230515901460107290) {
   out_1230515901460107290[0] = state[4];
   out_1230515901460107290[1] = state[5];
}
void H_24(double *state, double *unused, double *out_2149658643741178446) {
   out_2149658643741178446[0] = 0;
   out_2149658643741178446[1] = 0;
   out_2149658643741178446[2] = 0;
   out_2149658643741178446[3] = 0;
   out_2149658643741178446[4] = 1;
   out_2149658643741178446[5] = 0;
   out_2149658643741178446[6] = 0;
   out_2149658643741178446[7] = 0;
   out_2149658643741178446[8] = 0;
   out_2149658643741178446[9] = 0;
   out_2149658643741178446[10] = 0;
   out_2149658643741178446[11] = 0;
   out_2149658643741178446[12] = 0;
   out_2149658643741178446[13] = 0;
   out_2149658643741178446[14] = 1;
   out_2149658643741178446[15] = 0;
   out_2149658643741178446[16] = 0;
   out_2149658643741178446[17] = 0;
}
void h_30(double *state, double *unused, double *out_8058897693190838659) {
   out_8058897693190838659[0] = state[4];
}
void H_30(double *state, double *unused, double *out_3922035088966742910) {
   out_3922035088966742910[0] = 0;
   out_3922035088966742910[1] = 0;
   out_3922035088966742910[2] = 0;
   out_3922035088966742910[3] = 0;
   out_3922035088966742910[4] = 1;
   out_3922035088966742910[5] = 0;
   out_3922035088966742910[6] = 0;
   out_3922035088966742910[7] = 0;
   out_3922035088966742910[8] = 0;
}
void h_26(double *state, double *unused, double *out_9220102579442571220) {
   out_9220102579442571220[0] = state[7];
}
void H_26(double *state, double *unused, double *out_4708228100220294884) {
   out_4708228100220294884[0] = 0;
   out_4708228100220294884[1] = 0;
   out_4708228100220294884[2] = 0;
   out_4708228100220294884[3] = 0;
   out_4708228100220294884[4] = 0;
   out_4708228100220294884[5] = 0;
   out_4708228100220294884[6] = 0;
   out_4708228100220294884[7] = 1;
   out_4708228100220294884[8] = 0;
}
void h_27(double *state, double *unused, double *out_2298619599565500315) {
   out_2298619599565500315[0] = state[3];
}
void H_27(double *state, double *unused, double *out_1747271777166317999) {
   out_1747271777166317999[0] = 0;
   out_1747271777166317999[1] = 0;
   out_1747271777166317999[2] = 0;
   out_1747271777166317999[3] = 1;
   out_1747271777166317999[4] = 0;
   out_1747271777166317999[5] = 0;
   out_1747271777166317999[6] = 0;
   out_1747271777166317999[7] = 0;
   out_1747271777166317999[8] = 0;
}
void h_29(double *state, double *unused, double *out_5246345589920985276) {
   out_5246345589920985276[0] = state[1];
}
void H_29(double *state, double *unused, double *out_4432266433281135094) {
   out_4432266433281135094[0] = 0;
   out_4432266433281135094[1] = 1;
   out_4432266433281135094[2] = 0;
   out_4432266433281135094[3] = 0;
   out_4432266433281135094[4] = 0;
   out_4432266433281135094[5] = 0;
   out_4432266433281135094[6] = 0;
   out_4432266433281135094[7] = 0;
   out_4432266433281135094[8] = 0;
}
void h_28(double *state, double *unused, double *out_305785721243197336) {
   out_305785721243197336[0] = state[0];
}
void H_28(double *state, double *unused, double *out_6395896704846461345) {
   out_6395896704846461345[0] = 1;
   out_6395896704846461345[1] = 0;
   out_6395896704846461345[2] = 0;
   out_6395896704846461345[3] = 0;
   out_6395896704846461345[4] = 0;
   out_6395896704846461345[5] = 0;
   out_6395896704846461345[6] = 0;
   out_6395896704846461345[7] = 0;
   out_6395896704846461345[8] = 0;
}
void h_31(double *state, double *unused, double *out_4146254102652310420) {
   out_4146254102652310420[0] = state[8];
}
void H_31(double *state, double *unused, double *out_4082019997986943408) {
   out_4082019997986943408[0] = 0;
   out_4082019997986943408[1] = 0;
   out_4082019997986943408[2] = 0;
   out_4082019997986943408[3] = 0;
   out_4082019997986943408[4] = 0;
   out_4082019997986943408[5] = 0;
   out_4082019997986943408[6] = 0;
   out_4082019997986943408[7] = 0;
   out_4082019997986943408[8] = 1;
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
void car_err_fun(double *nom_x, double *delta_x, double *out_5782437437922017696) {
  err_fun(nom_x, delta_x, out_5782437437922017696);
}
void car_inv_err_fun(double *nom_x, double *true_x, double *out_3069345515207192424) {
  inv_err_fun(nom_x, true_x, out_3069345515207192424);
}
void car_H_mod_fun(double *state, double *out_3546039593909686268) {
  H_mod_fun(state, out_3546039593909686268);
}
void car_f_fun(double *state, double dt, double *out_6892514724228758730) {
  f_fun(state,  dt, out_6892514724228758730);
}
void car_F_fun(double *state, double dt, double *out_6959612356761705790) {
  F_fun(state,  dt, out_6959612356761705790);
}
void car_h_25(double *state, double *unused, double *out_7783703630906332770) {
  h_25(state, unused, out_7783703630906332770);
}
void car_H_25(double *state, double *unused, double *out_4051374036109982980) {
  H_25(state, unused, out_4051374036109982980);
}
void car_h_24(double *state, double *unused, double *out_1230515901460107290) {
  h_24(state, unused, out_1230515901460107290);
}
void car_H_24(double *state, double *unused, double *out_2149658643741178446) {
  H_24(state, unused, out_2149658643741178446);
}
void car_h_30(double *state, double *unused, double *out_8058897693190838659) {
  h_30(state, unused, out_8058897693190838659);
}
void car_H_30(double *state, double *unused, double *out_3922035088966742910) {
  H_30(state, unused, out_3922035088966742910);
}
void car_h_26(double *state, double *unused, double *out_9220102579442571220) {
  h_26(state, unused, out_9220102579442571220);
}
void car_H_26(double *state, double *unused, double *out_4708228100220294884) {
  H_26(state, unused, out_4708228100220294884);
}
void car_h_27(double *state, double *unused, double *out_2298619599565500315) {
  h_27(state, unused, out_2298619599565500315);
}
void car_H_27(double *state, double *unused, double *out_1747271777166317999) {
  H_27(state, unused, out_1747271777166317999);
}
void car_h_29(double *state, double *unused, double *out_5246345589920985276) {
  h_29(state, unused, out_5246345589920985276);
}
void car_H_29(double *state, double *unused, double *out_4432266433281135094) {
  H_29(state, unused, out_4432266433281135094);
}
void car_h_28(double *state, double *unused, double *out_305785721243197336) {
  h_28(state, unused, out_305785721243197336);
}
void car_H_28(double *state, double *unused, double *out_6395896704846461345) {
  H_28(state, unused, out_6395896704846461345);
}
void car_h_31(double *state, double *unused, double *out_4146254102652310420) {
  h_31(state, unused, out_4146254102652310420);
}
void car_H_31(double *state, double *unused, double *out_4082019997986943408) {
  H_31(state, unused, out_4082019997986943408);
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
