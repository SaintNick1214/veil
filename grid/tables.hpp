/*!
 * \copy
 *     Copyright (c)  2013, Cisco Systems
 *     All rights reserved.
 *
 *     Redistribution and use in source and binary forms, with or without
 *     modification, are permitted provided that the following conditions
 *     are met:
 *
 *        * Redistributions of source code must retain the above copyright
 *          notice, this list of conditions and the following disclaimer.
 *
 *        * Redistributions in binary form must reproduce the above copyright
 *          notice, this list of conditions and the following disclaimer in
 *          the documentation and/or other materials provided with the
 *          distribution.
 *
 *     THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
 *     "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
 *     LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
 *     FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 *     COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
 *     INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
 *     BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
 *     LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
 *     CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
 *     LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN
 *     ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 *     POSSIBILITY OF SUCH DAMAGE.
 *
 */
// Subset of normative ITU-T H.264 arithmetic tables. Constants transcribed
// from Cisco OpenH264 v2.6.0 codec/common/src/common_tables.cpp (BSD above).
#pragma once
#include <cstdint>
static const uint8_t rangeLPS[64][4] = {
  { 128, 176, 208, 240}, { 128, 167, 197, 227}, { 128, 158, 187, 216}, { 123, 150, 178, 205}, { 116, 142, 169, 195}, { 111, 135, 160, 185}, { 105, 128, 152, 175}, { 100, 122, 144, 166},
  {  95, 116, 137, 158}, {  90, 110, 130, 150}, {  85, 104, 123, 142}, {  81,  99, 117, 135}, {  77,  94, 111, 128}, {  73,  89, 105, 122}, {  69,  85, 100, 116}, {  66,  80,  95, 110},
  {  62,  76,  90, 104}, {  59,  72,  86,  99}, {  56,  69,  81,  94}, {  53,  65,  77,  89}, {  51,  62,  73,  85}, {  48,  59,  69,  80}, {  46,  56,  66,  76}, {  43,  53,  63,  72},
  {  41,  50,  59,  69}, {  39,  48,  56,  65}, {  37,  45,  54,  62}, {  35,  43,  51,  59}, {  33,  41,  48,  56}, {  32,  39,  46,  53}, {  30,  37,  43,  50}, {  29,  35,  41,  48},
  {  27,  33,  39,  45}, {  26,  31,  37,  43}, {  24,  30,  35,  41}, {  23,  28,  33,  39}, {  22,  27,  32,  37}, {  21,  26,  30,  35}, {  20,  24,  29,  33}, {  19,  23,  27,  31},
  {  18,  22,  26,  30}, {  17,  21,  25,  28}, {  16,  20,  23,  27}, {  15,  19,  22,  25}, {  14,  18,  21,  24}, {  14,  17,  20,  23}, {  13,  16,  19,  22}, {  12,  15,  18,  21},
  {  12,  14,  17,  20}, {  11,  14,  16,  19}, {  11,  13,  15,  18}, {  10,  12,  15,  17}, {  10,  12,  14,  16}, {   9,  11,  13,  15}, {   9,  11,  12,  14}, {   8,  10,  12,  14},
  {   8,   9,  11,  13}, {   7,   9,  11,  12}, {   7,   9,  10,  12}, {   7,   8,  10,  11}, {   6,   8,   9,  11}, {   6,   7,   9,  10}, {   6,   7,   8,   9}, {   2,   2,   2,   2}
};
static const uint8_t transitions[64][2] = {

  {0, 1}, {0, 2}, {1, 3}, {2, 4}, {2, 5}, {4, 6}, {4, 7}, {5, 8}, {6, 9}, {7, 10},

  {8, 11}, {9, 12}, {9, 13}, {11, 14}, {11, 15}, {12, 16}, {13, 17}, {13, 18}, {15, 19}, {15, 20},

  {16, 21}, {16, 22}, {18, 23}, {18, 24}, {19, 25}, {19, 26}, {21, 27}, {21, 28}, {22, 29}, {22, 30},

  {23, 31}, {24, 32}, {24, 33}, {25, 34}, {26, 35}, {26, 36}, {27, 37}, {27, 38}, {28, 39}, {29, 40},

  {29, 41}, {30, 42}, {30, 43}, {30, 44}, {31, 45}, {32, 46}, {32, 47}, {33, 48}, {33, 49}, {33, 50},

  {34, 51}, {34, 52}, {35, 53}, {35, 54}, {35, 55}, {36, 56}, {36, 57}, {36, 58}, {37, 59}, {37, 60},

  {37, 61}, {38, 62}, {38, 62}, {63, 63}

};
struct ContextInit { int idx; int m; int n; };
static constexpr ContextInit cabacInit0[] = {
    {11, 23, 33},
    {12, 23, 2},
    {13, 21, 0},
    {14, 1, 9},
    {15, 0, 49},
    {16, -37, 118},
    {17, 5, 57},
    {21, 12, 49},
    {22, -4, 73},
    {23, 17, 50},
    {40, -3, 69},
    {47, 0, 58},
    {54, -7, 67},
    {55, -5, 74},
    {56, -4, 74},
    {57, -5, 80},
    {58, -7, 72},
    {59, 1, 58},
    {60, 0, 41},
    {61, 0, 63},
    {62, 0, 63},
    {63, 0, 63},
    {73, -27, 126},
    {74, -28, 98},
    {75, -25, 101},
    {76, -23, 67},
    {77, -28, 82},
    {78, -20, 94},
    {79, -16, 83},
    {80, -22, 110},
    {399, 12, 40},
    {400, 11, 51},
    {401, 14, 59},
    {402, -4, 79},
    {417, 9, -2},
    {427, -7, 35},
    {431, -12, 56},
};

static constexpr ContextInit cabacInitI[] = {
    {3, 20, -15},
    {4, 2, 54},
    {5, 3, 74},
    {6, -28, 127},
    {7, -23, 104},
    {8, -6, 53},
    {9, -1, 54},
    {10, 7, 51},
    {60, 0, 41},
    {61, 0, 63},
    {62, 0, 63},
    {63, 0, 63},
    {64, -9, 83},
    {85, -17, 123},
    {86, -12, 115},
    {87, -16, 122},
    {88, -11, 115},
    {105, -7, 93},
    {106, -11, 87},
    {107, -3, 77},
    {108, -5, 71},
    {109, -4, 63},
    {166, 24, 0},
    {167, 15, 9},
    {168, 8, 25},
    {169, 13, 18},
    {170, 15, 9},
    {227, -3, 71},
    {228, -6, 42},
    {229, -5, 50},
    {230, -3, 54},
    {231, -2, 62},
    {232, 0, 58},
    {233, 1, 63},
    {234, -2, 72},
    {235, -1, 74},
    {236, -9, 91},
};
