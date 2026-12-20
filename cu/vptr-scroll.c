/* Wheel-scroll once through a wlr virtual pointer: cu-vptr-scroll X Y W H STEPS (STEPS > 0 scrolls down). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "wlr-virtual-pointer-unstable-v1-client-protocol.h"
static struct wl_seat *seat; static struct zwlr_virtual_pointer_manager_v1 *mgr;
static void g(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) {
  if (!strcmp(i, wl_seat_interface.name) && !seat) seat = wl_registry_bind(r, n, &wl_seat_interface, 1);
  if (!strcmp(i, zwlr_virtual_pointer_manager_v1_interface.name)) mgr = wl_registry_bind(r, n, &zwlr_virtual_pointer_manager_v1_interface, 1);
}
static void gr(void *d, struct wl_registry *r, uint32_t n) {}
static const struct wl_registry_listener L = { g, gr };
static uint32_t ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
int main(int c, char **v) {
  if (c != 6) { fprintf(stderr, "usage: cu-vptr-scroll X Y W H STEPS\n"); return 2; }
  int x = atoi(v[1]), y = atoi(v[2]), w = atoi(v[3]), h = atoi(v[4]), n = atoi(v[5]);
  struct wl_display *dpy = wl_display_connect(NULL); if (!dpy) { fprintf(stderr, "no display\n"); return 1; }
  wl_registry_add_listener(wl_display_get_registry(dpy), &L, NULL); wl_display_roundtrip(dpy);
  if (!mgr) { fprintf(stderr, "no virtual pointer manager\n"); return 1; }
  struct zwlr_virtual_pointer_v1 *p = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(mgr, seat);
  wl_display_roundtrip(dpy);
  zwlr_virtual_pointer_v1_motion_absolute(p, ms(), x, y, w, h); zwlr_virtual_pointer_v1_frame(p);
  wl_display_roundtrip(dpy); usleep(50000);
  int dir = n < 0 ? -1 : 1; if (n < 0) n = -n;
  for (int k = 0; k < n; k++) {
    zwlr_virtual_pointer_v1_axis_source(p, WL_POINTER_AXIS_SOURCE_WHEEL);
    zwlr_virtual_pointer_v1_axis_discrete(p, ms(), WL_POINTER_AXIS_VERTICAL_SCROLL, wl_fixed_from_int(15 * dir), dir);
    zwlr_virtual_pointer_v1_frame(p); wl_display_roundtrip(dpy); usleep(40000);
  }
  zwlr_virtual_pointer_v1_destroy(p); wl_display_roundtrip(dpy); wl_display_disconnect(dpy);
  return 0;
}
