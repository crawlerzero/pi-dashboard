"""Console cursor suppression.

The getty on tty1 still owns the virtual console while we write
directly to /dev/fb0; the kernel's cursor-blink timer redraws the VT
cursor over our frames. Sending the standard "cursor invisible" escape
(``ESC[?25l``) to the VT stops that. A console redraw (e.g. a getty
re-prompt) can re-enable it, so the app re-sends it on each data tick.
Re-enable manually with ``setterm -cursor on`` on the console.
"""

from __future__ import annotations

import os

_CURSOR_OFF = b"\x1b[?25l"


def hide_console_cursor(tty: str = "/dev/tty1") -> bool:
    """Hide the kernel console cursor on *tty*; True on success."""
    try:
        fd = os.open(tty, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        os.write(fd, _CURSOR_OFF)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)
