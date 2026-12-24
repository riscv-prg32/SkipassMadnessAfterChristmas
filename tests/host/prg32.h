/* Minimal host stand-in for the PRG32 cartridge API used by game.c.
 * Only for the host harness in tests/host (rendering previews, autopilot
 * timing and sanitizer fuzzing); the real cartridge uses the SDK header. */
#ifndef HOST_PRG32_H
#define HOST_PRG32_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#define PRG32_BTN_LEFT (1u << 0)
#define PRG32_BTN_RIGHT (1u << 1)
#define PRG32_BTN_UP (1u << 2)
#define PRG32_BTN_DOWN (1u << 3)
#define PRG32_BTN_A (1u << 4)
#define PRG32_BTN_B (1u << 5)
#define PRG32_BTN_START (1u << 6)
#define PRG32_KEY_CHAR_MASK 0x00FFu
#define PRG32_KEY_MOD_CTRL 0x0100u
#define PRG32_KEY_MOD_ALT 0x0200u
#define PRG32_AUDIO_MIX_PER_BUS 1
#define PRG32_SAVE_ERR_NOT_FOUND (-2)
#define PRG32_SAVE_ERR_BUSY (-8)
#define PRG32_SD_READ 0u
#define PRG32_SD_WRITE 1u
#define PRG32_SPRITE_BPP_4 4
#define PRG32_MP_FLAG_ENABLE (1u << 0)

typedef struct {
  const uint8_t *pixels;
  const uint16_t *palette;
  uint16_t width, height, frame_count, palette_count;
  uint8_t bits_per_pixel;
  int16_t transparent_index;
} prg32_indexed_sprite_t;

typedef struct {
  uint32_t player_id;
  int16_t x, y;
  uint16_t sprite, flags;
  uint32_t input, frame, last_seen_ms;
} prg32_player_state_t;

typedef struct { uint32_t size, schema, sequence, timestamp; } prg32_save_info_t;

uint32_t prg32_ticks_ms(void);
int32_t prg32_input_axis_x(void);
int prg32_input_has_analog(void);
uint16_t prg32_read_key(void);
int prg32_save_write(uint32_t slot, uint32_t schema, const void *data, uint32_t size);
int prg32_save_read(uint32_t slot, void *buffer, uint32_t capacity);
int prg32_save_info(uint32_t slot, prg32_save_info_t *info);
int prg32_sd_available(void);
int prg32_sd_open(const char *name, uint32_t mode);
int prg32_sd_read(int handle, void *buffer, uint32_t size);
int prg32_sd_eof(int handle);
int prg32_sd_write(int handle, const void *data, uint32_t size);
int prg32_sd_close(int handle);
int prg32_audio_set_mix_mode(uint8_t mode);
uint8_t prg32_audio_voice_count(void);
int prg32_audio_reserve_voices(uint8_t bus, uint8_t count);
uint32_t prg32_audio_clock_ms(void);
int prg32_audio_note_at(uint32_t at_ms, uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, uint32_t dur);
int prg32_audio_note_handle(uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, uint32_t dur);
int prg32_audio_voice_set_pan(int handle, int8_t pan);
uint32_t prg32_input_read(void);
void prg32_gfx_rect_indexed(int x, int y, int w, int h, uint8_t index);
void prg32_gfx_text8(int x, int y, const char *s, uint16_t fg, uint16_t bg);
void prg32_palette_set(uint8_t index, uint16_t rgb565);
void prg32_sprite_draw_indexed(int x, int y, const prg32_indexed_sprite_t *sprite, uint32_t frame);
void prg32_audio_note_on_pan(uint8_t ch, uint8_t inst, uint8_t note, uint8_t vol, int8_t pan);
void prg32_audio_note_off(uint8_t ch);
void prg32_audio_stop_track(void);
void prg32_audio_stop_all(void);
void prg32_audio_play_track(uint16_t t);
void prg32_audio_set_master_volume(uint8_t v);
void prg32_audio_set_channel_volume(uint8_t ch, uint8_t v);
void prg32_audio_set_channel_pan(uint8_t ch, int8_t pan);
bool prg32_multiplayer_available(void);
void prg32_multiplayer_init(void);
int prg32_multiplayer_join(const char *sig, uint32_t flags);
void prg32_multiplayer_tick(void);
int prg32_multiplayer_set_local_state(int16_t x, int16_t y, uint16_t sprite, uint16_t flags);
int prg32_multiplayer_set_input(uint32_t input);
int prg32_multiplayer_get_peer_count(void);
int prg32_multiplayer_get_peer(int index, prg32_player_state_t *out);
#endif
