/* Keep one wlr virtual pointer attached to a Wayland seat until killed. */
#include <stdio.h>
#include <string.h>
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
int main(void) {
  struct wl_display *dpy = wl_display_connect(NULL); if (!dpy) { fprintf(stderr, "no display\n"); return 1; }
  wl_registry_add_listener(wl_display_get_registry(dpy), &L, NULL); wl_display_roundtrip(dpy);
  if (!mgr) { fprintf(stderr, "no virtual pointer manager\n"); return 1; }
  zwlr_virtual_pointer_manager_v1_create_virtual_pointer(mgr, seat); wl_display_flush(dpy);
  while (wl_display_dispatch(dpy) != -1) {}
  return 0;
}
