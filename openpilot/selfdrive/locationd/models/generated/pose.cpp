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
void err_fun(double *nom_x, double *delta_x, double *out_5760325400714360887) {
   out_5760325400714360887[0] = delta_x[0] + nom_x[0];
   out_5760325400714360887[1] = delta_x[1] + nom_x[1];
   out_5760325400714360887[2] = delta_x[2] + nom_x[2];
   out_5760325400714360887[3] = delta_x[3] + nom_x[3];
   out_5760325400714360887[4] = delta_x[4] + nom_x[4];
   out_5760325400714360887[5] = delta_x[5] + nom_x[5];
   out_5760325400714360887[6] = delta_x[6] + nom_x[6];
   out_5760325400714360887[7] = delta_x[7] + nom_x[7];
   out_5760325400714360887[8] = delta_x[8] + nom_x[8];
   out_5760325400714360887[9] = delta_x[9] + nom_x[9];
   out_5760325400714360887[10] = delta_x[10] + nom_x[10];
   out_5760325400714360887[11] = delta_x[11] + nom_x[11];
   out_5760325400714360887[12] = delta_x[12] + nom_x[12];
   out_5760325400714360887[13] = delta_x[13] + nom_x[13];
   out_5760325400714360887[14] = delta_x[14] + nom_x[14];
   out_5760325400714360887[15] = delta_x[15] + nom_x[15];
   out_5760325400714360887[16] = delta_x[16] + nom_x[16];
   out_5760325400714360887[17] = delta_x[17] + nom_x[17];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_6140023061651157150) {
   out_6140023061651157150[0] = -nom_x[0] + true_x[0];
   out_6140023061651157150[1] = -nom_x[1] + true_x[1];
   out_6140023061651157150[2] = -nom_x[2] + true_x[2];
   out_6140023061651157150[3] = -nom_x[3] + true_x[3];
   out_6140023061651157150[4] = -nom_x[4] + true_x[4];
   out_6140023061651157150[5] = -nom_x[5] + true_x[5];
   out_6140023061651157150[6] = -nom_x[6] + true_x[6];
   out_6140023061651157150[7] = -nom_x[7] + true_x[7];
   out_6140023061651157150[8] = -nom_x[8] + true_x[8];
   out_6140023061651157150[9] = -nom_x[9] + true_x[9];
   out_6140023061651157150[10] = -nom_x[10] + true_x[10];
   out_6140023061651157150[11] = -nom_x[11] + true_x[11];
   out_6140023061651157150[12] = -nom_x[12] + true_x[12];
   out_6140023061651157150[13] = -nom_x[13] + true_x[13];
   out_6140023061651157150[14] = -nom_x[14] + true_x[14];
   out_6140023061651157150[15] = -nom_x[15] + true_x[15];
   out_6140023061651157150[16] = -nom_x[16] + true_x[16];
   out_6140023061651157150[17] = -nom_x[17] + true_x[17];
}
void H_mod_fun(double *state, double *out_9174586536799644066) {
   out_9174586536799644066[0] = 1.0;
   out_9174586536799644066[1] = 0.0;
   out_9174586536799644066[2] = 0.0;
   out_9174586536799644066[3] = 0.0;
   out_9174586536799644066[4] = 0.0;
   out_9174586536799644066[5] = 0.0;
   out_9174586536799644066[6] = 0.0;
   out_9174586536799644066[7] = 0.0;
   out_9174586536799644066[8] = 0.0;
   out_9174586536799644066[9] = 0.0;
   out_9174586536799644066[10] = 0.0;
   out_9174586536799644066[11] = 0.0;
   out_9174586536799644066[12] = 0.0;
   out_9174586536799644066[13] = 0.0;
   out_9174586536799644066[14] = 0.0;
   out_9174586536799644066[15] = 0.0;
   out_9174586536799644066[16] = 0.0;
   out_9174586536799644066[17] = 0.0;
   out_9174586536799644066[18] = 0.0;
   out_9174586536799644066[19] = 1.0;
   out_9174586536799644066[20] = 0.0;
   out_9174586536799644066[21] = 0.0;
   out_9174586536799644066[22] = 0.0;
   out_9174586536799644066[23] = 0.0;
   out_9174586536799644066[24] = 0.0;
   out_9174586536799644066[25] = 0.0;
   out_9174586536799644066[26] = 0.0;
   out_9174586536799644066[27] = 0.0;
   out_9174586536799644066[28] = 0.0;
   out_9174586536799644066[29] = 0.0;
   out_9174586536799644066[30] = 0.0;
   out_9174586536799644066[31] = 0.0;
   out_9174586536799644066[32] = 0.0;
   out_9174586536799644066[33] = 0.0;
   out_9174586536799644066[34] = 0.0;
   out_9174586536799644066[35] = 0.0;
   out_9174586536799644066[36] = 0.0;
   out_9174586536799644066[37] = 0.0;
   out_9174586536799644066[38] = 1.0;
   out_9174586536799644066[39] = 0.0;
   out_9174586536799644066[40] = 0.0;
   out_9174586536799644066[41] = 0.0;
   out_9174586536799644066[42] = 0.0;
   out_9174586536799644066[43] = 0.0;
   out_9174586536799644066[44] = 0.0;
   out_9174586536799644066[45] = 0.0;
   out_9174586536799644066[46] = 0.0;
   out_9174586536799644066[47] = 0.0;
   out_9174586536799644066[48] = 0.0;
   out_9174586536799644066[49] = 0.0;
   out_9174586536799644066[50] = 0.0;
   out_9174586536799644066[51] = 0.0;
   out_9174586536799644066[52] = 0.0;
   out_9174586536799644066[53] = 0.0;
   out_9174586536799644066[54] = 0.0;
   out_9174586536799644066[55] = 0.0;
   out_9174586536799644066[56] = 0.0;
   out_9174586536799644066[57] = 1.0;
   out_9174586536799644066[58] = 0.0;
   out_9174586536799644066[59] = 0.0;
   out_9174586536799644066[60] = 0.0;
   out_9174586536799644066[61] = 0.0;
   out_9174586536799644066[62] = 0.0;
   out_9174586536799644066[63] = 0.0;
   out_9174586536799644066[64] = 0.0;
   out_9174586536799644066[65] = 0.0;
   out_9174586536799644066[66] = 0.0;
   out_9174586536799644066[67] = 0.0;
   out_9174586536799644066[68] = 0.0;
   out_9174586536799644066[69] = 0.0;
   out_9174586536799644066[70] = 0.0;
   out_9174586536799644066[71] = 0.0;
   out_9174586536799644066[72] = 0.0;
   out_9174586536799644066[73] = 0.0;
   out_9174586536799644066[74] = 0.0;
   out_9174586536799644066[75] = 0.0;
   out_9174586536799644066[76] = 1.0;
   out_9174586536799644066[77] = 0.0;
   out_9174586536799644066[78] = 0.0;
   out_9174586536799644066[79] = 0.0;
   out_9174586536799644066[80] = 0.0;
   out_9174586536799644066[81] = 0.0;
   out_9174586536799644066[82] = 0.0;
   out_9174586536799644066[83] = 0.0;
   out_9174586536799644066[84] = 0.0;
   out_9174586536799644066[85] = 0.0;
   out_9174586536799644066[86] = 0.0;
   out_9174586536799644066[87] = 0.0;
   out_9174586536799644066[88] = 0.0;
   out_9174586536799644066[89] = 0.0;
   out_9174586536799644066[90] = 0.0;
   out_9174586536799644066[91] = 0.0;
   out_9174586536799644066[92] = 0.0;
   out_9174586536799644066[93] = 0.0;
   out_9174586536799644066[94] = 0.0;
   out_9174586536799644066[95] = 1.0;
   out_9174586536799644066[96] = 0.0;
   out_9174586536799644066[97] = 0.0;
   out_9174586536799644066[98] = 0.0;
   out_9174586536799644066[99] = 0.0;
   out_9174586536799644066[100] = 0.0;
   out_9174586536799644066[101] = 0.0;
   out_9174586536799644066[102] = 0.0;
   out_9174586536799644066[103] = 0.0;
   out_9174586536799644066[104] = 0.0;
   out_9174586536799644066[105] = 0.0;
   out_9174586536799644066[106] = 0.0;
   out_9174586536799644066[107] = 0.0;
   out_9174586536799644066[108] = 0.0;
   out_9174586536799644066[109] = 0.0;
   out_9174586536799644066[110] = 0.0;
   out_9174586536799644066[111] = 0.0;
   out_9174586536799644066[112] = 0.0;
   out_9174586536799644066[113] = 0.0;
   out_9174586536799644066[114] = 1.0;
   out_9174586536799644066[115] = 0.0;
   out_9174586536799644066[116] = 0.0;
   out_9174586536799644066[117] = 0.0;
   out_9174586536799644066[118] = 0.0;
   out_9174586536799644066[119] = 0.0;
   out_9174586536799644066[120] = 0.0;
   out_9174586536799644066[121] = 0.0;
   out_9174586536799644066[122] = 0.0;
   out_9174586536799644066[123] = 0.0;
   out_9174586536799644066[124] = 0.0;
   out_9174586536799644066[125] = 0.0;
   out_9174586536799644066[126] = 0.0;
   out_9174586536799644066[127] = 0.0;
   out_9174586536799644066[128] = 0.0;
   out_9174586536799644066[129] = 0.0;
   out_9174586536799644066[130] = 0.0;
   out_9174586536799644066[131] = 0.0;
   out_9174586536799644066[132] = 0.0;
   out_9174586536799644066[133] = 1.0;
   out_9174586536799644066[134] = 0.0;
   out_9174586536799644066[135] = 0.0;
   out_9174586536799644066[136] = 0.0;
   out_9174586536799644066[137] = 0.0;
   out_9174586536799644066[138] = 0.0;
   out_9174586536799644066[139] = 0.0;
   out_9174586536799644066[140] = 0.0;
   out_9174586536799644066[141] = 0.0;
   out_9174586536799644066[142] = 0.0;
   out_9174586536799644066[143] = 0.0;
   out_9174586536799644066[144] = 0.0;
   out_9174586536799644066[145] = 0.0;
   out_9174586536799644066[146] = 0.0;
   out_9174586536799644066[147] = 0.0;
   out_9174586536799644066[148] = 0.0;
   out_9174586536799644066[149] = 0.0;
   out_9174586536799644066[150] = 0.0;
   out_9174586536799644066[151] = 0.0;
   out_9174586536799644066[152] = 1.0;
   out_9174586536799644066[153] = 0.0;
   out_9174586536799644066[154] = 0.0;
   out_9174586536799644066[155] = 0.0;
   out_9174586536799644066[156] = 0.0;
   out_9174586536799644066[157] = 0.0;
   out_9174586536799644066[158] = 0.0;
   out_9174586536799644066[159] = 0.0;
   out_9174586536799644066[160] = 0.0;
   out_9174586536799644066[161] = 0.0;
   out_9174586536799644066[162] = 0.0;
   out_9174586536799644066[163] = 0.0;
   out_9174586536799644066[164] = 0.0;
   out_9174586536799644066[165] = 0.0;
   out_9174586536799644066[166] = 0.0;
   out_9174586536799644066[167] = 0.0;
   out_9174586536799644066[168] = 0.0;
   out_9174586536799644066[169] = 0.0;
   out_9174586536799644066[170] = 0.0;
   out_9174586536799644066[171] = 1.0;
   out_9174586536799644066[172] = 0.0;
   out_9174586536799644066[173] = 0.0;
   out_9174586536799644066[174] = 0.0;
   out_9174586536799644066[175] = 0.0;
   out_9174586536799644066[176] = 0.0;
   out_9174586536799644066[177] = 0.0;
   out_9174586536799644066[178] = 0.0;
   out_9174586536799644066[179] = 0.0;
   out_9174586536799644066[180] = 0.0;
   out_9174586536799644066[181] = 0.0;
   out_9174586536799644066[182] = 0.0;
   out_9174586536799644066[183] = 0.0;
   out_9174586536799644066[184] = 0.0;
   out_9174586536799644066[185] = 0.0;
   out_9174586536799644066[186] = 0.0;
   out_9174586536799644066[187] = 0.0;
   out_9174586536799644066[188] = 0.0;
   out_9174586536799644066[189] = 0.0;
   out_9174586536799644066[190] = 1.0;
   out_9174586536799644066[191] = 0.0;
   out_9174586536799644066[192] = 0.0;
   out_9174586536799644066[193] = 0.0;
   out_9174586536799644066[194] = 0.0;
   out_9174586536799644066[195] = 0.0;
   out_9174586536799644066[196] = 0.0;
   out_9174586536799644066[197] = 0.0;
   out_9174586536799644066[198] = 0.0;
   out_9174586536799644066[199] = 0.0;
   out_9174586536799644066[200] = 0.0;
   out_9174586536799644066[201] = 0.0;
   out_9174586536799644066[202] = 0.0;
   out_9174586536799644066[203] = 0.0;
   out_9174586536799644066[204] = 0.0;
   out_9174586536799644066[205] = 0.0;
   out_9174586536799644066[206] = 0.0;
   out_9174586536799644066[207] = 0.0;
   out_9174586536799644066[208] = 0.0;
   out_9174586536799644066[209] = 1.0;
   out_9174586536799644066[210] = 0.0;
   out_9174586536799644066[211] = 0.0;
   out_9174586536799644066[212] = 0.0;
   out_9174586536799644066[213] = 0.0;
   out_9174586536799644066[214] = 0.0;
   out_9174586536799644066[215] = 0.0;
   out_9174586536799644066[216] = 0.0;
   out_9174586536799644066[217] = 0.0;
   out_9174586536799644066[218] = 0.0;
   out_9174586536799644066[219] = 0.0;
   out_9174586536799644066[220] = 0.0;
   out_9174586536799644066[221] = 0.0;
   out_9174586536799644066[222] = 0.0;
   out_9174586536799644066[223] = 0.0;
   out_9174586536799644066[224] = 0.0;
   out_9174586536799644066[225] = 0.0;
   out_9174586536799644066[226] = 0.0;
   out_9174586536799644066[227] = 0.0;
   out_9174586536799644066[228] = 1.0;
   out_9174586536799644066[229] = 0.0;
   out_9174586536799644066[230] = 0.0;
   out_9174586536799644066[231] = 0.0;
   out_9174586536799644066[232] = 0.0;
   out_9174586536799644066[233] = 0.0;
   out_9174586536799644066[234] = 0.0;
   out_9174586536799644066[235] = 0.0;
   out_9174586536799644066[236] = 0.0;
   out_9174586536799644066[237] = 0.0;
   out_9174586536799644066[238] = 0.0;
   out_9174586536799644066[239] = 0.0;
   out_9174586536799644066[240] = 0.0;
   out_9174586536799644066[241] = 0.0;
   out_9174586536799644066[242] = 0.0;
   out_9174586536799644066[243] = 0.0;
   out_9174586536799644066[244] = 0.0;
   out_9174586536799644066[245] = 0.0;
   out_9174586536799644066[246] = 0.0;
   out_9174586536799644066[247] = 1.0;
   out_9174586536799644066[248] = 0.0;
   out_9174586536799644066[249] = 0.0;
   out_9174586536799644066[250] = 0.0;
   out_9174586536799644066[251] = 0.0;
   out_9174586536799644066[252] = 0.0;
   out_9174586536799644066[253] = 0.0;
   out_9174586536799644066[254] = 0.0;
   out_9174586536799644066[255] = 0.0;
   out_9174586536799644066[256] = 0.0;
   out_9174586536799644066[257] = 0.0;
   out_9174586536799644066[258] = 0.0;
   out_9174586536799644066[259] = 0.0;
   out_9174586536799644066[260] = 0.0;
   out_9174586536799644066[261] = 0.0;
   out_9174586536799644066[262] = 0.0;
   out_9174586536799644066[263] = 0.0;
   out_9174586536799644066[264] = 0.0;
   out_9174586536799644066[265] = 0.0;
   out_9174586536799644066[266] = 1.0;
   out_9174586536799644066[267] = 0.0;
   out_9174586536799644066[268] = 0.0;
   out_9174586536799644066[269] = 0.0;
   out_9174586536799644066[270] = 0.0;
   out_9174586536799644066[271] = 0.0;
   out_9174586536799644066[272] = 0.0;
   out_9174586536799644066[273] = 0.0;
   out_9174586536799644066[274] = 0.0;
   out_9174586536799644066[275] = 0.0;
   out_9174586536799644066[276] = 0.0;
   out_9174586536799644066[277] = 0.0;
   out_9174586536799644066[278] = 0.0;
   out_9174586536799644066[279] = 0.0;
   out_9174586536799644066[280] = 0.0;
   out_9174586536799644066[281] = 0.0;
   out_9174586536799644066[282] = 0.0;
   out_9174586536799644066[283] = 0.0;
   out_9174586536799644066[284] = 0.0;
   out_9174586536799644066[285] = 1.0;
   out_9174586536799644066[286] = 0.0;
   out_9174586536799644066[287] = 0.0;
   out_9174586536799644066[288] = 0.0;
   out_9174586536799644066[289] = 0.0;
   out_9174586536799644066[290] = 0.0;
   out_9174586536799644066[291] = 0.0;
   out_9174586536799644066[292] = 0.0;
   out_9174586536799644066[293] = 0.0;
   out_9174586536799644066[294] = 0.0;
   out_9174586536799644066[295] = 0.0;
   out_9174586536799644066[296] = 0.0;
   out_9174586536799644066[297] = 0.0;
   out_9174586536799644066[298] = 0.0;
   out_9174586536799644066[299] = 0.0;
   out_9174586536799644066[300] = 0.0;
   out_9174586536799644066[301] = 0.0;
   out_9174586536799644066[302] = 0.0;
   out_9174586536799644066[303] = 0.0;
   out_9174586536799644066[304] = 1.0;
   out_9174586536799644066[305] = 0.0;
   out_9174586536799644066[306] = 0.0;
   out_9174586536799644066[307] = 0.0;
   out_9174586536799644066[308] = 0.0;
   out_9174586536799644066[309] = 0.0;
   out_9174586536799644066[310] = 0.0;
   out_9174586536799644066[311] = 0.0;
   out_9174586536799644066[312] = 0.0;
   out_9174586536799644066[313] = 0.0;
   out_9174586536799644066[314] = 0.0;
   out_9174586536799644066[315] = 0.0;
   out_9174586536799644066[316] = 0.0;
   out_9174586536799644066[317] = 0.0;
   out_9174586536799644066[318] = 0.0;
   out_9174586536799644066[319] = 0.0;
   out_9174586536799644066[320] = 0.0;
   out_9174586536799644066[321] = 0.0;
   out_9174586536799644066[322] = 0.0;
   out_9174586536799644066[323] = 1.0;
}
void f_fun(double *state, double dt, double *out_3822537418970230960) {
   out_3822537418970230960[0] = atan2((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), -(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]));
   out_3822537418970230960[1] = asin(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]));
   out_3822537418970230960[2] = atan2(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), -(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]));
   out_3822537418970230960[3] = dt*state[12] + state[3];
   out_3822537418970230960[4] = dt*state[13] + state[4];
   out_3822537418970230960[5] = dt*state[14] + state[5];
   out_3822537418970230960[6] = state[6];
   out_3822537418970230960[7] = state[7];
   out_3822537418970230960[8] = state[8];
   out_3822537418970230960[9] = state[9];
   out_3822537418970230960[10] = state[10];
   out_3822537418970230960[11] = state[11];
   out_3822537418970230960[12] = state[12];
   out_3822537418970230960[13] = state[13];
   out_3822537418970230960[14] = state[14];
   out_3822537418970230960[15] = state[15];
   out_3822537418970230960[16] = state[16];
   out_3822537418970230960[17] = state[17];
}
void F_fun(double *state, double dt, double *out_802813086483449947) {
   out_802813086483449947[0] = ((-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*cos(state[0])*cos(state[1]) - sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*cos(state[0])*cos(state[1]) - sin(dt*state[6])*sin(state[0])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_802813086483449947[1] = ((-sin(dt*state[6])*sin(dt*state[8]) - sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*cos(state[1]) - (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*sin(state[1]) - sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(state[0]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*sin(state[1]) + (-sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) + sin(dt*state[8])*cos(dt*state[6]))*cos(state[1]) - sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(state[0]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_802813086483449947[2] = 0;
   out_802813086483449947[3] = 0;
   out_802813086483449947[4] = 0;
   out_802813086483449947[5] = 0;
   out_802813086483449947[6] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(dt*cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) - dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_802813086483449947[7] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*sin(dt*state[7])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[6])*sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) - dt*sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[7])*cos(dt*state[6])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[8])*sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]) - dt*sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_802813086483449947[8] = ((dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((dt*sin(dt*state[6])*sin(dt*state[8]) + dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_802813086483449947[9] = 0;
   out_802813086483449947[10] = 0;
   out_802813086483449947[11] = 0;
   out_802813086483449947[12] = 0;
   out_802813086483449947[13] = 0;
   out_802813086483449947[14] = 0;
   out_802813086483449947[15] = 0;
   out_802813086483449947[16] = 0;
   out_802813086483449947[17] = 0;
   out_802813086483449947[18] = (-sin(dt*state[7])*sin(state[0])*cos(state[1]) - sin(dt*state[8])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_802813086483449947[19] = (-sin(dt*state[7])*sin(state[1])*cos(state[0]) + sin(dt*state[8])*sin(state[0])*sin(state[1])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_802813086483449947[20] = 0;
   out_802813086483449947[21] = 0;
   out_802813086483449947[22] = 0;
   out_802813086483449947[23] = 0;
   out_802813086483449947[24] = 0;
   out_802813086483449947[25] = (dt*sin(dt*state[7])*sin(dt*state[8])*sin(state[0])*cos(state[1]) - dt*sin(dt*state[7])*sin(state[1])*cos(dt*state[8]) + dt*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_802813086483449947[26] = (-dt*sin(dt*state[8])*sin(state[1])*cos(dt*state[7]) - dt*sin(state[0])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_802813086483449947[27] = 0;
   out_802813086483449947[28] = 0;
   out_802813086483449947[29] = 0;
   out_802813086483449947[30] = 0;
   out_802813086483449947[31] = 0;
   out_802813086483449947[32] = 0;
   out_802813086483449947[33] = 0;
   out_802813086483449947[34] = 0;
   out_802813086483449947[35] = 0;
   out_802813086483449947[36] = ((sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_802813086483449947[37] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-sin(dt*state[7])*sin(state[2])*cos(state[0])*cos(state[1]) + sin(dt*state[8])*sin(state[0])*sin(state[2])*cos(dt*state[7])*cos(state[1]) - sin(state[1])*sin(state[2])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(-sin(dt*state[7])*cos(state[0])*cos(state[1])*cos(state[2]) + sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1])*cos(state[2]) - sin(state[1])*cos(dt*state[7])*cos(dt*state[8])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_802813086483449947[38] = ((-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (-sin(state[0])*sin(state[1])*sin(state[2]) - cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_802813086483449947[39] = 0;
   out_802813086483449947[40] = 0;
   out_802813086483449947[41] = 0;
   out_802813086483449947[42] = 0;
   out_802813086483449947[43] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(dt*(sin(state[0])*cos(state[2]) - sin(state[1])*sin(state[2])*cos(state[0]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*sin(state[2])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(dt*(-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_802813086483449947[44] = (dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*sin(state[2])*cos(dt*state[7])*cos(state[1]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + (dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[7])*cos(state[1])*cos(state[2]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_802813086483449947[45] = 0;
   out_802813086483449947[46] = 0;
   out_802813086483449947[47] = 0;
   out_802813086483449947[48] = 0;
   out_802813086483449947[49] = 0;
   out_802813086483449947[50] = 0;
   out_802813086483449947[51] = 0;
   out_802813086483449947[52] = 0;
   out_802813086483449947[53] = 0;
   out_802813086483449947[54] = 0;
   out_802813086483449947[55] = 0;
   out_802813086483449947[56] = 0;
   out_802813086483449947[57] = 1;
   out_802813086483449947[58] = 0;
   out_802813086483449947[59] = 0;
   out_802813086483449947[60] = 0;
   out_802813086483449947[61] = 0;
   out_802813086483449947[62] = 0;
   out_802813086483449947[63] = 0;
   out_802813086483449947[64] = 0;
   out_802813086483449947[65] = 0;
   out_802813086483449947[66] = dt;
   out_802813086483449947[67] = 0;
   out_802813086483449947[68] = 0;
   out_802813086483449947[69] = 0;
   out_802813086483449947[70] = 0;
   out_802813086483449947[71] = 0;
   out_802813086483449947[72] = 0;
   out_802813086483449947[73] = 0;
   out_802813086483449947[74] = 0;
   out_802813086483449947[75] = 0;
   out_802813086483449947[76] = 1;
   out_802813086483449947[77] = 0;
   out_802813086483449947[78] = 0;
   out_802813086483449947[79] = 0;
   out_802813086483449947[80] = 0;
   out_802813086483449947[81] = 0;
   out_802813086483449947[82] = 0;
   out_802813086483449947[83] = 0;
   out_802813086483449947[84] = 0;
   out_802813086483449947[85] = dt;
   out_802813086483449947[86] = 0;
   out_802813086483449947[87] = 0;
   out_802813086483449947[88] = 0;
   out_802813086483449947[89] = 0;
   out_802813086483449947[90] = 0;
   out_802813086483449947[91] = 0;
   out_802813086483449947[92] = 0;
   out_802813086483449947[93] = 0;
   out_802813086483449947[94] = 0;
   out_802813086483449947[95] = 1;
   out_802813086483449947[96] = 0;
   out_802813086483449947[97] = 0;
   out_802813086483449947[98] = 0;
   out_802813086483449947[99] = 0;
   out_802813086483449947[100] = 0;
   out_802813086483449947[101] = 0;
   out_802813086483449947[102] = 0;
   out_802813086483449947[103] = 0;
   out_802813086483449947[104] = dt;
   out_802813086483449947[105] = 0;
   out_802813086483449947[106] = 0;
   out_802813086483449947[107] = 0;
   out_802813086483449947[108] = 0;
   out_802813086483449947[109] = 0;
   out_802813086483449947[110] = 0;
   out_802813086483449947[111] = 0;
   out_802813086483449947[112] = 0;
   out_802813086483449947[113] = 0;
   out_802813086483449947[114] = 1;
   out_802813086483449947[115] = 0;
   out_802813086483449947[116] = 0;
   out_802813086483449947[117] = 0;
   out_802813086483449947[118] = 0;
   out_802813086483449947[119] = 0;
   out_802813086483449947[120] = 0;
   out_802813086483449947[121] = 0;
   out_802813086483449947[122] = 0;
   out_802813086483449947[123] = 0;
   out_802813086483449947[124] = 0;
   out_802813086483449947[125] = 0;
   out_802813086483449947[126] = 0;
   out_802813086483449947[127] = 0;
   out_802813086483449947[128] = 0;
   out_802813086483449947[129] = 0;
   out_802813086483449947[130] = 0;
   out_802813086483449947[131] = 0;
   out_802813086483449947[132] = 0;
   out_802813086483449947[133] = 1;
   out_802813086483449947[134] = 0;
   out_802813086483449947[135] = 0;
   out_802813086483449947[136] = 0;
   out_802813086483449947[137] = 0;
   out_802813086483449947[138] = 0;
   out_802813086483449947[139] = 0;
   out_802813086483449947[140] = 0;
   out_802813086483449947[141] = 0;
   out_802813086483449947[142] = 0;
   out_802813086483449947[143] = 0;
   out_802813086483449947[144] = 0;
   out_802813086483449947[145] = 0;
   out_802813086483449947[146] = 0;
   out_802813086483449947[147] = 0;
   out_802813086483449947[148] = 0;
   out_802813086483449947[149] = 0;
   out_802813086483449947[150] = 0;
   out_802813086483449947[151] = 0;
   out_802813086483449947[152] = 1;
   out_802813086483449947[153] = 0;
   out_802813086483449947[154] = 0;
   out_802813086483449947[155] = 0;
   out_802813086483449947[156] = 0;
   out_802813086483449947[157] = 0;
   out_802813086483449947[158] = 0;
   out_802813086483449947[159] = 0;
   out_802813086483449947[160] = 0;
   out_802813086483449947[161] = 0;
   out_802813086483449947[162] = 0;
   out_802813086483449947[163] = 0;
   out_802813086483449947[164] = 0;
   out_802813086483449947[165] = 0;
   out_802813086483449947[166] = 0;
   out_802813086483449947[167] = 0;
   out_802813086483449947[168] = 0;
   out_802813086483449947[169] = 0;
   out_802813086483449947[170] = 0;
   out_802813086483449947[171] = 1;
   out_802813086483449947[172] = 0;
   out_802813086483449947[173] = 0;
   out_802813086483449947[174] = 0;
   out_802813086483449947[175] = 0;
   out_802813086483449947[176] = 0;
   out_802813086483449947[177] = 0;
   out_802813086483449947[178] = 0;
   out_802813086483449947[179] = 0;
   out_802813086483449947[180] = 0;
   out_802813086483449947[181] = 0;
   out_802813086483449947[182] = 0;
   out_802813086483449947[183] = 0;
   out_802813086483449947[184] = 0;
   out_802813086483449947[185] = 0;
   out_802813086483449947[186] = 0;
   out_802813086483449947[187] = 0;
   out_802813086483449947[188] = 0;
   out_802813086483449947[189] = 0;
   out_802813086483449947[190] = 1;
   out_802813086483449947[191] = 0;
   out_802813086483449947[192] = 0;
   out_802813086483449947[193] = 0;
   out_802813086483449947[194] = 0;
   out_802813086483449947[195] = 0;
   out_802813086483449947[196] = 0;
   out_802813086483449947[197] = 0;
   out_802813086483449947[198] = 0;
   out_802813086483449947[199] = 0;
   out_802813086483449947[200] = 0;
   out_802813086483449947[201] = 0;
   out_802813086483449947[202] = 0;
   out_802813086483449947[203] = 0;
   out_802813086483449947[204] = 0;
   out_802813086483449947[205] = 0;
   out_802813086483449947[206] = 0;
   out_802813086483449947[207] = 0;
   out_802813086483449947[208] = 0;
   out_802813086483449947[209] = 1;
   out_802813086483449947[210] = 0;
   out_802813086483449947[211] = 0;
   out_802813086483449947[212] = 0;
   out_802813086483449947[213] = 0;
   out_802813086483449947[214] = 0;
   out_802813086483449947[215] = 0;
   out_802813086483449947[216] = 0;
   out_802813086483449947[217] = 0;
   out_802813086483449947[218] = 0;
   out_802813086483449947[219] = 0;
   out_802813086483449947[220] = 0;
   out_802813086483449947[221] = 0;
   out_802813086483449947[222] = 0;
   out_802813086483449947[223] = 0;
   out_802813086483449947[224] = 0;
   out_802813086483449947[225] = 0;
   out_802813086483449947[226] = 0;
   out_802813086483449947[227] = 0;
   out_802813086483449947[228] = 1;
   out_802813086483449947[229] = 0;
   out_802813086483449947[230] = 0;
   out_802813086483449947[231] = 0;
   out_802813086483449947[232] = 0;
   out_802813086483449947[233] = 0;
   out_802813086483449947[234] = 0;
   out_802813086483449947[235] = 0;
   out_802813086483449947[236] = 0;
   out_802813086483449947[237] = 0;
   out_802813086483449947[238] = 0;
   out_802813086483449947[239] = 0;
   out_802813086483449947[240] = 0;
   out_802813086483449947[241] = 0;
   out_802813086483449947[242] = 0;
   out_802813086483449947[243] = 0;
   out_802813086483449947[244] = 0;
   out_802813086483449947[245] = 0;
   out_802813086483449947[246] = 0;
   out_802813086483449947[247] = 1;
   out_802813086483449947[248] = 0;
   out_802813086483449947[249] = 0;
   out_802813086483449947[250] = 0;
   out_802813086483449947[251] = 0;
   out_802813086483449947[252] = 0;
   out_802813086483449947[253] = 0;
   out_802813086483449947[254] = 0;
   out_802813086483449947[255] = 0;
   out_802813086483449947[256] = 0;
   out_802813086483449947[257] = 0;
   out_802813086483449947[258] = 0;
   out_802813086483449947[259] = 0;
   out_802813086483449947[260] = 0;
   out_802813086483449947[261] = 0;
   out_802813086483449947[262] = 0;
   out_802813086483449947[263] = 0;
   out_802813086483449947[264] = 0;
   out_802813086483449947[265] = 0;
   out_802813086483449947[266] = 1;
   out_802813086483449947[267] = 0;
   out_802813086483449947[268] = 0;
   out_802813086483449947[269] = 0;
   out_802813086483449947[270] = 0;
   out_802813086483449947[271] = 0;
   out_802813086483449947[272] = 0;
   out_802813086483449947[273] = 0;
   out_802813086483449947[274] = 0;
   out_802813086483449947[275] = 0;
   out_802813086483449947[276] = 0;
   out_802813086483449947[277] = 0;
   out_802813086483449947[278] = 0;
   out_802813086483449947[279] = 0;
   out_802813086483449947[280] = 0;
   out_802813086483449947[281] = 0;
   out_802813086483449947[282] = 0;
   out_802813086483449947[283] = 0;
   out_802813086483449947[284] = 0;
   out_802813086483449947[285] = 1;
   out_802813086483449947[286] = 0;
   out_802813086483449947[287] = 0;
   out_802813086483449947[288] = 0;
   out_802813086483449947[289] = 0;
   out_802813086483449947[290] = 0;
   out_802813086483449947[291] = 0;
   out_802813086483449947[292] = 0;
   out_802813086483449947[293] = 0;
   out_802813086483449947[294] = 0;
   out_802813086483449947[295] = 0;
   out_802813086483449947[296] = 0;
   out_802813086483449947[297] = 0;
   out_802813086483449947[298] = 0;
   out_802813086483449947[299] = 0;
   out_802813086483449947[300] = 0;
   out_802813086483449947[301] = 0;
   out_802813086483449947[302] = 0;
   out_802813086483449947[303] = 0;
   out_802813086483449947[304] = 1;
   out_802813086483449947[305] = 0;
   out_802813086483449947[306] = 0;
   out_802813086483449947[307] = 0;
   out_802813086483449947[308] = 0;
   out_802813086483449947[309] = 0;
   out_802813086483449947[310] = 0;
   out_802813086483449947[311] = 0;
   out_802813086483449947[312] = 0;
   out_802813086483449947[313] = 0;
   out_802813086483449947[314] = 0;
   out_802813086483449947[315] = 0;
   out_802813086483449947[316] = 0;
   out_802813086483449947[317] = 0;
   out_802813086483449947[318] = 0;
   out_802813086483449947[319] = 0;
   out_802813086483449947[320] = 0;
   out_802813086483449947[321] = 0;
   out_802813086483449947[322] = 0;
   out_802813086483449947[323] = 1;
}
void h_4(double *state, double *unused, double *out_5095741253750817278) {
   out_5095741253750817278[0] = state[6] + state[9];
   out_5095741253750817278[1] = state[7] + state[10];
   out_5095741253750817278[2] = state[8] + state[11];
}
void H_4(double *state, double *unused, double *out_4022068151760563331) {
   out_4022068151760563331[0] = 0;
   out_4022068151760563331[1] = 0;
   out_4022068151760563331[2] = 0;
   out_4022068151760563331[3] = 0;
   out_4022068151760563331[4] = 0;
   out_4022068151760563331[5] = 0;
   out_4022068151760563331[6] = 1;
   out_4022068151760563331[7] = 0;
   out_4022068151760563331[8] = 0;
   out_4022068151760563331[9] = 1;
   out_4022068151760563331[10] = 0;
   out_4022068151760563331[11] = 0;
   out_4022068151760563331[12] = 0;
   out_4022068151760563331[13] = 0;
   out_4022068151760563331[14] = 0;
   out_4022068151760563331[15] = 0;
   out_4022068151760563331[16] = 0;
   out_4022068151760563331[17] = 0;
   out_4022068151760563331[18] = 0;
   out_4022068151760563331[19] = 0;
   out_4022068151760563331[20] = 0;
   out_4022068151760563331[21] = 0;
   out_4022068151760563331[22] = 0;
   out_4022068151760563331[23] = 0;
   out_4022068151760563331[24] = 0;
   out_4022068151760563331[25] = 1;
   out_4022068151760563331[26] = 0;
   out_4022068151760563331[27] = 0;
   out_4022068151760563331[28] = 1;
   out_4022068151760563331[29] = 0;
   out_4022068151760563331[30] = 0;
   out_4022068151760563331[31] = 0;
   out_4022068151760563331[32] = 0;
   out_4022068151760563331[33] = 0;
   out_4022068151760563331[34] = 0;
   out_4022068151760563331[35] = 0;
   out_4022068151760563331[36] = 0;
   out_4022068151760563331[37] = 0;
   out_4022068151760563331[38] = 0;
   out_4022068151760563331[39] = 0;
   out_4022068151760563331[40] = 0;
   out_4022068151760563331[41] = 0;
   out_4022068151760563331[42] = 0;
   out_4022068151760563331[43] = 0;
   out_4022068151760563331[44] = 1;
   out_4022068151760563331[45] = 0;
   out_4022068151760563331[46] = 0;
   out_4022068151760563331[47] = 1;
   out_4022068151760563331[48] = 0;
   out_4022068151760563331[49] = 0;
   out_4022068151760563331[50] = 0;
   out_4022068151760563331[51] = 0;
   out_4022068151760563331[52] = 0;
   out_4022068151760563331[53] = 0;
}
void h_10(double *state, double *unused, double *out_8269634372328558986) {
   out_8269634372328558986[0] = 9.8100000000000005*sin(state[1]) - state[4]*state[8] + state[5]*state[7] + state[12] + state[15];
   out_8269634372328558986[1] = -9.8100000000000005*sin(state[0])*cos(state[1]) + state[3]*state[8] - state[5]*state[6] + state[13] + state[16];
   out_8269634372328558986[2] = -9.8100000000000005*cos(state[0])*cos(state[1]) - state[3]*state[7] + state[4]*state[6] + state[14] + state[17];
}
void H_10(double *state, double *unused, double *out_4781556368020837190) {
   out_4781556368020837190[0] = 0;
   out_4781556368020837190[1] = 9.8100000000000005*cos(state[1]);
   out_4781556368020837190[2] = 0;
   out_4781556368020837190[3] = 0;
   out_4781556368020837190[4] = -state[8];
   out_4781556368020837190[5] = state[7];
   out_4781556368020837190[6] = 0;
   out_4781556368020837190[7] = state[5];
   out_4781556368020837190[8] = -state[4];
   out_4781556368020837190[9] = 0;
   out_4781556368020837190[10] = 0;
   out_4781556368020837190[11] = 0;
   out_4781556368020837190[12] = 1;
   out_4781556368020837190[13] = 0;
   out_4781556368020837190[14] = 0;
   out_4781556368020837190[15] = 1;
   out_4781556368020837190[16] = 0;
   out_4781556368020837190[17] = 0;
   out_4781556368020837190[18] = -9.8100000000000005*cos(state[0])*cos(state[1]);
   out_4781556368020837190[19] = 9.8100000000000005*sin(state[0])*sin(state[1]);
   out_4781556368020837190[20] = 0;
   out_4781556368020837190[21] = state[8];
   out_4781556368020837190[22] = 0;
   out_4781556368020837190[23] = -state[6];
   out_4781556368020837190[24] = -state[5];
   out_4781556368020837190[25] = 0;
   out_4781556368020837190[26] = state[3];
   out_4781556368020837190[27] = 0;
   out_4781556368020837190[28] = 0;
   out_4781556368020837190[29] = 0;
   out_4781556368020837190[30] = 0;
   out_4781556368020837190[31] = 1;
   out_4781556368020837190[32] = 0;
   out_4781556368020837190[33] = 0;
   out_4781556368020837190[34] = 1;
   out_4781556368020837190[35] = 0;
   out_4781556368020837190[36] = 9.8100000000000005*sin(state[0])*cos(state[1]);
   out_4781556368020837190[37] = 9.8100000000000005*sin(state[1])*cos(state[0]);
   out_4781556368020837190[38] = 0;
   out_4781556368020837190[39] = -state[7];
   out_4781556368020837190[40] = state[6];
   out_4781556368020837190[41] = 0;
   out_4781556368020837190[42] = state[4];
   out_4781556368020837190[43] = -state[3];
   out_4781556368020837190[44] = 0;
   out_4781556368020837190[45] = 0;
   out_4781556368020837190[46] = 0;
   out_4781556368020837190[47] = 0;
   out_4781556368020837190[48] = 0;
   out_4781556368020837190[49] = 0;
   out_4781556368020837190[50] = 1;
   out_4781556368020837190[51] = 0;
   out_4781556368020837190[52] = 0;
   out_4781556368020837190[53] = 1;
}
void h_13(double *state, double *unused, double *out_8743917211913604999) {
   out_8743917211913604999[0] = state[3];
   out_8743917211913604999[1] = state[4];
   out_8743917211913604999[2] = state[5];
}
void H_13(double *state, double *unused, double *out_7855823615063087355) {
   out_7855823615063087355[0] = 0;
   out_7855823615063087355[1] = 0;
   out_7855823615063087355[2] = 0;
   out_7855823615063087355[3] = 1;
   out_7855823615063087355[4] = 0;
   out_7855823615063087355[5] = 0;
   out_7855823615063087355[6] = 0;
   out_7855823615063087355[7] = 0;
   out_7855823615063087355[8] = 0;
   out_7855823615063087355[9] = 0;
   out_7855823615063087355[10] = 0;
   out_7855823615063087355[11] = 0;
   out_7855823615063087355[12] = 0;
   out_7855823615063087355[13] = 0;
   out_7855823615063087355[14] = 0;
   out_7855823615063087355[15] = 0;
   out_7855823615063087355[16] = 0;
   out_7855823615063087355[17] = 0;
   out_7855823615063087355[18] = 0;
   out_7855823615063087355[19] = 0;
   out_7855823615063087355[20] = 0;
   out_7855823615063087355[21] = 0;
   out_7855823615063087355[22] = 1;
   out_7855823615063087355[23] = 0;
   out_7855823615063087355[24] = 0;
   out_7855823615063087355[25] = 0;
   out_7855823615063087355[26] = 0;
   out_7855823615063087355[27] = 0;
   out_7855823615063087355[28] = 0;
   out_7855823615063087355[29] = 0;
   out_7855823615063087355[30] = 0;
   out_7855823615063087355[31] = 0;
   out_7855823615063087355[32] = 0;
   out_7855823615063087355[33] = 0;
   out_7855823615063087355[34] = 0;
   out_7855823615063087355[35] = 0;
   out_7855823615063087355[36] = 0;
   out_7855823615063087355[37] = 0;
   out_7855823615063087355[38] = 0;
   out_7855823615063087355[39] = 0;
   out_7855823615063087355[40] = 0;
   out_7855823615063087355[41] = 1;
   out_7855823615063087355[42] = 0;
   out_7855823615063087355[43] = 0;
   out_7855823615063087355[44] = 0;
   out_7855823615063087355[45] = 0;
   out_7855823615063087355[46] = 0;
   out_7855823615063087355[47] = 0;
   out_7855823615063087355[48] = 0;
   out_7855823615063087355[49] = 0;
   out_7855823615063087355[50] = 0;
   out_7855823615063087355[51] = 0;
   out_7855823615063087355[52] = 0;
   out_7855823615063087355[53] = 0;
}
void h_14(double *state, double *unused, double *out_5698403430880295442) {
   out_5698403430880295442[0] = state[6];
   out_5698403430880295442[1] = state[7];
   out_5698403430880295442[2] = state[8];
}
void H_14(double *state, double *unused, double *out_7104856584055935627) {
   out_7104856584055935627[0] = 0;
   out_7104856584055935627[1] = 0;
   out_7104856584055935627[2] = 0;
   out_7104856584055935627[3] = 0;
   out_7104856584055935627[4] = 0;
   out_7104856584055935627[5] = 0;
   out_7104856584055935627[6] = 1;
   out_7104856584055935627[7] = 0;
   out_7104856584055935627[8] = 0;
   out_7104856584055935627[9] = 0;
   out_7104856584055935627[10] = 0;
   out_7104856584055935627[11] = 0;
   out_7104856584055935627[12] = 0;
   out_7104856584055935627[13] = 0;
   out_7104856584055935627[14] = 0;
   out_7104856584055935627[15] = 0;
   out_7104856584055935627[16] = 0;
   out_7104856584055935627[17] = 0;
   out_7104856584055935627[18] = 0;
   out_7104856584055935627[19] = 0;
   out_7104856584055935627[20] = 0;
   out_7104856584055935627[21] = 0;
   out_7104856584055935627[22] = 0;
   out_7104856584055935627[23] = 0;
   out_7104856584055935627[24] = 0;
   out_7104856584055935627[25] = 1;
   out_7104856584055935627[26] = 0;
   out_7104856584055935627[27] = 0;
   out_7104856584055935627[28] = 0;
   out_7104856584055935627[29] = 0;
   out_7104856584055935627[30] = 0;
   out_7104856584055935627[31] = 0;
   out_7104856584055935627[32] = 0;
   out_7104856584055935627[33] = 0;
   out_7104856584055935627[34] = 0;
   out_7104856584055935627[35] = 0;
   out_7104856584055935627[36] = 0;
   out_7104856584055935627[37] = 0;
   out_7104856584055935627[38] = 0;
   out_7104856584055935627[39] = 0;
   out_7104856584055935627[40] = 0;
   out_7104856584055935627[41] = 0;
   out_7104856584055935627[42] = 0;
   out_7104856584055935627[43] = 0;
   out_7104856584055935627[44] = 1;
   out_7104856584055935627[45] = 0;
   out_7104856584055935627[46] = 0;
   out_7104856584055935627[47] = 0;
   out_7104856584055935627[48] = 0;
   out_7104856584055935627[49] = 0;
   out_7104856584055935627[50] = 0;
   out_7104856584055935627[51] = 0;
   out_7104856584055935627[52] = 0;
   out_7104856584055935627[53] = 0;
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
void pose_err_fun(double *nom_x, double *delta_x, double *out_5760325400714360887) {
  err_fun(nom_x, delta_x, out_5760325400714360887);
}
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_6140023061651157150) {
  inv_err_fun(nom_x, true_x, out_6140023061651157150);
}
void pose_H_mod_fun(double *state, double *out_9174586536799644066) {
  H_mod_fun(state, out_9174586536799644066);
}
void pose_f_fun(double *state, double dt, double *out_3822537418970230960) {
  f_fun(state,  dt, out_3822537418970230960);
}
void pose_F_fun(double *state, double dt, double *out_802813086483449947) {
  F_fun(state,  dt, out_802813086483449947);
}
void pose_h_4(double *state, double *unused, double *out_5095741253750817278) {
  h_4(state, unused, out_5095741253750817278);
}
void pose_H_4(double *state, double *unused, double *out_4022068151760563331) {
  H_4(state, unused, out_4022068151760563331);
}
void pose_h_10(double *state, double *unused, double *out_8269634372328558986) {
  h_10(state, unused, out_8269634372328558986);
}
void pose_H_10(double *state, double *unused, double *out_4781556368020837190) {
  H_10(state, unused, out_4781556368020837190);
}
void pose_h_13(double *state, double *unused, double *out_8743917211913604999) {
  h_13(state, unused, out_8743917211913604999);
}
void pose_H_13(double *state, double *unused, double *out_7855823615063087355) {
  H_13(state, unused, out_7855823615063087355);
}
void pose_h_14(double *state, double *unused, double *out_5698403430880295442) {
  h_14(state, unused, out_5698403430880295442);
}
void pose_H_14(double *state, double *unused, double *out_7104856584055935627) {
  H_14(state, unused, out_7104856584055935627);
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
