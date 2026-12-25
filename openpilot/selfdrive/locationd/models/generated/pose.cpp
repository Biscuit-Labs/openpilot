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
void err_fun(double *nom_x, double *delta_x, double *out_472421696317469532) {
   out_472421696317469532[0] = delta_x[0] + nom_x[0];
   out_472421696317469532[1] = delta_x[1] + nom_x[1];
   out_472421696317469532[2] = delta_x[2] + nom_x[2];
   out_472421696317469532[3] = delta_x[3] + nom_x[3];
   out_472421696317469532[4] = delta_x[4] + nom_x[4];
   out_472421696317469532[5] = delta_x[5] + nom_x[5];
   out_472421696317469532[6] = delta_x[6] + nom_x[6];
   out_472421696317469532[7] = delta_x[7] + nom_x[7];
   out_472421696317469532[8] = delta_x[8] + nom_x[8];
   out_472421696317469532[9] = delta_x[9] + nom_x[9];
   out_472421696317469532[10] = delta_x[10] + nom_x[10];
   out_472421696317469532[11] = delta_x[11] + nom_x[11];
   out_472421696317469532[12] = delta_x[12] + nom_x[12];
   out_472421696317469532[13] = delta_x[13] + nom_x[13];
   out_472421696317469532[14] = delta_x[14] + nom_x[14];
   out_472421696317469532[15] = delta_x[15] + nom_x[15];
   out_472421696317469532[16] = delta_x[16] + nom_x[16];
   out_472421696317469532[17] = delta_x[17] + nom_x[17];
}
void inv_err_fun(double *nom_x, double *true_x, double *out_3769963871936104850) {
   out_3769963871936104850[0] = -nom_x[0] + true_x[0];
   out_3769963871936104850[1] = -nom_x[1] + true_x[1];
   out_3769963871936104850[2] = -nom_x[2] + true_x[2];
   out_3769963871936104850[3] = -nom_x[3] + true_x[3];
   out_3769963871936104850[4] = -nom_x[4] + true_x[4];
   out_3769963871936104850[5] = -nom_x[5] + true_x[5];
   out_3769963871936104850[6] = -nom_x[6] + true_x[6];
   out_3769963871936104850[7] = -nom_x[7] + true_x[7];
   out_3769963871936104850[8] = -nom_x[8] + true_x[8];
   out_3769963871936104850[9] = -nom_x[9] + true_x[9];
   out_3769963871936104850[10] = -nom_x[10] + true_x[10];
   out_3769963871936104850[11] = -nom_x[11] + true_x[11];
   out_3769963871936104850[12] = -nom_x[12] + true_x[12];
   out_3769963871936104850[13] = -nom_x[13] + true_x[13];
   out_3769963871936104850[14] = -nom_x[14] + true_x[14];
   out_3769963871936104850[15] = -nom_x[15] + true_x[15];
   out_3769963871936104850[16] = -nom_x[16] + true_x[16];
   out_3769963871936104850[17] = -nom_x[17] + true_x[17];
}
void H_mod_fun(double *state, double *out_425372833815736684) {
   out_425372833815736684[0] = 1.0;
   out_425372833815736684[1] = 0.0;
   out_425372833815736684[2] = 0.0;
   out_425372833815736684[3] = 0.0;
   out_425372833815736684[4] = 0.0;
   out_425372833815736684[5] = 0.0;
   out_425372833815736684[6] = 0.0;
   out_425372833815736684[7] = 0.0;
   out_425372833815736684[8] = 0.0;
   out_425372833815736684[9] = 0.0;
   out_425372833815736684[10] = 0.0;
   out_425372833815736684[11] = 0.0;
   out_425372833815736684[12] = 0.0;
   out_425372833815736684[13] = 0.0;
   out_425372833815736684[14] = 0.0;
   out_425372833815736684[15] = 0.0;
   out_425372833815736684[16] = 0.0;
   out_425372833815736684[17] = 0.0;
   out_425372833815736684[18] = 0.0;
   out_425372833815736684[19] = 1.0;
   out_425372833815736684[20] = 0.0;
   out_425372833815736684[21] = 0.0;
   out_425372833815736684[22] = 0.0;
   out_425372833815736684[23] = 0.0;
   out_425372833815736684[24] = 0.0;
   out_425372833815736684[25] = 0.0;
   out_425372833815736684[26] = 0.0;
   out_425372833815736684[27] = 0.0;
   out_425372833815736684[28] = 0.0;
   out_425372833815736684[29] = 0.0;
   out_425372833815736684[30] = 0.0;
   out_425372833815736684[31] = 0.0;
   out_425372833815736684[32] = 0.0;
   out_425372833815736684[33] = 0.0;
   out_425372833815736684[34] = 0.0;
   out_425372833815736684[35] = 0.0;
   out_425372833815736684[36] = 0.0;
   out_425372833815736684[37] = 0.0;
   out_425372833815736684[38] = 1.0;
   out_425372833815736684[39] = 0.0;
   out_425372833815736684[40] = 0.0;
   out_425372833815736684[41] = 0.0;
   out_425372833815736684[42] = 0.0;
   out_425372833815736684[43] = 0.0;
   out_425372833815736684[44] = 0.0;
   out_425372833815736684[45] = 0.0;
   out_425372833815736684[46] = 0.0;
   out_425372833815736684[47] = 0.0;
   out_425372833815736684[48] = 0.0;
   out_425372833815736684[49] = 0.0;
   out_425372833815736684[50] = 0.0;
   out_425372833815736684[51] = 0.0;
   out_425372833815736684[52] = 0.0;
   out_425372833815736684[53] = 0.0;
   out_425372833815736684[54] = 0.0;
   out_425372833815736684[55] = 0.0;
   out_425372833815736684[56] = 0.0;
   out_425372833815736684[57] = 1.0;
   out_425372833815736684[58] = 0.0;
   out_425372833815736684[59] = 0.0;
   out_425372833815736684[60] = 0.0;
   out_425372833815736684[61] = 0.0;
   out_425372833815736684[62] = 0.0;
   out_425372833815736684[63] = 0.0;
   out_425372833815736684[64] = 0.0;
   out_425372833815736684[65] = 0.0;
   out_425372833815736684[66] = 0.0;
   out_425372833815736684[67] = 0.0;
   out_425372833815736684[68] = 0.0;
   out_425372833815736684[69] = 0.0;
   out_425372833815736684[70] = 0.0;
   out_425372833815736684[71] = 0.0;
   out_425372833815736684[72] = 0.0;
   out_425372833815736684[73] = 0.0;
   out_425372833815736684[74] = 0.0;
   out_425372833815736684[75] = 0.0;
   out_425372833815736684[76] = 1.0;
   out_425372833815736684[77] = 0.0;
   out_425372833815736684[78] = 0.0;
   out_425372833815736684[79] = 0.0;
   out_425372833815736684[80] = 0.0;
   out_425372833815736684[81] = 0.0;
   out_425372833815736684[82] = 0.0;
   out_425372833815736684[83] = 0.0;
   out_425372833815736684[84] = 0.0;
   out_425372833815736684[85] = 0.0;
   out_425372833815736684[86] = 0.0;
   out_425372833815736684[87] = 0.0;
   out_425372833815736684[88] = 0.0;
   out_425372833815736684[89] = 0.0;
   out_425372833815736684[90] = 0.0;
   out_425372833815736684[91] = 0.0;
   out_425372833815736684[92] = 0.0;
   out_425372833815736684[93] = 0.0;
   out_425372833815736684[94] = 0.0;
   out_425372833815736684[95] = 1.0;
   out_425372833815736684[96] = 0.0;
   out_425372833815736684[97] = 0.0;
   out_425372833815736684[98] = 0.0;
   out_425372833815736684[99] = 0.0;
   out_425372833815736684[100] = 0.0;
   out_425372833815736684[101] = 0.0;
   out_425372833815736684[102] = 0.0;
   out_425372833815736684[103] = 0.0;
   out_425372833815736684[104] = 0.0;
   out_425372833815736684[105] = 0.0;
   out_425372833815736684[106] = 0.0;
   out_425372833815736684[107] = 0.0;
   out_425372833815736684[108] = 0.0;
   out_425372833815736684[109] = 0.0;
   out_425372833815736684[110] = 0.0;
   out_425372833815736684[111] = 0.0;
   out_425372833815736684[112] = 0.0;
   out_425372833815736684[113] = 0.0;
   out_425372833815736684[114] = 1.0;
   out_425372833815736684[115] = 0.0;
   out_425372833815736684[116] = 0.0;
   out_425372833815736684[117] = 0.0;
   out_425372833815736684[118] = 0.0;
   out_425372833815736684[119] = 0.0;
   out_425372833815736684[120] = 0.0;
   out_425372833815736684[121] = 0.0;
   out_425372833815736684[122] = 0.0;
   out_425372833815736684[123] = 0.0;
   out_425372833815736684[124] = 0.0;
   out_425372833815736684[125] = 0.0;
   out_425372833815736684[126] = 0.0;
   out_425372833815736684[127] = 0.0;
   out_425372833815736684[128] = 0.0;
   out_425372833815736684[129] = 0.0;
   out_425372833815736684[130] = 0.0;
   out_425372833815736684[131] = 0.0;
   out_425372833815736684[132] = 0.0;
   out_425372833815736684[133] = 1.0;
   out_425372833815736684[134] = 0.0;
   out_425372833815736684[135] = 0.0;
   out_425372833815736684[136] = 0.0;
   out_425372833815736684[137] = 0.0;
   out_425372833815736684[138] = 0.0;
   out_425372833815736684[139] = 0.0;
   out_425372833815736684[140] = 0.0;
   out_425372833815736684[141] = 0.0;
   out_425372833815736684[142] = 0.0;
   out_425372833815736684[143] = 0.0;
   out_425372833815736684[144] = 0.0;
   out_425372833815736684[145] = 0.0;
   out_425372833815736684[146] = 0.0;
   out_425372833815736684[147] = 0.0;
   out_425372833815736684[148] = 0.0;
   out_425372833815736684[149] = 0.0;
   out_425372833815736684[150] = 0.0;
   out_425372833815736684[151] = 0.0;
   out_425372833815736684[152] = 1.0;
   out_425372833815736684[153] = 0.0;
   out_425372833815736684[154] = 0.0;
   out_425372833815736684[155] = 0.0;
   out_425372833815736684[156] = 0.0;
   out_425372833815736684[157] = 0.0;
   out_425372833815736684[158] = 0.0;
   out_425372833815736684[159] = 0.0;
   out_425372833815736684[160] = 0.0;
   out_425372833815736684[161] = 0.0;
   out_425372833815736684[162] = 0.0;
   out_425372833815736684[163] = 0.0;
   out_425372833815736684[164] = 0.0;
   out_425372833815736684[165] = 0.0;
   out_425372833815736684[166] = 0.0;
   out_425372833815736684[167] = 0.0;
   out_425372833815736684[168] = 0.0;
   out_425372833815736684[169] = 0.0;
   out_425372833815736684[170] = 0.0;
   out_425372833815736684[171] = 1.0;
   out_425372833815736684[172] = 0.0;
   out_425372833815736684[173] = 0.0;
   out_425372833815736684[174] = 0.0;
   out_425372833815736684[175] = 0.0;
   out_425372833815736684[176] = 0.0;
   out_425372833815736684[177] = 0.0;
   out_425372833815736684[178] = 0.0;
   out_425372833815736684[179] = 0.0;
   out_425372833815736684[180] = 0.0;
   out_425372833815736684[181] = 0.0;
   out_425372833815736684[182] = 0.0;
   out_425372833815736684[183] = 0.0;
   out_425372833815736684[184] = 0.0;
   out_425372833815736684[185] = 0.0;
   out_425372833815736684[186] = 0.0;
   out_425372833815736684[187] = 0.0;
   out_425372833815736684[188] = 0.0;
   out_425372833815736684[189] = 0.0;
   out_425372833815736684[190] = 1.0;
   out_425372833815736684[191] = 0.0;
   out_425372833815736684[192] = 0.0;
   out_425372833815736684[193] = 0.0;
   out_425372833815736684[194] = 0.0;
   out_425372833815736684[195] = 0.0;
   out_425372833815736684[196] = 0.0;
   out_425372833815736684[197] = 0.0;
   out_425372833815736684[198] = 0.0;
   out_425372833815736684[199] = 0.0;
   out_425372833815736684[200] = 0.0;
   out_425372833815736684[201] = 0.0;
   out_425372833815736684[202] = 0.0;
   out_425372833815736684[203] = 0.0;
   out_425372833815736684[204] = 0.0;
   out_425372833815736684[205] = 0.0;
   out_425372833815736684[206] = 0.0;
   out_425372833815736684[207] = 0.0;
   out_425372833815736684[208] = 0.0;
   out_425372833815736684[209] = 1.0;
   out_425372833815736684[210] = 0.0;
   out_425372833815736684[211] = 0.0;
   out_425372833815736684[212] = 0.0;
   out_425372833815736684[213] = 0.0;
   out_425372833815736684[214] = 0.0;
   out_425372833815736684[215] = 0.0;
   out_425372833815736684[216] = 0.0;
   out_425372833815736684[217] = 0.0;
   out_425372833815736684[218] = 0.0;
   out_425372833815736684[219] = 0.0;
   out_425372833815736684[220] = 0.0;
   out_425372833815736684[221] = 0.0;
   out_425372833815736684[222] = 0.0;
   out_425372833815736684[223] = 0.0;
   out_425372833815736684[224] = 0.0;
   out_425372833815736684[225] = 0.0;
   out_425372833815736684[226] = 0.0;
   out_425372833815736684[227] = 0.0;
   out_425372833815736684[228] = 1.0;
   out_425372833815736684[229] = 0.0;
   out_425372833815736684[230] = 0.0;
   out_425372833815736684[231] = 0.0;
   out_425372833815736684[232] = 0.0;
   out_425372833815736684[233] = 0.0;
   out_425372833815736684[234] = 0.0;
   out_425372833815736684[235] = 0.0;
   out_425372833815736684[236] = 0.0;
   out_425372833815736684[237] = 0.0;
   out_425372833815736684[238] = 0.0;
   out_425372833815736684[239] = 0.0;
   out_425372833815736684[240] = 0.0;
   out_425372833815736684[241] = 0.0;
   out_425372833815736684[242] = 0.0;
   out_425372833815736684[243] = 0.0;
   out_425372833815736684[244] = 0.0;
   out_425372833815736684[245] = 0.0;
   out_425372833815736684[246] = 0.0;
   out_425372833815736684[247] = 1.0;
   out_425372833815736684[248] = 0.0;
   out_425372833815736684[249] = 0.0;
   out_425372833815736684[250] = 0.0;
   out_425372833815736684[251] = 0.0;
   out_425372833815736684[252] = 0.0;
   out_425372833815736684[253] = 0.0;
   out_425372833815736684[254] = 0.0;
   out_425372833815736684[255] = 0.0;
   out_425372833815736684[256] = 0.0;
   out_425372833815736684[257] = 0.0;
   out_425372833815736684[258] = 0.0;
   out_425372833815736684[259] = 0.0;
   out_425372833815736684[260] = 0.0;
   out_425372833815736684[261] = 0.0;
   out_425372833815736684[262] = 0.0;
   out_425372833815736684[263] = 0.0;
   out_425372833815736684[264] = 0.0;
   out_425372833815736684[265] = 0.0;
   out_425372833815736684[266] = 1.0;
   out_425372833815736684[267] = 0.0;
   out_425372833815736684[268] = 0.0;
   out_425372833815736684[269] = 0.0;
   out_425372833815736684[270] = 0.0;
   out_425372833815736684[271] = 0.0;
   out_425372833815736684[272] = 0.0;
   out_425372833815736684[273] = 0.0;
   out_425372833815736684[274] = 0.0;
   out_425372833815736684[275] = 0.0;
   out_425372833815736684[276] = 0.0;
   out_425372833815736684[277] = 0.0;
   out_425372833815736684[278] = 0.0;
   out_425372833815736684[279] = 0.0;
   out_425372833815736684[280] = 0.0;
   out_425372833815736684[281] = 0.0;
   out_425372833815736684[282] = 0.0;
   out_425372833815736684[283] = 0.0;
   out_425372833815736684[284] = 0.0;
   out_425372833815736684[285] = 1.0;
   out_425372833815736684[286] = 0.0;
   out_425372833815736684[287] = 0.0;
   out_425372833815736684[288] = 0.0;
   out_425372833815736684[289] = 0.0;
   out_425372833815736684[290] = 0.0;
   out_425372833815736684[291] = 0.0;
   out_425372833815736684[292] = 0.0;
   out_425372833815736684[293] = 0.0;
   out_425372833815736684[294] = 0.0;
   out_425372833815736684[295] = 0.0;
   out_425372833815736684[296] = 0.0;
   out_425372833815736684[297] = 0.0;
   out_425372833815736684[298] = 0.0;
   out_425372833815736684[299] = 0.0;
   out_425372833815736684[300] = 0.0;
   out_425372833815736684[301] = 0.0;
   out_425372833815736684[302] = 0.0;
   out_425372833815736684[303] = 0.0;
   out_425372833815736684[304] = 1.0;
   out_425372833815736684[305] = 0.0;
   out_425372833815736684[306] = 0.0;
   out_425372833815736684[307] = 0.0;
   out_425372833815736684[308] = 0.0;
   out_425372833815736684[309] = 0.0;
   out_425372833815736684[310] = 0.0;
   out_425372833815736684[311] = 0.0;
   out_425372833815736684[312] = 0.0;
   out_425372833815736684[313] = 0.0;
   out_425372833815736684[314] = 0.0;
   out_425372833815736684[315] = 0.0;
   out_425372833815736684[316] = 0.0;
   out_425372833815736684[317] = 0.0;
   out_425372833815736684[318] = 0.0;
   out_425372833815736684[319] = 0.0;
   out_425372833815736684[320] = 0.0;
   out_425372833815736684[321] = 0.0;
   out_425372833815736684[322] = 0.0;
   out_425372833815736684[323] = 1.0;
}
void f_fun(double *state, double dt, double *out_2657295204137997512) {
   out_2657295204137997512[0] = atan2((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), -(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]));
   out_2657295204137997512[1] = asin(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]));
   out_2657295204137997512[2] = atan2(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), -(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]));
   out_2657295204137997512[3] = dt*state[12] + state[3];
   out_2657295204137997512[4] = dt*state[13] + state[4];
   out_2657295204137997512[5] = dt*state[14] + state[5];
   out_2657295204137997512[6] = state[6];
   out_2657295204137997512[7] = state[7];
   out_2657295204137997512[8] = state[8];
   out_2657295204137997512[9] = state[9];
   out_2657295204137997512[10] = state[10];
   out_2657295204137997512[11] = state[11];
   out_2657295204137997512[12] = state[12];
   out_2657295204137997512[13] = state[13];
   out_2657295204137997512[14] = state[14];
   out_2657295204137997512[15] = state[15];
   out_2657295204137997512[16] = state[16];
   out_2657295204137997512[17] = state[17];
}
void F_fun(double *state, double dt, double *out_2527122498427296082) {
   out_2527122498427296082[0] = ((-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*cos(state[0])*cos(state[1]) - sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*cos(state[0])*cos(state[1]) - sin(dt*state[6])*sin(state[0])*cos(dt*state[7])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_2527122498427296082[1] = ((-sin(dt*state[6])*sin(dt*state[8]) - sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*cos(state[1]) - (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*sin(state[1]) - sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(state[0]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*sin(state[1]) + (-sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) + sin(dt*state[8])*cos(dt*state[6]))*cos(state[1]) - sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(state[0]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_2527122498427296082[2] = 0;
   out_2527122498427296082[3] = 0;
   out_2527122498427296082[4] = 0;
   out_2527122498427296082[5] = 0;
   out_2527122498427296082[6] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(dt*cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) - dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_2527122498427296082[7] = (-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[6])*sin(dt*state[7])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[6])*sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) - dt*sin(dt*state[6])*sin(state[1])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + (-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))*(-dt*sin(dt*state[7])*cos(dt*state[6])*cos(state[0])*cos(state[1]) + dt*sin(dt*state[8])*sin(state[0])*cos(dt*state[6])*cos(dt*state[7])*cos(state[1]) - dt*sin(state[1])*cos(dt*state[6])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_2527122498427296082[8] = ((dt*sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + dt*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (dt*sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]))*(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2)) + ((dt*sin(dt*state[6])*sin(dt*state[8]) + dt*sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (-dt*sin(dt*state[6])*cos(dt*state[8]) + dt*sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]))*(-(sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) + (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) - sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/(pow(-(sin(dt*state[6])*sin(dt*state[8]) + sin(dt*state[7])*cos(dt*state[6])*cos(dt*state[8]))*sin(state[1]) + (-sin(dt*state[6])*cos(dt*state[8]) + sin(dt*state[7])*sin(dt*state[8])*cos(dt*state[6]))*sin(state[0])*cos(state[1]) + cos(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2) + pow((sin(dt*state[6])*sin(dt*state[7])*sin(dt*state[8]) + cos(dt*state[6])*cos(dt*state[8]))*sin(state[0])*cos(state[1]) - (sin(dt*state[6])*sin(dt*state[7])*cos(dt*state[8]) - sin(dt*state[8])*cos(dt*state[6]))*sin(state[1]) + sin(dt*state[6])*cos(dt*state[7])*cos(state[0])*cos(state[1]), 2));
   out_2527122498427296082[9] = 0;
   out_2527122498427296082[10] = 0;
   out_2527122498427296082[11] = 0;
   out_2527122498427296082[12] = 0;
   out_2527122498427296082[13] = 0;
   out_2527122498427296082[14] = 0;
   out_2527122498427296082[15] = 0;
   out_2527122498427296082[16] = 0;
   out_2527122498427296082[17] = 0;
   out_2527122498427296082[18] = (-sin(dt*state[7])*sin(state[0])*cos(state[1]) - sin(dt*state[8])*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_2527122498427296082[19] = (-sin(dt*state[7])*sin(state[1])*cos(state[0]) + sin(dt*state[8])*sin(state[0])*sin(state[1])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_2527122498427296082[20] = 0;
   out_2527122498427296082[21] = 0;
   out_2527122498427296082[22] = 0;
   out_2527122498427296082[23] = 0;
   out_2527122498427296082[24] = 0;
   out_2527122498427296082[25] = (dt*sin(dt*state[7])*sin(dt*state[8])*sin(state[0])*cos(state[1]) - dt*sin(dt*state[7])*sin(state[1])*cos(dt*state[8]) + dt*cos(dt*state[7])*cos(state[0])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_2527122498427296082[26] = (-dt*sin(dt*state[8])*sin(state[1])*cos(dt*state[7]) - dt*sin(state[0])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/sqrt(1 - pow(sin(dt*state[7])*cos(state[0])*cos(state[1]) - sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1]) + sin(state[1])*cos(dt*state[7])*cos(dt*state[8]), 2));
   out_2527122498427296082[27] = 0;
   out_2527122498427296082[28] = 0;
   out_2527122498427296082[29] = 0;
   out_2527122498427296082[30] = 0;
   out_2527122498427296082[31] = 0;
   out_2527122498427296082[32] = 0;
   out_2527122498427296082[33] = 0;
   out_2527122498427296082[34] = 0;
   out_2527122498427296082[35] = 0;
   out_2527122498427296082[36] = ((sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_2527122498427296082[37] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-sin(dt*state[7])*sin(state[2])*cos(state[0])*cos(state[1]) + sin(dt*state[8])*sin(state[0])*sin(state[2])*cos(dt*state[7])*cos(state[1]) - sin(state[1])*sin(state[2])*cos(dt*state[7])*cos(dt*state[8]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(-sin(dt*state[7])*cos(state[0])*cos(state[1])*cos(state[2]) + sin(dt*state[8])*sin(state[0])*cos(dt*state[7])*cos(state[1])*cos(state[2]) - sin(state[1])*cos(dt*state[7])*cos(dt*state[8])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_2527122498427296082[38] = ((-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (-sin(state[0])*sin(state[1])*sin(state[2]) - cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_2527122498427296082[39] = 0;
   out_2527122498427296082[40] = 0;
   out_2527122498427296082[41] = 0;
   out_2527122498427296082[42] = 0;
   out_2527122498427296082[43] = (-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))*(dt*(sin(state[0])*cos(state[2]) - sin(state[1])*sin(state[2])*cos(state[0]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*sin(state[2])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + ((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))*(dt*(-sin(state[0])*sin(state[2]) - sin(state[1])*cos(state[0])*cos(state[2]))*cos(dt*state[7]) - dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[7])*sin(dt*state[8]) - dt*sin(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_2527122498427296082[44] = (dt*(sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*sin(state[2])*cos(dt*state[7])*cos(state[1]))*(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2)) + (dt*(sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*cos(dt*state[7])*cos(dt*state[8]) - dt*sin(dt*state[8])*cos(dt*state[7])*cos(state[1])*cos(state[2]))*((-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) - (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) - sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]))/(pow(-(sin(state[0])*sin(state[2]) + sin(state[1])*cos(state[0])*cos(state[2]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*cos(state[2]) - sin(state[2])*cos(state[0]))*sin(dt*state[8])*cos(dt*state[7]) + cos(dt*state[7])*cos(dt*state[8])*cos(state[1])*cos(state[2]), 2) + pow(-(-sin(state[0])*cos(state[2]) + sin(state[1])*sin(state[2])*cos(state[0]))*sin(dt*state[7]) + (sin(state[0])*sin(state[1])*sin(state[2]) + cos(state[0])*cos(state[2]))*sin(dt*state[8])*cos(dt*state[7]) + sin(state[2])*cos(dt*state[7])*cos(dt*state[8])*cos(state[1]), 2));
   out_2527122498427296082[45] = 0;
   out_2527122498427296082[46] = 0;
   out_2527122498427296082[47] = 0;
   out_2527122498427296082[48] = 0;
   out_2527122498427296082[49] = 0;
   out_2527122498427296082[50] = 0;
   out_2527122498427296082[51] = 0;
   out_2527122498427296082[52] = 0;
   out_2527122498427296082[53] = 0;
   out_2527122498427296082[54] = 0;
   out_2527122498427296082[55] = 0;
   out_2527122498427296082[56] = 0;
   out_2527122498427296082[57] = 1;
   out_2527122498427296082[58] = 0;
   out_2527122498427296082[59] = 0;
   out_2527122498427296082[60] = 0;
   out_2527122498427296082[61] = 0;
   out_2527122498427296082[62] = 0;
   out_2527122498427296082[63] = 0;
   out_2527122498427296082[64] = 0;
   out_2527122498427296082[65] = 0;
   out_2527122498427296082[66] = dt;
   out_2527122498427296082[67] = 0;
   out_2527122498427296082[68] = 0;
   out_2527122498427296082[69] = 0;
   out_2527122498427296082[70] = 0;
   out_2527122498427296082[71] = 0;
   out_2527122498427296082[72] = 0;
   out_2527122498427296082[73] = 0;
   out_2527122498427296082[74] = 0;
   out_2527122498427296082[75] = 0;
   out_2527122498427296082[76] = 1;
   out_2527122498427296082[77] = 0;
   out_2527122498427296082[78] = 0;
   out_2527122498427296082[79] = 0;
   out_2527122498427296082[80] = 0;
   out_2527122498427296082[81] = 0;
   out_2527122498427296082[82] = 0;
   out_2527122498427296082[83] = 0;
   out_2527122498427296082[84] = 0;
   out_2527122498427296082[85] = dt;
   out_2527122498427296082[86] = 0;
   out_2527122498427296082[87] = 0;
   out_2527122498427296082[88] = 0;
   out_2527122498427296082[89] = 0;
   out_2527122498427296082[90] = 0;
   out_2527122498427296082[91] = 0;
   out_2527122498427296082[92] = 0;
   out_2527122498427296082[93] = 0;
   out_2527122498427296082[94] = 0;
   out_2527122498427296082[95] = 1;
   out_2527122498427296082[96] = 0;
   out_2527122498427296082[97] = 0;
   out_2527122498427296082[98] = 0;
   out_2527122498427296082[99] = 0;
   out_2527122498427296082[100] = 0;
   out_2527122498427296082[101] = 0;
   out_2527122498427296082[102] = 0;
   out_2527122498427296082[103] = 0;
   out_2527122498427296082[104] = dt;
   out_2527122498427296082[105] = 0;
   out_2527122498427296082[106] = 0;
   out_2527122498427296082[107] = 0;
   out_2527122498427296082[108] = 0;
   out_2527122498427296082[109] = 0;
   out_2527122498427296082[110] = 0;
   out_2527122498427296082[111] = 0;
   out_2527122498427296082[112] = 0;
   out_2527122498427296082[113] = 0;
   out_2527122498427296082[114] = 1;
   out_2527122498427296082[115] = 0;
   out_2527122498427296082[116] = 0;
   out_2527122498427296082[117] = 0;
   out_2527122498427296082[118] = 0;
   out_2527122498427296082[119] = 0;
   out_2527122498427296082[120] = 0;
   out_2527122498427296082[121] = 0;
   out_2527122498427296082[122] = 0;
   out_2527122498427296082[123] = 0;
   out_2527122498427296082[124] = 0;
   out_2527122498427296082[125] = 0;
   out_2527122498427296082[126] = 0;
   out_2527122498427296082[127] = 0;
   out_2527122498427296082[128] = 0;
   out_2527122498427296082[129] = 0;
   out_2527122498427296082[130] = 0;
   out_2527122498427296082[131] = 0;
   out_2527122498427296082[132] = 0;
   out_2527122498427296082[133] = 1;
   out_2527122498427296082[134] = 0;
   out_2527122498427296082[135] = 0;
   out_2527122498427296082[136] = 0;
   out_2527122498427296082[137] = 0;
   out_2527122498427296082[138] = 0;
   out_2527122498427296082[139] = 0;
   out_2527122498427296082[140] = 0;
   out_2527122498427296082[141] = 0;
   out_2527122498427296082[142] = 0;
   out_2527122498427296082[143] = 0;
   out_2527122498427296082[144] = 0;
   out_2527122498427296082[145] = 0;
   out_2527122498427296082[146] = 0;
   out_2527122498427296082[147] = 0;
   out_2527122498427296082[148] = 0;
   out_2527122498427296082[149] = 0;
   out_2527122498427296082[150] = 0;
   out_2527122498427296082[151] = 0;
   out_2527122498427296082[152] = 1;
   out_2527122498427296082[153] = 0;
   out_2527122498427296082[154] = 0;
   out_2527122498427296082[155] = 0;
   out_2527122498427296082[156] = 0;
   out_2527122498427296082[157] = 0;
   out_2527122498427296082[158] = 0;
   out_2527122498427296082[159] = 0;
   out_2527122498427296082[160] = 0;
   out_2527122498427296082[161] = 0;
   out_2527122498427296082[162] = 0;
   out_2527122498427296082[163] = 0;
   out_2527122498427296082[164] = 0;
   out_2527122498427296082[165] = 0;
   out_2527122498427296082[166] = 0;
   out_2527122498427296082[167] = 0;
   out_2527122498427296082[168] = 0;
   out_2527122498427296082[169] = 0;
   out_2527122498427296082[170] = 0;
   out_2527122498427296082[171] = 1;
   out_2527122498427296082[172] = 0;
   out_2527122498427296082[173] = 0;
   out_2527122498427296082[174] = 0;
   out_2527122498427296082[175] = 0;
   out_2527122498427296082[176] = 0;
   out_2527122498427296082[177] = 0;
   out_2527122498427296082[178] = 0;
   out_2527122498427296082[179] = 0;
   out_2527122498427296082[180] = 0;
   out_2527122498427296082[181] = 0;
   out_2527122498427296082[182] = 0;
   out_2527122498427296082[183] = 0;
   out_2527122498427296082[184] = 0;
   out_2527122498427296082[185] = 0;
   out_2527122498427296082[186] = 0;
   out_2527122498427296082[187] = 0;
   out_2527122498427296082[188] = 0;
   out_2527122498427296082[189] = 0;
   out_2527122498427296082[190] = 1;
   out_2527122498427296082[191] = 0;
   out_2527122498427296082[192] = 0;
   out_2527122498427296082[193] = 0;
   out_2527122498427296082[194] = 0;
   out_2527122498427296082[195] = 0;
   out_2527122498427296082[196] = 0;
   out_2527122498427296082[197] = 0;
   out_2527122498427296082[198] = 0;
   out_2527122498427296082[199] = 0;
   out_2527122498427296082[200] = 0;
   out_2527122498427296082[201] = 0;
   out_2527122498427296082[202] = 0;
   out_2527122498427296082[203] = 0;
   out_2527122498427296082[204] = 0;
   out_2527122498427296082[205] = 0;
   out_2527122498427296082[206] = 0;
   out_2527122498427296082[207] = 0;
   out_2527122498427296082[208] = 0;
   out_2527122498427296082[209] = 1;
   out_2527122498427296082[210] = 0;
   out_2527122498427296082[211] = 0;
   out_2527122498427296082[212] = 0;
   out_2527122498427296082[213] = 0;
   out_2527122498427296082[214] = 0;
   out_2527122498427296082[215] = 0;
   out_2527122498427296082[216] = 0;
   out_2527122498427296082[217] = 0;
   out_2527122498427296082[218] = 0;
   out_2527122498427296082[219] = 0;
   out_2527122498427296082[220] = 0;
   out_2527122498427296082[221] = 0;
   out_2527122498427296082[222] = 0;
   out_2527122498427296082[223] = 0;
   out_2527122498427296082[224] = 0;
   out_2527122498427296082[225] = 0;
   out_2527122498427296082[226] = 0;
   out_2527122498427296082[227] = 0;
   out_2527122498427296082[228] = 1;
   out_2527122498427296082[229] = 0;
   out_2527122498427296082[230] = 0;
   out_2527122498427296082[231] = 0;
   out_2527122498427296082[232] = 0;
   out_2527122498427296082[233] = 0;
   out_2527122498427296082[234] = 0;
   out_2527122498427296082[235] = 0;
   out_2527122498427296082[236] = 0;
   out_2527122498427296082[237] = 0;
   out_2527122498427296082[238] = 0;
   out_2527122498427296082[239] = 0;
   out_2527122498427296082[240] = 0;
   out_2527122498427296082[241] = 0;
   out_2527122498427296082[242] = 0;
   out_2527122498427296082[243] = 0;
   out_2527122498427296082[244] = 0;
   out_2527122498427296082[245] = 0;
   out_2527122498427296082[246] = 0;
   out_2527122498427296082[247] = 1;
   out_2527122498427296082[248] = 0;
   out_2527122498427296082[249] = 0;
   out_2527122498427296082[250] = 0;
   out_2527122498427296082[251] = 0;
   out_2527122498427296082[252] = 0;
   out_2527122498427296082[253] = 0;
   out_2527122498427296082[254] = 0;
   out_2527122498427296082[255] = 0;
   out_2527122498427296082[256] = 0;
   out_2527122498427296082[257] = 0;
   out_2527122498427296082[258] = 0;
   out_2527122498427296082[259] = 0;
   out_2527122498427296082[260] = 0;
   out_2527122498427296082[261] = 0;
   out_2527122498427296082[262] = 0;
   out_2527122498427296082[263] = 0;
   out_2527122498427296082[264] = 0;
   out_2527122498427296082[265] = 0;
   out_2527122498427296082[266] = 1;
   out_2527122498427296082[267] = 0;
   out_2527122498427296082[268] = 0;
   out_2527122498427296082[269] = 0;
   out_2527122498427296082[270] = 0;
   out_2527122498427296082[271] = 0;
   out_2527122498427296082[272] = 0;
   out_2527122498427296082[273] = 0;
   out_2527122498427296082[274] = 0;
   out_2527122498427296082[275] = 0;
   out_2527122498427296082[276] = 0;
   out_2527122498427296082[277] = 0;
   out_2527122498427296082[278] = 0;
   out_2527122498427296082[279] = 0;
   out_2527122498427296082[280] = 0;
   out_2527122498427296082[281] = 0;
   out_2527122498427296082[282] = 0;
   out_2527122498427296082[283] = 0;
   out_2527122498427296082[284] = 0;
   out_2527122498427296082[285] = 1;
   out_2527122498427296082[286] = 0;
   out_2527122498427296082[287] = 0;
   out_2527122498427296082[288] = 0;
   out_2527122498427296082[289] = 0;
   out_2527122498427296082[290] = 0;
   out_2527122498427296082[291] = 0;
   out_2527122498427296082[292] = 0;
   out_2527122498427296082[293] = 0;
   out_2527122498427296082[294] = 0;
   out_2527122498427296082[295] = 0;
   out_2527122498427296082[296] = 0;
   out_2527122498427296082[297] = 0;
   out_2527122498427296082[298] = 0;
   out_2527122498427296082[299] = 0;
   out_2527122498427296082[300] = 0;
   out_2527122498427296082[301] = 0;
   out_2527122498427296082[302] = 0;
   out_2527122498427296082[303] = 0;
   out_2527122498427296082[304] = 1;
   out_2527122498427296082[305] = 0;
   out_2527122498427296082[306] = 0;
   out_2527122498427296082[307] = 0;
   out_2527122498427296082[308] = 0;
   out_2527122498427296082[309] = 0;
   out_2527122498427296082[310] = 0;
   out_2527122498427296082[311] = 0;
   out_2527122498427296082[312] = 0;
   out_2527122498427296082[313] = 0;
   out_2527122498427296082[314] = 0;
   out_2527122498427296082[315] = 0;
   out_2527122498427296082[316] = 0;
   out_2527122498427296082[317] = 0;
   out_2527122498427296082[318] = 0;
   out_2527122498427296082[319] = 0;
   out_2527122498427296082[320] = 0;
   out_2527122498427296082[321] = 0;
   out_2527122498427296082[322] = 0;
   out_2527122498427296082[323] = 1;
}
void h_4(double *state, double *unused, double *out_5410294465536261857) {
   out_5410294465536261857[0] = state[6] + state[9];
   out_5410294465536261857[1] = state[7] + state[10];
   out_5410294465536261857[2] = state[8] + state[11];
}
void H_4(double *state, double *unused, double *out_9077009573835993590) {
   out_9077009573835993590[0] = 0;
   out_9077009573835993590[1] = 0;
   out_9077009573835993590[2] = 0;
   out_9077009573835993590[3] = 0;
   out_9077009573835993590[4] = 0;
   out_9077009573835993590[5] = 0;
   out_9077009573835993590[6] = 1;
   out_9077009573835993590[7] = 0;
   out_9077009573835993590[8] = 0;
   out_9077009573835993590[9] = 1;
   out_9077009573835993590[10] = 0;
   out_9077009573835993590[11] = 0;
   out_9077009573835993590[12] = 0;
   out_9077009573835993590[13] = 0;
   out_9077009573835993590[14] = 0;
   out_9077009573835993590[15] = 0;
   out_9077009573835993590[16] = 0;
   out_9077009573835993590[17] = 0;
   out_9077009573835993590[18] = 0;
   out_9077009573835993590[19] = 0;
   out_9077009573835993590[20] = 0;
   out_9077009573835993590[21] = 0;
   out_9077009573835993590[22] = 0;
   out_9077009573835993590[23] = 0;
   out_9077009573835993590[24] = 0;
   out_9077009573835993590[25] = 1;
   out_9077009573835993590[26] = 0;
   out_9077009573835993590[27] = 0;
   out_9077009573835993590[28] = 1;
   out_9077009573835993590[29] = 0;
   out_9077009573835993590[30] = 0;
   out_9077009573835993590[31] = 0;
   out_9077009573835993590[32] = 0;
   out_9077009573835993590[33] = 0;
   out_9077009573835993590[34] = 0;
   out_9077009573835993590[35] = 0;
   out_9077009573835993590[36] = 0;
   out_9077009573835993590[37] = 0;
   out_9077009573835993590[38] = 0;
   out_9077009573835993590[39] = 0;
   out_9077009573835993590[40] = 0;
   out_9077009573835993590[41] = 0;
   out_9077009573835993590[42] = 0;
   out_9077009573835993590[43] = 0;
   out_9077009573835993590[44] = 1;
   out_9077009573835993590[45] = 0;
   out_9077009573835993590[46] = 0;
   out_9077009573835993590[47] = 1;
   out_9077009573835993590[48] = 0;
   out_9077009573835993590[49] = 0;
   out_9077009573835993590[50] = 0;
   out_9077009573835993590[51] = 0;
   out_9077009573835993590[52] = 0;
   out_9077009573835993590[53] = 0;
}
void h_10(double *state, double *unused, double *out_1086369450706051152) {
   out_1086369450706051152[0] = 9.8100000000000005*sin(state[1]) - state[4]*state[8] + state[5]*state[7] + state[12] + state[15];
   out_1086369450706051152[1] = -9.8100000000000005*sin(state[0])*cos(state[1]) + state[3]*state[8] - state[5]*state[6] + state[13] + state[16];
   out_1086369450706051152[2] = -9.8100000000000005*cos(state[0])*cos(state[1]) - state[3]*state[7] + state[4]*state[6] + state[14] + state[17];
}
void H_10(double *state, double *unused, double *out_672010790822280311) {
   out_672010790822280311[0] = 0;
   out_672010790822280311[1] = 9.8100000000000005*cos(state[1]);
   out_672010790822280311[2] = 0;
   out_672010790822280311[3] = 0;
   out_672010790822280311[4] = -state[8];
   out_672010790822280311[5] = state[7];
   out_672010790822280311[6] = 0;
   out_672010790822280311[7] = state[5];
   out_672010790822280311[8] = -state[4];
   out_672010790822280311[9] = 0;
   out_672010790822280311[10] = 0;
   out_672010790822280311[11] = 0;
   out_672010790822280311[12] = 1;
   out_672010790822280311[13] = 0;
   out_672010790822280311[14] = 0;
   out_672010790822280311[15] = 1;
   out_672010790822280311[16] = 0;
   out_672010790822280311[17] = 0;
   out_672010790822280311[18] = -9.8100000000000005*cos(state[0])*cos(state[1]);
   out_672010790822280311[19] = 9.8100000000000005*sin(state[0])*sin(state[1]);
   out_672010790822280311[20] = 0;
   out_672010790822280311[21] = state[8];
   out_672010790822280311[22] = 0;
   out_672010790822280311[23] = -state[6];
   out_672010790822280311[24] = -state[5];
   out_672010790822280311[25] = 0;
   out_672010790822280311[26] = state[3];
   out_672010790822280311[27] = 0;
   out_672010790822280311[28] = 0;
   out_672010790822280311[29] = 0;
   out_672010790822280311[30] = 0;
   out_672010790822280311[31] = 1;
   out_672010790822280311[32] = 0;
   out_672010790822280311[33] = 0;
   out_672010790822280311[34] = 1;
   out_672010790822280311[35] = 0;
   out_672010790822280311[36] = 9.8100000000000005*sin(state[0])*cos(state[1]);
   out_672010790822280311[37] = 9.8100000000000005*sin(state[1])*cos(state[0]);
   out_672010790822280311[38] = 0;
   out_672010790822280311[39] = -state[7];
   out_672010790822280311[40] = state[6];
   out_672010790822280311[41] = 0;
   out_672010790822280311[42] = state[4];
   out_672010790822280311[43] = -state[3];
   out_672010790822280311[44] = 0;
   out_672010790822280311[45] = 0;
   out_672010790822280311[46] = 0;
   out_672010790822280311[47] = 0;
   out_672010790822280311[48] = 0;
   out_672010790822280311[49] = 0;
   out_672010790822280311[50] = 1;
   out_672010790822280311[51] = 0;
   out_672010790822280311[52] = 0;
   out_672010790822280311[53] = 1;
}
void h_13(double *state, double *unused, double *out_1669075751420780294) {
   out_1669075751420780294[0] = state[3];
   out_1669075751420780294[1] = state[4];
   out_1669075751420780294[2] = state[5];
}
void H_13(double *state, double *unused, double *out_1759103291556857097) {
   out_1759103291556857097[0] = 0;
   out_1759103291556857097[1] = 0;
   out_1759103291556857097[2] = 0;
   out_1759103291556857097[3] = 1;
   out_1759103291556857097[4] = 0;
   out_1759103291556857097[5] = 0;
   out_1759103291556857097[6] = 0;
   out_1759103291556857097[7] = 0;
   out_1759103291556857097[8] = 0;
   out_1759103291556857097[9] = 0;
   out_1759103291556857097[10] = 0;
   out_1759103291556857097[11] = 0;
   out_1759103291556857097[12] = 0;
   out_1759103291556857097[13] = 0;
   out_1759103291556857097[14] = 0;
   out_1759103291556857097[15] = 0;
   out_1759103291556857097[16] = 0;
   out_1759103291556857097[17] = 0;
   out_1759103291556857097[18] = 0;
   out_1759103291556857097[19] = 0;
   out_1759103291556857097[20] = 0;
   out_1759103291556857097[21] = 0;
   out_1759103291556857097[22] = 1;
   out_1759103291556857097[23] = 0;
   out_1759103291556857097[24] = 0;
   out_1759103291556857097[25] = 0;
   out_1759103291556857097[26] = 0;
   out_1759103291556857097[27] = 0;
   out_1759103291556857097[28] = 0;
   out_1759103291556857097[29] = 0;
   out_1759103291556857097[30] = 0;
   out_1759103291556857097[31] = 0;
   out_1759103291556857097[32] = 0;
   out_1759103291556857097[33] = 0;
   out_1759103291556857097[34] = 0;
   out_1759103291556857097[35] = 0;
   out_1759103291556857097[36] = 0;
   out_1759103291556857097[37] = 0;
   out_1759103291556857097[38] = 0;
   out_1759103291556857097[39] = 0;
   out_1759103291556857097[40] = 0;
   out_1759103291556857097[41] = 1;
   out_1759103291556857097[42] = 0;
   out_1759103291556857097[43] = 0;
   out_1759103291556857097[44] = 0;
   out_1759103291556857097[45] = 0;
   out_1759103291556857097[46] = 0;
   out_1759103291556857097[47] = 0;
   out_1759103291556857097[48] = 0;
   out_1759103291556857097[49] = 0;
   out_1759103291556857097[50] = 0;
   out_1759103291556857097[51] = 0;
   out_1759103291556857097[52] = 0;
   out_1759103291556857097[53] = 0;
}
void h_14(double *state, double *unused, double *out_7935826993664838154) {
   out_7935826993664838154[0] = state[6];
   out_7935826993664838154[1] = state[7];
   out_7935826993664838154[2] = state[8];
}
void H_14(double *state, double *unused, double *out_5994221141540621294) {
   out_5994221141540621294[0] = 0;
   out_5994221141540621294[1] = 0;
   out_5994221141540621294[2] = 0;
   out_5994221141540621294[3] = 0;
   out_5994221141540621294[4] = 0;
   out_5994221141540621294[5] = 0;
   out_5994221141540621294[6] = 1;
   out_5994221141540621294[7] = 0;
   out_5994221141540621294[8] = 0;
   out_5994221141540621294[9] = 0;
   out_5994221141540621294[10] = 0;
   out_5994221141540621294[11] = 0;
   out_5994221141540621294[12] = 0;
   out_5994221141540621294[13] = 0;
   out_5994221141540621294[14] = 0;
   out_5994221141540621294[15] = 0;
   out_5994221141540621294[16] = 0;
   out_5994221141540621294[17] = 0;
   out_5994221141540621294[18] = 0;
   out_5994221141540621294[19] = 0;
   out_5994221141540621294[20] = 0;
   out_5994221141540621294[21] = 0;
   out_5994221141540621294[22] = 0;
   out_5994221141540621294[23] = 0;
   out_5994221141540621294[24] = 0;
   out_5994221141540621294[25] = 1;
   out_5994221141540621294[26] = 0;
   out_5994221141540621294[27] = 0;
   out_5994221141540621294[28] = 0;
   out_5994221141540621294[29] = 0;
   out_5994221141540621294[30] = 0;
   out_5994221141540621294[31] = 0;
   out_5994221141540621294[32] = 0;
   out_5994221141540621294[33] = 0;
   out_5994221141540621294[34] = 0;
   out_5994221141540621294[35] = 0;
   out_5994221141540621294[36] = 0;
   out_5994221141540621294[37] = 0;
   out_5994221141540621294[38] = 0;
   out_5994221141540621294[39] = 0;
   out_5994221141540621294[40] = 0;
   out_5994221141540621294[41] = 0;
   out_5994221141540621294[42] = 0;
   out_5994221141540621294[43] = 0;
   out_5994221141540621294[44] = 1;
   out_5994221141540621294[45] = 0;
   out_5994221141540621294[46] = 0;
   out_5994221141540621294[47] = 0;
   out_5994221141540621294[48] = 0;
   out_5994221141540621294[49] = 0;
   out_5994221141540621294[50] = 0;
   out_5994221141540621294[51] = 0;
   out_5994221141540621294[52] = 0;
   out_5994221141540621294[53] = 0;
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
void pose_err_fun(double *nom_x, double *delta_x, double *out_472421696317469532) {
  err_fun(nom_x, delta_x, out_472421696317469532);
}
void pose_inv_err_fun(double *nom_x, double *true_x, double *out_3769963871936104850) {
  inv_err_fun(nom_x, true_x, out_3769963871936104850);
}
void pose_H_mod_fun(double *state, double *out_425372833815736684) {
  H_mod_fun(state, out_425372833815736684);
}
void pose_f_fun(double *state, double dt, double *out_2657295204137997512) {
  f_fun(state,  dt, out_2657295204137997512);
}
void pose_F_fun(double *state, double dt, double *out_2527122498427296082) {
  F_fun(state,  dt, out_2527122498427296082);
}
void pose_h_4(double *state, double *unused, double *out_5410294465536261857) {
  h_4(state, unused, out_5410294465536261857);
}
void pose_H_4(double *state, double *unused, double *out_9077009573835993590) {
  H_4(state, unused, out_9077009573835993590);
}
void pose_h_10(double *state, double *unused, double *out_1086369450706051152) {
  h_10(state, unused, out_1086369450706051152);
}
void pose_H_10(double *state, double *unused, double *out_672010790822280311) {
  H_10(state, unused, out_672010790822280311);
}
void pose_h_13(double *state, double *unused, double *out_1669075751420780294) {
  h_13(state, unused, out_1669075751420780294);
}
void pose_H_13(double *state, double *unused, double *out_1759103291556857097) {
  H_13(state, unused, out_1759103291556857097);
}
void pose_h_14(double *state, double *unused, double *out_7935826993664838154) {
  h_14(state, unused, out_7935826993664838154);
}
void pose_H_14(double *state, double *unused, double *out_5994221141540621294) {
  H_14(state, unused, out_5994221141540621294);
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
