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
void err_fun(double *nom_x, double *delta_x, double *out_5550043248608186034) {
   out_5550043248608186034[0] = delta_x[0] + nom_x[0];
   out_5550043248608186034[1] = delta_x[1] + nom_x[1];
   out_5550043248608186034[2] = delta_x[2] + nom_x[2];
   out_5550043248608186034[3] = delta_x[3] + nom_x[3];
   out_5550043248608186034[4] = delta_x[4] + nom_x[4];
   out_5550043248608186034[5] = delta_x[5] + nom_x[5];
   out_5550043248608186034[6] = delta_x[6] + nom_x[6];
   out_5550043248608186034[7] = delta_x[7] + nom_x[7];
   out_5550043248608186034[8] = delta_x[8] + nom_x[8];
   out_5550043248608186034[9] = delta_x[9] + nom_x[9];
   out_5550043248608186034[10] = delta_x[10] + nom_x[10];
   out_5550043248608186034[11] = delta_x[11] + nom_x[11];
   out_5550043248608186034[12] = delta_x[12] + nom_x[12];
   out_5550043248608186034[13] = delta_x[13] + nom_x[13];
   out_5550043248608186034[14] = delta_x[14] + nom_x[14];
   out_5550043248608186034[15] = delta_x[15] + nom_x[15];
   out_5550043248608186034[16] = delta_x[16] + nom_x[16];
   out_5550043248608186034[17] = delta_x[17] + nom_x[17];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_8624949346980608428) {
   out_8624949346980608428[0] = -nom_x[0] + true_x[0];
   out_8624949346980608428[1] = -nom_x[1] + true_x[1];
   out_8624949346980608428[2] = -nom_x[2] + true_x[2];
   out_8624949346980608428[3] = -nom_x[3] + true_x[3];
   out_8624949346980608428[4] = -nom_x[4] + true_x[4];
   out_8624949346980608428[5] = -nom_x[5] + true_x[5];
   out_8624949346980608428[6] = -nom_x[6] + true_x[6];
   out_8624949346980608428[7] = -nom_x[7] + true_x[7];
   out_8624949346980608428[8] = -nom_x[8] + true_x[8];
   out_8624949346980608428[9] = -nom_x[9] + true_x[9];
   out_8624949346980608428[10] = -nom_x[10] + true_x[10];
   out_8624949346980608428[11] = -nom_x[11] + true_x[11];
   out_8624949346980608428[12] = -nom_x[12] + true_x[12];
   out_8624949346980608428[13] = -nom_x[13] + true_x[13];
   out_8624949346980608428[14] = -nom_x[14] + true_x[14];
   out_8624949346980608428[15] = -nom_x[15] + true_x[15];
   out_8624949346980608428[16] = -nom_x[16] + true_x[16];
   out_8624949346980608428[17] = -nom_x[17] + true_x[17];
}
void H_mod_fun(double *state, double *out_4668861676907935018) {
   out_4668861676907935018[0] = 1.0;
   out_4668861676907935018[1] = 0.0;
   out_4668861676907935018[2] = 0.0;
   out_4668861676907935018[3] = 0.0;
   out_4668861676907935018[4] = 0.0;
   out_4668861676907935018[5] = 0.0;
   out_4668861676907935018[6] = 0.0;
   out_4668861676907935018[7] = 0.0;
   out_4668861676907935018[8] = 0.0;
   out_4668861676907935018[9] = 0.0;
   out_4668861676907935018[10] = 0.0;
   out_4668861676907935018[11] = 0.0;
   out_4668861676907935018[12] = 0.0;
   out_4668861676907935018[13] = 0.0;
   out_4668861676907935018[14] = 0.0;
   out_4668861676907935018[15] = 0.0;
   out_4668861676907935018[16] = 0.0;
   out_4668861676907935018[17] = 0.0;
   out_4668861676907935018[18] = 0.0;
   out_4668861676907935018[19] = 1.0;
   out_4668861676907935018[20] = 0.0;
   out_4668861676907935018[21] = 0.0;
   out_4668861676907935018[22] = 0.0;
   out_4668861676907935018[23] = 0.0;
   out_4668861676907935018[24] = 0.0;
   out_4668861676907935018[25] = 0.0;
   out_4668861676907935018[26] = 0.0;
   out_4668861676907935018[27] = 0.0;
   out_4668861676907935018[28] = 0.0;
   out_4668861676907935018[29] = 0.0;
   out_4668861676907935018[30] = 0.0;
   out_4668861676907935018[31] = 0.0;
   out_4668861676907935018[32] = 0.0;
   out_4668861676907935018[33] = 0.0;
   out_4668861676907935018[34] = 0.0;
   out_4668861676907935018[35] = 0.0;
   out_4668861676907935018[36] = 0.0;
   out_4668861676907935018[37] = 0.0;
   out_4668861676907935018[38] = 1.0;
   out_4668861676907935018[39] = 0.0;
   out_4668861676907935018[40] = 0.0;
   out_4668861676907935018[41] = 0.0;
   out_4668861676907935018[42] = 0.0;
   out_4668861676907935018[43] = 0.0;
   out_4668861676907935018[44] = 0.0;
   out_4668861676907935018[45] = 0.0;
   out_4668861676907935018[46] = 0.0;
   out_4668861676907935018[47] = 0.0;
   out_4668861676907935018[48] = 0.0;
   out_4668861676907935018[49] = 0.0;
   out_4668861676907935018[50] = 0.0;
   out_4668861676907935018[51] = 0.0;
   out_4668861676907935018[52] = 0.0;
   out_4668861676907935018[53] = 0.0;
   out_4668861676907935018[54] = 0.0;
   out_4668861676907935018[55] = 0.0;
   out_4668861676907935018[56] = 0.0;
   out_4668861676907935018[57] = 1.0;
   out_4668861676907935018[58] = 0.0;
   out_4668861676907935018[59] = 0.0;
   out_4668861676907935018[60] = 0.0;
   out_4668861676907935018[61] = 0.0;
   out_4668861676907935018[62] = 0.0;
   out_4668861676907935018[63] = 0.0;
   out_4668861676907935018[64] = 0.0;
   out_4668861676907935018[65] = 0.0;
   out_4668861676907935018[66] = 0.0;
   out_4668861676907935018[67] = 0.0;
   out_4668861676907935018[68] = 0.0;
   out_4668861676907935018[69] = 0.0;
   out_4668861676907935018[70] = 0.0;
   out_4668861676907935018[71] = 0.0;
   out_4668861676907935018[72] = 0.0;
   out_4668861676907935018[73] = 0.0;
   out_4668861676907935018[74] = 0.0;
   out_4668861676907935018[75] = 0.0;
   out_4668861676907935018[76] = 1.0;
   out_4668861676907935018[77] = 0.0;
   out_4668861676907935018[78] = 0.0;
   out_4668861676907935018[79] = 0.0;
   out_4668861676907935018[80] = 0.0;
   out_4668861676907935018[81] = 0.0;
   out_4668861676907935018[82] = 0.0;
   out_4668861676907935018[83] = 0.0;
   out_4668861676907935018[84] = 0.0;
   out_4668861676907935018[85] = 0.0;
   out_4668861676907935018[86] = 0.0;
   out_4668861676907935018[87] = 0.0;
   out_4668861676907935018[88] = 0.0;
   out_4668861676907935018[89] = 0.0;
   out_4668861676907935018[90] = 0.0;
   out_4668861676907935018[91] = 0.0;
   out_4668861676907935018[92] = 0.0;
   out_4668861676907935018[93] = 0.0;
   out_4668861676907935018[94] = 0.0;
   out_4668861676907935018[95] = 1.0;
   out_4668861676907935018[96] = 0.0;
   out_4668861676907935018[97] = 0.0;
   out_4668861676907935018[98] = 0.0;
   out_4668861676907935018[99] = 0.0;
   out_4668861676907935018[100] = 0.0;
   out_4668861676907935018[101] = 0.0;
   out_4668861676907935018[102] = 0.0;
   out_4668861676907935018[103] = 0.0;
   out_4668861676907935018[104] = 0.0;
   out_4668861676907935018[105] = 0.0;
   out_4668861676907935018[106] = 0.0;
   out_4668861676907935018[107] = 0.0;
   out_4668861676907935018[108] = 0.0;
   out_4668861676907935018[109] = 0.0;
   out_4668861676907935018[110] = 0.0;
   out_4668861676907935018[111] = 0.0;
   out_4668861676907935018[112] = 0.0;
   out_4668861676907935018[113] = 0.0;
   out_4668861676907935018[114] = 1.0;
   out_4668861676907935018[115] = 0.0;
   out_4668861676907935018[116] = 0.0;
   out_4668861676907935018[117] = 0.0;
   out_4668861676907935018[118] = 0.0;
   out_4668861676907935018[119] = 0.0;
   out_4668861676907935018[120] = 0.0;
   out_4668861676907935018[121] = 0.0;
   out_4668861676907935018[122] = 0.0;
   out_4668861676907935018[123] = 0.0;
   out_4668861676907935018[124] = 0.0;
   out_4668861676907935018[125] = 0.0;
   out_4668861676907935018[126] = 0.0;
   out_4668861676907935018[127] = 0.0;
   out_4668861676907935018[128] = 0.0;
   out_4668861676907935018[129] = 0.0;
   out_4668861676907935018[130] = 0.0;
   out_4668861676907935018[131] = 0.0;
   out_4668861676907935018[132] = 0.0;
   out_4668861676907935018[133] = 1.0;
   out_4668861676907935018[134] = 0.0;
   out_4668861676907935018[135] = 0.0;
   out_4668861676907935018[136] = 0.0;
   out_4668861676907935018[137] = 0.0;
   out_4668861676907935018[138] = 0.0;
   out_4668861676907935018[139] = 0.0;
   out_4668861676907935018[140] = 0.0;
   out_4668861676907935018[141] = 0.0;
   out_4668861676907935018[142] = 0.0;
   out_4668861676907935018[143] = 0.0;
   out_4668861676907935018[144] = 0.0;
   out_4668861676907935018[145] = 0.0;
   out_4668861676907935018[146] = 0.0;
   out_4668861676907935018[147] = 0.0;
   out_4668861676907935018[148] = 0.0;
   out_4668861676907935018[149] = 0.0;
   out_4668861676907935018[150] = 0.0;
   out_4668861676907935018[151] = 0.0;
   out_4668861676907935018[152] = 1.0;
   out_4668861676907935018[153] = 0.0;
   out_4668861676907935018[154] = 0.0;
   out_4668861676907935018[155] = 0.0;
   out_4668861676907935018[156] = 0.0;
   out_4668861676907935018[157] = 0.0;
   out_4668861676907935018[158] = 0.0;
   out_4668861676907935018[159] = 0.0;
   out_4668861676907935018[160] = 0.0;
   out_4668861676907935018[161] = 0.0;
   out_4668861676907935018[162] = 0.0;
   out_4668861676907935018[163] = 0.0;
   out_4668861676907935018[164] = 0.0;
   out_4668861676907935018[165] = 0.0;
   out_4668861676907935018[166] = 0.0;
   out_4668861676907935018[167] = 0.0;
   out_4668861676907935018[168] = 0.0;
   out_4668861676907935018[169] = 0.0;
   out_4668861676907935018[170] = 0.0;
   out_4668861676907935018[171] = 1.0;
   out_4668861676907935018[172] = 0.0;
   out_4668861676907935018[173] = 0.0;
   out_4668861676907935018[174] = 0.0;
   out_4668861676907935018[175] = 0.0;
   out_4668861676907935018[176] = 0.0;
   out_4668861676907935018[177] = 0.0;
   out_4668861676907935018[178] = 0.0;
   out_4668861676907935018[179] = 0.0;
   out_4668861676907935018[180] = 0.0;
   out_4668861676907935018[181] = 0.0;
   out_4668861676907935018[182] = 0.0;
   out_4668861676907935018[183] = 0.0;
   out_4668861676907935018[184] = 0.0;
   out_4668861676907935018[185] = 0.0;
   out_4668861676907935018[186] = 0.0;
   out_4668861676907935018[187] = 0.0;
   out_4668861676907935018[188] = 0.0;
   out_4668861676907935018[189] = 0.0;
   out_4668861676907935018[190] = 1.0;
   out_4668861676907935018[191] = 0.0;
   out_4668861676907935018[192] = 0.0;
   out_4668861676907935018[193] = 0.0;
   out_4668861676907935018[194] = 0.0;
   out_4668861676907935018[195] = 0.0;
   out_4668861676907935018[196] = 0.0;
   out_4668861676907935018[197] = 0.0;
   out_4668861676907935018[198] = 0.0;
   out_4668861676907935018[199] = 0.0;
   out_4668861676907935018[200] = 0.0;
   out_4668861676907935018[201] = 0.0;
   out_4668861676907935018[202] = 0.0;
   out_4668861676907935018[203] = 0.0;
   out_4668861676907935018[204] = 0.0;
   out_4668861676907935018[205] = 0.0;
   out_4668861676907935018[206] = 0.0;
   out_4668861676907935018[207] = 0.0;
   out_4668861676907935018[208] = 0.0;
   out_4668861676907935018[209] = 1.0;
   out_4668861676907935018[210] = 0.0;
   out_4668861676907935018[211] = 0.0;
   out_4668861676907935018[212] = 0.0;
   out_4668861676907935018[213] = 0.0;
   out_4668861676907935018[214] = 0.0;
   out_4668861676907935018[215] = 0.0;
   out_4668861676907935018[216] = 0.0;
   out_4668861676907935018[217] = 0.0;
   out_4668861676907935018[218] = 0.0;
   out_4668861676907935018[219] = 0.0;
   out_4668861676907935018[220] = 0.0;
   out_4668861676907935018[221] = 0.0;
   out_4668861676907935018[222] = 0.0;
   out_4668861676907935018[223] = 0.0;
   out_4668861676907935018[224] = 0.0;
   out_4668861676907935018[225] = 0.0;
   out_4668861676907935018[226] = 0.0;
   out_4668861676907935018[227] = 0.0;
   out_4668861676907935018[228] = 1.0;
   out_4668861676907935018[229] = 0.0;
   out_4668861676907935018[230] = 0.0;
   out_4668861676907935018[231] = 0.0;
   out_4668861676907935018[232] = 0.0;
   out_4668861676907935018[233] = 0.0;
   out_4668861676907935018[234] = 0.0;
   out_4668861676907935018[235] = 0.0;
   out_4668861676907935018[236] = 0.0;
   out_4668861676907935018[237] = 0.0;
   out_4668861676907935018[238] = 0.0;
   out_4668861676907935018[239] = 0.0;
   out_4668861676907935018[240] = 0.0;
   out_4668861676907935018[241] = 0.0;
   out_4668861676907935018[242] = 0.0;
   out_4668861676907935018[243] = 0.0;
   out_4668861676907935018[244] = 0.0;
   out_4668861676907935018[245] = 0.0;
   out_4668861676907935018[246] = 0.0;
   out_4668861676907935018[247] = 1.0;
   out_4668861676907935018[248] = 0.0;
   out_4668861676907935018[249] = 0.0;
   out_4668861676907935018[250] = 0.0;
   out_4668861676907935018[251] = 0.0;
   out_4668861676907935018[252] = 0.0;
   out_4668861676907935018[253] = 0.0;
   out_4668861676907935018[254] = 0.0;
   out_4668861676907935018[255] = 0.0;
   out_4668861676907935018[256] = 0.0;
   out_4668861676907935018[257] = 0.0;
   out_4668861676907935018[258] = 0.0;
   out_4668861676907935018[259] = 0.0;
   out_4668861676907935018[260] = 0.0;
   out_4668861676907935018[261] = 0.0;
   out_4668861676907935018[262] = 0.0;
   out_4668861676907935018[263] = 0.0;
   out_4668861676907935018[264] = 0.0;
   out_4668861676907935018[265] = 0.0;
   out_4668861676907935018[266] = 1.0;
   out_4668861676907935018[267] = 0.0;
   out_4668861676907935018[268] = 0.0;
   out_4668861676907935018[269] = 0.0;
   out_4668861676907935018[270] = 0.0;
   out_4668861676907935018[271] = 0.0;
   out_4668861676907935018[272] = 0.0;
   out_4668861676907935018[273] = 0.0;
   out_4668861676907935018[274] = 0.0;
   out_4668861676907935018[275] = 0.0;
   out_4668861676907935018[276] = 0.0;
   out_4668861676907935018[277] = 0.0;
   out_4668861676907935018[278] = 0.0;
   out_4668861676907935018[279] = 0.0;
   out_4668861676907935018[280] = 0.0;
   out_4668861676907935018[281] = 0.0;
   out_4668861676907935018[282] = 0.0;
   out_4668861676907935018[283] = 0.0;
   out_4668861676907935018[284] = 0.0;
   out_4668861676907935018[285] = 1.0;
   out_4668861676907935018[286] = 0.0;
   out_4668861676907935018[287] = 0.0;
   out_4668861676907935018[288] = 0.0;
   out_4668861676907935018[289] = 0.0;
   out_4668861676907935018[290] = 0.0;
   out_4668861676907935018[291] = 0.0;
   out_4668861676907935018[292] = 0.0;
   out_4668861676907935018[293] = 0.0;
   out_4668861676907935018[294] = 0.0;
   out_4668861676907935018[295] = 0.0;
   out_4668861676907935018[296] = 0.0;
   out_4668861676907935018[297] = 0.0;
   out_4668861676907935018[298] = 0.0;
   out_4668861676907935018[299] = 0.0;
   out_4668861676907935018[300] = 0.0;
   out_4668861676907935018[301] = 0.0;
   out_4668861676907935018[302] = 0.0;
   out_4668861676907935018[303] = 0.0;
   out_4668861676907935018[304] = 1.0;
   out_4668861676907935018[305] = 0.0;
   out_4668861676907935018[306] = 0.0;
   out_4668861676907935018[307] = 0.0;
   out_4668861676907935018[308] = 0.0;
   out_4668861676907935018[309] = 0.0;
   out_4668861676907935018[310] = 0.0;
   out_4668861676907935018[311] = 0.0;
   out_4668861676907935018[312] = 0.0;
   out_4668861676907935018[313] = 0.0;
   out_4668861676907935018[314] = 0.0;
   out_4668861676907935018[315] = 0.0;
   out_4668861676907935018[316] = 0.0;
   out_4668861676907935018[317] = 0.0;
   out_4668861676907935018[318] = 0.0;
   out_4668861676907935018[319] = 0.0;
   out_4668861676907935018[320] = 0.0;
   out_4668861676907935018[321] = 0.0;
   out_4668861676907935018[322] = 0.0;
   out_4668861676907935018[323] = 1.0;
}
void f_fun(double *state, double dt, double *out_9119730628057054365) {
   out_9119730628057054365[0] = atan2((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), -(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]));
   out_9119730628057054365[1] = asin(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]));
   out_9119730628057054365[2] = atan2(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), -(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]));
   out_9119730628057054365[3] = dt*state[12] + state[3];
   out_9119730628057054365[4] = dt*state[13] + state[4];
   out_9119730628057054365[5] = dt*state[14] + state[5];
   out_9119730628057054365[6] = state[6];
   out_9119730628057054365[7] = state[7];
   out_9119730628057054365[8] = state[8];
   out_9119730628057054365[9] = state[9];
   out_9119730628057054365[10] = state[10];
   out_9119730628057054365[11] = state[11];
   out_9119730628057054365[12] = state[12];
   out_9119730628057054365[13] = state[13];
   out_9119730628057054365[14] = state[14];
   out_9119730628057054365[15] = state[15];
   out_9119730628057054365[16] = state[16];
   out_9119730628057054365[17] = state[17];
}
void F_fun(double *state, double dt, double *out_3551748981357857983) {
   out_3551748981357857983[0] = ((-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*cos(state[0])*cos(state[1]) - sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*cos(state[0])*cos(state[1]) - sin(dt*state[6])*sin(state[0])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_3551748981357857983[1] = ((-sin(dt*state[6])*sin(dt*state[8]) - sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*cos(state[1]) - (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*sin(state[1]) - sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(state[0]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*sin(state[1]) + (-sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) + sin(dt*state[8])*cos(dt*state[6]))*cos(state[1]) - sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(state[0]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_3551748981357857983[2] = 0;
   out_3551748981357857983[3] = 0;
   out_3551748981357857983[4] = 0;
   out_3551748981357857983[5] = 0;
   out_3551748981357857983[6] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(dt*cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) - dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_3551748981357857983[7] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*sin(dt*state[7])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[6])*sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) - dt*sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[7])*cos(dt*state[6])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[8])*sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]) - dt*sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_3551748981357857983[8] = ((dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((dt*sin(dt*state[6])*sin(dt*state[8]) + dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_3551748981357857983[9] = 0;
   out_3551748981357857983[10] = 0;
   out_3551748981357857983[11] = 0;
   out_3551748981357857983[12] = 0;
   out_3551748981357857983[13] = 0;
   out_3551748981357857983[14] = 0;
   out_3551748981357857983[15] = 0;
   out_3551748981357857983[16] = 0;
   out_3551748981357857983[17] = 0;
   out_3551748981357857983[18] = (-sin(dt*state[7])*sin(state[0])*cos(state[1]) - sin(dt*state[8])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_3551748981357857983[19] = (-sin(dt*state[7])*sin(state[1])*cos(state[0]) + sin(dt*state[8])*sin(state[0])*sin(state[1])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_3551748981357857983[20] = 0;
   out_3551748981357857983[21] = 0;
   out_3551748981357857983[22] = 0;
   out_3551748981357857983[23] = 0;
   out_3551748981357857983[24] = 0;
   out_3551748981357857983[25] = (dt*sin(dt*state[7])*sin(dt*state[8])*sin(state[0])*cos(state[1]) - dt*sin(dt*state[7])*sin(state[1])*cos(dt*state[8]) + dt*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_3551748981357857983[26] = (-dt*sin(dt*state[8])*sin(state[1])*cos(dt*state[7]) - dt*sin(state[0])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_3551748981357857983[27] = 0;
   out_3551748981357857983[28] = 0;
   out_3551748981357857983[29] = 0;
   out_3551748981357857983[30] = 0;
   out_3551748981357857983[31] = 0;
   out_3551748981357857983[32] = 0;
   out_3551748981357857983[33] = 0;
   out_3551748981357857983[34] = 0;
   out_3551748981357857983[35] = 0;
   out_3551748981357857983[36] = ((sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_3551748981357857983[37] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-sin(dt*state[7])*sin(state[2])*cos(state[0])*cos(state[1]) + sin(dt*state[8])*sin(state[0])*sin(state[2])*cos(dt*state[7])*cos(state[1]) - sin(state[1])*sin(state[2])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(-sin(dt*state[7])*cos(state[0])*cos(state[1])*cos(state[2]) + sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1])*cos(state[2]) - sin(state[1])*cos(dt*state[7])*cos(dt*state[8])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_3551748981357857983[38] = ((-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (-sin(state[0])*sin(state[1])*sin(state[2]) - cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_3551748981357857983[39] = 0;
   out_3551748981357857983[40] = 0;
   out_3551748981357857983[41] = 0;
   out_3551748981357857983[42] = 0;
   out_3551748981357857983[43] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(dt*(sin(state[0])*cos(state[2]) - sin(state[1])*sin(state[2])*cos(state[0]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*sin(state[2])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(dt*(-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_3551748981357857983[44] = (dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*sin(state[2])*cos(dt*state[7])*cos(state[1]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + (dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[7])*cos(state[1])*cos(state[2]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_3551748981357857983[45] = 0;
   out_3551748981357857983[46] = 0;
   out_3551748981357857983[47] = 0;
   out_3551748981357857983[48] = 0;
   out_3551748981357857983[49] = 0;
   out_3551748981357857983[50] = 0;
   out_3551748981357857983[51] = 0;
   out_3551748981357857983[52] = 0;
   out_3551748981357857983[53] = 0;
   out_3551748981357857983[54] = 0;
   out_3551748981357857983[55] = 0;
   out_3551748981357857983[56] = 0;
   out_3551748981357857983[57] = 1;
   out_3551748981357857983[58] = 0;
   out_3551748981357857983[59] = 0;
   out_3551748981357857983[60] = 0;
   out_3551748981357857983[61] = 0;
   out_3551748981357857983[62] = 0;
   out_3551748981357857983[63] = 0;
   out_3551748981357857983[64] = 0;
   out_3551748981357857983[65] = 0;
   out_3551748981357857983[66] = dt;
   out_3551748981357857983[67] = 0;
   out_3551748981357857983[68] = 0;
   out_3551748981357857983[69] = 0;
   out_3551748981357857983[70] = 0;
   out_3551748981357857983[71] = 0;
   out_3551748981357857983[72] = 0;
   out_3551748981357857983[73] = 0;
   out_3551748981357857983[74] = 0;
   out_3551748981357857983[75] = 0;
   out_3551748981357857983[76] = 1;
   out_3551748981357857983[77] = 0;
   out_3551748981357857983[78] = 0;
   out_3551748981357857983[79] = 0;
   out_3551748981357857983[80] = 0;
   out_3551748981357857983[81] = 0;
   out_3551748981357857983[82] = 0;
   out_3551748981357857983[83] = 0;
   out_3551748981357857983[84] = 0;
   out_3551748981357857983[85] = dt;
   out_3551748981357857983[86] = 0;
   out_3551748981357857983[87] = 0;
   out_3551748981357857983[88] = 0;
   out_3551748981357857983[89] = 0;
   out_3551748981357857983[90] = 0;
   out_3551748981357857983[91] = 0;
   out_3551748981357857983[92] = 0;
   out_3551748981357857983[93] = 0;
   out_3551748981357857983[94] = 0;
   out_3551748981357857983[95] = 1;
   out_3551748981357857983[96] = 0;
   out_3551748981357857983[97] = 0;
   out_3551748981357857983[98] = 0;
   out_3551748981357857983[99] = 0;
   out_3551748981357857983[100] = 0;
   out_3551748981357857983[101] = 0;
   out_3551748981357857983[102] = 0;
   out_3551748981357857983[103] = 0;
   out_3551748981357857983[104] = dt;
   out_3551748981357857983[105] = 0;
   out_3551748981357857983[106] = 0;
   out_3551748981357857983[107] = 0;
   out_3551748981357857983[108] = 0;
   out_3551748981357857983[109] = 0;
   out_3551748981357857983[110] = 0;
   out_3551748981357857983[111] = 0;
   out_3551748981357857983[112] = 0;
   out_3551748981357857983[113] = 0;
   out_3551748981357857983[114] = 1;
   out_3551748981357857983[115] = 0;
   out_3551748981357857983[116] = 0;
   out_3551748981357857983[117] = 0;
   out_3551748981357857983[118] = 0;
   out_3551748981357857983[119] = 0;
   out_3551748981357857983[120] = 0;
   out_3551748981357857983[121] = 0;
   out_3551748981357857983[122] = 0;
   out_3551748981357857983[123] = 0;
   out_3551748981357857983[124] = 0;
   out_3551748981357857983[125] = 0;
   out_3551748981357857983[126] = 0;
   out_3551748981357857983[127] = 0;
   out_3551748981357857983[128] = 0;
   out_3551748981357857983[129] = 0;
   out_3551748981357857983[130] = 0;
   out_3551748981357857983[131] = 0;
   out_3551748981357857983[132] = 0;
   out_3551748981357857983[133] = 1;
   out_3551748981357857983[134] = 0;
   out_3551748981357857983[135] = 0;
   out_3551748981357857983[136] = 0;
   out_3551748981357857983[137] = 0;
   out_3551748981357857983[138] = 0;
   out_3551748981357857983[139] = 0;
   out_3551748981357857983[140] = 0;
   out_3551748981357857983[141] = 0;
   out_3551748981357857983[142] = 0;
   out_3551748981357857983[143] = 0;
   out_3551748981357857983[144] = 0;
   out_3551748981357857983[145] = 0;
   out_3551748981357857983[146] = 0;
   out_3551748981357857983[147] = 0;
   out_3551748981357857983[148] = 0;
   out_3551748981357857983[149] = 0;
   out_3551748981357857983[150] = 0;
   out_3551748981357857983[151] = 0;
   out_3551748981357857983[152] = 1;
   out_3551748981357857983[153] = 0;
   out_3551748981357857983[154] = 0;
   out_3551748981357857983[155] = 0;
   out_3551748981357857983[156] = 0;
   out_3551748981357857983[157] = 0;
   out_3551748981357857983[158] = 0;
   out_3551748981357857983[159] = 0;
   out_3551748981357857983[160] = 0;
   out_3551748981357857983[161] = 0;
   out_3551748981357857983[162] = 0;
   out_3551748981357857983[163] = 0;
   out_3551748981357857983[164] = 0;
   out_3551748981357857983[165] = 0;
   out_3551748981357857983[166] = 0;
   out_3551748981357857983[167] = 0;
   out_3551748981357857983[168] = 0;
   out_3551748981357857983[169] = 0;
   out_3551748981357857983[170] = 0;
   out_3551748981357857983[171] = 1;
   out_3551748981357857983[172] = 0;
   out_3551748981357857983[173] = 0;
   out_3551748981357857983[174] = 0;
   out_3551748981357857983[175] = 0;
   out_3551748981357857983[176] = 0;
   out_3551748981357857983[177] = 0;
   out_3551748981357857983[178] = 0;
   out_3551748981357857983[179] = 0;
   out_3551748981357857983[180] = 0;
   out_3551748981357857983[181] = 0;
   out_3551748981357857983[182] = 0;
   out_3551748981357857983[183] = 0;
   out_3551748981357857983[184] = 0;
   out_3551748981357857983[185] = 0;
   out_3551748981357857983[186] = 0;
   out_3551748981357857983[187] = 0;
   out_3551748981357857983[188] = 0;
   out_3551748981357857983[189] = 0;
   out_3551748981357857983[190] = 1;
   out_3551748981357857983[191] = 0;
   out_3551748981357857983[192] = 0;
   out_3551748981357857983[193] = 0;
   out_3551748981357857983[194] = 0;
   out_3551748981357857983[195] = 0;
   out_3551748981357857983[196] = 0;
   out_3551748981357857983[197] = 0;
   out_3551748981357857983[198] = 0;
   out_3551748981357857983[199] = 0;
   out_3551748981357857983[200] = 0;
   out_3551748981357857983[201] = 0;
   out_3551748981357857983[202] = 0;
   out_3551748981357857983[203] = 0;
   out_3551748981357857983[204] = 0;
   out_3551748981357857983[205] = 0;
   out_3551748981357857983[206] = 0;
   out_3551748981357857983[207] = 0;
   out_3551748981357857983[208] = 0;
   out_3551748981357857983[209] = 1;
   out_3551748981357857983[210] = 0;
   out_3551748981357857983[211] = 0;
   out_3551748981357857983[212] = 0;
   out_3551748981357857983[213] = 0;
   out_3551748981357857983[214] = 0;
   out_3551748981357857983[215] = 0;
   out_3551748981357857983[216] = 0;
   out_3551748981357857983[217] = 0;
   out_3551748981357857983[218] = 0;
   out_3551748981357857983[219] = 0;
   out_3551748981357857983[220] = 0;
   out_3551748981357857983[221] = 0;
   out_3551748981357857983[222] = 0;
   out_3551748981357857983[223] = 0;
   out_3551748981357857983[224] = 0;
   out_3551748981357857983[225] = 0;
   out_3551748981357857983[226] = 0;
   out_3551748981357857983[227] = 0;
   out_3551748981357857983[228] = 1;
   out_3551748981357857983[229] = 0;
   out_3551748981357857983[230] = 0;
   out_3551748981357857983[231] = 0;
   out_3551748981357857983[232] = 0;
   out_3551748981357857983[233] = 0;
   out_3551748981357857983[234] = 0;
   out_3551748981357857983[235] = 0;
   out_3551748981357857983[236] = 0;
   out_3551748981357857983[237] = 0;
   out_3551748981357857983[238] = 0;
   out_3551748981357857983[239] = 0;
   out_3551748981357857983[240] = 0;
   out_3551748981357857983[241] = 0;
   out_3551748981357857983[242] = 0;
   out_3551748981357857983[243] = 0;
   out_3551748981357857983[244] = 0;
   out_3551748981357857983[245] = 0;
   out_3551748981357857983[246] = 0;
   out_3551748981357857983[247] = 1;
   out_3551748981357857983[248] = 0;
   out_3551748981357857983[249] = 0;
   out_3551748981357857983[250] = 0;
   out_3551748981357857983[251] = 0;
   out_3551748981357857983[252] = 0;
   out_3551748981357857983[253] = 0;
   out_3551748981357857983[254] = 0;
   out_3551748981357857983[255] = 0;
   out_3551748981357857983[256] = 0;
   out_3551748981357857983[257] = 0;
   out_3551748981357857983[258] = 0;
   out_3551748981357857983[259] = 0;
   out_3551748981357857983[260] = 0;
   out_3551748981357857983[261] = 0;
   out_3551748981357857983[262] = 0;
   out_3551748981357857983[263] = 0;
   out_3551748981357857983[264] = 0;
   out_3551748981357857983[265] = 0;
   out_3551748981357857983[266] = 1;
   out_3551748981357857983[267] = 0;
   out_3551748981357857983[268] = 0;
   out_3551748981357857983[269] = 0;
   out_3551748981357857983[270] = 0;
   out_3551748981357857983[271] = 0;
   out_3551748981357857983[272] = 0;
   out_3551748981357857983[273] = 0;
   out_3551748981357857983[274] = 0;
   out_3551748981357857983[275] = 0;
   out_3551748981357857983[276] = 0;
   out_3551748981357857983[277] = 0;
   out_3551748981357857983[278] = 0;
   out_3551748981357857983[279] = 0;
   out_3551748981357857983[280] = 0;
   out_3551748981357857983[281] = 0;
   out_3551748981357857983[282] = 0;
   out_3551748981357857983[283] = 0;
   out_3551748981357857983[284] = 0;
   out_3551748981357857983[285] = 1;
   out_3551748981357857983[286] = 0;
   out_3551748981357857983[287] = 0;
   out_3551748981357857983[288] = 0;
   out_3551748981357857983[289] = 0;
   out_3551748981357857983[290] = 0;
   out_3551748981357857983[291] = 0;
   out_3551748981357857983[292] = 0;
   out_3551748981357857983[293] = 0;
   out_3551748981357857983[294] = 0;
   out_3551748981357857983[295] = 0;
   out_3551748981357857983[296] = 0;
   out_3551748981357857983[297] = 0;
   out_3551748981357857983[298] = 0;
   out_3551748981357857983[299] = 0;
   out_3551748981357857983[300] = 0;
   out_3551748981357857983[301] = 0;
   out_3551748981357857983[302] = 0;
   out_3551748981357857983[303] = 0;
   out_3551748981357857983[304] = 1;
   out_3551748981357857983[305] = 0;
   out_3551748981357857983[306] = 0;
   out_3551748981357857983[307] = 0;
   out_3551748981357857983[308] = 0;
   out_3551748981357857983[309] = 0;
   out_3551748981357857983[310] = 0;
   out_3551748981357857983[311] = 0;
   out_3551748981357857983[312] = 0;
   out_3551748981357857983[313] = 0;
   out_3551748981357857983[314] = 0;
   out_3551748981357857983[315] = 0;
   out_3551748981357857983[316] = 0;
   out_3551748981357857983[317] = 0;
   out_3551748981357857983[318] = 0;
   out_3551748981357857983[319] = 0;
   out_3551748981357857983[320] = 0;
   out_3551748981357857983[321] = 0;
   out_3551748981357857983[322] = 0;
   out_3551748981357857983[323] = 1;
}
void h_4(double *state, double *unused, double *out_7506652880994462509) {
   out_7506652880994462509[0] = state[6] + state[9];
   out_7506652880994462509[1] = state[7] + state[10];
   out_7506652880994462509[2] = state[8] + state[11];
}
void H_4(double *state, double *unused, double *out_7943083755698884271) {
   out_7943083755698884271[0] = 0;
   out_7943083755698884271[1] = 0;
   out_7943083755698884271[2] = 0;
   out_7943083755698884271[3] = 0;
   out_7943083755698884271[4] = 0;
   out_7943083755698884271[5] = 0;
   out_7943083755698884271[6] = 1;
   out_7943083755698884271[7] = 0;
   out_7943083755698884271[8] = 0;
   out_7943083755698884271[9] = 1;
   out_7943083755698884271[10] = 0;
   out_7943083755698884271[11] = 0;
   out_7943083755698884271[12] = 0;
   out_7943083755698884271[13] = 0;
   out_7943083755698884271[14] = 0;
   out_7943083755698884271[15] = 0;
   out_7943083755698884271[16] = 0;
   out_7943083755698884271[17] = 0;
   out_7943083755698884271[18] = 0;
   out_7943083755698884271[19] = 0;
   out_7943083755698884271[20] = 0;
   out_7943083755698884271[21] = 0;
   out_7943083755698884271[22] = 0;
   out_7943083755698884271[23] = 0;
   out_7943083755698884271[24] = 0;
   out_7943083755698884271[25] = 1;
   out_7943083755698884271[26] = 0;
   out_7943083755698884271[27] = 0;
   out_7943083755698884271[28] = 1;
   out_7943083755698884271[29] = 0;
   out_7943083755698884271[30] = 0;
   out_7943083755698884271[31] = 0;
   out_7943083755698884271[32] = 0;
   out_7943083755698884271[33] = 0;
   out_7943083755698884271[34] = 0;
   out_7943083755698884271[35] = 0;
   out_7943083755698884271[36] = 0;
   out_7943083755698884271[37] = 0;
   out_7943083755698884271[38] = 0;
   out_7943083755698884271[39] = 0;
   out_7943083755698884271[40] = 0;
   out_7943083755698884271[41] = 0;
   out_7943083755698884271[42] = 0;
   out_7943083755698884271[43] = 0;
   out_7943083755698884271[44] = 1;
   out_7943083755698884271[45] = 0;
   out_7943083755698884271[46] = 0;
   out_7943083755698884271[47] = 1;
   out_7943083755698884271[48] = 0;
   out_7943083755698884271[49] = 0;
   out_7943083755698884271[50] = 0;
   out_7943083755698884271[51] = 0;
   out_7943083755698884271[52] = 0;
   out_7943083755698884271[53] = 0;
}
void h_10(double *state, double *unused, double *out_4658245216797796024) {
   out_4658245216797796024[0] = 9.8100000000000005*sin(state[1]) - state[4]*state[8] + state[5]*state[7] + state[12] + state[15];
   out_4658245216797796024[1] = -9.8100000000000005*sin(state[0])*cos(state[1]) + state[3]*state[8] - state[5]*state[6] + state[13] + state[16];
   out_4658245216797796024[2] = -9.8100000000000005*cos(state[0])*cos(state[1]) - state[3]*state[7] + state[4]*state[6] + state[14] + state[17];
}
void H_10(double *state, double *unused, double *out_6009126101347816176) {
   out_6009126101347816176[0] = 0;
   out_6009126101347816176[1] = 9.8100000000000005*cos(state[1]);
   out_6009126101347816176[2] = 0;
   out_6009126101347816176[3] = 0;
   out_6009126101347816176[4] = -state[8];
   out_6009126101347816176[5] = state[7];
   out_6009126101347816176[6] = 0;
   out_6009126101347816176[7] = state[5];
   out_6009126101347816176[8] = -state[4];
   out_6009126101347816176[9] = 0;
   out_6009126101347816176[10] = 0;
   out_6009126101347816176[11] = 0;
   out_6009126101347816176[12] = 1;
   out_6009126101347816176[13] = 0;
   out_6009126101347816176[14] = 0;
   out_6009126101347816176[15] = 1;
   out_6009126101347816176[16] = 0;
   out_6009126101347816176[17] = 0;
   out_6009126101347816176[18] = -9.8100000000000005*cos(state[0])*cos(state[1]);
   out_6009126101347816176[19] = 9.8100000000000005*sin(state[0])*sin(state[1]);
   out_6009126101347816176[20] = 0;
   out_6009126101347816176[21] = state[8];
   out_6009126101347816176[22] = 0;
   out_6009126101347816176[23] = -state[6];
   out_6009126101347816176[24] = -state[5];
   out_6009126101347816176[25] = 0;
   out_6009126101347816176[26] = state[3];
   out_6009126101347816176[27] = 0;
   out_6009126101347816176[28] = 0;
   out_6009126101347816176[29] = 0;
   out_6009126101347816176[30] = 0;
   out_6009126101347816176[31] = 1;
   out_6009126101347816176[32] = 0;
   out_6009126101347816176[33] = 0;
   out_6009126101347816176[34] = 1;
   out_6009126101347816176[35] = 0;
   out_6009126101347816176[36] = 9.8100000000000005*sin(state[0])*cos(state[1]);
   out_6009126101347816176[37] = 9.8100000000000005*sin(state[1])*cos(state[0]);
   out_6009126101347816176[38] = 0;
   out_6009126101347816176[39] = -state[7];
   out_6009126101347816176[40] = state[6];
   out_6009126101347816176[41] = 0;
   out_6009126101347816176[42] = state[4];
   out_6009126101347816176[43] = -state[3];
   out_6009126101347816176[44] = 0;
   out_6009126101347816176[45] = 0;
   out_6009126101347816176[46] = 0;
   out_6009126101347816176[47] = 0;
   out_6009126101347816176[48] = 0;
   out_6009126101347816176[49] = 0;
   out_6009126101347816176[50] = 1;
   out_6009126101347816176[51] = 0;
   out_6009126101347816176[52] = 0;
   out_6009126101347816176[53] = 1;
}
void h_13(double *state, double *unused, double *out_8785340362620176395) {
   out_8785340362620176395[0] = state[3];
   out_8785340362620176395[1] = state[4];
   out_8785340362620176395[2] = state[5];
}
void H_13(double *state, double *unused, double *out_4730809930366551470) {
   out_4730809930366551470[0] = 0;
   out_4730809930366551470[1] = 0;
   out_4730809930366551470[2] = 0;
   out_4730809930366551470[3] = 1;
   out_4730809930366551470[4] = 0;
   out_4730809930366551470[5] = 0;
   out_4730809930366551470[6] = 0;
   out_4730809930366551470[7] = 0;
   out_4730809930366551470[8] = 0;
   out_4730809930366551470[9] = 0;
   out_4730809930366551470[10] = 0;
   out_4730809930366551470[11] = 0;
   out_4730809930366551470[12] = 0;
   out_4730809930366551470[13] = 0;
   out_4730809930366551470[14] = 0;
   out_4730809930366551470[15] = 0;
   out_4730809930366551470[16] = 0;
   out_4730809930366551470[17] = 0;
   out_4730809930366551470[18] = 0;
   out_4730809930366551470[19] = 0;
   out_4730809930366551470[20] = 0;
   out_4730809930366551470[21] = 0;
   out_4730809930366551470[22] = 1;
   out_4730809930366551470[23] = 0;
   out_4730809930366551470[24] = 0;
   out_4730809930366551470[25] = 0;
   out_4730809930366551470[26] = 0;
   out_4730809930366551470[27] = 0;
   out_4730809930366551470[28] = 0;
   out_4730809930366551470[29] = 0;
   out_4730809930366551470[30] = 0;
   out_4730809930366551470[31] = 0;
   out_4730809930366551470[32] = 0;
   out_4730809930366551470[33] = 0;
   out_4730809930366551470[34] = 0;
   out_4730809930366551470[35] = 0;
   out_4730809930366551470[36] = 0;
   out_4730809930366551470[37] = 0;
   out_4730809930366551470[38] = 0;
   out_4730809930366551470[39] = 0;
   out_4730809930366551470[40] = 0;
   out_4730809930366551470[41] = 1;
   out_4730809930366551470[42] = 0;
   out_4730809930366551470[43] = 0;
   out_4730809930366551470[44] = 0;
   out_4730809930366551470[45] = 0;
   out_4730809930366551470[46] = 0;
   out_4730809930366551470[47] = 0;
   out_4730809930366551470[48] = 0;
   out_4730809930366551470[49] = 0;
   out_4730809930366551470[50] = 0;
   out_4730809930366551470[51] = 0;
   out_4730809930366551470[52] = 0;
   out_4730809930366551470[53] = 0;
}
void h_14(double *state, double *unused, double *out_4743955251469728497) {
   out_4743955251469728497[0] = state[6];
   out_4743955251469728497[1] = state[7];
   out_4743955251469728497[2] = state[8];
}
void H_14(double *state, double *unused, double *out_3979842899359399742) {
   out_3979842899359399742[0] = 0;
   out_3979842899359399742[1] = 0;
   out_3979842899359399742[2] = 0;
   out_3979842899359399742[3] = 0;
   out_3979842899359399742[4] = 0;
   out_3979842899359399742[5] = 0;
   out_3979842899359399742[6] = 1;
   out_3979842899359399742[7] = 0;
   out_3979842899359399742[8] = 0;
   out_3979842899359399742[9] = 0;
   out_3979842899359399742[10] = 0;
   out_3979842899359399742[11] = 0;
   out_3979842899359399742[12] = 0;
   out_3979842899359399742[13] = 0;
   out_3979842899359399742[14] = 0;
   out_3979842899359399742[15] = 0;
   out_3979842899359399742[16] = 0;
   out_3979842899359399742[17] = 0;
   out_3979842899359399742[18] = 0;
   out_3979842899359399742[19] = 0;
   out_3979842899359399742[20] = 0;
   out_3979842899359399742[21] = 0;
   out_3979842899359399742[22] = 0;
   out_3979842899359399742[23] = 0;
   out_3979842899359399742[24] = 0;
   out_3979842899359399742[25] = 1;
   out_3979842899359399742[26] = 0;
   out_3979842899359399742[27] = 0;
   out_3979842899359399742[28] = 0;
   out_3979842899359399742[29] = 0;
   out_3979842899359399742[30] = 0;
   out_3979842899359399742[31] = 0;
   out_3979842899359399742[32] = 0;
   out_3979842899359399742[33] = 0;
   out_3979842899359399742[34] = 0;
   out_3979842899359399742[35] = 0;
   out_3979842899359399742[36] = 0;
   out_3979842899359399742[37] = 0;
   out_3979842899359399742[38] = 0;
   out_3979842899359399742[39] = 0;
   out_3979842899359399742[40] = 0;
   out_3979842899359399742[41] = 0;
   out_3979842899359399742[42] = 0;
   out_3979842899359399742[43] = 0;
   out_3979842899359399742[44] = 1;
   out_3979842899359399742[45] = 0;
   out_3979842899359399742[46] = 0;
   out_3979842899359399742[47] = 0;
   out_3979842899359399742[48] = 0;
   out_3979842899359399742[49] = 0;
   out_3979842899359399742[50] = 0;
   out_3979842899359399742[51] = 0;
   out_3979842899359399742[52] = 0;
   out_3979842899359399742[53] = 0;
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
void pose_err_fun(double *nom_x, double *delta_x, double *out_5550043248608186034) {
  err_fun(nom_x, delta_x, out_5550043248608186034);
}
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_8624949346980608428) {
  inv_err_fun(nom_x, true_x, out_8624949346980608428);
}
void pose_H_mod_fun(double *state, double *out_4668861676907935018) {
  H_mod_fun(state, out_4668861676907935018);
}
void pose_f_fun(double *state, double dt, double *out_9119730628057054365) {
  f_fun(state,  dt, out_9119730628057054365);
}
void pose_F_fun(double *state, double dt, double *out_3551748981357857983) {
  F_fun(state,  dt, out_3551748981357857983);
}
void pose_h_4(double *state, double *unused, double *out_7506652880994462509) {
  h_4(state, unused, out_7506652880994462509);
}
void pose_H_4(double *state, double *unused, double *out_7943083755698884271) {
  H_4(state, unused, out_7943083755698884271);
}
void pose_h_10(double *state, double *unused, double *out_4658245216797796024) {
  h_10(state, unused, out_4658245216797796024);
}
void pose_H_10(double *state, double *unused, double *out_6009126101347816176) {
  H_10(state, unused, out_6009126101347816176);
}
void pose_h_13(double *state, double *unused, double *out_8785340362620176395) {
  h_13(state, unused, out_8785340362620176395);
}
void pose_H_13(double *state, double *unused, double *out_4730809930366551470) {
  H_13(state, unused, out_4730809930366551470);
}
void pose_h_14(double *state, double *unused, double *out_4743955251469728497) {
  h_14(state, unused, out_4743955251469728497);
}
void pose_H_14(double *state, double *unused, double *out_3979842899359399742) {
  H_14(state, unused, out_3979842899359399742);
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
