// Runs a net of iCE40 logic cells, as config_upset.py read it from the file for the flight FPGA, and prints the bytes that leave it.
// Zero delay: after each clock every cell settles before the next one. Input: numbers, in the order of the scanf calls.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { CPB = 104, PERIOD = 22000, SECOND = 12000000, TIMEOUT = 18012000, PIPE = 1 << 16 };
typedef struct { int lut, in[4], carry_on, ff_on, set, async, cen, sr, clk, cin, queued; } Cell;
static Cell *cell;
static unsigned char *v;                      // signals: 0 and 1 constant, 2 the pulse, then out, lout and cout of each cell
static int cells, queue[PIPE], head, tail;
#define OUT(c) (3 + 3 * (c))

static struct { int *to, n; } *fan;
static void wake(int c) {
    if (!cell[c].queued) { cell[c].queued = 1; queue[tail++ % PIPE] = c; }
}
static void put(int s, int value) {
    if (v[s] == value) return;
    v[s] = value;
    for (int i = 0; i < fan[s].n; i++) wake(fan[s].to[i]);
}
static void listen(int s, int c) {
    fan[s].to = realloc(fan[s].to, (fan[s].n + 1) * sizeof(int));
    fan[s].to[fan[s].n++] = c;
}
static int settle(void) {
    for (long n = 0; head < tail; n++) {
        if (n > 200000) return 0;             // it swings and never settles
        Cell *c = &cell[queue[head++ % PIPE]];
        int o = OUT(c - cell), a = v[c->in[0]] | v[c->in[1]] << 1 | v[c->in[2]] << 2 | v[c->in[3]] << 3, b = v[c->in[1]] + v[c->in[2]];
        c->queued = 0;
        put(o + 1, c->lut >> a & 1);
        if (c->carry_on) put(o + 2, b + v[c->cin] > 1);
        if (!c->ff_on) put(o, v[o + 1]);
        else if (c->async && v[c->sr]) put(o, c->set);
    }
    head = tail = 0;
    return 1;
}

static void add(const int *bit, int n, long long by) {
    long long x = 0;
    for (int i = 0; i < n; i++) x |= (long long)v[OUT(bit[i])] << i;
    x += by;
    for (int i = 0; i < n; i++) if (cell[bit[i]].ff_on) put(OUT(bit[i]), x >> i & 1);
}

int main(void) {
    int data, floats, ticks[48], quiet[32], wait = -1, bits = 0, byte = 0;
    long long start;
    if (scanf("%d %d %d %lld", &cells, &data, &floats, &start) != 4) return 2;
    cell = calloc(cells, sizeof *cell);
    v = calloc(3 + 3 * cells, 1);
    fan = calloc(3 + 3 * cells, sizeof *fan);
    unsigned char *next = calloc(cells, 1);
    int *reg = calloc(cells, sizeof *reg), regs = 0;
    for (int i = 0; i < 48; i++) if (scanf("%d", &ticks[i]) != 1) return 2;
    for (int i = 0; i < 32; i++) if (scanf("%d", &quiet[i]) != 1) return 2;
    v[1] = 1;
    for (int i = 0; i < cells; i++) {
        Cell *c = &cell[i];
        int *p[] = {&c->lut, c->in, c->in + 1, c->in + 2, c->in + 3, &c->carry_on, &c->ff_on, &c->set, &c->async, &c->cen, &c->sr, &c->clk, &c->cin};
        for (int k = 0; k < 13; k++) {
            if (scanf("%d", p[k]) != 1) return 2;
            if (k && (k < 5 || k == 9 || k == 10 || k == 12) && *p[k] == -1) *p[k] = floats;  // a wire that nothing drives
        }
        for (int k = 0; k < 4; k++) listen(c->in[k], i);
        listen(c->cin, i);
        if (c->async) listen(c->sr, i);
        if (c->ff_on && c->clk) reg[regs++] = i;
        wake(i);
    }
    if (data == -1) data = floats;
    if (!settle()) { puts("SWINGS"); return 0; }
    for (long t = 0; t < 6L * PERIOD + 600; t++) {
        long in = t - 500, period = in / PERIOD, at = in % PERIOD;  // pulses begin period 0, 1, 2, 4 and 5; a heartbeat falls into 3
        if (t == 400) add(ticks, 48, start);
        if (in >= 0 && at == PERIOD - 50) {
            long long by = period < 2 || period == 4 ? SECOND - PERIOD : period == 2 ? TIMEOUT - 1L - PERIOD : 2LL * SECOND - TIMEOUT + 1 - PERIOD;
            add(ticks, 48, by);
            add(quiet, 32, period == 3 ? 2LL * SECOND - TIMEOUT - PERIOD : by);
        }
        put(2, in >= 0 && period != 3 && at < PERIOD - 1000);
        if (!settle()) { puts("SWINGS"); return 0; }
        for (int k = 0; k < regs; k++) {
            int i = reg[k], o = OUT(i);
            Cell *c = &cell[i];
            next[k] = c->async && v[c->sr] ? c->set : !v[c->cen] ? v[o] : !c->async && v[c->sr] ? c->set : v[o + 1];
        }
        for (int k = 0; k < regs; k++) put(OUT(reg[k]), next[k]);
        if (!settle()) { puts("SWINGS"); return 0; }
        // the receiver of the logger: it samples the middle of each bit and drops a byte without a stop bit
        if (wait < 0) { if (!v[data]) { wait = CPB / 2; bits = 0; } }
        else if (--wait == 0) {
            wait = CPB;
            if (!bits) { if (v[data]) wait = -1; }
            else if (bits < 9) byte = byte >> 1 | v[data] << 7;
            else { if (v[data]) printf("%02x", byte); wait = -1; }
            bits++;
        }
    }
    puts("");
    return 0;
}
