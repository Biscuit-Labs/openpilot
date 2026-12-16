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
void err_fun(double *nom_x, double *delta_x, double *out_8412513194272881281) {
   out_8412513194272881281[0] = delta_x[0] + nom_x[0];
   out_8412513194272881281[1] = delta_x[1] + nom_x[1];
   out_8412513194272881281[2] = delta_x[2] + nom_x[2];
   out_8412513194272881281[3] = delta_x[3] + nom_x[3];
   out_8412513194272881281[4] = delta_x[4] + nom_x[4];
   out_8412513194272881281[5] = delta_x[5] + nom_x[5];
   out_8412513194272881281[6] = delta_x[6] + nom_x[6];
   out_8412513194272881281[7] = delta_x[7] + nom_x[7];
   out_8412513194272881281[8] = delta_x[8] + nom_x[8];
   out_8412513194272881281[9] = delta_x[9] + nom_x[9];
   out_8412513194272881281[10] = delta_x[10] + nom_x[10];
   out_8412513194272881281[11] = delta_x[11] + nom_x[11];
   out_8412513194272881281[12] = delta_x[12] + nom_x[12];
   out_8412513194272881281[13] = delta_x[13] + nom_x[13];
   out_8412513194272881281[14] = delta_x[14] + nom_x[14];
   out_8412513194272881281[15] = delta_x[15] + nom_x[15];
   out_8412513194272881281[16] = delta_x[16] + nom_x[16];
   out_8412513194272881281[17] = delta_x[17] + nom_x[17];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_3946179511594589385) {
   out_3946179511594589385[0] = -nom_x[0] + true_x[0];
   out_3946179511594589385[1] = -nom_x[1] + true_x[1];
   out_3946179511594589385[2] = -nom_x[2] + true_x[2];
   out_3946179511594589385[3] = -nom_x[3] + true_x[3];
   out_3946179511594589385[4] = -nom_x[4] + true_x[4];
   out_3946179511594589385[5] = -nom_x[5] + true_x[5];
   out_3946179511594589385[6] = -nom_x[6] + true_x[6];
   out_3946179511594589385[7] = -nom_x[7] + true_x[7];
   out_3946179511594589385[8] = -nom_x[8] + true_x[8];
   out_3946179511594589385[9] = -nom_x[9] + true_x[9];
   out_3946179511594589385[10] = -nom_x[10] + true_x[10];
   out_3946179511594589385[11] = -nom_x[11] + true_x[11];
   out_3946179511594589385[12] = -nom_x[12] + true_x[12];
   out_3946179511594589385[13] = -nom_x[13] + true_x[13];
   out_3946179511594589385[14] = -nom_x[14] + true_x[14];
   out_3946179511594589385[15] = -nom_x[15] + true_x[15];
   out_3946179511594589385[16] = -nom_x[16] + true_x[16];
   out_3946179511594589385[17] = -nom_x[17] + true_x[17];
}
void H_mod_fun(double *state, double *out_8616513967181011319) {
   out_8616513967181011319[0] = 1.0;
   out_8616513967181011319[1] = 0.0;
   out_8616513967181011319[2] = 0.0;
   out_8616513967181011319[3] = 0.0;
   out_8616513967181011319[4] = 0.0;
   out_8616513967181011319[5] = 0.0;
   out_8616513967181011319[6] = 0.0;
   out_8616513967181011319[7] = 0.0;
   out_8616513967181011319[8] = 0.0;
   out_8616513967181011319[9] = 0.0;
   out_8616513967181011319[10] = 0.0;
   out_8616513967181011319[11] = 0.0;
   out_8616513967181011319[12] = 0.0;
   out_8616513967181011319[13] = 0.0;
   out_8616513967181011319[14] = 0.0;
   out_8616513967181011319[15] = 0.0;
   out_8616513967181011319[16] = 0.0;
   out_8616513967181011319[17] = 0.0;
   out_8616513967181011319[18] = 0.0;
   out_8616513967181011319[19] = 1.0;
   out_8616513967181011319[20] = 0.0;
   out_8616513967181011319[21] = 0.0;
   out_8616513967181011319[22] = 0.0;
   out_8616513967181011319[23] = 0.0;
   out_8616513967181011319[24] = 0.0;
   out_8616513967181011319[25] = 0.0;
   out_8616513967181011319[26] = 0.0;
   out_8616513967181011319[27] = 0.0;
   out_8616513967181011319[28] = 0.0;
   out_8616513967181011319[29] = 0.0;
   out_8616513967181011319[30] = 0.0;
   out_8616513967181011319[31] = 0.0;
   out_8616513967181011319[32] = 0.0;
   out_8616513967181011319[33] = 0.0;
   out_8616513967181011319[34] = 0.0;
   out_8616513967181011319[35] = 0.0;
   out_8616513967181011319[36] = 0.0;
   out_8616513967181011319[37] = 0.0;
   out_8616513967181011319[38] = 1.0;
   out_8616513967181011319[39] = 0.0;
   out_8616513967181011319[40] = 0.0;
   out_8616513967181011319[41] = 0.0;
   out_8616513967181011319[42] = 0.0;
   out_8616513967181011319[43] = 0.0;
   out_8616513967181011319[44] = 0.0;
   out_8616513967181011319[45] = 0.0;
   out_8616513967181011319[46] = 0.0;
   out_8616513967181011319[47] = 0.0;
   out_8616513967181011319[48] = 0.0;
   out_8616513967181011319[49] = 0.0;
   out_8616513967181011319[50] = 0.0;
   out_8616513967181011319[51] = 0.0;
   out_8616513967181011319[52] = 0.0;
   out_8616513967181011319[53] = 0.0;
   out_8616513967181011319[54] = 0.0;
   out_8616513967181011319[55] = 0.0;
   out_8616513967181011319[56] = 0.0;
   out_8616513967181011319[57] = 1.0;
   out_8616513967181011319[58] = 0.0;
   out_8616513967181011319[59] = 0.0;
   out_8616513967181011319[60] = 0.0;
   out_8616513967181011319[61] = 0.0;
   out_8616513967181011319[62] = 0.0;
   out_8616513967181011319[63] = 0.0;
   out_8616513967181011319[64] = 0.0;
   out_8616513967181011319[65] = 0.0;
   out_8616513967181011319[66] = 0.0;
   out_8616513967181011319[67] = 0.0;
   out_8616513967181011319[68] = 0.0;
   out_8616513967181011319[69] = 0.0;
   out_8616513967181011319[70] = 0.0;
   out_8616513967181011319[71] = 0.0;
   out_8616513967181011319[72] = 0.0;
   out_8616513967181011319[73] = 0.0;
   out_8616513967181011319[74] = 0.0;
   out_8616513967181011319[75] = 0.0;
   out_8616513967181011319[76] = 1.0;
   out_8616513967181011319[77] = 0.0;
   out_8616513967181011319[78] = 0.0;
   out_8616513967181011319[79] = 0.0;
   out_8616513967181011319[80] = 0.0;
   out_8616513967181011319[81] = 0.0;
   out_8616513967181011319[82] = 0.0;
   out_8616513967181011319[83] = 0.0;
   out_8616513967181011319[84] = 0.0;
   out_8616513967181011319[85] = 0.0;
   out_8616513967181011319[86] = 0.0;
   out_8616513967181011319[87] = 0.0;
   out_8616513967181011319[88] = 0.0;
   out_8616513967181011319[89] = 0.0;
   out_8616513967181011319[90] = 0.0;
   out_8616513967181011319[91] = 0.0;
   out_8616513967181011319[92] = 0.0;
   out_8616513967181011319[93] = 0.0;
   out_8616513967181011319[94] = 0.0;
   out_8616513967181011319[95] = 1.0;
   out_8616513967181011319[96] = 0.0;
   out_8616513967181011319[97] = 0.0;
   out_8616513967181011319[98] = 0.0;
   out_8616513967181011319[99] = 0.0;
   out_8616513967181011319[100] = 0.0;
   out_8616513967181011319[101] = 0.0;
   out_8616513967181011319[102] = 0.0;
   out_8616513967181011319[103] = 0.0;
   out_8616513967181011319[104] = 0.0;
   out_8616513967181011319[105] = 0.0;
   out_8616513967181011319[106] = 0.0;
   out_8616513967181011319[107] = 0.0;
   out_8616513967181011319[108] = 0.0;
   out_8616513967181011319[109] = 0.0;
   out_8616513967181011319[110] = 0.0;
   out_8616513967181011319[111] = 0.0;
   out_8616513967181011319[112] = 0.0;
   out_8616513967181011319[113] = 0.0;
   out_8616513967181011319[114] = 1.0;
   out_8616513967181011319[115] = 0.0;
   out_8616513967181011319[116] = 0.0;
   out_8616513967181011319[117] = 0.0;
   out_8616513967181011319[118] = 0.0;
   out_8616513967181011319[119] = 0.0;
   out_8616513967181011319[120] = 0.0;
   out_8616513967181011319[121] = 0.0;
   out_8616513967181011319[122] = 0.0;
   out_8616513967181011319[123] = 0.0;
   out_8616513967181011319[124] = 0.0;
   out_8616513967181011319[125] = 0.0;
   out_8616513967181011319[126] = 0.0;
   out_8616513967181011319[127] = 0.0;
   out_8616513967181011319[128] = 0.0;
   out_8616513967181011319[129] = 0.0;
   out_8616513967181011319[130] = 0.0;
   out_8616513967181011319[131] = 0.0;
   out_8616513967181011319[132] = 0.0;
   out_8616513967181011319[133] = 1.0;
   out_8616513967181011319[134] = 0.0;
   out_8616513967181011319[135] = 0.0;
   out_8616513967181011319[136] = 0.0;
   out_8616513967181011319[137] = 0.0;
   out_8616513967181011319[138] = 0.0;
   out_8616513967181011319[139] = 0.0;
   out_8616513967181011319[140] = 0.0;
   out_8616513967181011319[141] = 0.0;
   out_8616513967181011319[142] = 0.0;
   out_8616513967181011319[143] = 0.0;
   out_8616513967181011319[144] = 0.0;
   out_8616513967181011319[145] = 0.0;
   out_8616513967181011319[146] = 0.0;
   out_8616513967181011319[147] = 0.0;
   out_8616513967181011319[148] = 0.0;
   out_8616513967181011319[149] = 0.0;
   out_8616513967181011319[150] = 0.0;
   out_8616513967181011319[151] = 0.0;
   out_8616513967181011319[152] = 1.0;
   out_8616513967181011319[153] = 0.0;
   out_8616513967181011319[154] = 0.0;
   out_8616513967181011319[155] = 0.0;
   out_8616513967181011319[156] = 0.0;
   out_8616513967181011319[157] = 0.0;
   out_8616513967181011319[158] = 0.0;
   out_8616513967181011319[159] = 0.0;
   out_8616513967181011319[160] = 0.0;
   out_8616513967181011319[161] = 0.0;
   out_8616513967181011319[162] = 0.0;
   out_8616513967181011319[163] = 0.0;
   out_8616513967181011319[164] = 0.0;
   out_8616513967181011319[165] = 0.0;
   out_8616513967181011319[166] = 0.0;
   out_8616513967181011319[167] = 0.0;
   out_8616513967181011319[168] = 0.0;
   out_8616513967181011319[169] = 0.0;
   out_8616513967181011319[170] = 0.0;
   out_8616513967181011319[171] = 1.0;
   out_8616513967181011319[172] = 0.0;
   out_8616513967181011319[173] = 0.0;
   out_8616513967181011319[174] = 0.0;
   out_8616513967181011319[175] = 0.0;
   out_8616513967181011319[176] = 0.0;
   out_8616513967181011319[177] = 0.0;
   out_8616513967181011319[178] = 0.0;
   out_8616513967181011319[179] = 0.0;
   out_8616513967181011319[180] = 0.0;
   out_8616513967181011319[181] = 0.0;
   out_8616513967181011319[182] = 0.0;
   out_8616513967181011319[183] = 0.0;
   out_8616513967181011319[184] = 0.0;
   out_8616513967181011319[185] = 0.0;
   out_8616513967181011319[186] = 0.0;
   out_8616513967181011319[187] = 0.0;
   out_8616513967181011319[188] = 0.0;
   out_8616513967181011319[189] = 0.0;
   out_8616513967181011319[190] = 1.0;
   out_8616513967181011319[191] = 0.0;
   out_8616513967181011319[192] = 0.0;
   out_8616513967181011319[193] = 0.0;
   out_8616513967181011319[194] = 0.0;
   out_8616513967181011319[195] = 0.0;
   out_8616513967181011319[196] = 0.0;
   out_8616513967181011319[197] = 0.0;
   out_8616513967181011319[198] = 0.0;
   out_8616513967181011319[199] = 0.0;
   out_8616513967181011319[200] = 0.0;
   out_8616513967181011319[201] = 0.0;
   out_8616513967181011319[202] = 0.0;
   out_8616513967181011319[203] = 0.0;
   out_8616513967181011319[204] = 0.0;
   out_8616513967181011319[205] = 0.0;
   out_8616513967181011319[206] = 0.0;
   out_8616513967181011319[207] = 0.0;
   out_8616513967181011319[208] = 0.0;
   out_8616513967181011319[209] = 1.0;
   out_8616513967181011319[210] = 0.0;
   out_8616513967181011319[211] = 0.0;
   out_8616513967181011319[212] = 0.0;
   out_8616513967181011319[213] = 0.0;
   out_8616513967181011319[214] = 0.0;
   out_8616513967181011319[215] = 0.0;
   out_8616513967181011319[216] = 0.0;
   out_8616513967181011319[217] = 0.0;
   out_8616513967181011319[218] = 0.0;
   out_8616513967181011319[219] = 0.0;
   out_8616513967181011319[220] = 0.0;
   out_8616513967181011319[221] = 0.0;
   out_8616513967181011319[222] = 0.0;
   out_8616513967181011319[223] = 0.0;
   out_8616513967181011319[224] = 0.0;
   out_8616513967181011319[225] = 0.0;
   out_8616513967181011319[226] = 0.0;
   out_8616513967181011319[227] = 0.0;
   out_8616513967181011319[228] = 1.0;
   out_8616513967181011319[229] = 0.0;
   out_8616513967181011319[230] = 0.0;
   out_8616513967181011319[231] = 0.0;
   out_8616513967181011319[232] = 0.0;
   out_8616513967181011319[233] = 0.0;
   out_8616513967181011319[234] = 0.0;
   out_8616513967181011319[235] = 0.0;
   out_8616513967181011319[236] = 0.0;
   out_8616513967181011319[237] = 0.0;
   out_8616513967181011319[238] = 0.0;
   out_8616513967181011319[239] = 0.0;
   out_8616513967181011319[240] = 0.0;
   out_8616513967181011319[241] = 0.0;
   out_8616513967181011319[242] = 0.0;
   out_8616513967181011319[243] = 0.0;
   out_8616513967181011319[244] = 0.0;
   out_8616513967181011319[245] = 0.0;
   out_8616513967181011319[246] = 0.0;
   out_8616513967181011319[247] = 1.0;
   out_8616513967181011319[248] = 0.0;
   out_8616513967181011319[249] = 0.0;
   out_8616513967181011319[250] = 0.0;
   out_8616513967181011319[251] = 0.0;
   out_8616513967181011319[252] = 0.0;
   out_8616513967181011319[253] = 0.0;
   out_8616513967181011319[254] = 0.0;
   out_8616513967181011319[255] = 0.0;
   out_8616513967181011319[256] = 0.0;
   out_8616513967181011319[257] = 0.0;
   out_8616513967181011319[258] = 0.0;
   out_8616513967181011319[259] = 0.0;
   out_8616513967181011319[260] = 0.0;
   out_8616513967181011319[261] = 0.0;
   out_8616513967181011319[262] = 0.0;
   out_8616513967181011319[263] = 0.0;
   out_8616513967181011319[264] = 0.0;
   out_8616513967181011319[265] = 0.0;
   out_8616513967181011319[266] = 1.0;
   out_8616513967181011319[267] = 0.0;
   out_8616513967181011319[268] = 0.0;
   out_8616513967181011319[269] = 0.0;
   out_8616513967181011319[270] = 0.0;
   out_8616513967181011319[271] = 0.0;
   out_8616513967181011319[272] = 0.0;
   out_8616513967181011319[273] = 0.0;
   out_8616513967181011319[274] = 0.0;
   out_8616513967181011319[275] = 0.0;
   out_8616513967181011319[276] = 0.0;
   out_8616513967181011319[277] = 0.0;
   out_8616513967181011319[278] = 0.0;
   out_8616513967181011319[279] = 0.0;
   out_8616513967181011319[280] = 0.0;
   out_8616513967181011319[281] = 0.0;
   out_8616513967181011319[282] = 0.0;
   out_8616513967181011319[283] = 0.0;
   out_8616513967181011319[284] = 0.0;
   out_8616513967181011319[285] = 1.0;
   out_8616513967181011319[286] = 0.0;
   out_8616513967181011319[287] = 0.0;
   out_8616513967181011319[288] = 0.0;
   out_8616513967181011319[289] = 0.0;
   out_8616513967181011319[290] = 0.0;
   out_8616513967181011319[291] = 0.0;
   out_8616513967181011319[292] = 0.0;
   out_8616513967181011319[293] = 0.0;
   out_8616513967181011319[294] = 0.0;
   out_8616513967181011319[295] = 0.0;
   out_8616513967181011319[296] = 0.0;
   out_8616513967181011319[297] = 0.0;
   out_8616513967181011319[298] = 0.0;
   out_8616513967181011319[299] = 0.0;
   out_8616513967181011319[300] = 0.0;
   out_8616513967181011319[301] = 0.0;
   out_8616513967181011319[302] = 0.0;
   out_8616513967181011319[303] = 0.0;
   out_8616513967181011319[304] = 1.0;
   out_8616513967181011319[305] = 0.0;
   out_8616513967181011319[306] = 0.0;
   out_8616513967181011319[307] = 0.0;
   out_8616513967181011319[308] = 0.0;
   out_8616513967181011319[309] = 0.0;
   out_8616513967181011319[310] = 0.0;
   out_8616513967181011319[311] = 0.0;
   out_8616513967181011319[312] = 0.0;
   out_8616513967181011319[313] = 0.0;
   out_8616513967181011319[314] = 0.0;
   out_8616513967181011319[315] = 0.0;
   out_8616513967181011319[316] = 0.0;
   out_8616513967181011319[317] = 0.0;
   out_8616513967181011319[318] = 0.0;
   out_8616513967181011319[319] = 0.0;
   out_8616513967181011319[320] = 0.0;
   out_8616513967181011319[321] = 0.0;
   out_8616513967181011319[322] = 0.0;
   out_8616513967181011319[323] = 1.0;
}
void f_fun(double *state, double dt, double *out_1245450527759544491) {
   out_1245450527759544491[0] = atan2((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), -(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]));
   out_1245450527759544491[1] = asin(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]));
   out_1245450527759544491[2] = atan2(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), -(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]));
   out_1245450527759544491[3] = dt*state[12] + state[3];
   out_1245450527759544491[4] = dt*state[13] + state[4];
   out_1245450527759544491[5] = dt*state[14] + state[5];
   out_1245450527759544491[6] = state[6];
   out_1245450527759544491[7] = state[7];
   out_1245450527759544491[8] = state[8];
   out_1245450527759544491[9] = state[9];
   out_1245450527759544491[10] = state[10];
   out_1245450527759544491[11] = state[11];
   out_1245450527759544491[12] = state[12];
   out_1245450527759544491[13] = state[13];
   out_1245450527759544491[14] = state[14];
   out_1245450527759544491[15] = state[15];
   out_1245450527759544491[16] = state[16];
   out_1245450527759544491[17] = state[17];
}
void F_fun(double *state, double dt, double *out_6754680101369027090) {
   out_6754680101369027090[0] = ((-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*cos(state[0])*cos(state[1]) - sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*cos(state[0])*cos(state[1]) - sin(dt*state[6])*sin(state[0])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_6754680101369027090[1] = ((-sin(dt*state[6])*sin(dt*state[8]) - sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*cos(state[1]) - (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*sin(state[1]) - sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(state[0]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*sin(state[1]) + (-sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) + sin(dt*state[8])*cos(dt*state[6]))*cos(state[1]) - sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(state[0]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_6754680101369027090[2] = 0;
   out_6754680101369027090[3] = 0;
   out_6754680101369027090[4] = 0;
   out_6754680101369027090[5] = 0;
   out_6754680101369027090[6] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(dt*cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) - dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_6754680101369027090[7] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*sin(dt*state[7])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[6])*sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) - dt*sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[7])*cos(dt*state[6])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[8])*sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]) - dt*sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_6754680101369027090[8] = ((dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((dt*sin(dt*state[6])*sin(dt*state[8]) + dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_6754680101369027090[9] = 0;
   out_6754680101369027090[10] = 0;
   out_6754680101369027090[11] = 0;
   out_6754680101369027090[12] = 0;
   out_6754680101369027090[13] = 0;
   out_6754680101369027090[14] = 0;
   out_6754680101369027090[15] = 0;
   out_6754680101369027090[16] = 0;
   out_6754680101369027090[17] = 0;
   out_6754680101369027090[18] = (-sin(dt*state[7])*sin(state[0])*cos(state[1]) - sin(dt*state[8])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_6754680101369027090[19] = (-sin(dt*state[7])*sin(state[1])*cos(state[0]) + sin(dt*state[8])*sin(state[0])*sin(state[1])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_6754680101369027090[20] = 0;
   out_6754680101369027090[21] = 0;
   out_6754680101369027090[22] = 0;
   out_6754680101369027090[23] = 0;
   out_6754680101369027090[24] = 0;
   out_6754680101369027090[25] = (dt*sin(dt*state[7])*sin(dt*state[8])*sin(state[0])*cos(state[1]) - dt*sin(dt*state[7])*sin(state[1])*cos(dt*state[8]) + dt*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_6754680101369027090[26] = (-dt*sin(dt*state[8])*sin(state[1])*cos(dt*state[7]) - dt*sin(state[0])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_6754680101369027090[27] = 0;
   out_6754680101369027090[28] = 0;
   out_6754680101369027090[29] = 0;
   out_6754680101369027090[30] = 0;
   out_6754680101369027090[31] = 0;
   out_6754680101369027090[32] = 0;
   out_6754680101369027090[33] = 0;
   out_6754680101369027090[34] = 0;
   out_6754680101369027090[35] = 0;
   out_6754680101369027090[36] = ((sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_6754680101369027090[37] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-sin(dt*state[7])*sin(state[2])*cos(state[0])*cos(state[1]) + sin(dt*state[8])*sin(state[0])*sin(state[2])*cos(dt*state[7])*cos(state[1]) - sin(state[1])*sin(state[2])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(-sin(dt*state[7])*cos(state[0])*cos(state[1])*cos(state[2]) + sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1])*cos(state[2]) - sin(state[1])*cos(dt*state[7])*cos(dt*state[8])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_6754680101369027090[38] = ((-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (-sin(state[0])*sin(state[1])*sin(state[2]) - cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_6754680101369027090[39] = 0;
   out_6754680101369027090[40] = 0;
   out_6754680101369027090[41] = 0;
   out_6754680101369027090[42] = 0;
   out_6754680101369027090[43] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(dt*(sin(state[0])*cos(state[2]) - sin(state[1])*sin(state[2])*cos(state[0]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*sin(state[2])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(dt*(-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_6754680101369027090[44] = (dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*sin(state[2])*cos(dt*state[7])*cos(state[1]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + (dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[7])*cos(state[1])*cos(state[2]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_6754680101369027090[45] = 0;
   out_6754680101369027090[46] = 0;
   out_6754680101369027090[47] = 0;
   out_6754680101369027090[48] = 0;
   out_6754680101369027090[49] = 0;
   out_6754680101369027090[50] = 0;
   out_6754680101369027090[51] = 0;
   out_6754680101369027090[52] = 0;
   out_6754680101369027090[53] = 0;
   out_6754680101369027090[54] = 0;
   out_6754680101369027090[55] = 0;
   out_6754680101369027090[56] = 0;
   out_6754680101369027090[57] = 1;
   out_6754680101369027090[58] = 0;
   out_6754680101369027090[59] = 0;
   out_6754680101369027090[60] = 0;
   out_6754680101369027090[61] = 0;
   out_6754680101369027090[62] = 0;
   out_6754680101369027090[63] = 0;
   out_6754680101369027090[64] = 0;
   out_6754680101369027090[65] = 0;
   out_6754680101369027090[66] = dt;
   out_6754680101369027090[67] = 0;
   out_6754680101369027090[68] = 0;
   out_6754680101369027090[69] = 0;
   out_6754680101369027090[70] = 0;
   out_6754680101369027090[71] = 0;
   out_6754680101369027090[72] = 0;
   out_6754680101369027090[73] = 0;
   out_6754680101369027090[74] = 0;
   out_6754680101369027090[75] = 0;
   out_6754680101369027090[76] = 1;
   out_6754680101369027090[77] = 0;
   out_6754680101369027090[78] = 0;
   out_6754680101369027090[79] = 0;
   out_6754680101369027090[80] = 0;
   out_6754680101369027090[81] = 0;
   out_6754680101369027090[82] = 0;
   out_6754680101369027090[83] = 0;
   out_6754680101369027090[84] = 0;
   out_6754680101369027090[85] = dt;
   out_6754680101369027090[86] = 0;
   out_6754680101369027090[87] = 0;
   out_6754680101369027090[88] = 0;
   out_6754680101369027090[89] = 0;
   out_6754680101369027090[90] = 0;
   out_6754680101369027090[91] = 0;
   out_6754680101369027090[92] = 0;
   out_6754680101369027090[93] = 0;
   out_6754680101369027090[94] = 0;
   out_6754680101369027090[95] = 1;
   out_6754680101369027090[96] = 0;
   out_6754680101369027090[97] = 0;
   out_6754680101369027090[98] = 0;
   out_6754680101369027090[99] = 0;
   out_6754680101369027090[100] = 0;
   out_6754680101369027090[101] = 0;
   out_6754680101369027090[102] = 0;
   out_6754680101369027090[103] = 0;
   out_6754680101369027090[104] = dt;
   out_6754680101369027090[105] = 0;
   out_6754680101369027090[106] = 0;
   out_6754680101369027090[107] = 0;
   out_6754680101369027090[108] = 0;
   out_6754680101369027090[109] = 0;
   out_6754680101369027090[110] = 0;
   out_6754680101369027090[111] = 0;
   out_6754680101369027090[112] = 0;
   out_6754680101369027090[113] = 0;
   out_6754680101369027090[114] = 1;
   out_6754680101369027090[115] = 0;
   out_6754680101369027090[116] = 0;
   out_6754680101369027090[117] = 0;
   out_6754680101369027090[118] = 0;
   out_6754680101369027090[119] = 0;
   out_6754680101369027090[120] = 0;
   out_6754680101369027090[121] = 0;
   out_6754680101369027090[122] = 0;
   out_6754680101369027090[123] = 0;
   out_6754680101369027090[124] = 0;
   out_6754680101369027090[125] = 0;
   out_6754680101369027090[126] = 0;
   out_6754680101369027090[127] = 0;
   out_6754680101369027090[128] = 0;
   out_6754680101369027090[129] = 0;
   out_6754680101369027090[130] = 0;
   out_6754680101369027090[131] = 0;
   out_6754680101369027090[132] = 0;
   out_6754680101369027090[133] = 1;
   out_6754680101369027090[134] = 0;
   out_6754680101369027090[135] = 0;
   out_6754680101369027090[136] = 0;
   out_6754680101369027090[137] = 0;
   out_6754680101369027090[138] = 0;
   out_6754680101369027090[139] = 0;
   out_6754680101369027090[140] = 0;
   out_6754680101369027090[141] = 0;
   out_6754680101369027090[142] = 0;
   out_6754680101369027090[143] = 0;
   out_6754680101369027090[144] = 0;
   out_6754680101369027090[145] = 0;
   out_6754680101369027090[146] = 0;
   out_6754680101369027090[147] = 0;
   out_6754680101369027090[148] = 0;
   out_6754680101369027090[149] = 0;
   out_6754680101369027090[150] = 0;
   out_6754680101369027090[151] = 0;
   out_6754680101369027090[152] = 1;
   out_6754680101369027090[153] = 0;
   out_6754680101369027090[154] = 0;
   out_6754680101369027090[155] = 0;
   out_6754680101369027090[156] = 0;
   out_6754680101369027090[157] = 0;
   out_6754680101369027090[158] = 0;
   out_6754680101369027090[159] = 0;
   out_6754680101369027090[160] = 0;
   out_6754680101369027090[161] = 0;
   out_6754680101369027090[162] = 0;
   out_6754680101369027090[163] = 0;
   out_6754680101369027090[164] = 0;
   out_6754680101369027090[165] = 0;
   out_6754680101369027090[166] = 0;
   out_6754680101369027090[167] = 0;
   out_6754680101369027090[168] = 0;
   out_6754680101369027090[169] = 0;
   out_6754680101369027090[170] = 0;
   out_6754680101369027090[171] = 1;
   out_6754680101369027090[172] = 0;
   out_6754680101369027090[173] = 0;
   out_6754680101369027090[174] = 0;
   out_6754680101369027090[175] = 0;
   out_6754680101369027090[176] = 0;
   out_6754680101369027090[177] = 0;
   out_6754680101369027090[178] = 0;
   out_6754680101369027090[179] = 0;
   out_6754680101369027090[180] = 0;
   out_6754680101369027090[181] = 0;
   out_6754680101369027090[182] = 0;
   out_6754680101369027090[183] = 0;
   out_6754680101369027090[184] = 0;
   out_6754680101369027090[185] = 0;
   out_6754680101369027090[186] = 0;
   out_6754680101369027090[187] = 0;
   out_6754680101369027090[188] = 0;
   out_6754680101369027090[189] = 0;
   out_6754680101369027090[190] = 1;
   out_6754680101369027090[191] = 0;
   out_6754680101369027090[192] = 0;
   out_6754680101369027090[193] = 0;
   out_6754680101369027090[194] = 0;
   out_6754680101369027090[195] = 0;
   out_6754680101369027090[196] = 0;
   out_6754680101369027090[197] = 0;
   out_6754680101369027090[198] = 0;
   out_6754680101369027090[199] = 0;
   out_6754680101369027090[200] = 0;
   out_6754680101369027090[201] = 0;
   out_6754680101369027090[202] = 0;
   out_6754680101369027090[203] = 0;
   out_6754680101369027090[204] = 0;
   out_6754680101369027090[205] = 0;
   out_6754680101369027090[206] = 0;
   out_6754680101369027090[207] = 0;
   out_6754680101369027090[208] = 0;
   out_6754680101369027090[209] = 1;
   out_6754680101369027090[210] = 0;
   out_6754680101369027090[211] = 0;
   out_6754680101369027090[212] = 0;
   out_6754680101369027090[213] = 0;
   out_6754680101369027090[214] = 0;
   out_6754680101369027090[215] = 0;
   out_6754680101369027090[216] = 0;
   out_6754680101369027090[217] = 0;
   out_6754680101369027090[218] = 0;
   out_6754680101369027090[219] = 0;
   out_6754680101369027090[220] = 0;
   out_6754680101369027090[221] = 0;
   out_6754680101369027090[222] = 0;
   out_6754680101369027090[223] = 0;
   out_6754680101369027090[224] = 0;
   out_6754680101369027090[225] = 0;
   out_6754680101369027090[226] = 0;
   out_6754680101369027090[227] = 0;
   out_6754680101369027090[228] = 1;
   out_6754680101369027090[229] = 0;
   out_6754680101369027090[230] = 0;
   out_6754680101369027090[231] = 0;
   out_6754680101369027090[232] = 0;
   out_6754680101369027090[233] = 0;
   out_6754680101369027090[234] = 0;
   out_6754680101369027090[235] = 0;
   out_6754680101369027090[236] = 0;
   out_6754680101369027090[237] = 0;
   out_6754680101369027090[238] = 0;
   out_6754680101369027090[239] = 0;
   out_6754680101369027090[240] = 0;
   out_6754680101369027090[241] = 0;
   out_6754680101369027090[242] = 0;
   out_6754680101369027090[243] = 0;
   out_6754680101369027090[244] = 0;
   out_6754680101369027090[245] = 0;
   out_6754680101369027090[246] = 0;
   out_6754680101369027090[247] = 1;
   out_6754680101369027090[248] = 0;
   out_6754680101369027090[249] = 0;
   out_6754680101369027090[250] = 0;
   out_6754680101369027090[251] = 0;
   out_6754680101369027090[252] = 0;
   out_6754680101369027090[253] = 0;
   out_6754680101369027090[254] = 0;
   out_6754680101369027090[255] = 0;
   out_6754680101369027090[256] = 0;
   out_6754680101369027090[257] = 0;
   out_6754680101369027090[258] = 0;
   out_6754680101369027090[259] = 0;
   out_6754680101369027090[260] = 0;
   out_6754680101369027090[261] = 0;
   out_6754680101369027090[262] = 0;
   out_6754680101369027090[263] = 0;
   out_6754680101369027090[264] = 0;
   out_6754680101369027090[265] = 0;
   out_6754680101369027090[266] = 1;
   out_6754680101369027090[267] = 0;
   out_6754680101369027090[268] = 0;
   out_6754680101369027090[269] = 0;
   out_6754680101369027090[270] = 0;
   out_6754680101369027090[271] = 0;
   out_6754680101369027090[272] = 0;
   out_6754680101369027090[273] = 0;
   out_6754680101369027090[274] = 0;
   out_6754680101369027090[275] = 0;
   out_6754680101369027090[276] = 0;
   out_6754680101369027090[277] = 0;
   out_6754680101369027090[278] = 0;
   out_6754680101369027090[279] = 0;
   out_6754680101369027090[280] = 0;
   out_6754680101369027090[281] = 0;
   out_6754680101369027090[282] = 0;
   out_6754680101369027090[283] = 0;
   out_6754680101369027090[284] = 0;
   out_6754680101369027090[285] = 1;
   out_6754680101369027090[286] = 0;
   out_6754680101369027090[287] = 0;
   out_6754680101369027090[288] = 0;
   out_6754680101369027090[289] = 0;
   out_6754680101369027090[290] = 0;
   out_6754680101369027090[291] = 0;
   out_6754680101369027090[292] = 0;
   out_6754680101369027090[293] = 0;
   out_6754680101369027090[294] = 0;
   out_6754680101369027090[295] = 0;
   out_6754680101369027090[296] = 0;
   out_6754680101369027090[297] = 0;
   out_6754680101369027090[298] = 0;
   out_6754680101369027090[299] = 0;
   out_6754680101369027090[300] = 0;
   out_6754680101369027090[301] = 0;
   out_6754680101369027090[302] = 0;
   out_6754680101369027090[303] = 0;
   out_6754680101369027090[304] = 1;
   out_6754680101369027090[305] = 0;
   out_6754680101369027090[306] = 0;
   out_6754680101369027090[307] = 0;
   out_6754680101369027090[308] = 0;
   out_6754680101369027090[309] = 0;
   out_6754680101369027090[310] = 0;
   out_6754680101369027090[311] = 0;
   out_6754680101369027090[312] = 0;
   out_6754680101369027090[313] = 0;
   out_6754680101369027090[314] = 0;
   out_6754680101369027090[315] = 0;
   out_6754680101369027090[316] = 0;
   out_6754680101369027090[317] = 0;
   out_6754680101369027090[318] = 0;
   out_6754680101369027090[319] = 0;
   out_6754680101369027090[320] = 0;
   out_6754680101369027090[321] = 0;
   out_6754680101369027090[322] = 0;
   out_6754680101369027090[323] = 1;
}
void h_4(double *state, double *unused, double *out_280880717713528611) {
   out_280880717713528611[0] = state[6] + state[9];
   out_280880717713528611[1] = state[7] + state[10];
   out_280880717713528611[2] = state[8] + state[11];
}
void H_4(double *state, double *unused, double *out_1830426219035632892) {
   out_1830426219035632892[0] = 0;
   out_1830426219035632892[1] = 0;
   out_1830426219035632892[2] = 0;
   out_1830426219035632892[3] = 0;
   out_1830426219035632892[4] = 0;
   out_1830426219035632892[5] = 0;
   out_1830426219035632892[6] = 1;
   out_1830426219035632892[7] = 0;
   out_1830426219035632892[8] = 0;
   out_1830426219035632892[9] = 1;
   out_1830426219035632892[10] = 0;
   out_1830426219035632892[11] = 0;
   out_1830426219035632892[12] = 0;
   out_1830426219035632892[13] = 0;
   out_1830426219035632892[14] = 0;
   out_1830426219035632892[15] = 0;
   out_1830426219035632892[16] = 0;
   out_1830426219035632892[17] = 0;
   out_1830426219035632892[18] = 0;
   out_1830426219035632892[19] = 0;
   out_1830426219035632892[20] = 0;
   out_1830426219035632892[21] = 0;
   out_1830426219035632892[22] = 0;
   out_1830426219035632892[23] = 0;
   out_1830426219035632892[24] = 0;
   out_1830426219035632892[25] = 1;
   out_1830426219035632892[26] = 0;
   out_1830426219035632892[27] = 0;
   out_1830426219035632892[28] = 1;
   out_1830426219035632892[29] = 0;
   out_1830426219035632892[30] = 0;
   out_1830426219035632892[31] = 0;
   out_1830426219035632892[32] = 0;
   out_1830426219035632892[33] = 0;
   out_1830426219035632892[34] = 0;
   out_1830426219035632892[35] = 0;
   out_1830426219035632892[36] = 0;
   out_1830426219035632892[37] = 0;
   out_1830426219035632892[38] = 0;
   out_1830426219035632892[39] = 0;
   out_1830426219035632892[40] = 0;
   out_1830426219035632892[41] = 0;
   out_1830426219035632892[42] = 0;
   out_1830426219035632892[43] = 0;
   out_1830426219035632892[44] = 1;
   out_1830426219035632892[45] = 0;
   out_1830426219035632892[46] = 0;
   out_1830426219035632892[47] = 1;
   out_1830426219035632892[48] = 0;
   out_1830426219035632892[49] = 0;
   out_1830426219035632892[50] = 0;
   out_1830426219035632892[51] = 0;
   out_1830426219035632892[52] = 0;
   out_1830426219035632892[53] = 0;
}
void h_10(double *state, double *unused, double *out_6589573772009274098) {
   out_6589573772009274098[0] = 9.8100000000000005*sin(state[1]) - state[4]*state[8] + state[5]*state[7] + state[12] + state[15];
   out_6589573772009274098[1] = -9.8100000000000005*sin(state[0])*cos(state[1]) + state[3]*state[8] - state[5]*state[6] + state[13] + state[16];
   out_6589573772009274098[2] = -9.8100000000000005*cos(state[0])*cos(state[1]) - state[3]*state[7] + state[4]*state[6] + state[14] + state[17];
}
void H_10(double *state, double *unused, double *out_1910942095841895185) {
   out_1910942095841895185[0] = 0;
   out_1910942095841895185[1] = 9.8100000000000005*cos(state[1]);
   out_1910942095841895185[2] = 0;
   out_1910942095841895185[3] = 0;
   out_1910942095841895185[4] = -state[8];
   out_1910942095841895185[5] = state[7];
   out_1910942095841895185[6] = 0;
   out_1910942095841895185[7] = state[5];
   out_1910942095841895185[8] = -state[4];
   out_1910942095841895185[9] = 0;
   out_1910942095841895185[10] = 0;
   out_1910942095841895185[11] = 0;
   out_1910942095841895185[12] = 1;
   out_1910942095841895185[13] = 0;
   out_1910942095841895185[14] = 0;
   out_1910942095841895185[15] = 1;
   out_1910942095841895185[16] = 0;
   out_1910942095841895185[17] = 0;
   out_1910942095841895185[18] = -9.8100000000000005*cos(state[0])*cos(state[1]);
   out_1910942095841895185[19] = 9.8100000000000005*sin(state[0])*sin(state[1]);
   out_1910942095841895185[20] = 0;
   out_1910942095841895185[21] = state[8];
   out_1910942095841895185[22] = 0;
   out_1910942095841895185[23] = -state[6];
   out_1910942095841895185[24] = -state[5];
   out_1910942095841895185[25] = 0;
   out_1910942095841895185[26] = state[3];
   out_1910942095841895185[27] = 0;
   out_1910942095841895185[28] = 0;
   out_1910942095841895185[29] = 0;
   out_1910942095841895185[30] = 0;
   out_1910942095841895185[31] = 1;
   out_1910942095841895185[32] = 0;
   out_1910942095841895185[33] = 0;
   out_1910942095841895185[34] = 1;
   out_1910942095841895185[35] = 0;
   out_1910942095841895185[36] = 9.8100000000000005*sin(state[0])*cos(state[1]);
   out_1910942095841895185[37] = 9.8100000000000005*sin(state[1])*cos(state[0]);
   out_1910942095841895185[38] = 0;
   out_1910942095841895185[39] = -state[7];
   out_1910942095841895185[40] = state[6];
   out_1910942095841895185[41] = 0;
   out_1910942095841895185[42] = state[4];
   out_1910942095841895185[43] = -state[3];
   out_1910942095841895185[44] = 0;
   out_1910942095841895185[45] = 0;
   out_1910942095841895185[46] = 0;
   out_1910942095841895185[47] = 0;
   out_1910942095841895185[48] = 0;
   out_1910942095841895185[49] = 0;
   out_1910942095841895185[50] = 1;
   out_1910942095841895185[51] = 0;
   out_1910942095841895185[52] = 0;
   out_1910942095841895185[53] = 1;
}
void h_13(double *state, double *unused, double *out_7403875980705247685) {
   out_7403875980705247685[0] = state[3];
   out_7403875980705247685[1] = state[4];
   out_7403875980705247685[2] = state[5];
}
void H_13(double *state, double *unused, double *out_5042700044367965693) {
   out_5042700044367965693[0] = 0;
   out_5042700044367965693[1] = 0;
   out_5042700044367965693[2] = 0;
   out_5042700044367965693[3] = 1;
   out_5042700044367965693[4] = 0;
   out_5042700044367965693[5] = 0;
   out_5042700044367965693[6] = 0;
   out_5042700044367965693[7] = 0;
   out_5042700044367965693[8] = 0;
   out_5042700044367965693[9] = 0;
   out_5042700044367965693[10] = 0;
   out_5042700044367965693[11] = 0;
   out_5042700044367965693[12] = 0;
   out_5042700044367965693[13] = 0;
   out_5042700044367965693[14] = 0;
   out_5042700044367965693[15] = 0;
   out_5042700044367965693[16] = 0;
   out_5042700044367965693[17] = 0;
   out_5042700044367965693[18] = 0;
   out_5042700044367965693[19] = 0;
   out_5042700044367965693[20] = 0;
   out_5042700044367965693[21] = 0;
   out_5042700044367965693[22] = 1;
   out_5042700044367965693[23] = 0;
   out_5042700044367965693[24] = 0;
   out_5042700044367965693[25] = 0;
   out_5042700044367965693[26] = 0;
   out_5042700044367965693[27] = 0;
   out_5042700044367965693[28] = 0;
   out_5042700044367965693[29] = 0;
   out_5042700044367965693[30] = 0;
   out_5042700044367965693[31] = 0;
   out_5042700044367965693[32] = 0;
   out_5042700044367965693[33] = 0;
   out_5042700044367965693[34] = 0;
   out_5042700044367965693[35] = 0;
   out_5042700044367965693[36] = 0;
   out_5042700044367965693[37] = 0;
   out_5042700044367965693[38] = 0;
   out_5042700044367965693[39] = 0;
   out_5042700044367965693[40] = 0;
   out_5042700044367965693[41] = 1;
   out_5042700044367965693[42] = 0;
   out_5042700044367965693[43] = 0;
   out_5042700044367965693[44] = 0;
   out_5042700044367965693[45] = 0;
   out_5042700044367965693[46] = 0;
   out_5042700044367965693[47] = 0;
   out_5042700044367965693[48] = 0;
   out_5042700044367965693[49] = 0;
   out_5042700044367965693[50] = 0;
   out_5042700044367965693[51] = 0;
   out_5042700044367965693[52] = 0;
   out_5042700044367965693[53] = 0;
}
void h_14(double *state, double *unused, double *out_8568439189455648758) {
   out_8568439189455648758[0] = state[6];
   out_8568439189455648758[1] = state[7];
   out_8568439189455648758[2] = state[8];
}
void H_14(double *state, double *unused, double *out_1252362213259739404) {
   out_1252362213259739404[0] = 0;
   out_1252362213259739404[1] = 0;
   out_1252362213259739404[2] = 0;
   out_1252362213259739404[3] = 0;
   out_1252362213259739404[4] = 0;
   out_1252362213259739404[5] = 0;
   out_1252362213259739404[6] = 1;
   out_1252362213259739404[7] = 0;
   out_1252362213259739404[8] = 0;
   out_1252362213259739404[9] = 0;
   out_1252362213259739404[10] = 0;
   out_1252362213259739404[11] = 0;
   out_1252362213259739404[12] = 0;
   out_1252362213259739404[13] = 0;
   out_1252362213259739404[14] = 0;
   out_1252362213259739404[15] = 0;
   out_1252362213259739404[16] = 0;
   out_1252362213259739404[17] = 0;
   out_1252362213259739404[18] = 0;
   out_1252362213259739404[19] = 0;
   out_1252362213259739404[20] = 0;
   out_1252362213259739404[21] = 0;
   out_1252362213259739404[22] = 0;
   out_1252362213259739404[23] = 0;
   out_1252362213259739404[24] = 0;
   out_1252362213259739404[25] = 1;
   out_1252362213259739404[26] = 0;
   out_1252362213259739404[27] = 0;
   out_1252362213259739404[28] = 0;
   out_1252362213259739404[29] = 0;
   out_1252362213259739404[30] = 0;
   out_1252362213259739404[31] = 0;
   out_1252362213259739404[32] = 0;
   out_1252362213259739404[33] = 0;
   out_1252362213259739404[34] = 0;
   out_1252362213259739404[35] = 0;
   out_1252362213259739404[36] = 0;
   out_1252362213259739404[37] = 0;
   out_1252362213259739404[38] = 0;
   out_1252362213259739404[39] = 0;
   out_1252362213259739404[40] = 0;
   out_1252362213259739404[41] = 0;
   out_1252362213259739404[42] = 0;
   out_1252362213259739404[43] = 0;
   out_1252362213259739404[44] = 1;
   out_1252362213259739404[45] = 0;
   out_1252362213259739404[46] = 0;
   out_1252362213259739404[47] = 0;
   out_1252362213259739404[48] = 0;
   out_1252362213259739404[49] = 0;
   out_1252362213259739404[50] = 0;
   out_1252362213259739404[51] = 0;
   out_1252362213259739404[52] = 0;
   out_1252362213259739404[53] = 0;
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
void pose_err_fun(double *nom_x, double *delta_x, double *out_8412513194272881281) {
  err_fun(nom_x, delta_x, out_8412513194272881281);
}
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_3946179511594589385) {
  inv_err_fun(nom_x, true_x, out_3946179511594589385);
}
void pose_H_mod_fun(double *state, double *out_8616513967181011319) {
  H_mod_fun(state, out_8616513967181011319);
}
void pose_f_fun(double *state, double dt, double *out_1245450527759544491) {
  f_fun(state,  dt, out_1245450527759544491);
}
void pose_F_fun(double *state, double dt, double *out_6754680101369027090) {
  F_fun(state,  dt, out_6754680101369027090);
}
void pose_h_4(double *state, double *unused, double *out_280880717713528611) {
  h_4(state, unused, out_280880717713528611);
}
void pose_H_4(double *state, double *unused, double *out_1830426219035632892) {
  H_4(state, unused, out_1830426219035632892);
}
void pose_h_10(double *state, double *unused, double *out_6589573772009274098) {
  h_10(state, unused, out_6589573772009274098);
}
void pose_H_10(double *state, double *unused, double *out_1910942095841895185) {
  H_10(state, unused, out_1910942095841895185);
}
void pose_h_13(double *state, double *unused, double *out_7403875980705247685) {
  h_13(state, unused, out_7403875980705247685);
}
void pose_H_13(double *state, double *unused, double *out_5042700044367965693) {
  H_13(state, unused, out_5042700044367965693);
}
void pose_h_14(double *state, double *unused, double *out_8568439189455648758) {
  h_14(state, unused, out_8568439189455648758);
}
void pose_H_14(double *state, double *unused, double *out_1252362213259739404) {
  H_14(state, unused, out_1252362213259739404);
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
