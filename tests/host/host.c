/* Host harness for Skipass Madness: compiles game.c against a stub PRG32 API.
 *
 *   host render <course> <ms> <out.ppm> [keys]  render a frame of a played run
 *   host title <course> <out.ppm>                render the title screen
 *   host sim                                     autopilot time and falls, piste by vehicle
 *   host run                                     two full runs: records, ghost, microSD
 *   host phys                                    terminal speeds against the closed formula
 *   host seen                                    the rider is in every picture of every piste
 *   host fuzz <seconds>                          random input soak (use sanitizers)
 *   host plan                                    course centrelines and profiles (CSV)
 *
 * VEH=0..2 and COND=0..4 choose vehicle and weather; SD=1 inserts a card.
 * keys: one character per 33 ms frame from: l r u d a b s . (none);
 * the last key repeats. Not part of the cartridge. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../game.c"

static uint16_t fb[200][320], palette[256];
static long rect_calls, rect_px;
static int player_drawn;   /* pixels of the player's sprite in the last picture */
static uint32_t host_ms, host_in;
static int peers_fake;

uint32_t prg32_ticks_ms(void) { return host_ms; }
uint32_t prg32_input_read(void) { return host_in; }
void prg32_palette_set(uint8_t i, uint16_t c) { palette[i] = c; }
void prg32_gfx_rect_indexed(int x, int y, int w, int h, uint8_t index) {
  if (x < 0 || y < 0 || x + w > 320 || y + h > 200 || w <= 0 || h <= 0) { fprintf(stderr, "rect out of range %d %d %d %d\n", x, y, w, h); abort(); }
  rect_calls++; rect_px += (long)w * h;
  for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) fb[j][i] = palette[index];
}
void prg32_gfx_text8(int x, int y, const char *s, uint16_t fg, uint16_t bg) {
  for (; *s; s++, x += 8) {
    const uint8_t *gl = FONT[glyph(*s)];
    for (int r = 0; r < 8; r++) for (int c = 0; c < 8; c++) {
      int on = r < 7 && c >= 1 && c < 6 && (gl[r] >> (5 - c) & 1);
      if (x + c >= 0 && x + c < 320 && y + r >= 0 && y + r < 200) fb[y + r][x + c] = on ? fg : bg;
    }
  }
}
void prg32_sprite_draw_indexed(int x, int y, const prg32_indexed_sprite_t *sp, uint32_t frame) {
  if (frame >= sp->frame_count) { fprintf(stderr, "bad frame\n"); abort(); }
  const uint8_t *px = sp->pixels + frame * sp->width * sp->height / 2;
  for (int j = 0; j < sp->height; j++) for (int i = 0; i < sp->width; i++) {
    int n = j * sp->width + i;
    int c = (n & 1) ? (px[n >> 1] & 15) : (px[n >> 1] >> 4);
    if (c == sp->transparent_index) continue;
    if (sp->palette == pals[PAL_PLAYER] && x + i >= 0 && x + i < 320 && y + j >= 0 && y + j < 200) player_drawn++;
    if (x + i >= 0 && x + i < 320 && y + j >= 0 && y + j < 200) fb[y + j][x + i] = sp->palette[c];
  }
}
/* Analog stick, typed keys, saves and a microSD card kept in memory. */
static int host_axis, host_analog, host_key, host_sd;
int32_t prg32_input_axis_x(void) { return host_analog ? host_axis : ((host_in & PRG32_BTN_RIGHT) ? 127 : 0) - ((host_in & PRG32_BTN_LEFT) ? 127 : 0); }
int prg32_input_has_analog(void) { return host_analog; }
uint16_t prg32_read_key(void) { int k = host_key; host_key = 0; return (uint16_t)k; }
static struct { uint8_t data[16384]; uint32_t size, schema, at; int used; } saves[9];
int prg32_save_write(uint32_t slot, uint32_t schema, const void *data, uint32_t size) {
  if (slot > 8 || size > 16384) { fprintf(stderr, "bad save\n"); abort(); }
  if (saves[slot].used && host_ms - saves[slot].at < 1000) return PRG32_SAVE_ERR_BUSY;
  memcpy(saves[slot].data, data, size); saves[slot].size = size; saves[slot].schema = schema; saves[slot].at = host_ms; saves[slot].used = 1;
  return 0;
}
int prg32_save_read(uint32_t slot, void *buffer, uint32_t capacity) {
  if (!saves[slot].used) return PRG32_SAVE_ERR_NOT_FOUND;
  if (saves[slot].size > capacity) return -3;
  memcpy(buffer, saves[slot].data, saves[slot].size);
  return (int)saves[slot].size;
}
int prg32_save_info(uint32_t slot, prg32_save_info_t *i) {
  if (!saves[slot].used) return PRG32_SAVE_ERR_NOT_FOUND;
  memset(i, 0, sizeof *i); i->size = saves[slot].size; i->schema = saves[slot].schema;
  return 0;
}
static struct { char name[33]; uint8_t data[65536]; uint32_t size; } card[24];
static struct { int file, write, eof; uint32_t pos; } fds[4] = {{-1, 0, 0, 0}, {-1, 0, 0, 0}, {-1, 0, 0, 0}, {-1, 0, 0, 0}};
int prg32_sd_available(void) { return host_sd; }
int prg32_sd_open(const char *name, uint32_t mode) {
  if (!host_sd) return -1;
  int f = -1;
  for (int i = 0; i < 24; i++) if (!strcmp(card[i].name, name)) f = i;
  if (f < 0 && mode == PRG32_SD_READ) return -3;
  for (int i = 0; i < 24 && f < 0; i++) if (!card[i].name[0]) { f = i; snprintf(card[i].name, 33, "%s", name); }
  if (mode == PRG32_SD_WRITE) card[f].size = 0;
  for (int h = 0; h < 4; h++) if (fds[h].file < 0) { fds[h].file = f; fds[h].write = mode == PRG32_SD_WRITE; fds[h].eof = 0; fds[h].pos = 0; return h; }
  fprintf(stderr, "too many files open\n"); abort();
}
int prg32_sd_read(int h, void *b, uint32_t n) {
  uint32_t left = card[fds[h].file].size - fds[h].pos;
  if (n > left) { n = left; fds[h].eof = 1; }
  memcpy(b, card[fds[h].file].data + fds[h].pos, n); fds[h].pos += n;
  return (int)n;
}
int prg32_sd_eof(int h) { return fds[h].eof; }
int prg32_sd_write(int h, const void *b, uint32_t n) {
  if (fds[h].pos + n > 65536) return -7;
  memcpy(card[fds[h].file].data + fds[h].pos, b, n); fds[h].pos += n; card[fds[h].file].size = fds[h].pos;
  return (int)n;
}
int prg32_sd_close(int h) { fds[h].file = -1; return 0; }
static int audio_log;
int prg32_audio_set_mix_mode(uint8_t m) { (void)m; return 0; }
uint8_t prg32_audio_voice_count(void) { return 32; }
int prg32_audio_reserve_voices(uint8_t b, uint8_t c) { (void)b; (void)c; return 0; }
uint32_t prg32_audio_clock_ms(void) { return host_ms; }
int prg32_audio_note_at(uint32_t at, uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, uint32_t dur) { (void)dur; if (audio_log) printf("%u at %u ch%u inst%u n%u v%u\n", host_ms, at, ch, inst, note, vol); return 0; }
int prg32_audio_note_handle(uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, uint32_t dur) { (void)dur; if (audio_log) printf("%u handle ch%u inst%u n%u v%u\n", host_ms, ch, inst, note, vol); return 1; }
int prg32_audio_voice_set_pan(int h, int8_t pan) { (void)h; (void)pan; return 0; }
void prg32_audio_note_on_pan(uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, int8_t pan) { if (audio_log) printf("%u note ch%u inst%u n%u v%u p%d\n", host_ms, ch, inst, note, vol, pan); }
void prg32_audio_note_off(uint8_t ch) { (void)ch; }
void prg32_audio_stop_track(void) {}
void prg32_audio_stop_all(void) {}
void prg32_audio_play_track(uint16_t t) { if (audio_log) printf("%u PLAY_TRACK %u\n", host_ms, t); }
void prg32_audio_set_master_volume(uint8_t v) { (void)v; }
void prg32_audio_set_channel_volume(uint8_t ch, uint8_t v) { (void)ch; (void)v; }
void prg32_audio_set_channel_pan(uint8_t ch, int8_t pan) { (void)ch; (void)pan; }
bool prg32_multiplayer_available(void) { return peers_fake > 0; }
void prg32_multiplayer_init(void) {}
int prg32_multiplayer_join(const char *sig, uint32_t f) { (void)sig; (void)f; return 0; }
void prg32_multiplayer_tick(void) {}
int prg32_multiplayer_set_local_state(int16_t x, int16_t y, uint16_t s, uint16_t f) { (void)x; (void)y; (void)s; (void)f; return 0; }
int prg32_multiplayer_set_input(uint32_t i) { (void)i; return 0; }
int prg32_multiplayer_get_peer_count(void) { return peers_fake; }
int prg32_multiplayer_get_peer(int i, prg32_player_state_t *o) {
  memset(o, 0, sizeof *o);
  o->player_id = 100 + i; o->x = (int16_t)(i ? 600 : -500); o->y = (int16_t)((p.s + 2500 + i * 1800) / 20);
  o->sprite = (uint16_t)(g.course | ((i ? SPR_BOB_STRAIGHT : SPR_BRD_L1) << 4)); o->flags = PLAY;
  return 0;
}

