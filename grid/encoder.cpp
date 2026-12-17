// Minimal H.264 High, 8-bit 4:2:0, progressive, closed GOP, 1920x1080p30.
// Specialized to VEIL's 240x135 luma cells. No crypto, I/O beyond stdin/stdout,
// account handling or side data. See grid/README.md for the wire layout.
#include "tables.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
using namespace std;
constexpr int W = 240, H = 135, MBW = W / 2, MBH = (H + 1) / 2;
static bool dual = false;
constexpr int compact_step = 48, GOP = 120;
using Grid = array<uint8_t, W * H>;
struct Bits {
    vector<uint8_t> b;
    int freebits = 0;
    void put(unsigned v) {
        if (!freebits) {
            b.push_back(0);
            freebits = 8;
        }
        b.back() |= (v & 1) << --freebits;
    }
    void bits(unsigned v, int n) {
        for (int k = n - 1; k >= 0; k--)
            put(v >> k);
    }
    void ue(unsigned x) {
        unsigned y = x + 1;
        int n = 0;
        for (unsigned t = y; t > 1; t >>= 1)
            n++;
        bits(0, n);
        bits(y, n + 1);
    }
    void se(int x) { ue(x > 0 ? 2 * x - 1 : -2 * x); }
    void finish() {
        put(1);
        while (freebits)
            put(0);
    }
    void emit(int hdr) const {
        if (freebits) throw runtime_error("unaligned");
        vector<uint8_t> out{0, 0, 0, 1, uint8_t(hdr)};
        int zeros = 0;
        for (auto v : b) {
            if (zeros == 2 && v <= 3) {
                out.push_back(3);
                zeros = 0;
            }
            out.push_back(v);
            zeros = v ? 0 : zeros + 1;
        }
        if (fwrite(out.data(), 1, out.size(), stdout) != out.size()) throw runtime_error("write failed");
    }
};
static void sps() {
    Bits u;
    u.bits(100, 8);
    u.bits(0, 8);
    u.bits(40, 8);
    u.ue(0); // High, level 4.0
    u.ue(1);
    u.ue(0);
    u.ue(0);
    u.put(0);
    u.put(0); // 4:2:0, 8 bit
    u.ue(4);
    u.ue(2);
    u.ue(1);
    u.put(0); // 8-bit frame_num, POC type 2, one ref
    u.ue(MBW - 1);
    u.ue(MBH - 1);
    u.put(1);
    u.put(1);
    u.put(1);
    u.ue(0);
    u.ue(0);
    u.ue(0);
    u.ue(4);  // crop coded 1088 to 1080
    u.put(1); // VUI
    u.put(1);
    u.bits(1, 8);
    u.put(0); // square pixels, no overscan
    u.put(1);
    u.bits(5, 3);
    u.put(0);
    u.put(1);
    u.bits(1, 8);
    u.bits(1, 8);
    u.bits(1, 8);
    u.put(0); // limited range, BT.709
    u.put(1);
    u.bits(1, 32);
    u.bits(60, 32);
    u.put(1);
    u.put(0);
    u.put(0);
    u.put(0);
    u.put(1);
    u.put(1);
    u.ue(0);
    u.ue(0);
    u.ue(10);
    u.ue(10);
    u.ue(0);
    u.ue(1); // no reorder
    u.finish();
    u.emit(0x67);
}
static void pps(bool inter) {
    Bits u;
    u.ue(inter);
    u.ue(0);
    u.put(1);
    u.put(0);
    u.ue(0);
    u.ue(0);
    u.ue(0);
    u.put(inter);
    u.bits(0, 2);
    u.se(0);
    u.se(0);
    u.se(0);
    u.put(1);
    u.put(0);
    u.put(0);
    u.put(inter);
    u.put(1);
    // Flat custom scaling lists for inter 8x8 Y and intra 4x4 Y.
    int step = dual ? compact_step : 54;
    int weight = inter ? step : step / 2;
    if (inter) u.bits(0, 7);
    u.put(1);
    u.se(weight - 8);
    u.se(-weight);
    if (!inter) u.bits(0, 5);
    u.se(0);
    u.finish();
    u.emit(0x68);
}
static void slice_header(Bits &u, int n, int group, bool idr, int qp, int first = 0,
                         int prediction = 126) {
    u.ue(first);
    u.ue(idr ? 7 : 5);
    u.ue(idr ? 0 : 1);
    u.bits(n, 8);
    if (idr) u.ue(group & 1);
    if (!idr) {
        u.put(0);
        u.put(0); // default reference count and order
        u.ue(0);
        u.ue(0);
        u.put(1);
        u.se(0);
        u.se(prediction);
        u.put(0); // constant luma predictor
    }
    u.put(0);
    if (idr) u.put(0); // ref marking
    if (!idr) u.ue(0);
    u.se(qp - 26);
    u.ue(1); // deblocking disabled
    while (u.freebits)
        u.put(1); // CABAC alignment
}
// ITU-T H.264 section 9.3 arithmetic encoding. All sign bins are bypass-coded.
struct Contribution {
    unsigned shifts, increment;
    bool conditional;
};
struct CABAC {
    unsigned shifts = 0;
    vector<Contribution> *trace = nullptr;
    Bits &u;
    unsigned low = 0, range = 510, pending = 0;
    bool first = true;
    struct Ctx {
        int state, mps;
    };
    Ctx c[460]{};
    CABAC(Bits &out, int qp, bool intra = false) : u(out) {
        auto init = [&](const auto &table) {
            for (auto [j, m, n] : table) {
                int z = m * qp;
                int a = clamp((z >= 0 ? z / 16 : -((-z + 15) / 16)) + n, 1, 126);
                c[j] = {a < 64 ? 63 - a : a - 64, a >= 64};
            }
        };
        if (intra)
            init(cabacInitI);
        else
            init(cabacInit0);
    }
    void deliver(int bit) {
        if (!first)
            u.put(bit);
        else {
            if (bit) throw runtime_error("arithmetic overflow");
            first = false;
        }
        while (pending) {
            u.put(1 - bit);
            pending--;
        }
    }
    void norm() {
        while (range < 256) {
            ++shifts;
            if (low < 256)
                deliver(0);
            else if (low >= 512) {
                deliver(1);
                low -= 512;
            } else {
                pending++;
                low -= 256;
            }
            range <<= 1;
            low <<= 1;
        }
    }
    void bin(unsigned j, int v) {
        auto &a = c[j];
        unsigned l = rangeLPS[a.state][(range >> 6) & 3];
        range -= l;
        if (v == a.mps)
            a.state = transitions[a.state][1];
        else {
            if (trace) trace->push_back({shifts, range, false});
            low += range;
            range = l;
            if (!a.state) a.mps ^= 1;
            a.state = transitions[a.state][0];
        }
        norm();
    }
    void bypass(int bit) {
        ++shifts;
        if (trace) trace->push_back({shifts, range, true});
        low <<= 1;
        if (bit) low += range;
        if (low >= 1024) {
            deliver(1);
            low -= 1024;
        } else if (low < 512)
            deliver(0);
        else {
            pending++;
            low -= 512;
        }
    }
    void more() {
        range -= 2;
        norm();
    }
    void end() {
        if (trace) trace->push_back({shifts, range - 2, false});
        low += range - 2;
        range = 2;
        norm();
        deliver(low >> 9);
        u.put((low >> 8) & 1);
        u.finish();
    }
};
static int at(const Grid &g, int x, int y) { return g[min(H - 1, y) * W + x]; }
static void idr_frame(const Grid &g, int group) {
    Bits u;
    slice_header(u, 0, group, true, 0);
    CABAC ac(u, 0, true);
    bool prev[MBW] = {};
    bool left = false;
    for (int y = 0; y < H; y += 2)
        for (int x = 0; x < W; x += 2) {
            int p = 0;
            if (x) p += at(g, x - 1, y) + at(g, x - 1, y + 1);
            if (y) p += at(g, x, y - 1) + at(g, x + 1, y - 1);
            p = (x && y) ? (p + 2) / 4 : (x || y) ? (p + 1) / 2 : 128;
            int a = at(g, x, y), b = at(g, x + 1, y), c = at(g, x, y + 1), d = at(g, x + 1, y + 1);
            if (x || y) ac.more();
            // I_16x16 DC luma, no AC, DC chroma.
            ac.bin(3 + int(x > 0) + int(y > 0), 1);
            ac.more();
            ac.bin(6, 0);
            ac.bin(7, 0);
            ac.bin(9, 1);
            ac.bin(10, 0);
            ac.bin(64, 0);
            if (!y && x == 2) {
                ac.bin(60, 1);
                ac.bin(62, 1);
                for (int j = 2; j < 12; j++)
                    ac.bin(63, 1);
                ac.bin(63, 0);
            } else
                ac.bin(60 + (!y && x == 4), 0);
            int values[] = {(a + b + c + d) / 4 - p, (a - b + c - d) / 4, (a + b - c - d) / 4, 0,
                            (a - b - c + d) / 4};
            // The first predictor is 128. At QP 0 the inverse step
            // is sufficiently fine to reproduce every integer target.
            // All later predictors lie on the DC lattice at QP 46.
            const int weight = dual ? compact_step / 2 : 27;
            for (int &v : values) {
                if (!x && !y)
                    v = int(lround(v * 4096.0 / (10 * weight)));
                else
                    v = 2 * v / weight;
            }
            // Only the four quadrant-average coefficients can be nonzero.
            int last = 4;
            while (last >= 0 && !values[last])
                --last;
            ac.bin(85 + int(!x || left) + 2 * int(!y || prev[x / 2]), last >= 0);
            prev[x / 2] = left = last >= 0;
            for (int j = 0; j <= last; ++j) {
                ac.bin(105 + j, values[j] != 0);
                if (values[j]) ac.bin(166 + j, j == last);
            }
            int gt = 0, one = 0;
            for (int j = last; j >= 0; --j)
                if (values[j]) {
                    int m = abs(values[j]);
                    ac.bin(227 + (gt ? 0 : min(4, one + 1)), m > 1);
                    if (m > 1) {
                        int cc = 232 + min(4, gt++);
                        for (int k = 2; k < min(15, m); ++k)
                            ac.bin(cc, 1);
                        if (m < 15)
                            ac.bin(cc, 0);
                        else {
                            int rem = m - 15, n = 0;
                            while (rem >= (1 << n)) {
                                ac.bypass(1);
                                rem -= 1 << n;
                                ++n;
                            }
                            ac.bypass(0);
                            for (int z = n - 1; z >= 0; --z)
                                ac.bypass((rem >> z) & 1);
                        }
                    } else
                        ++one;
                    ac.bypass(values[j] < 0);
                }
        }
    ac.end();
    u.emit(0x65);
}

