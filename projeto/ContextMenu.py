import tkinter as tk

import customtkinter as ctk

MENU_FILL = "#2b2b2f"
MENU_BORDER = "#3e3e45"
ITEM_HOVER = "#3a3a41"
ITEM_TEXT = "#e8e8ec"
DANGER_TEXT = "#f2777a"
HEADER_TEXT = "#8b8b94"
TRANSPARENT_KEY = "#010203"
MENU_WIDTH = 220
REVEAL_DELAY_MS = 30
FOCUS_GUARD_MS = 200


class ContextMenu:
    def __init__(self, master, header=None):
        self._master = master
        self._header = header
        self._entries = []
        self._window = None
        self._previous_grab = None
        self._on_close = None

    def add_item(self, label, command, danger=False):
        self._entries.append(("item", label, command, danger))

    def add_separator(self):
        self._entries.append(("separator",))

    def show(self, x_root, y_root, on_close=None):
        self._on_close = on_close
        window = ctk.CTkToplevel(self._master)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.configure(fg_color=TRANSPARENT_KEY)
        try:
            window.attributes("-transparentcolor", TRANSPARENT_KEY)
            corner_radius = 10
        except tk.TclError:
            window.configure(fg_color=MENU_FILL)
            corner_radius = 0
        self._window = window

        body = ctk.CTkFrame(window, fg_color=MENU_FILL, bg_color=TRANSPARENT_KEY, border_color=MENU_BORDER,
                            border_width=1, corner_radius=corner_radius)
        body.pack()
        content = ctk.CTkFrame(body, fg_color="transparent")
        content.pack(padx=6, pady=6)

        if self._header:
            ctk.CTkLabel(content, text=self._header, text_color=HEADER_TEXT, anchor="w", height=22,
                         font=ctk.CTkFont(size=11)).pack(fill="x", padx=10, pady=(2, 2))
            self._build_separator(content)

        for entry in self._entries:
            if entry[0] == "separator":
                self._build_separator(content)
                continue
            _, label, command, danger = entry
            ctk.CTkButton(content, text=label, anchor="w", width=MENU_WIDTH, height=32, corner_radius=6,
                          fg_color="transparent", hover_color=ITEM_HOVER,
                          text_color=DANGER_TEXT if danger else ITEM_TEXT, font=ctk.CTkFont(size=13),
                          command=lambda action=command: self._choose(action)).pack(fill="x")

        window.after(REVEAL_DELAY_MS, lambda: self._reveal(x_root, y_root))

    def close(self):
        window = self._window
        if window is None:
            return
        self._window = None
        try:
            window.grab_release()
            window.destroy()
        except tk.TclError:
            pass
        if self._previous_grab is not None:
            try:
                self._previous_grab.grab_set()
            except tk.TclError:
                pass
            self._previous_grab = None
        if self._on_close is not None:
            self._on_close()

    def _build_separator(self, parent):
        tk.Frame(parent, height=1, bg=MENU_BORDER, bd=0, highlightthickness=0).pack(fill="x", padx=4, pady=5)

    def _reveal(self, x_root, y_root):
        window = self._window
        if window is None:
            return
        window.update_idletasks()
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        screen_width, screen_height = window.winfo_screenwidth(), window.winfo_screenheight()
        x = x_root + 2 if x_root + 2 + width <= screen_width else x_root - width - 2
        y = y_root + 2 if y_root + 2 + height <= screen_height else y_root - height - 2
        window.geometry(f"+{max(0, x)}+{max(0, y)}")
        window.deiconify()
        window.lift()
        window.focus_force()
        self._previous_grab = window.grab_current()
        try:
            window.grab_set()
        except tk.TclError:
            pass
        window.bind("<ButtonPress>", self._handle_press)
        window.bind("<Escape>", lambda event: self.close())
        window.after(FOCUS_GUARD_MS, self._watch_focus)

    def _watch_focus(self):
        window = self._window
        if window is None:
            return
        window.bind("<FocusOut>", self._handle_focus_out)

    def _handle_press(self, event):
        window = self._window
        if window is None:
            return
        left, top = window.winfo_rootx(), window.winfo_rooty()
        inside = left <= event.x_root < left + window.winfo_width() and top <= event.y_root < top + window.winfo_height()
        if not inside:
            self.close()

    def _handle_focus_out(self, event):
        window = self._window
        if window is None or event.widget is not window:
            return
        window.after(1, self._close_if_unfocused)

    def _close_if_unfocused(self):
        window = self._window
        if window is None:
            return
        try:
            focused = window.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        if focused is None or focused.winfo_toplevel() is not window:
            self.close()

    def _choose(self, action):
        self.close()
        self._master.after_idle(action)