static void save(const char *path) {
  FILE *f = fopen(path, "wb");
  fprintf(f, "P6 320 200 255\n");
  for (int y = 0; y < 200; y++) for (int x = 0; x < 320; x++) {
    uint16_t c = fb[y][x];
    unsigned char rgb[3] = {(unsigned char)((c >> 11) << 3), (unsigned char)(((c >> 5) & 63) << 2), (unsigned char)((c & 31) << 3)};
    fwrite(rgb, 1, 3, f);
  }
  fclose(f);
}
static uint32_t key(char k) {
  switch (k) { case 'l': return PRG32_BTN_LEFT; case 'r': return PRG32_BTN_RIGHT; case 'u': return PRG32_BTN_UP;
    case 'd': return PRG32_BTN_DOWN; case 'a': return PRG32_BTN_A; case 'b': return PRG32_BTN_B; case 's': return PRG32_BTN_START; }
  return 0;
}
static void frame(void) { skipass_madness_update(); skipass_madness_draw(); host_ms += 33; }

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  host_ms = 1000;
  if (getenv("PEERS")) peers_fake = atoi(getenv("PEERS"));
  audio_log = getenv("AUDIO_LOG") != NULL;
  int veh = getenv("VEH") ? atoi(getenv("VEH")) : 0, cond = getenv("COND") ? atoi(getenv("COND")) : 0;
  host_sd = getenv("SD") != NULL;
  for (int i = 16; i < 232; i++) palette[i] = c565((uint8_t)i);   /* firmware default colour cube */
  skipass_madness_init();
  if (!strcmp(argv[1], "title")) {
    int c = atoi(argv[2]);
    for (int i = 0; i < c; i++) { host_in = PRG32_BTN_RIGHT; frame(); host_in = 0; frame(); }
    frame();
    if (argc > 4) { host_in = PRG32_BTN_A; frame(); host_in = 0; g.sel_veh = veh; g.sel_cond = cond; show_title(); frame(); }
    save(argv[3]);
    return 0;
  }
  if (!strcmp(argv[1], "render")) {
    int c = atoi(argv[2]), ms = atoi(argv[3]);
    const char *keys = argc > 5 ? argv[5] : "";
    for (int i = 0; i < c; i++) { host_in = PRG32_BTN_RIGHT; frame(); host_in = 0; frame(); }
    host_in = PRG32_BTN_A; frame(); host_in = 0; frame();
    g.sel_veh = veh; g.sel_cond = cond;
    host_in = PRG32_BTN_A; frame(); host_in = 0; frame();
    int n = 0, auto_pilot = !strcmp(keys, "auto");
    for (uint32_t t = 0; t < (uint32_t)ms; t += 33, n++) {
      if (auto_pilot) host_in = (g.mode == PLAY) ? autopilot() : 0;
      else { size_t L = strlen(keys); host_in = L ? key(keys[(size_t)n < L ? n : L - 1]) : 0; }
      frame();
    }
    save(argv[4]);
    rect_calls = rect_px = 0; skipass_madness_draw();
    printf("last frame: %ld rects, %ld px\n", rect_calls, rect_px);
    printf("mode %d s %d m x %d v %d km/h alt %d h %d crashes %d run %u limit %u\n", g.mode, (int)(p.s / 100), (int)p.x, p.v * 36 / 1000,
           (int)(p.alt / 100), p.h / 16, g.crashes, g.run_ms, g.limit_ms);
    return 0;
  }
  if (!strcmp(argv[1], "sim")) {   /* every piste with every vehicle; SEEDS runs vary the crowd's timing */
    int seeds = getenv("SEEDS") ? atoi(getenv("SEEDS")) : 1;
    for (int c = 0; c < 6; c++) for (int vh = 0; vh < NVEH; vh++) {
      int falls = 0, worst = 0, maxk = 0, maxg = 0; long total = 0;
      for (int sd = 0; sd < seeds; sd++) {
      g.course = c; g.sel_veh = vh; g.sel_cond = cond;
      begin_run(0);
      g.mode = PLAY;
      int steps = 0;
      for (int i = 0; i < nob; i++) if (MOVING(ob[i].type)) ob[i].phase = (uint16_t)((ob[i].phase + sd * 977) % 5760);
      while (p.s < c_len && steps < 20000) {
        g.now += DT;
        update_objects();
        uint32_t a = autopilot();
        physics_step(a, a, ap_steer);
        if (g.mode == CRASH) {
          if (getenv("WHY")) printf("  %s fall %d at %d m x %d slip %d\n", VNAME[vh], g.crash_reason, (int)(p.s / 100), (int)p.x, p.slip);
          for (int k = 0; k < 48; k++) tumble();
          recover(); g.mode = PLAY; steps += 48;
        }
        steps++;
        if (getenv("TRACE") && atoi(getenv("TRACE")) == c * 10 + vh && steps % 30 == 0)
          printf("  t %5.1f s %5d m v %3d km/h grade %3d%% hw %4d x %5d h %4d lat %4d load %4d slip %4d env %02x\n", steps * 0.033, (int)(p.s / 100), p.v * 36 / 1000,
                 lerp16(c_sin, p.s) * 100 / 4096, lerp16(c_hw, p.s), (int)p.x, p.h / 16, p.lat, p.load, p.slip, c_env[p.s / STEP]);
        int k = p.v * 36 / 1000; if (k > maxk) maxk = k;
        if (!p.air && p.load > maxg) maxg = p.load;
      }
      falls += g.crashes; total += steps; if (steps > worst) worst = steps;
      }
      double t = total * 0.033 / seeds;
      printf("%s %-16s %-9s %4d m drop %3d m  time %5.1f s (worst %5.1f)  falls %.1f  top %d km/h  avg %d km/h  max %.1f g\n", PCODE[c], PNAME[c], VNAME[vh], (int)(c_len / 100),
             TOP_M[c] - BOT_M[c], t, worst * 0.033, (double)falls / seeds, maxk, (int)(c_len / 100 * 3.6 / t), maxg / 981.0);
    }
    return 0;
  }
  if (!strcmp(argv[1], "run")) {   /* whole runs through the real update and draw: records, ghost, card */
    for (int k = 0; k < 2; k++) {
      g.course = 0; g.sel_veh = veh; g.sel_cond = cond;
      begin_run(0);
      while (g.mode != WIN && g.mode != OVER) { host_in = 0; g.assist = 1; if (g.mode == PLAY) host_in = autopilot() & (PRG32_BTN_UP | PRG32_BTN_DOWN | PRG32_BTN_B); frame(); }
      printf("run %d: mode %d time %u ms, record %d, ghost %d points %u ms\n", k, g.mode, g.run_ms, g.record, ghost.h.n, ghost.h.ms);
      for (int i = 0; i < 90; i++) { host_in = 0; frame(); }
    }
    records_t check;
    if (prg32_save_read(0, &check, sizeof check) != (int)sizeof check || !check.best[0][veh]) { fprintf(stderr, "record not saved\n"); return 1; }
    memset(&ghost, 0, sizeof ghost); ghost_load(0);
    if (!ghost.h.n || ghost.h.ms != check.best[0][veh]) { fprintf(stderr, "ghost not saved\n"); return 1; }
    if (host_sd) {
      saves[1].used = 0; memset(&ghost, 0, sizeof ghost); ghost_load(0);
      if (!ghost.h.n) { fprintf(stderr, "ghost not on the card\n"); return 1; }
      for (int i = 0; i < 24; i++) if (card[i].name[0]) printf("card: %s %u bytes\n", card[i].name, card[i].size);
      if (getenv("CSV")) for (int i = 0; i < 24; i++) if (!strncmp(card[i].name, "RUN-", 4)) fwrite(card[i].data, 1, card[i].size, stdout);
    }
    return 0;
  }
  if (!strcmp(argv[1], "phys")) {   /* an endless even slope: the speed must settle where gravity = friction + drag */
    int bad = 0;
    build_course(0); nob = 0;
    static const int GRADE[3] = {600, 1000, 1500};   /* sine, Q12: 15, 25 and 39 % */
    for (int gr = 0; gr < 3; gr++) for (int vh = 0; vh < NVEH; vh++) for (int tuck = 0; tuck < 2; tuck++) {
      double sn = GRADE[gr] / 4096.0, cs = sqrt(1 - sn * sn);
      for (int i = 0; i < MAXS; i++) { c_sin[i] = (int16_t)GRADE[gr]; c_cos[i] = (int16_t)(cs * 4096); c_phi[i] = 0; c_env[i] = 0; c_hw[i] = 1500; c_alt[i] = 200000 - (int32_t)(i * STEP * sn / cs); }
      g.veh = (uint8_t)vh; g.cond = C_CLEAR; g.mode = PLAY;
      memset(&p, 0, sizeof p); p.s = 20000; p.v = 500; p.vs = 500 * 256; p.alt = ground_at(p.s);
      for (int i = 0; i < 4000; i++) {
        physics_step(tuck ? PRG32_BTN_UP : 0, 0, 0);
        if (p.s > 60000) { p.s -= 30000; p.alt = ground_at(p.s); }
      }
      double a = 981 * (sn - MU[vh][0] / 4096.0 * cs), want = a > 0 ? sqrt(a * DRAG[vh][tuck]) : 0, err = (p.v - want) / (want > 100 ? want : 100);
      printf("grade %2d%% %-9s %-7s settles at %5.1f km/h, theory %5.1f km/h\n", (int)(sn / cs * 100), VNAME[vh], tuck ? "tucked" : "upright", p.v * 0.036, want * 0.036);
      if (g.mode != PLAY || err > 0.04 || err < -0.04) bad++;
    }
    if (bad) { fprintf(stderr, "%d speeds off by more than 4%%\n", bad); return 1; }
    return 0;
  }
  if (!strcmp(argv[1], "seen")) {   /* the rider must be in the picture in every frame of every piste */
    int frames = 0, lost = 0, most = 0;
    for (int c = 0; c < 6; c++) {
      g.course = c; g.sel_veh = c % NVEH; g.sel_cond = c % NCOND;
      begin_run(0); g.mode = PLAY; g.last_ms = g.now = host_ms;
      while (p.s < c_len) {
        host_ms += DT; g.now += DT; g.last_ms = g.now;
        update_objects();
        uint32_t a = autopilot();
        physics_step(a, a, ap_steer);
        if (g.mode == CRASH) { for (int k = 0; k < 48; k++) tumble(); recover(); g.mode = PLAY; }
        if (++frames % 3) continue;
        player_drawn = 0;
        scene();
        int ok = 0;
        for (int i = 0; i < ndl; i++) if (dl[i].kind == D_PLAYER) ok = player_drawn > 60;
        if (ndl > most) most = ndl;
        if (!ok) { if (getenv("WHY")) printf("%s %d m: %d items, not drawn\n", PCODE[c], (int)(p.s / 100), ndl); lost++; }
      }
    }
    printf("rider missing in %d of %d frames, longest draw list %d of %d\n", lost, frames / 3, most, DL_MAX);
    return lost != 0;
  }
  if (!strcmp(argv[1], "plan")) {
    printf("course,sample,u_m,v_m,alt_m,half_width_m,env\n");
    for (int c = 0; c < 6; c++) {
      build_course(c);
      for (int i = 0; i < c_n; i++) printf("%d,%d,%d,%d,%d,%d,%d\n", c, i, (int)(c_u[i] / 100), (int)(c_v[i] / 100), (int)(c_alt[i] / 100), c_hw[i] / 100, c_env[i]);
    }
    return 0;
  }
  if (!strcmp(argv[1], "fuzz")) {
    int secs = atoi(argv[2]);
    srand(7);
    uint32_t hold = 0;
    for (int i = 0; i < secs * 30; i++) {
      if (rand() % 6 == 0) hold = (uint32_t)rand() & 0x7f;
      host_in = hold;
      if (rand() % 90 == 0) host_key = (rand() % 128) | (rand() % 4 << 8);
      if (rand() % 200 == 0) host_analog = rand() % 2;
      host_axis = rand() % 255 - 127;
      if (rand() % 400 == 0) host_ms += (uint32_t)(rand() % 3000);
      frame();
    }
    printf("fuzz ok: mode %d course %d s %d\n", g.mode, g.course, (int)p.s);
    return 0;
  }
  return 2;
}