static void p_bins(CABAC &a, const Grid &g, int rows) {
    for (int y = 0; y < 2 * rows; y += 2)
        for (int x = 0; x < W; x += 2) {
            if (x || y) a.more();
            int neighbours = (x != 0) + (y != 0);
            a.bin(11 + neighbours, 0); // no skip
            a.bin(14, 0);
            a.bin(15, 0);
            a.bin(16, 0); // P_L0_16x16
            a.bin(40, 0);
            a.bin(47, 0); // zero motion
            // Every symbol differs from 126. All four luma quadrants carry
            // DC residuals, so the coded neighbours are known in advance.
            for (int k = 0; k < 4; k++)
                a.bin(73, 1);
            a.bin(77, 0);
            a.bin(399 + neighbours, 1);
            a.bin(60, 0); // fixed QP
            for (int k = 0; k < 4; k++) {
                // With QP 46, the inverse DC gain is 32 * weight * 2 / 64.
                // A single DC level selects 126 +/- the chosen amplitude.
                int yval = at(g, x + (k & 1), y + (k >> 1));
                bool outer = dual && abs(yval - 126) == 2 * compact_step;
                a.bin(402, 1);
                a.bin(417, 1);
                a.bin(427, outer);
                if (outer) a.bin(431, 0);
                a.bypass(yval < 126);
            }
        }
    a.end();
}
// Binary P pictures have a fixed decision path. Each bypass bit (the sign
// of the 8x8 DC coefficient) affects only the lower bound, never the range.
// Trace the ordinary encoder once. An addition by R after j of T shifts
// contributes R*2^(T-j) to that lower bound. Carry out all additions on
// little-endian 16-bit limbs, keeping eight fractional bits until the end.
// The result must match the scalar CABAC writer byte for byte.
struct BinaryPlan {
    struct Term {
        uint16_t pos, cell;
        uint32_t value;
    };
    vector<Term> terms;
    vector<uint32_t> base, tmp;
    unsigned bytes, tail;
    explicit BinaryPlan(int rows) {
        Grid ref;
        ref.fill(180);
        Bits u;
        vector<Contribution> log;
        CABAC ac(u, 46);
        ac.trace = &log;
        p_bins(ac, ref, rows);
        bytes = unsigned(u.b.size());
        tail = bytes * 8 - (ac.shifts + 1);
        if (tail < 1 || tail > 8) throw runtime_error("unexpected bit count");
        base.resize(bytes / 2 + 3);
        unsigned idx = 0;
        for (auto e : log) {
            unsigned offset = tail + ac.shifts - e.shifts;
            uint16_t pos = uint16_t(offset >> 4);
            uint32_t w = e.increment << (offset & 15);
            if (!e.conditional) {
                base.at(pos) += w;
                continue;
            }
            unsigned mb = idx / 4;
            int x = 2 * (mb % MBW) + (idx & 1);
            int y = 2 * (mb / MBW) + ((idx >> 1) & 1);
            terms.push_back({pos, uint16_t(min(H - 1, y) * W + x), w});
            ++idx;
        }
        if (idx != unsigned(4 * MBW * rows)) throw runtime_error("unexpected cell count");
        Bits zero;
        append(zero, ref);
        if (zero.b != u.b) throw runtime_error("CABAC plan verification failed");
    }
    void append(Bits &u, const Grid &g) {
        tmp = base;
        for (auto e : terms)
            tmp[e.pos] += e.value * unsigned(g[e.cell] < 126);
        for (unsigned j = 0; j + 1 < tmp.size(); j++)
            tmp[j + 1] += tmp[j] >> 16;
        size_t begin = u.b.size();
        u.b.resize(begin + bytes);
        for (unsigned j = 1; j <= bytes; j++)
            u.b[begin + bytes - j] = uint8_t(tmp[j / 2] >> ((j & 1) * 8));
        u.b.back() = uint8_t((u.b.back() & (255u << tail)) | (1u << (tail - 1)));
    }
};
static void p_frame(const Grid &g, int n, int rows) {
    Bits u;
    slice_header(u, n, 0, false, 46);
#ifndef GRID_SCALAR
    if (!dual) {
        static BinaryPlan plan(rows); // Fixed layout for the lifetime of this encoder.
        plan.append(u, g);
    } else
#endif
    {
        CABAC a(u, 46);
        p_bins(a, g, rows);
    }
    u.emit(0x41);
    if (rows < MBH) {
        // A second slice reproduces the empty bottom rectangle, pixel for
        // pixel. With a zero weight and the dark symbol as the offset, the
        // P_SKIP macroblocks all decode to the intended constant luma.
        Bits pad;
        slice_header(pad, n, 0, false, 46, rows * MBW, dual ? 30 : 72);
        CABAC a(pad, 46);
        for (int i = 0; i < (MBH - rows) * MBW; ++i) {
            if (i) a.more();
            a.bin(11, 1);
        }
        a.end();
        pad.emit(0x41);
    }
}

