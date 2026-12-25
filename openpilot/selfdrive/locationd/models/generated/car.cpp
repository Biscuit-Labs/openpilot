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
void err_fun(double *nom_x, double *delta_x, double *out_1465976279491731869) {
   out_1465976279491731869[0] = delta_x[0] + nom_x[0];
   out_1465976279491731869[1] = delta_x[1] + nom_x[1];
   out_1465976279491731869[2] = delta_x[2] + nom_x[2];
   out_1465976279491731869[3] = delta_x[3] + nom_x[3];
   out_1465976279491731869[4] = delta_x[4] + nom_x[4];
   out_1465976279491731869[5] = delta_x[5] + nom_x[5];
   out_1465976279491731869[6] = delta_x[6] + nom_x[6];
   out_1465976279491731869[7] = delta_x[7] + nom_x[7];
   out_1465976279491731869[8] = delta_x[8] + nom_x[8];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_2209791387956073309) {
   out_2209791387956073309[0] = -nom_x[0] + true_x[0];
   out_2209791387956073309[1] = -nom_x[1] + true_x[1];
   out_2209791387956073309[2] = -nom_x[2] + true_x[2];
   out_2209791387956073309[3] = -nom_x[3] + true_x[3];
   out_2209791387956073309[4] = -nom_x[4] + true_x[4];
   out_2209791387956073309[5] = -nom_x[5] + true_x[5];
   out_2209791387956073309[6] = -nom_x[6] + true_x[6];
   out_2209791387956073309[7] = -nom_x[7] + true_x[7];
   out_2209791387956073309[8] = -nom_x[8] + true_x[8];
}
void H_mod_fun(double *state, double *out_4117822312630233137) {
   out_4117822312630233137[0] = 1.0;
   out_4117822312630233137[1] = 0.0;
   out_4117822312630233137[2] = 0.0;
   out_4117822312630233137[3] = 0.0;
   out_4117822312630233137[4] = 0.0;
   out_4117822312630233137[5] = 0.0;
   out_4117822312630233137[6] = 0.0;
   out_4117822312630233137[7] = 0.0;
   out_4117822312630233137[8] = 0.0;
   out_4117822312630233137[9] = 0.0;
   out_4117822312630233137[10] = 1.0;
   out_4117822312630233137[11] = 0.0;
   out_4117822312630233137[12] = 0.0;
   out_4117822312630233137[13] = 0.0;
   out_4117822312630233137[14] = 0.0;
   out_4117822312630233137[15] = 0.0;
   out_4117822312630233137[16] = 0.0;
   out_4117822312630233137[17] = 0.0;
   out_4117822312630233137[18] = 0.0;
   out_4117822312630233137[19] = 0.0;
   out_4117822312630233137[20] = 1.0;
   out_4117822312630233137[21] = 0.0;
   out_4117822312630233137[22] = 0.0;
   out_4117822312630233137[23] = 0.0;
   out_4117822312630233137[24] = 0.0;
   out_4117822312630233137[25] = 0.0;
   out_4117822312630233137[26] = 0.0;
   out_4117822312630233137[27] = 0.0;
   out_4117822312630233137[28] = 0.0;
   out_4117822312630233137[29] = 0.0;
   out_4117822312630233137[30] = 1.0;
   out_4117822312630233137[31] = 0.0;
   out_4117822312630233137[32] = 0.0;
   out_4117822312630233137[33] = 0.0;
   out_4117822312630233137[34] = 0.0;
   out_4117822312630233137[35] = 0.0;
   out_4117822312630233137[36] = 0.0;
   out_4117822312630233137[37] = 0.0;
   out_4117822312630233137[38] = 0.0;
   out_4117822312630233137[39] = 0.0;
   out_4117822312630233137[40] = 1.0;
   out_4117822312630233137[41] = 0.0;
   out_4117822312630233137[42] = 0.0;
   out_4117822312630233137[43] = 0.0;
   out_4117822312630233137[44] = 0.0;
   out_4117822312630233137[45] = 0.0;
   out_4117822312630233137[46] = 0.0;
   out_4117822312630233137[47] = 0.0;
   out_4117822312630233137[48] = 0.0;
   out_4117822312630233137[49] = 0.0;
   out_4117822312630233137[50] = 1.0;
   out_4117822312630233137[51] = 0.0;
   out_4117822312630233137[52] = 0.0;
   out_4117822312630233137[53] = 0.0;
   out_4117822312630233137[54] = 0.0;
   out_4117822312630233137[55] = 0.0;
   out_4117822312630233137[56] = 0.0;
   out_4117822312630233137[57] = 0.0;
   out_4117822312630233137[58] = 0.0;
   out_4117822312630233137[59] = 0.0;
   out_4117822312630233137[60] = 1.0;
   out_4117822312630233137[61] = 0.0;
   out_4117822312630233137[62] = 0.0;
   out_4117822312630233137[63] = 0.0;
   out_4117822312630233137[64] = 0.0;
   out_4117822312630233137[65] = 0.0;
   out_4117822312630233137[66] = 0.0;
   out_4117822312630233137[67] = 0.0;
   out_4117822312630233137[68] = 0.0;
   out_4117822312630233137[69] = 0.0;
   out_4117822312630233137[70] = 1.0;
   out_4117822312630233137[71] = 0.0;
   out_4117822312630233137[72] = 0.0;
   out_4117822312630233137[73] = 0.0;
   out_4117822312630233137[74] = 0.0;
   out_4117822312630233137[75] = 0.0;
   out_4117822312630233137[76] = 0.0;
   out_4117822312630233137[77] = 0.0;
   out_4117822312630233137[78] = 0.0;
   out_4117822312630233137[79] = 0.0;
   out_4117822312630233137[80] = 1.0;
}
void f_fun(double *state, double dt, double *out_1720497148204080986) {
   out_1720497148204080986[0] = state[0];
   out_1720497148204080986[1] = state[1];
   out_1720497148204080986[2] = state[2];
   out_1720497148204080986[3] = state[3];
   out_1720497148204080986[4] = state[4];
   out_1720497148204080986[5] = dt*((-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]))*state[6] - 9.8100000000000005*state[8] + stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*state[1]) + (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*state[4])) + state[5];
   out_1720497148204080986[6] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*state[4])) + state[6];
   out_1720497148204080986[7] = state[7];
   out_1720497148204080986[8] = state[8];
}
void F_fun(double *state, double dt, double *out_5995653134211692192) {
   out_5995653134211692192[0] = 1;
   out_5995653134211692192[1] = 0;
   out_5995653134211692192[2] = 0;
   out_5995653134211692192[3] = 0;
   out_5995653134211692192[4] = 0;
   out_5995653134211692192[5] = 0;
   out_5995653134211692192[6] = 0;
   out_5995653134211692192[7] = 0;
   out_5995653134211692192[8] = 0;
   out_5995653134211692192[9] = 0;
   out_5995653134211692192[10] = 1;
   out_5995653134211692192[11] = 0;
   out_5995653134211692192[12] = 0;
   out_5995653134211692192[13] = 0;
   out_5995653134211692192[14] = 0;
   out_5995653134211692192[15] = 0;
   out_5995653134211692192[16] = 0;
   out_5995653134211692192[17] = 0;
   out_5995653134211692192[18] = 0;
   out_5995653134211692192[19] = 0;
   out_5995653134211692192[20] = 1;
   out_5995653134211692192[21] = 0;
   out_5995653134211692192[22] = 0;
   out_5995653134211692192[23] = 0;
   out_5995653134211692192[24] = 0;
   out_5995653134211692192[25] = 0;
   out_5995653134211692192[26] = 0;
   out_5995653134211692192[27] = 0;
   out_5995653134211692192[28] = 0;
   out_5995653134211692192[29] = 0;
   out_5995653134211692192[30] = 1;
   out_5995653134211692192[31] = 0;
   out_5995653134211692192[32] = 0;
   out_5995653134211692192[33] = 0;
   out_5995653134211692192[34] = 0;
   out_5995653134211692192[35] = 0;
   out_5995653134211692192[36] = 0;
   out_5995653134211692192[37] = 0;
   out_5995653134211692192[38] = 0;
   out_5995653134211692192[39] = 0;
   out_5995653134211692192[40] = 1;
   out_5995653134211692192[41] = 0;
   out_5995653134211692192[42] = 0;
   out_5995653134211692192[43] = 0;
   out_5995653134211692192[44] = 0;
   out_5995653134211692192[45] = dt*(stiffness_front*(-state[2] - state[3] + state[7])/(mass*state[1]) + (-stiffness_front - stiffness_rear)*state[5]/(mass*state[4]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[6]/(mass*state[4]));
   out_5995653134211692192[46] = -dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(mass*pow(state[1], 2));
   out_5995653134211692192[47] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_5995653134211692192[48] = -dt*stiffness_front*state[0]/(mass*state[1]);
   out_5995653134211692192[49] = dt*((-1 - (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*pow(state[4], 2)))*state[6] - (-stiffness_front*state[0] - stiffness_rear*state[0])*state[5]/(mass*pow(state[4], 2)));
   out_5995653134211692192[50] = dt*(-stiffness_front*state[0] - stiffness_rear*state[0])/(mass*state[4]) + 1;
   out_5995653134211692192[51] = dt*(-state[4] + (-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(mass*state[4]));
   out_5995653134211692192[52] = dt*stiffness_front*state[0]/(mass*state[1]);
   out_5995653134211692192[53] = -9.8100000000000005*dt;
   out_5995653134211692192[54] = dt*(center_to_front*stiffness_front*(-state[2] - state[3] + state[7])/(rotational_inertia*state[1]) + (-center_to_front*stiffness_front + center_to_rear*stiffness_rear)*state[5]/(rotational_inertia*state[4]) + (-pow(center_to_front, 2)*stiffness_front - pow(center_to_rear, 2)*stiffness_rear)*state[6]/(rotational_inertia*state[4]));
   out_5995653134211692192[55] = -center_to_front*dt*stiffness_front*(-state[2] - state[3] + state[7])*state[0]/(rotational_inertia*pow(state[1], 2));
   out_5995653134211692192[56] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_5995653134211692192[57] = -center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_5995653134211692192[58] = dt*(-(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])*state[5]/(rotational_inertia*pow(state[4], 2)) - (-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])*state[6]/(rotational_inertia*pow(state[4], 2)));
   out_5995653134211692192[59] = dt*(-center_to_front*stiffness_front*state[0] + center_to_rear*stiffness_rear*state[0])/(rotational_inertia*state[4]);
   out_5995653134211692192[60] = dt*(-pow(center_to_front, 2)*stiffness_front*state[0] - pow(center_to_rear, 2)*stiffness_rear*state[0])/(rotational_inertia*state[4]) + 1;
   out_5995653134211692192[61] = center_to_front*dt*stiffness_front*state[0]/(rotational_inertia*state[1]);
   out_5995653134211692192[62] = 0;
   out_5995653134211692192[63] = 0;
   out_5995653134211692192[64] = 0;
   out_5995653134211692192[65] = 0;
   out_5995653134211692192[66] = 0;
   out_5995653134211692192[67] = 0;
   out_5995653134211692192[68] = 0;
   out_5995653134211692192[69] = 0;
   out_5995653134211692192[70] = 1;
   out_5995653134211692192[71] = 0;
   out_5995653134211692192[72] = 0;
   out_5995653134211692192[73] = 0;
   out_5995653134211692192[74] = 0;
   out_5995653134211692192[75] = 0;
   out_5995653134211692192[76] = 0;
   out_5995653134211692192[77] = 0;
   out_5995653134211692192[78] = 0;
   out_5995653134211692192[79] = 0;
   out_5995653134211692192[80] = 1;
}
void h_25(double *state, double *unused, double *out_5225354374348448257) {
   out_5225354374348448257[0] = state[6];
}
void H_25(double *state, double *unused, double *out_7649225641243013568) {
   out_7649225641243013568[0] = 0;
   out_7649225641243013568[1] = 0;
   out_7649225641243013568[2] = 0;
   out_7649225641243013568[3] = 0;
   out_7649225641243013568[4] = 0;
   out_7649225641243013568[5] = 0;
   out_7649225641243013568[6] = 1;
   out_7649225641243013568[7] = 0;
   out_7649225641243013568[8] = 0;
}
void h_24(double *state, double *unused, double *out_8280461637360436747) {
   out_8280461637360436747[0] = state[4];
   out_8280461637360436747[1] = state[5];
}
void H_24(double *state, double *unused, double *out_8624868833461038482) {
   out_8624868833461038482[0] = 0;
   out_8624868833461038482[1] = 0;
   out_8624868833461038482[2] = 0;
   out_8624868833461038482[3] = 0;
   out_8624868833461038482[4] = 1;
   out_8624868833461038482[5] = 0;
   out_8624868833461038482[6] = 0;
   out_8624868833461038482[7] = 0;
   out_8624868833461038482[8] = 0;
   out_8624868833461038482[9] = 0;
   out_8624868833461038482[10] = 0;
   out_8624868833461038482[11] = 0;
   out_8624868833461038482[12] = 0;
   out_8624868833461038482[13] = 0;
   out_8624868833461038482[14] = 1;
   out_8624868833461038482[15] = 0;
   out_8624868833461038482[16] = 0;
   out_8624868833461038482[17] = 0;
}
void h_30(double *state, double *unused, double *out_2656396592651783891) {
   out_2656396592651783891[0] = state[4];
}
void H_30(double *state, double *unused, double *out_5130892682735764941) {
   out_5130892682735764941[0] = 0;
   out_5130892682735764941[1] = 0;
   out_5130892682735764941[2] = 0;
   out_5130892682735764941[3] = 0;
   out_5130892682735764941[4] = 1;
   out_5130892682735764941[5] = 0;
   out_5130892682735764941[6] = 0;
   out_5130892682735764941[7] = 0;
   out_5130892682735764941[8] = 0;
}
void h_26(double *state, double *unused, double *out_7658069860312629536) {
   out_7658069860312629536[0] = state[7];
}
void H_26(double *state, double *unused, double *out_7056015113592481824) {
   out_7056015113592481824[0] = 0;
   out_7056015113592481824[1] = 0;
   out_7056015113592481824[2] = 0;
   out_7056015113592481824[3] = 0;
   out_7056015113592481824[4] = 0;
   out_7056015113592481824[5] = 0;
   out_7056015113592481824[6] = 0;
   out_7056015113592481824[7] = 1;
   out_7056015113592481824[8] = 0;
}
void h_27(double *state, double *unused, double *out_2423990798962886085) {
   out_2423990798962886085[0] = state[3];
}
void H_27(double *state, double *unused, double *out_7305655994536189852) {
   out_7305655994536189852[0] = 0;
   out_7305655994536189852[1] = 0;
   out_7305655994536189852[2] = 0;
   out_7305655994536189852[3] = 1;
   out_7305655994536189852[4] = 0;
   out_7305655994536189852[5] = 0;
   out_7305655994536189852[6] = 0;
   out_7305655994536189852[7] = 0;
   out_7305655994536189852[8] = 0;
}
void h_29(double *state, double *unused, double *out_4346844427387464851) {
   out_4346844427387464851[0] = state[1];
}
void H_29(double *state, double *unused, double *out_4620661338421372757) {
   out_4620661338421372757[0] = 0;
   out_4620661338421372757[1] = 1;
   out_4620661338421372757[2] = 0;
   out_4620661338421372757[3] = 0;
   out_4620661338421372757[4] = 0;
   out_4620661338421372757[5] = 0;
   out_4620661338421372757[6] = 0;
   out_4620661338421372757[7] = 0;
   out_4620661338421372757[8] = 0;
}
void h_28(double *state, double *unused, double *out_1256246997886744348) {
   out_1256246997886744348[0] = state[0];
}
void H_28(double *state, double *unused, double *out_8743683718218648285) {
   out_8743683718218648285[0] = 1;
   out_8743683718218648285[1] = 0;
   out_8743683718218648285[2] = 0;
   out_8743683718218648285[3] = 0;
   out_8743683718218648285[4] = 0;
   out_8743683718218648285[5] = 0;
   out_8743683718218648285[6] = 0;
   out_8743683718218648285[7] = 0;
   out_8743683718218648285[8] = 0;
}
void h_31(double *state, double *unused, double *out_8862803902602470607) {
   out_8862803902602470607[0] = state[8];
}
void H_31(double *state, double *unused, double *out_6429807011359130348) {
   out_6429807011359130348[0] = 0;
   out_6429807011359130348[1] = 0;
   out_6429807011359130348[2] = 0;
   out_6429807011359130348[3] = 0;
   out_6429807011359130348[4] = 0;
   out_6429807011359130348[5] = 0;
   out_6429807011359130348[6] = 0;
   out_6429807011359130348[7] = 0;
   out_6429807011359130348[8] = 1;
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
void car_err_fun(double *nom_x, double *delta_x, double *out_1465976279491731869) {
  err_fun(nom_x, delta_x, out_1465976279491731869);
}
void car_inv_err_fun(double *nom_x, double *true_x, double *out_2209791387956073309) {
  inv_err_fun(nom_x, true_x, out_2209791387956073309);
}
void car_H_mod_fun(double *state, double *out_4117822312630233137) {
  H_mod_fun(state, out_4117822312630233137);
}
void car_f_fun(double *state, double dt, double *out_1720497148204080986) {
  f_fun(state,  dt, out_1720497148204080986);
}
void car_F_fun(double *state, double dt, double *out_5995653134211692192) {
  F_fun(state,  dt, out_5995653134211692192);
}
void car_h_25(double *state, double *unused, double *out_5225354374348448257) {
  h_25(state, unused, out_5225354374348448257);
}
void car_H_25(double *state, double *unused, double *out_7649225641243013568) {
  H_25(state, unused, out_7649225641243013568);
}
void car_h_24(double *state, double *unused, double *out_8280461637360436747) {
  h_24(state, unused, out_8280461637360436747);
}
void car_H_24(double *state, double *unused, double *out_8624868833461038482) {
  H_24(state, unused, out_8624868833461038482);
}
void car_h_30(double *state, double *unused, double *out_2656396592651783891) {
  h_30(state, unused, out_2656396592651783891);
}
void car_H_30(double *state, double *unused, double *out_5130892682735764941) {
  H_30(state, unused, out_5130892682735764941);
}
void car_h_26(double *state, double *unused, double *out_7658069860312629536) {
  h_26(state, unused, out_7658069860312629536);
}
void car_H_26(double *state, double *unused, double *out_7056015113592481824) {
  H_26(state, unused, out_7056015113592481824);
}
void car_h_27(double *state, double *unused, double *out_2423990798962886085) {
  h_27(state, unused, out_2423990798962886085);
}
void car_H_27(double *state, double *unused, double *out_7305655994536189852) {
  H_27(state, unused, out_7305655994536189852);
}
void car_h_29(double *state, double *unused, double *out_4346844427387464851) {
  h_29(state, unused, out_4346844427387464851);
}
void car_H_29(double *state, double *unused, double *out_4620661338421372757) {
  H_29(state, unused, out_4620661338421372757);
}
void car_h_28(double *state, double *unused, double *out_1256246997886744348) {
  h_28(state, unused, out_1256246997886744348);
}
void car_H_28(double *state, double *unused, double *out_8743683718218648285) {
  H_28(state, unused, out_8743683718218648285);
}
void car_h_31(double *state, double *unused, double *out_8862803902602470607) {
  h_31(state, unused, out_8862803902602470607);
}
void car_H_31(double *state, double *unused, double *out_6429807011359130348) {
  H_31(state, unused, out_6429807011359130348);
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
