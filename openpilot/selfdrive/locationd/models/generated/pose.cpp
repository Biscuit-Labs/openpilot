#include "pose.h"

namespace {
#define DIM 18
#define EDIM 18
#define MEDIM 18
typedef void (*Hfun)(double *, double *, double *);
const static double MAHA_THRESH_4 = 7.814727903251177;
const static double MAHA_THRESH_10 = 7.814727903251177;
const static double MAHA_THRESH_13 = 7.814727903251177;
const static double MAHA_THRESH_14 = 7.814727903251177;

/******************************************************************************
 *                      Code generated with SymPy 1.14.0                      *
 *                                                                            *
 *              See http://www.sympy.org/ for more information.               *
 *                                                                            *
 *                         This file is part of 'ekf'                         *
 ******************************************************************************/
void err_fun(double *nom_x, double *delta_x, double *out_8233646228713507314) {
   out_8233646228713507314[0] = delta_x[0] + nom_x[0];
   out_8233646228713507314[1] = delta_x[1] + nom_x[1];
   out_8233646228713507314[2] = delta_x[2] + nom_x[2];
   out_8233646228713507314[3] = delta_x[3] + nom_x[3];
   out_8233646228713507314[4] = delta_x[4] + nom_x[4];
   out_8233646228713507314[5] = delta_x[5] + nom_x[5];
   out_8233646228713507314[6] = delta_x[6] + nom_x[6];
   out_8233646228713507314[7] = delta_x[7] + nom_x[7];
   out_8233646228713507314[8] = delta_x[8] + nom_x[8];
   out_8233646228713507314[9] = delta_x[9] + nom_x[9];
   out_8233646228713507314[10] = delta_x[10] + nom_x[10];
   out_8233646228713507314[11] = delta_x[11] + nom_x[11];
   out_8233646228713507314[12] = delta_x[12] + nom_x[12];
   out_8233646228713507314[13] = delta_x[13] + nom_x[13];
   out_8233646228713507314[14] = delta_x[14] + nom_x[14];
   out_8233646228713507314[15] = delta_x[15] + nom_x[15];
   out_8233646228713507314[16] = delta_x[16] + nom_x[16];
   out_8233646228713507314[17] = delta_x[17] + nom_x[17];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_1723852899819419583) {
   out_1723852899819419583[0] = -nom_x[0] + true_x[0];
   out_1723852899819419583[1] = -nom_x[1] + true_x[1];
   out_1723852899819419583[2] = -nom_x[2] + true_x[2];
   out_1723852899819419583[3] = -nom_x[3] + true_x[3];
   out_1723852899819419583[4] = -nom_x[4] + true_x[4];
   out_1723852899819419583[5] = -nom_x[5] + true_x[5];
   out_1723852899819419583[6] = -nom_x[6] + true_x[6];
   out_1723852899819419583[7] = -nom_x[7] + true_x[7];
   out_1723852899819419583[8] = -nom_x[8] + true_x[8];
   out_1723852899819419583[9] = -nom_x[9] + true_x[9];
   out_1723852899819419583[10] = -nom_x[10] + true_x[10];
   out_1723852899819419583[11] = -nom_x[11] + true_x[11];
   out_1723852899819419583[12] = -nom_x[12] + true_x[12];
   out_1723852899819419583[13] = -nom_x[13] + true_x[13];
   out_1723852899819419583[14] = -nom_x[14] + true_x[14];
   out_1723852899819419583[15] = -nom_x[15] + true_x[15];
   out_1723852899819419583[16] = -nom_x[16] + true_x[16];
   out_1723852899819419583[17] = -nom_x[17] + true_x[17];
}
void H_mod_fun(double *state, double *out_3731178153962017074) {
   out_3731178153962017074[0] = 1.0;
   out_3731178153962017074[1] = 0.0;
   out_3731178153962017074[2] = 0.0;
   out_3731178153962017074[3] = 0.0;
   out_3731178153962017074[4] = 0.0;
   out_3731178153962017074[5] = 0.0;
   out_3731178153962017074[6] = 0.0;
   out_3731178153962017074[7] = 0.0;
   out_3731178153962017074[8] = 0.0;
   out_3731178153962017074[9] = 0.0;
   out_3731178153962017074[10] = 0.0;
   out_3731178153962017074[11] = 0.0;
   out_3731178153962017074[12] = 0.0;
   out_3731178153962017074[13] = 0.0;
   out_3731178153962017074[14] = 0.0;
   out_3731178153962017074[15] = 0.0;
   out_3731178153962017074[16] = 0.0;
   out_3731178153962017074[17] = 0.0;
   out_3731178153962017074[18] = 0.0;
   out_3731178153962017074[19] = 1.0;
   out_3731178153962017074[20] = 0.0;
   out_3731178153962017074[21] = 0.0;
   out_3731178153962017074[22] = 0.0;
   out_3731178153962017074[23] = 0.0;
   out_3731178153962017074[24] = 0.0;
   out_3731178153962017074[25] = 0.0;
   out_3731178153962017074[26] = 0.0;
   out_3731178153962017074[27] = 0.0;
   out_3731178153962017074[28] = 0.0;
   out_3731178153962017074[29] = 0.0;
   out_3731178153962017074[30] = 0.0;
   out_3731178153962017074[31] = 0.0;
   out_3731178153962017074[32] = 0.0;
   out_3731178153962017074[33] = 0.0;
   out_3731178153962017074[34] = 0.0;
   out_3731178153962017074[35] = 0.0;
   out_3731178153962017074[36] = 0.0;
   out_3731178153962017074[37] = 0.0;
   out_3731178153962017074[38] = 1.0;
   out_3731178153962017074[39] = 0.0;
   out_3731178153962017074[40] = 0.0;
   out_3731178153962017074[41] = 0.0;
   out_3731178153962017074[42] = 0.0;
   out_3731178153962017074[43] = 0.0;
   out_3731178153962017074[44] = 0.0;
   out_3731178153962017074[45] = 0.0;
   out_3731178153962017074[46] = 0.0;
   out_3731178153962017074[47] = 0.0;
   out_3731178153962017074[48] = 0.0;
   out_3731178153962017074[49] = 0.0;
   out_3731178153962017074[50] = 0.0;
   out_3731178153962017074[51] = 0.0;
   out_3731178153962017074[52] = 0.0;
   out_3731178153962017074[53] = 0.0;
   out_3731178153962017074[54] = 0.0;
   out_3731178153962017074[55] = 0.0;
   out_3731178153962017074[56] = 0.0;
   out_3731178153962017074[57] = 1.0;
   out_3731178153962017074[58] = 0.0;
   out_3731178153962017074[59] = 0.0;
   out_3731178153962017074[60] = 0.0;
   out_3731178153962017074[61] = 0.0;
   out_3731178153962017074[62] = 0.0;
   out_3731178153962017074[63] = 0.0;
   out_3731178153962017074[64] = 0.0;
   out_3731178153962017074[65] = 0.0;
   out_3731178153962017074[66] = 0.0;
   out_3731178153962017074[67] = 0.0;
   out_3731178153962017074[68] = 0.0;
   out_3731178153962017074[69] = 0.0;
   out_3731178153962017074[70] = 0.0;
   out_3731178153962017074[71] = 0.0;
   out_3731178153962017074[72] = 0.0;
   out_3731178153962017074[73] = 0.0;
   out_3731178153962017074[74] = 0.0;
   out_3731178153962017074[75] = 0.0;
   out_3731178153962017074[76] = 1.0;
   out_3731178153962017074[77] = 0.0;
   out_3731178153962017074[78] = 0.0;
   out_3731178153962017074[79] = 0.0;
   out_3731178153962017074[80] = 0.0;
   out_3731178153962017074[81] = 0.0;
   out_3731178153962017074[82] = 0.0;
   out_3731178153962017074[83] = 0.0;
   out_3731178153962017074[84] = 0.0;
   out_3731178153962017074[85] = 0.0;
   out_3731178153962017074[86] = 0.0;
   out_3731178153962017074[87] = 0.0;
   out_3731178153962017074[88] = 0.0;
   out_3731178153962017074[89] = 0.0;
   out_3731178153962017074[90] = 0.0;
   out_3731178153962017074[91] = 0.0;
   out_3731178153962017074[92] = 0.0;
   out_3731178153962017074[93] = 0.0;
   out_3731178153962017074[94] = 0.0;
   out_3731178153962017074[95] = 1.0;
   out_3731178153962017074[96] = 0.0;
   out_3731178153962017074[97] = 0.0;
   out_3731178153962017074[98] = 0.0;
   out_3731178153962017074[99] = 0.0;
   out_3731178153962017074[100] = 0.0;
   out_3731178153962017074[101] = 0.0;
   out_3731178153962017074[102] = 0.0;
   out_3731178153962017074[103] = 0.0;
   out_3731178153962017074[104] = 0.0;
   out_3731178153962017074[105] = 0.0;
   out_3731178153962017074[106] = 0.0;
   out_3731178153962017074[107] = 0.0;
   out_3731178153962017074[108] = 0.0;
   out_3731178153962017074[109] = 0.0;
   out_3731178153962017074[110] = 0.0;
   out_3731178153962017074[111] = 0.0;
   out_3731178153962017074[112] = 0.0;
   out_3731178153962017074[113] = 0.0;
   out_3731178153962017074[114] = 1.0;
   out_3731178153962017074[115] = 0.0;
   out_3731178153962017074[116] = 0.0;
   out_3731178153962017074[117] = 0.0;
   out_3731178153962017074[118] = 0.0;
   out_3731178153962017074[119] = 0.0;
   out_3731178153962017074[120] = 0.0;
   out_3731178153962017074[121] = 0.0;
   out_3731178153962017074[122] = 0.0;
   out_3731178153962017074[123] = 0.0;
   out_3731178153962017074[124] = 0.0;
   out_3731178153962017074[125] = 0.0;
   out_3731178153962017074[126] = 0.0;
   out_3731178153962017074[127] = 0.0;
   out_3731178153962017074[128] = 0.0;
   out_3731178153962017074[129] = 0.0;
   out_3731178153962017074[130] = 0.0;
   out_3731178153962017074[131] = 0.0;
   out_3731178153962017074[132] = 0.0;
   out_3731178153962017074[133] = 1.0;
   out_3731178153962017074[134] = 0.0;
   out_3731178153962017074[135] = 0.0;
   out_3731178153962017074[136] = 0.0;
   out_3731178153962017074[137] = 0.0;
   out_3731178153962017074[138] = 0.0;
   out_3731178153962017074[139] = 0.0;
   out_3731178153962017074[140] = 0.0;
   out_3731178153962017074[141] = 0.0;
   out_3731178153962017074[142] = 0.0;
   out_3731178153962017074[143] = 0.0;
   out_3731178153962017074[144] = 0.0;
   out_3731178153962017074[145] = 0.0;
   out_3731178153962017074[146] = 0.0;
   out_3731178153962017074[147] = 0.0;
   out_3731178153962017074[148] = 0.0;
   out_3731178153962017074[149] = 0.0;
   out_3731178153962017074[150] = 0.0;
   out_3731178153962017074[151] = 0.0;
   out_3731178153962017074[152] = 1.0;
   out_3731178153962017074[153] = 0.0;
   out_3731178153962017074[154] = 0.0;
   out_3731178153962017074[155] = 0.0;
   out_3731178153962017074[156] = 0.0;
   out_3731178153962017074[157] = 0.0;
   out_3731178153962017074[158] = 0.0;
   out_3731178153962017074[159] = 0.0;
   out_3731178153962017074[160] = 0.0;
   out_3731178153962017074[161] = 0.0;
   out_3731178153962017074[162] = 0.0;
   out_3731178153962017074[163] = 0.0;
   out_3731178153962017074[164] = 0.0;
   out_3731178153962017074[165] = 0.0;
   out_3731178153962017074[166] = 0.0;
   out_3731178153962017074[167] = 0.0;
   out_3731178153962017074[168] = 0.0;
   out_3731178153962017074[169] = 0.0;
   out_3731178153962017074[170] = 0.0;
   out_3731178153962017074[171] = 1.0;
   out_3731178153962017074[172] = 0.0;
   out_3731178153962017074[173] = 0.0;
   out_3731178153962017074[174] = 0.0;
   out_3731178153962017074[175] = 0.0;
   out_3731178153962017074[176] = 0.0;
   out_3731178153962017074[177] = 0.0;
   out_3731178153962017074[178] = 0.0;
   out_3731178153962017074[179] = 0.0;
   out_3731178153962017074[180] = 0.0;
   out_3731178153962017074[181] = 0.0;
   out_3731178153962017074[182] = 0.0;
   out_3731178153962017074[183] = 0.0;
   out_3731178153962017074[184] = 0.0;
   out_3731178153962017074[185] = 0.0;
   out_3731178153962017074[186] = 0.0;
   out_3731178153962017074[187] = 0.0;
   out_3731178153962017074[188] = 0.0;
   out_3731178153962017074[189] = 0.0;
   out_3731178153962017074[190] = 1.0;
   out_3731178153962017074[191] = 0.0;
   out_3731178153962017074[192] = 0.0;
   out_3731178153962017074[193] = 0.0;
   out_3731178153962017074[194] = 0.0;
   out_3731178153962017074[195] = 0.0;
   out_3731178153962017074[196] = 0.0;
   out_3731178153962017074[197] = 0.0;
   out_3731178153962017074[198] = 0.0;
   out_3731178153962017074[199] = 0.0;
   out_3731178153962017074[200] = 0.0;
   out_3731178153962017074[201] = 0.0;
   out_3731178153962017074[202] = 0.0;
   out_3731178153962017074[203] = 0.0;
   out_3731178153962017074[204] = 0.0;
   out_3731178153962017074[205] = 0.0;
   out_3731178153962017074[206] = 0.0;
   out_3731178153962017074[207] = 0.0;
   out_3731178153962017074[208] = 0.0;
   out_3731178153962017074[209] = 1.0;
   out_3731178153962017074[210] = 0.0;
   out_3731178153962017074[211] = 0.0;
   out_3731178153962017074[212] = 0.0;
   out_3731178153962017074[213] = 0.0;
   out_3731178153962017074[214] = 0.0;
   out_3731178153962017074[215] = 0.0;
   out_3731178153962017074[216] = 0.0;
   out_3731178153962017074[217] = 0.0;
   out_3731178153962017074[218] = 0.0;
   out_3731178153962017074[219] = 0.0;
   out_3731178153962017074[220] = 0.0;
   out_3731178153962017074[221] = 0.0;
   out_3731178153962017074[222] = 0.0;
   out_3731178153962017074[223] = 0.0;
   out_3731178153962017074[224] = 0.0;
   out_3731178153962017074[225] = 0.0;
   out_3731178153962017074[226] = 0.0;
   out_3731178153962017074[227] = 0.0;
   out_3731178153962017074[228] = 1.0;
   out_3731178153962017074[229] = 0.0;
   out_3731178153962017074[230] = 0.0;
   out_3731178153962017074[231] = 0.0;
   out_3731178153962017074[232] = 0.0;
   out_3731178153962017074[233] = 0.0;
   out_3731178153962017074[234] = 0.0;
   out_3731178153962017074[235] = 0.0;
   out_3731178153962017074[236] = 0.0;
   out_3731178153962017074[237] = 0.0;
   out_3731178153962017074[238] = 0.0;
   out_3731178153962017074[239] = 0.0;
   out_3731178153962017074[240] = 0.0;
   out_3731178153962017074[241] = 0.0;
   out_3731178153962017074[242] = 0.0;
   out_3731178153962017074[243] = 0.0;
   out_3731178153962017074[244] = 0.0;
   out_3731178153962017074[245] = 0.0;
   out_3731178153962017074[246] = 0.0;
   out_3731178153962017074[247] = 1.0;
   out_3731178153962017074[248] = 0.0;
   out_3731178153962017074[249] = 0.0;
   out_3731178153962017074[250] = 0.0;
   out_3731178153962017074[251] = 0.0;
   out_3731178153962017074[252] = 0.0;
   out_3731178153962017074[253] = 0.0;
   out_3731178153962017074[254] = 0.0;
   out_3731178153962017074[255] = 0.0;
   out_3731178153962017074[256] = 0.0;
   out_3731178153962017074[257] = 0.0;
   out_3731178153962017074[258] = 0.0;
   out_3731178153962017074[259] = 0.0;
   out_3731178153962017074[260] = 0.0;
   out_3731178153962017074[261] = 0.0;
   out_3731178153962017074[262] = 0.0;
   out_3731178153962017074[263] = 0.0;
   out_3731178153962017074[264] = 0.0;
   out_3731178153962017074[265] = 0.0;
   out_3731178153962017074[266] = 1.0;
   out_3731178153962017074[267] = 0.0;
   out_3731178153962017074[268] = 0.0;
   out_3731178153962017074[269] = 0.0;
   out_3731178153962017074[270] = 0.0;
   out_3731178153962017074[271] = 0.0;
   out_3731178153962017074[272] = 0.0;
   out_3731178153962017074[273] = 0.0;
   out_3731178153962017074[274] = 0.0;
   out_3731178153962017074[275] = 0.0;
   out_3731178153962017074[276] = 0.0;
   out_3731178153962017074[277] = 0.0;
   out_3731178153962017074[278] = 0.0;
   out_3731178153962017074[279] = 0.0;
   out_3731178153962017074[280] = 0.0;
   out_3731178153962017074[281] = 0.0;
   out_3731178153962017074[282] = 0.0;
   out_3731178153962017074[283] = 0.0;
   out_3731178153962017074[284] = 0.0;
   out_3731178153962017074[285] = 1.0;
   out_3731178153962017074[286] = 0.0;
   out_3731178153962017074[287] = 0.0;
   out_3731178153962017074[288] = 0.0;
   out_3731178153962017074[289] = 0.0;
   out_3731178153962017074[290] = 0.0;
   out_3731178153962017074[291] = 0.0;
   out_3731178153962017074[292] = 0.0;
   out_3731178153962017074[293] = 0.0;
   out_3731178153962017074[294] = 0.0;
   out_3731178153962017074[295] = 0.0;
   out_3731178153962017074[296] = 0.0;
   out_3731178153962017074[297] = 0.0;
   out_3731178153962017074[298] = 0.0;
   out_3731178153962017074[299] = 0.0;
   out_3731178153962017074[300] = 0.0;
   out_3731178153962017074[301] = 0.0;
   out_3731178153962017074[302] = 0.0;
   out_3731178153962017074[303] = 0.0;
   out_3731178153962017074[304] = 1.0;
   out_3731178153962017074[305] = 0.0;
   out_3731178153962017074[306] = 0.0;
   out_3731178153962017074[307] = 0.0;
   out_3731178153962017074[308] = 0.0;
   out_3731178153962017074[309] = 0.0;
   out_3731178153962017074[310] = 0.0;
   out_3731178153962017074[311] = 0.0;
   out_3731178153962017074[312] = 0.0;
   out_3731178153962017074[313] = 0.0;
   out_3731178153962017074[314] = 0.0;
   out_3731178153962017074[315] = 0.0;
   out_3731178153962017074[316] = 0.0;
   out_3731178153962017074[317] = 0.0;
   out_3731178153962017074[318] = 0.0;
   out_3731178153962017074[319] = 0.0;
   out_3731178153962017074[320] = 0.0;
   out_3731178153962017074[321] = 0.0;
   out_3731178153962017074[322] = 0.0;
   out_3731178153962017074[323] = 1.0;
}
void f_fun(double *state, double dt, double *out_5584401587717110786) {
   out_5584401587717110786[0] = atan2((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), -(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]));
   out_5584401587717110786[1] = asin(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]));
   out_5584401587717110786[2] = atan2(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), -(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]));
   out_5584401587717110786[3] = dt*state[12] + state[3];
   out_5584401587717110786[4] = dt*state[13] + state[4];
   out_5584401587717110786[5] = dt*state[14] + state[5];
   out_5584401587717110786[6] = state[6];
   out_5584401587717110786[7] = state[7];
   out_5584401587717110786[8] = state[8];
   out_5584401587717110786[9] = state[9];
   out_5584401587717110786[10] = state[10];
   out_5584401587717110786[11] = state[11];
   out_5584401587717110786[12] = state[12];
   out_5584401587717110786[13] = state[13];
   out_5584401587717110786[14] = state[14];
   out_5584401587717110786[15] = state[15];
   out_5584401587717110786[16] = state[16];
   out_5584401587717110786[17] = state[17];
}
void F_fun(double *state, double dt, double *out_4487614122787807773) {
   out_4487614122787807773[0] = ((-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*cos(state[0])*cos(state[1]) - sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*cos(state[0])*cos(state[1]) - sin(dt*state[6])*sin(state[0])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_4487614122787807773[1] = ((-sin(dt*state[6])*sin(dt*state[8]) - sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*cos(state[1]) - (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*sin(state[1]) - sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(state[0]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*sin(state[1]) + (-sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) + sin(dt*state[8])*cos(dt*state[6]))*cos(state[1]) - sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(state[0]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_4487614122787807773[2] = 0;
   out_4487614122787807773[3] = 0;
   out_4487614122787807773[4] = 0;
   out_4487614122787807773[5] = 0;
   out_4487614122787807773[6] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(dt*cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) - dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_4487614122787807773[7] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*sin(dt*state[7])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[6])*sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) - dt*sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[7])*cos(dt*state[6])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[8])*sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]) - dt*sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_4487614122787807773[8] = ((dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((dt*sin(dt*state[6])*sin(dt*state[8]) + dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_4487614122787807773[9] = 0;
   out_4487614122787807773[10] = 0;
   out_4487614122787807773[11] = 0;
   out_4487614122787807773[12] = 0;
   out_4487614122787807773[13] = 0;
   out_4487614122787807773[14] = 0;
   out_4487614122787807773[15] = 0;
   out_4487614122787807773[16] = 0;
   out_4487614122787807773[17] = 0;
   out_4487614122787807773[18] = (-sin(dt*state[7])*sin(state[0])*cos(state[1]) - sin(dt*state[8])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_4487614122787807773[19] = (-sin(dt*state[7])*sin(state[1])*cos(state[0]) + sin(dt*state[8])*sin(state[0])*sin(state[1])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_4487614122787807773[20] = 0;
   out_4487614122787807773[21] = 0;
   out_4487614122787807773[22] = 0;
   out_4487614122787807773[23] = 0;
   out_4487614122787807773[24] = 0;
   out_4487614122787807773[25] = (dt*sin(dt*state[7])*sin(dt*state[8])*sin(state[0])*cos(state[1]) - dt*sin(dt*state[7])*sin(state[1])*cos(dt*state[8]) + dt*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_4487614122787807773[26] = (-dt*sin(dt*state[8])*sin(state[1])*cos(dt*state[7]) - dt*sin(state[0])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_4487614122787807773[27] = 0;
   out_4487614122787807773[28] = 0;
   out_4487614122787807773[29] = 0;
   out_4487614122787807773[30] = 0;
   out_4487614122787807773[31] = 0;
   out_4487614122787807773[32] = 0;
   out_4487614122787807773[33] = 0;
   out_4487614122787807773[34] = 0;
   out_4487614122787807773[35] = 0;
   out_4487614122787807773[36] = ((sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_4487614122787807773[37] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-sin(dt*state[7])*sin(state[2])*cos(state[0])*cos(state[1]) + sin(dt*state[8])*sin(state[0])*sin(state[2])*cos(dt*state[7])*cos(state[1]) - sin(state[1])*sin(state[2])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(-sin(dt*state[7])*cos(state[0])*cos(state[1])*cos(state[2]) + sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1])*cos(state[2]) - sin(state[1])*cos(dt*state[7])*cos(dt*state[8])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_4487614122787807773[38] = ((-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (-sin(state[0])*sin(state[1])*sin(state[2]) - cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_4487614122787807773[39] = 0;
   out_4487614122787807773[40] = 0;
   out_4487614122787807773[41] = 0;
   out_4487614122787807773[42] = 0;
   out_4487614122787807773[43] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(dt*(sin(state[0])*cos(state[2]) - sin(state[1])*sin(state[2])*cos(state[0]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*sin(state[2])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(dt*(-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_4487614122787807773[44] = (dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*sin(state[2])*cos(dt*state[7])*cos(state[1]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + (dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[7])*cos(state[1])*cos(state[2]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_4487614122787807773[45] = 0;
   out_4487614122787807773[46] = 0;
   out_4487614122787807773[47] = 0;
   out_4487614122787807773[48] = 0;
   out_4487614122787807773[49] = 0;
   out_4487614122787807773[50] = 0;
   out_4487614122787807773[51] = 0;
   out_4487614122787807773[52] = 0;
   out_4487614122787807773[53] = 0;
   out_4487614122787807773[54] = 0;
   out_4487614122787807773[55] = 0;
   out_4487614122787807773[56] = 0;
   out_4487614122787807773[57] = 1;
   out_4487614122787807773[58] = 0;
   out_4487614122787807773[59] = 0;
   out_4487614122787807773[60] = 0;
   out_4487614122787807773[61] = 0;
   out_4487614122787807773[62] = 0;
   out_4487614122787807773[63] = 0;
   out_4487614122787807773[64] = 0;
   out_4487614122787807773[65] = 0;
   out_4487614122787807773[66] = dt;
   out_4487614122787807773[67] = 0;
   out_4487614122787807773[68] = 0;
   out_4487614122787807773[69] = 0;
   out_4487614122787807773[70] = 0;
   out_4487614122787807773[71] = 0;
   out_4487614122787807773[72] = 0;
   out_4487614122787807773[73] = 0;
   out_4487614122787807773[74] = 0;
   out_4487614122787807773[75] = 0;
   out_4487614122787807773[76] = 1;
   out_4487614122787807773[77] = 0;
   out_4487614122787807773[78] = 0;
   out_4487614122787807773[79] = 0;
   out_4487614122787807773[80] = 0;
   out_4487614122787807773[81] = 0;
   out_4487614122787807773[82] = 0;
   out_4487614122787807773[83] = 0;
   out_4487614122787807773[84] = 0;
   out_4487614122787807773[85] = dt;
   out_4487614122787807773[86] = 0;
   out_4487614122787807773[87] = 0;
   out_4487614122787807773[88] = 0;
   out_4487614122787807773[89] = 0;
   out_4487614122787807773[90] = 0;
   out_4487614122787807773[91] = 0;
   out_4487614122787807773[92] = 0;
   out_4487614122787807773[93] = 0;
   out_4487614122787807773[94] = 0;
   out_4487614122787807773[95] = 1;
   out_4487614122787807773[96] = 0;
   out_4487614122787807773[97] = 0;
   out_4487614122787807773[98] = 0;
   out_4487614122787807773[99] = 0;
   out_4487614122787807773[100] = 0;
   out_4487614122787807773[101] = 0;
   out_4487614122787807773[102] = 0;
   out_4487614122787807773[103] = 0;
   out_4487614122787807773[104] = dt;
   out_4487614122787807773[105] = 0;
   out_4487614122787807773[106] = 0;
   out_4487614122787807773[107] = 0;
   out_4487614122787807773[108] = 0;
   out_4487614122787807773[109] = 0;
   out_4487614122787807773[110] = 0;
   out_4487614122787807773[111] = 0;
   out_4487614122787807773[112] = 0;
   out_4487614122787807773[113] = 0;
   out_4487614122787807773[114] = 1;
   out_4487614122787807773[115] = 0;
   out_4487614122787807773[116] = 0;
   out_4487614122787807773[117] = 0;
   out_4487614122787807773[118] = 0;
   out_4487614122787807773[119] = 0;
   out_4487614122787807773[120] = 0;
   out_4487614122787807773[121] = 0;
   out_4487614122787807773[122] = 0;
   out_4487614122787807773[123] = 0;
   out_4487614122787807773[124] = 0;
   out_4487614122787807773[125] = 0;
   out_4487614122787807773[126] = 0;
   out_4487614122787807773[127] = 0;
   out_4487614122787807773[128] = 0;
   out_4487614122787807773[129] = 0;
   out_4487614122787807773[130] = 0;
   out_4487614122787807773[131] = 0;
   out_4487614122787807773[132] = 0;
   out_4487614122787807773[133] = 1;
   out_4487614122787807773[134] = 0;
   out_4487614122787807773[135] = 0;
   out_4487614122787807773[136] = 0;
   out_4487614122787807773[137] = 0;
   out_4487614122787807773[138] = 0;
   out_4487614122787807773[139] = 0;
   out_4487614122787807773[140] = 0;
   out_4487614122787807773[141] = 0;
   out_4487614122787807773[142] = 0;
   out_4487614122787807773[143] = 0;
   out_4487614122787807773[144] = 0;
   out_4487614122787807773[145] = 0;
   out_4487614122787807773[146] = 0;
   out_4487614122787807773[147] = 0;
   out_4487614122787807773[148] = 0;
   out_4487614122787807773[149] = 0;
   out_4487614122787807773[150] = 0;
   out_4487614122787807773[151] = 0;
   out_4487614122787807773[152] = 1;
   out_4487614122787807773[153] = 0;
   out_4487614122787807773[154] = 0;
   out_4487614122787807773[155] = 0;
   out_4487614122787807773[156] = 0;
   out_4487614122787807773[157] = 0;
   out_4487614122787807773[158] = 0;
   out_4487614122787807773[159] = 0;
   out_4487614122787807773[160] = 0;
   out_4487614122787807773[161] = 0;
   out_4487614122787807773[162] = 0;
   out_4487614122787807773[163] = 0;
   out_4487614122787807773[164] = 0;
   out_4487614122787807773[165] = 0;
   out_4487614122787807773[166] = 0;
   out_4487614122787807773[167] = 0;
   out_4487614122787807773[168] = 0;
   out_4487614122787807773[169] = 0;
   out_4487614122787807773[170] = 0;
   out_4487614122787807773[171] = 1;
   out_4487614122787807773[172] = 0;
   out_4487614122787807773[173] = 0;
   out_4487614122787807773[174] = 0;
   out_4487614122787807773[175] = 0;
   out_4487614122787807773[176] = 0;
   out_4487614122787807773[177] = 0;
   out_4487614122787807773[178] = 0;
   out_4487614122787807773[179] = 0;
   out_4487614122787807773[180] = 0;
   out_4487614122787807773[181] = 0;
   out_4487614122787807773[182] = 0;
   out_4487614122787807773[183] = 0;
   out_4487614122787807773[184] = 0;
   out_4487614122787807773[185] = 0;
   out_4487614122787807773[186] = 0;
   out_4487614122787807773[187] = 0;
   out_4487614122787807773[188] = 0;
   out_4487614122787807773[189] = 0;
   out_4487614122787807773[190] = 1;
   out_4487614122787807773[191] = 0;
   out_4487614122787807773[192] = 0;
   out_4487614122787807773[193] = 0;
   out_4487614122787807773[194] = 0;
   out_4487614122787807773[195] = 0;
   out_4487614122787807773[196] = 0;
   out_4487614122787807773[197] = 0;
   out_4487614122787807773[198] = 0;
   out_4487614122787807773[199] = 0;
   out_4487614122787807773[200] = 0;
   out_4487614122787807773[201] = 0;
   out_4487614122787807773[202] = 0;
   out_4487614122787807773[203] = 0;
   out_4487614122787807773[204] = 0;
   out_4487614122787807773[205] = 0;
   out_4487614122787807773[206] = 0;
   out_4487614122787807773[207] = 0;
   out_4487614122787807773[208] = 0;
   out_4487614122787807773[209] = 1;
   out_4487614122787807773[210] = 0;
   out_4487614122787807773[211] = 0;
   out_4487614122787807773[212] = 0;
   out_4487614122787807773[213] = 0;
   out_4487614122787807773[214] = 0;
   out_4487614122787807773[215] = 0;
   out_4487614122787807773[216] = 0;
   out_4487614122787807773[217] = 0;
   out_4487614122787807773[218] = 0;
   out_4487614122787807773[219] = 0;
   out_4487614122787807773[220] = 0;
   out_4487614122787807773[221] = 0;
   out_4487614122787807773[222] = 0;
   out_4487614122787807773[223] = 0;
   out_4487614122787807773[224] = 0;
   out_4487614122787807773[225] = 0;
   out_4487614122787807773[226] = 0;
   out_4487614122787807773[227] = 0;
   out_4487614122787807773[228] = 1;
   out_4487614122787807773[229] = 0;
   out_4487614122787807773[230] = 0;
   out_4487614122787807773[231] = 0;
   out_4487614122787807773[232] = 0;
   out_4487614122787807773[233] = 0;
   out_4487614122787807773[234] = 0;
   out_4487614122787807773[235] = 0;
   out_4487614122787807773[236] = 0;
   out_4487614122787807773[237] = 0;
   out_4487614122787807773[238] = 0;
   out_4487614122787807773[239] = 0;
   out_4487614122787807773[240] = 0;
   out_4487614122787807773[241] = 0;
   out_4487614122787807773[242] = 0;
   out_4487614122787807773[243] = 0;
   out_4487614122787807773[244] = 0;
   out_4487614122787807773[245] = 0;
   out_4487614122787807773[246] = 0;
   out_4487614122787807773[247] = 1;
   out_4487614122787807773[248] = 0;
   out_4487614122787807773[249] = 0;
   out_4487614122787807773[250] = 0;
   out_4487614122787807773[251] = 0;
   out_4487614122787807773[252] = 0;
   out_4487614122787807773[253] = 0;
   out_4487614122787807773[254] = 0;
   out_4487614122787807773[255] = 0;
   out_4487614122787807773[256] = 0;
   out_4487614122787807773[257] = 0;
   out_4487614122787807773[258] = 0;
   out_4487614122787807773[259] = 0;
   out_4487614122787807773[260] = 0;
   out_4487614122787807773[261] = 0;
   out_4487614122787807773[262] = 0;
   out_4487614122787807773[263] = 0;
   out_4487614122787807773[264] = 0;
   out_4487614122787807773[265] = 0;
   out_4487614122787807773[266] = 1;
   out_4487614122787807773[267] = 0;
   out_4487614122787807773[268] = 0;
   out_4487614122787807773[269] = 0;
   out_4487614122787807773[270] = 0;
   out_4487614122787807773[271] = 0;
   out_4487614122787807773[272] = 0;
   out_4487614122787807773[273] = 0;
   out_4487614122787807773[274] = 0;
   out_4487614122787807773[275] = 0;
   out_4487614122787807773[276] = 0;
   out_4487614122787807773[277] = 0;
   out_4487614122787807773[278] = 0;
   out_4487614122787807773[279] = 0;
   out_4487614122787807773[280] = 0;
   out_4487614122787807773[281] = 0;
   out_4487614122787807773[282] = 0;
   out_4487614122787807773[283] = 0;
   out_4487614122787807773[284] = 0;
   out_4487614122787807773[285] = 1;
   out_4487614122787807773[286] = 0;
   out_4487614122787807773[287] = 0;
   out_4487614122787807773[288] = 0;
   out_4487614122787807773[289] = 0;
   out_4487614122787807773[290] = 0;
   out_4487614122787807773[291] = 0;
   out_4487614122787807773[292] = 0;
   out_4487614122787807773[293] = 0;
   out_4487614122787807773[294] = 0;
   out_4487614122787807773[295] = 0;
   out_4487614122787807773[296] = 0;
   out_4487614122787807773[297] = 0;
   out_4487614122787807773[298] = 0;
   out_4487614122787807773[299] = 0;
   out_4487614122787807773[300] = 0;
   out_4487614122787807773[301] = 0;
   out_4487614122787807773[302] = 0;
   out_4487614122787807773[303] = 0;
   out_4487614122787807773[304] = 1;
   out_4487614122787807773[305] = 0;
   out_4487614122787807773[306] = 0;
   out_4487614122787807773[307] = 0;
   out_4487614122787807773[308] = 0;
   out_4487614122787807773[309] = 0;
   out_4487614122787807773[310] = 0;
   out_4487614122787807773[311] = 0;
   out_4487614122787807773[312] = 0;
   out_4487614122787807773[313] = 0;
   out_4487614122787807773[314] = 0;
   out_4487614122787807773[315] = 0;
   out_4487614122787807773[316] = 0;
   out_4487614122787807773[317] = 0;
   out_4487614122787807773[318] = 0;
   out_4487614122787807773[319] = 0;
   out_4487614122787807773[320] = 0;
   out_4487614122787807773[321] = 0;
   out_4487614122787807773[322] = 0;
   out_4487614122787807773[323] = 1;
}
void h_4(double *state, double *unused, double *out_8793255184674625162) {
   out_8793255184674625162[0] = state[6] + state[9];
   out_8793255184674625162[1] = state[7] + state[10];
   out_8793255184674625162[2] = state[8] + state[11];
}
void H_4(double *state, double *unused, double *out_2693122435359567622) {
   out_2693122435359567622[0] = 0;
   out_2693122435359567622[1] = 0;
   out_2693122435359567622[2] = 0;
   out_2693122435359567622[3] = 0;
   out_2693122435359567622[4] = 0;
   out_2693122435359567622[5] = 0;
   out_2693122435359567622[6] = 1;
   out_2693122435359567622[7] = 0;
   out_2693122435359567622[8] = 0;
   out_2693122435359567622[9] = 1;
   out_2693122435359567622[10] = 0;
   out_2693122435359567622[11] = 0;
   out_2693122435359567622[12] = 0;
   out_2693122435359567622[13] = 0;
   out_2693122435359567622[14] = 0;
   out_2693122435359567622[15] = 0;
   out_2693122435359567622[16] = 0;
   out_2693122435359567622[17] = 0;
   out_2693122435359567622[18] = 0;
   out_2693122435359567622[19] = 0;
   out_2693122435359567622[20] = 0;
   out_2693122435359567622[21] = 0;
   out_2693122435359567622[22] = 0;
   out_2693122435359567622[23] = 0;
   out_2693122435359567622[24] = 0;
   out_2693122435359567622[25] = 1;
   out_2693122435359567622[26] = 0;
   out_2693122435359567622[27] = 0;
   out_2693122435359567622[28] = 1;
   out_2693122435359567622[29] = 0;
   out_2693122435359567622[30] = 0;
   out_2693122435359567622[31] = 0;
   out_2693122435359567622[32] = 0;
   out_2693122435359567622[33] = 0;
   out_2693122435359567622[34] = 0;
   out_2693122435359567622[35] = 0;
   out_2693122435359567622[36] = 0;
   out_2693122435359567622[37] = 0;
   out_2693122435359567622[38] = 0;
   out_2693122435359567622[39] = 0;
   out_2693122435359567622[40] = 0;
   out_2693122435359567622[41] = 0;
   out_2693122435359567622[42] = 0;
   out_2693122435359567622[43] = 0;
   out_2693122435359567622[44] = 1;
   out_2693122435359567622[45] = 0;
   out_2693122435359567622[46] = 0;
   out_2693122435359567622[47] = 1;
   out_2693122435359567622[48] = 0;
   out_2693122435359567622[49] = 0;
   out_2693122435359567622[50] = 0;
   out_2693122435359567622[51] = 0;
   out_2693122435359567622[52] = 0;
   out_2693122435359567622[53] = 0;
}
void h_10(double *state, double *unused, double *out_4542053972533439801) {
   out_4542053972533439801[0] = 9.8100000000000005*sin(state[1]) - state[4]*state[8] + state[5]*state[7] + state[12] + state[15];
   out_4542053972533439801[1] = -9.8100000000000005*sin(state[0])*cos(state[1]) + state[3]*state[8] - state[5]*state[6] + state[13] + state[16];
   out_4542053972533439801[2] = -9.8100000000000005*cos(state[0])*cos(state[1]) - state[3]*state[7] + state[4]*state[6] + state[14] + state[17];
}
void H_10(double *state, double *unused, double *out_2818872849739517391) {
   out_2818872849739517391[0] = 0;
   out_2818872849739517391[1] = 9.8100000000000005*cos(state[1]);
   out_2818872849739517391[2] = 0;
   out_2818872849739517391[3] = 0;
   out_2818872849739517391[4] = -state[8];
   out_2818872849739517391[5] = state[7];
   out_2818872849739517391[6] = 0;
   out_2818872849739517391[7] = state[5];
   out_2818872849739517391[8] = -state[4];
   out_2818872849739517391[9] = 0;
   out_2818872849739517391[10] = 0;
   out_2818872849739517391[11] = 0;
   out_2818872849739517391[12] = 1;
   out_2818872849739517391[13] = 0;
   out_2818872849739517391[14] = 0;
   out_2818872849739517391[15] = 1;
   out_2818872849739517391[16] = 0;
   out_2818872849739517391[17] = 0;
   out_2818872849739517391[18] = -9.8100000000000005*cos(state[0])*cos(state[1]);
   out_2818872849739517391[19] = 9.8100000000000005*sin(state[0])*sin(state[1]);
   out_2818872849739517391[20] = 0;
   out_2818872849739517391[21] = state[8];
   out_2818872849739517391[22] = 0;
   out_2818872849739517391[23] = -state[6];
   out_2818872849739517391[24] = -state[5];
   out_2818872849739517391[25] = 0;
   out_2818872849739517391[26] = state[3];
   out_2818872849739517391[27] = 0;
   out_2818872849739517391[28] = 0;
   out_2818872849739517391[29] = 0;
   out_2818872849739517391[30] = 0;
   out_2818872849739517391[31] = 1;
   out_2818872849739517391[32] = 0;
   out_2818872849739517391[33] = 0;
   out_2818872849739517391[34] = 1;
   out_2818872849739517391[35] = 0;
   out_2818872849739517391[36] = 9.8100000000000005*sin(state[0])*cos(state[1]);
   out_2818872849739517391[37] = 9.8100000000000005*sin(state[1])*cos(state[0]);
   out_2818872849739517391[38] = 0;
   out_2818872849739517391[39] = -state[7];
   out_2818872849739517391[40] = state[6];
   out_2818872849739517391[41] = 0;
   out_2818872849739517391[42] = state[4];
   out_2818872849739517391[43] = -state[3];
   out_2818872849739517391[44] = 0;
   out_2818872849739517391[45] = 0;
   out_2818872849739517391[46] = 0;
   out_2818872849739517391[47] = 0;
   out_2818872849739517391[48] = 0;
   out_2818872849739517391[49] = 0;
   out_2818872849739517391[50] = 1;
   out_2818872849739517391[51] = 0;
   out_2818872849739517391[52] = 0;
   out_2818872849739517391[53] = 1;
}
void h_13(double *state, double *unused, double *out_8461574814076824545) {
   out_8461574814076824545[0] = state[3];
   out_8461574814076824545[1] = state[4];
   out_8461574814076824545[2] = state[5];
}
void H_13(double *state, double *unused, double *out_8142990430033283065) {
   out_8142990430033283065[0] = 0;
   out_8142990430033283065[1] = 0;
   out_8142990430033283065[2] = 0;
   out_8142990430033283065[3] = 1;
   out_8142990430033283065[4] = 0;
   out_8142990430033283065[5] = 0;
   out_8142990430033283065[6] = 0;
   out_8142990430033283065[7] = 0;
   out_8142990430033283065[8] = 0;
   out_8142990430033283065[9] = 0;
   out_8142990430033283065[10] = 0;
   out_8142990430033283065[11] = 0;
   out_8142990430033283065[12] = 0;
   out_8142990430033283065[13] = 0;
   out_8142990430033283065[14] = 0;
   out_8142990430033283065[15] = 0;
   out_8142990430033283065[16] = 0;
   out_8142990430033283065[17] = 0;
   out_8142990430033283065[18] = 0;
   out_8142990430033283065[19] = 0;
   out_8142990430033283065[20] = 0;
   out_8142990430033283065[21] = 0;
   out_8142990430033283065[22] = 1;
   out_8142990430033283065[23] = 0;
   out_8142990430033283065[24] = 0;
   out_8142990430033283065[25] = 0;
   out_8142990430033283065[26] = 0;
   out_8142990430033283065[27] = 0;
   out_8142990430033283065[28] = 0;
   out_8142990430033283065[29] = 0;
   out_8142990430033283065[30] = 0;
   out_8142990430033283065[31] = 0;
   out_8142990430033283065[32] = 0;
   out_8142990430033283065[33] = 0;
   out_8142990430033283065[34] = 0;
   out_8142990430033283065[35] = 0;
   out_8142990430033283065[36] = 0;
   out_8142990430033283065[37] = 0;
   out_8142990430033283065[38] = 0;
   out_8142990430033283065[39] = 0;
   out_8142990430033283065[40] = 0;
   out_8142990430033283065[41] = 1;
   out_8142990430033283065[42] = 0;
   out_8142990430033283065[43] = 0;
   out_8142990430033283065[44] = 0;
   out_8142990430033283065[45] = 0;
   out_8142990430033283065[46] = 0;
   out_8142990430033283065[47] = 0;
   out_8142990430033283065[48] = 0;
   out_8142990430033283065[49] = 0;
   out_8142990430033283065[50] = 0;
   out_8142990430033283065[51] = 0;
   out_8142990430033283065[52] = 0;
   out_8142990430033283065[53] = 0;
}
void h_14(double *state, double *unused, double *out_855713336270856087) {
   out_855713336270856087[0] = state[6];
   out_855713336270856087[1] = state[7];
   out_855713336270856087[2] = state[8];
}
void H_14(double *state, double *unused, double *out_6656363291699052151) {
   out_6656363291699052151[0] = 0;
   out_6656363291699052151[1] = 0;
   out_6656363291699052151[2] = 0;
   out_6656363291699052151[3] = 0;
   out_6656363291699052151[4] = 0;
   out_6656363291699052151[5] = 0;
   out_6656363291699052151[6] = 1;
   out_6656363291699052151[7] = 0;
   out_6656363291699052151[8] = 0;
   out_6656363291699052151[9] = 0;
   out_6656363291699052151[10] = 0;
   out_6656363291699052151[11] = 0;
   out_6656363291699052151[12] = 0;
   out_6656363291699052151[13] = 0;
   out_6656363291699052151[14] = 0;
   out_6656363291699052151[15] = 0;
   out_6656363291699052151[16] = 0;
   out_6656363291699052151[17] = 0;
   out_6656363291699052151[18] = 0;
   out_6656363291699052151[19] = 0;
   out_6656363291699052151[20] = 0;
   out_6656363291699052151[21] = 0;
   out_6656363291699052151[22] = 0;
   out_6656363291699052151[23] = 0;
   out_6656363291699052151[24] = 0;
   out_6656363291699052151[25] = 1;
   out_6656363291699052151[26] = 0;
   out_6656363291699052151[27] = 0;
   out_6656363291699052151[28] = 0;
   out_6656363291699052151[29] = 0;
   out_6656363291699052151[30] = 0;
   out_6656363291699052151[31] = 0;
   out_6656363291699052151[32] = 0;
   out_6656363291699052151[33] = 0;
   out_6656363291699052151[34] = 0;
   out_6656363291699052151[35] = 0;
   out_6656363291699052151[36] = 0;
   out_6656363291699052151[37] = 0;
   out_6656363291699052151[38] = 0;
   out_6656363291699052151[39] = 0;
   out_6656363291699052151[40] = 0;
   out_6656363291699052151[41] = 0;
   out_6656363291699052151[42] = 0;
   out_6656363291699052151[43] = 0;
   out_6656363291699052151[44] = 1;
   out_6656363291699052151[45] = 0;
   out_6656363291699052151[46] = 0;
   out_6656363291699052151[47] = 0;
   out_6656363291699052151[48] = 0;
   out_6656363291699052151[49] = 0;
   out_6656363291699052151[50] = 0;
   out_6656363291699052151[51] = 0;
   out_6656363291699052151[52] = 0;
   out_6656363291699052151[53] = 0;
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

void pose_update_4(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<3, 3, 0>(in_x, in_P, h_4, H_4, NULL, in_z, in_R, in_ea, MAHA_THRESH_4);
}
void pose_update_10(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<3, 3, 0>(in_x, in_P, h_10, H_10, NULL, in_z, in_R, in_ea, MAHA_THRESH_10);
}
void pose_update_13(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<3, 3, 0>(in_x, in_P, h_13, H_13, NULL, in_z, in_R, in_ea, MAHA_THRESH_13);
}
void pose_update_14(double *in_x, double *in_P, double *in_z, double *in_R, double *in_ea) {
  update<3, 3, 0>(in_x, in_P, h_14, H_14, NULL, in_z, in_R, in_ea, MAHA_THRESH_14);
}
void pose_err_fun(double *nom_x, double *delta_x, double *out_8233646228713507314) {
  err_fun(nom_x, delta_x, out_8233646228713507314);
}
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_1723852899819419583) {
  inv_err_fun(nom_x, true_x, out_1723852899819419583);
}
void pose_H_mod_fun(double *state, double *out_3731178153962017074) {
  H_mod_fun(state, out_3731178153962017074);
}
void pose_f_fun(double *state, double dt, double *out_5584401587717110786) {
  f_fun(state,  dt, out_5584401587717110786);
}
void pose_F_fun(double *state, double dt, double *out_4487614122787807773) {
  F_fun(state,  dt, out_4487614122787807773);
}
void pose_h_4(double *state, double *unused, double *out_8793255184674625162) {
  h_4(state, unused, out_8793255184674625162);
}
void pose_H_4(double *state, double *unused, double *out_2693122435359567622) {
  H_4(state, unused, out_2693122435359567622);
}
void pose_h_10(double *state, double *unused, double *out_4542053972533439801) {
  h_10(state, unused, out_4542053972533439801);
}
void pose_H_10(double *state, double *unused, double *out_2818872849739517391) {
  H_10(state, unused, out_2818872849739517391);
}
void pose_h_13(double *state, double *unused, double *out_8461574814076824545) {
  h_13(state, unused, out_8461574814076824545);
}
void pose_H_13(double *state, double *unused, double *out_8142990430033283065) {
  H_13(state, unused, out_8142990430033283065);
}
void pose_h_14(double *state, double *unused, double *out_855713336270856087) {
  h_14(state, unused, out_855713336270856087);
}
void pose_H_14(double *state, double *unused, double *out_6656363291699052151) {
  H_14(state, unused, out_6656363291699052151);
}
void pose_predict(double *in_x, double *in_P, double *in_Q, double dt) {
  predict(in_x, in_P, in_Q, dt);
}
}

const EKF pose = {
  .name = "pose",
  .kinds = { 4, 10, 13, 14 },
  .feature_kinds = {  },
  .f_fun = pose_f_fun,
  .F_fun = pose_F_fun,
  .err_fun = pose_err_fun,
  .inv_err_fun = pose_inv_err_fun,
  .H_mod_fun = pose_H_mod_fun,
  .predict = pose_predict,
  .hs = {
    { 4, pose_h_4 },
    { 10, pose_h_10 },
    { 13, pose_h_13 },
    { 14, pose_h_14 },
  },
  .Hs = {
    { 4, pose_H_4 },
    { 10, pose_H_10 },
    { 13, pose_H_13 },
    { 14, pose_H_14 },
  },
  .updates = {
    { 4, pose_update_4 },
    { 10, pose_update_10 },
    { 13, pose_update_13 },
    { 14, pose_update_14 },
  },
  .Hes = {
  },
  .sets = {
  },
  .extra_routines = {
  },
};

ekf_lib_init(pose)