// Transport packets are packed MSB first. A 4050-byte row is one
// picture. In Compact mode it is followed by the 450-byte coarse row.
static void expand(const uint8_t *p, Grid &g) {
    for (int i = 0; i < W * H; ++i) {
        int fine = (p[i >> 3] >> (7 - (i & 7))) & 1;
        if (!dual)
            g[i] = uint8_t(72 + 108 * fine);
        else {
            int j = (i / W / 3) * (W / 3) + (i % W) / 3;
            int coarse = (p[4050 + (j >> 3)] >> (7 - (j & 7))) & 1;
            g[i] = uint8_t(126 - 2 * compact_step + 3 * compact_step * coarse + compact_step * fine);
        }
    }
}
static int decimal(const string &s) {
    if (s.empty() || s.size() > 4 || s.find_first_not_of("0123456789") != string::npos)
        throw runtime_error("expected a small integer");
    return stoi(s);
}
int main(int argc, char **argv) {
    try {
#ifdef _WIN32
        _setmode(_fileno(stdin), _O_BINARY);
        _setmode(_fileno(stdout), _O_BINARY);
#endif
        if (argc != 3) throw runtime_error("Usage: odrm-grid MAIN_WIDTH BASE_WIDTH");
        int a = decimal(argv[1]), b = decimal(argv[2]);
        if (a < 1 || a > 4038 || b > 438) throw runtime_error("bad row width");
        dual = b != 0;

        // The protected packet includes an 8-byte header and a 4-byte CRC.
        // A luma row contains 30 bytes of main or 10 bytes of base symbols.
        // Only complete macroblock rows below both layers can be skipped.
        int fine = (a + 12 + 29) / 30;
        int coarse = dual ? 3 * ((b + 12 + 9) / 10) : 0;
        int rows = (max(fine, coarse) + 1) / 2;
        Grid g;
        array<uint8_t, 4500> row;
        const size_t want = dual ? 4500 : 4050;
        unsigned frame = 0;
        for (;;) {
            size_t n = fread(row.data(), 1, want, stdin);
            if (ferror(stdin)) throw runtime_error("read failed");
            if (!n && feof(stdin)) break;
            if (n != want) throw runtime_error("partial input picture");
            expand(row.data(), g);
            if (rows < MBH &&
                !all_of(
                    g.begin() + rows * 2 * W, g.end(), [](uint8_t v) { return v == (dual ? 30 : 72); }))
                throw runtime_error("nonzero bits in empty rows");
            if (frame % GOP == 0) {
                sps();
                pps(false);
                pps(true);
                idr_frame(g, int((frame / GOP) & 1));
            } else
                p_frame(g, int(frame % GOP), rows);
            ++frame;
        }
        if (!frame) throw runtime_error("expected at least one picture");
        return fflush(stdout) != 0;
    } catch (const exception &ex) {
        fprintf(stderr, "%s\n", ex.what());
        return 1;
    }
}
