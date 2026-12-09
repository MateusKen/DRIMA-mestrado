import math

import customtkinter as ctk
from PIL import Image, ImageDraw

DIRECTIONS = ("E", "NE", "N", "NW", "W", "SW", "S", "SE", "X")

TILE_LAYOUT = (
    ("NW", 0, 0), ("N", 0, 1), ("NE", 0, 2),
    ("W", 1, 0), ("X", 1, 1), ("E", 1, 2),
    ("SW", 2, 0), ("S", 2, 1), ("SE", 2, 2),
)

ARROW_VECTORS = {"E": (1, 0), "NE": (1, -1), "N": (0, -1), "NW": (-1, -1),
                 "W": (-1, 0), "SW": (-1, 1), "S": (0, 1), "SE": (1, 1)}
ARROW_SIZE = 22
ARROW_CANVAS = 96
_arrow_cache = {}

AGENT_COLORS = {"R": "#0000ff", "D": "#ff0000"}

PALETTES = {
    "R": {"fill": "#17275a", "fill_hover": "#1e3272", "border": "#4a74ff", "entry": "#0d1838"},
    "D": {"fill": "#4f1a1d", "fill_hover": "#622125", "border": "#ff5a5f", "entry": "#300f11"},
}

IDLE_FILL = "#2a2d33"
IDLE_FILL_HOVER = "#31353c"
IDLE_BORDER = "#3a3f47"
IDLE_BORDER_HOVER = "#56606d"
MUTED_TEXT = "#7d8590"
ACTIVE_TEXT = "#f3f4f6"
WARNING_TEXT = "#f0b429"

TILE_SIZE = 84
TILE_GAP = 4
TOTAL_TOLERANCE = 0.05


def format_percent(value):
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def parse_number(text):
    return float(text.strip().replace(",", "."))


def arrow_image(direction, color):
    key = (direction, color)
    if key in _arrow_cache:
        return _arrow_cache[key]

    image = Image.new("RGBA", (ARROW_CANVAS, ARROW_CANVAS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    dx, dy = ARROW_VECTORS[direction]
    length = math.hypot(dx, dy)
    unit_x, unit_y = dx / length, dy / length
    center, reach, head, stroke = ARROW_CANVAS / 2, 34, 24, 8

    tail = (center - unit_x * reach, center - unit_y * reach)
    tip = (center + unit_x * reach, center + unit_y * reach)
    segments = [(tail, tip)]
    for angle in (math.radians(140), math.radians(-140)):
        head_x = unit_x * math.cos(angle) - unit_y * math.sin(angle)
        head_y = unit_x * math.sin(angle) + unit_y * math.cos(angle)
        segments.append((tip, (tip[0] + head_x * head, tip[1] + head_y * head)))

    radius = stroke / 2
    for start, end in segments:
        draw.line([start, end], fill=color, width=stroke)
        for x, y in (start, end):
            draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)

    _arrow_cache[key] = ctk.CTkImage(light_image=image, dark_image=image, size=(ARROW_SIZE, ARROW_SIZE))
    return _arrow_cache[key]


class DirectionTile(ctk.CTkFrame):
    def __init__(self, master, direction, on_click):
        super().__init__(master, width=TILE_SIZE, height=TILE_SIZE, corner_radius=10, border_width=2,
                         fg_color=IDLE_FILL, border_color=IDLE_BORDER, cursor="hand2")
        self.direction = direction
        self._on_click = on_click
        self._hovered = False
        self._state = None
        self._applied_colors = None

        if direction == "X":
            self.icon = ctk.CTkLabel(self, text="", width=40, height=40, corner_radius=0,
                                     fg_color=AGENT_COLORS["R"], text_color="white",
                                     font=ctk.CTkFont(size=11, weight="bold"))
            self.icon.place(relx=0.5, rely=0.4, anchor="center")
        else:
            self.icon = ctk.CTkLabel(self, text="", image=arrow_image(direction, MUTED_TEXT),
                                     width=ARROW_SIZE, height=ARROW_SIZE)
            self.icon.place(relx=0.5, rely=0.38, anchor="center")

        self.caption = ctk.CTkLabel(self, text="", text_color=MUTED_TEXT, height=16,
                                    font=ctk.CTkFont(size=11))
        self.entry_var = ctk.StringVar()
        self.entry = ctk.CTkEntry(self, textvariable=self.entry_var, width=46, height=22, corner_radius=6,
                                  border_width=1, justify="center", text_color=ACTIVE_TEXT,
                                  font=ctk.CTkFont(size=11))
        self.percent_sign = ctk.CTkLabel(self, text="%", text_color=ACTIVE_TEXT, width=10, height=16,
                                         font=ctk.CTkFont(size=11))

        for widget in (self, self.icon, self.caption, self.percent_sign):
            widget.bind("<Button-1>", lambda event: self._on_click(self.direction))
        for widget in (self, self.icon, self.caption, self.percent_sign, self.entry):
            widget.bind("<Enter>", self._handle_enter)
            widget.bind("<Leave>", self._handle_leave)

    def render(self, kind, active, caption, show_entry, agent_name=""):
        self._state = (kind, active, caption, show_entry, agent_name)
        palette = PALETTES[kind]
        if active:
            fill = palette["fill_hover"] if self._hovered else palette["fill"]
            border = palette["border"]
        else:
            fill = IDLE_FILL_HOVER if self._hovered else IDLE_FILL
            border = IDLE_BORDER_HOVER if self._hovered else IDLE_BORDER
        if self._applied_colors != (fill, border):
            self.configure(fg_color=fill, border_color=border)
            self._applied_colors = (fill, border)

        text_color = ACTIVE_TEXT if active else MUTED_TEXT
        if self.direction == "X":
            self.icon.configure(text=agent_name, fg_color=AGENT_COLORS[kind])
        else:
            self.icon.configure(image=arrow_image(self.direction, text_color))

        if show_entry:
            self.caption.place_forget()
            self.entry.configure(fg_color=palette["entry"], border_color=palette["border"])
            self.entry.place(relx=0.5, rely=0.8, x=-6, anchor="center")
            self.percent_sign.place(relx=0.5, rely=0.8, x=24, anchor="center")
        else:
            self.entry.place_forget()
            self.percent_sign.place_forget()
            self.caption.configure(text=caption, text_color=text_color)
            self.caption.place(relx=0.5, rely=0.8, anchor="center")

    def focus_entry(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _handle_enter(self, event):
        if not self._hovered:
            self._hovered = True
            self._rerender()

    def _handle_leave(self, event):
        pointer_x, pointer_y = self.winfo_pointerxy()
        left, top = self.winfo_rootx(), self.winfo_rooty()
        inside = left <= pointer_x < left + self.winfo_width() and top <= pointer_y < top + self.winfo_height()
        if self._hovered and not inside:
            self._hovered = False
            self._rerender()

    def _rerender(self):
        if self._state is not None:
            self.render(*self._state)


class DirectionPicker(ctk.CTkFrame):
    def __init__(self, master, on_change=None):
        super().__init__(master, fg_color="transparent")
        self._on_change = on_change
        self._kind = "R"
        self._agent_name = ""
        self._active = set(DIRECTIONS)
        self._single = "N"
        self._custom = False
        self._exact_values = {}

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack()
        self._tiles = {}
        for direction, row, column in TILE_LAYOUT:
            tile = DirectionTile(grid, direction, self._toggle)
            tile.grid(row=row, column=column, padx=TILE_GAP, pady=TILE_GAP)
            tile.entry_var.trace_add("write", lambda *_: self._refresh_footer())
            self._tiles[direction] = tile

        self._footer = ctk.CTkFrame(self, fg_color="transparent")
        self._custom_var = ctk.BooleanVar(value=False)
        self._custom_switch = ctk.CTkSwitch(self._footer, text="Custom weights", variable=self._custom_var,
                                            command=self._handle_custom_switch, font=ctk.CTkFont(size=12))
        self._custom_switch.grid(row=0, column=0, sticky="w")
        self._summary = ctk.CTkLabel(self._footer, text="", text_color=MUTED_TEXT, font=ctk.CTkFont(size=12))
        self._summary.grid(row=0, column=1, sticky="e")
        self._scale_hint = ctk.CTkLabel(self._footer, text="Weights will be scaled to 100% on save.",
                                        text_color=WARNING_TEXT, font=ctk.CTkFont(size=11), height=16)
        self._footer.grid_columnconfigure(1, weight=1)

        self._refresh()

    def set_agent(self, kind, name):
        self._kind = kind
        self._agent_name = name
        if kind == "R":
            self._footer.pack(fill="x", padx=TILE_GAP, pady=(10, 0))
        else:
            self._footer.pack_forget()
        self._refresh()

    def load_pattern(self, pattern):
        probabilities = dict(zip(DIRECTIONS, pattern))
        if self._kind == "D":
            self._single = max(DIRECTIONS, key=lambda direction: probabilities[direction])
            self._refresh()
            return

        self._active = {direction for direction, value in probabilities.items() if value > 1e-12} or set(DIRECTIONS)
        values = [probabilities[direction] for direction in self._active]
        self._custom = not all(math.isclose(value, values[0], rel_tol=1e-6, abs_tol=1e-12) for value in values)
        self._custom_var.set(self._custom)
        self._exact_values = {}
        if self._custom:
            for direction in self._active:
                text = format_percent(probabilities[direction] * 100)
                self._exact_values[direction] = (text, probabilities[direction])
                self._tiles[direction].entry_var.set(text)
        self._refresh()

    def has_selection(self):
        return self._kind == "D" or bool(self._active)

    def get_pattern(self):
        if self._kind == "D":
            return [1.0 if direction == self._single else 0.0 for direction in DIRECTIONS]
        if not self._active:
            raise ValueError("Select at least one direction.")
        if not self._custom:
            share = 1.0 / len(self._active)
            return [share if direction in self._active else 0.0 for direction in DIRECTIONS]

        weights = {}
        for direction in self._active:
            text = self._tiles[direction].entry_var.get().strip()
            exact = self._exact_values.get(direction)
            if exact is not None and exact[0] == text:
                weights[direction] = exact[1]
                continue
            try:
                value = parse_number(text) if text else 0.0
            except ValueError:
                raise ValueError(f"'{text}' is not a valid weight for {direction}.")
            if value < 0:
                raise ValueError(f"The weight for {direction} cannot be negative.")
            weights[direction] = value / 100
        total = sum(weights.values())
        if total <= 0:
            raise ValueError("Give at least one direction a weight above zero.")
        return [weights.get(direction, 0.0) / total for direction in DIRECTIONS]

    def _toggle(self, direction):
        if self._kind == "D":
            self._single = direction
        elif direction in self._active:
            self._active.discard(direction)
        else:
            self._active.add(direction)
            if self._custom:
                remainder = max(0.0, 100.0 - self._custom_total(exclude=direction))
                self._exact_values.pop(direction, None)
                self._tiles[direction].entry_var.set(format_percent(remainder))
        self._refresh()
        if self._kind == "R" and self._custom and direction in self._active:
            self._tiles[direction].focus_entry()
        self._notify()

    def _handle_custom_switch(self):
        self._custom = self._custom_var.get()
        self._exact_values = {}
        if self._custom and self._active:
            share = format_percent(100.0 / len(self._active))
            for direction in self._active:
                self._tiles[direction].entry_var.set(share)
        self._refresh()
        self._notify()

    def _custom_total(self, exclude=None):
        total = 0.0
        for direction in self._active:
            if direction == exclude:
                continue
            try:
                total += parse_number(self._tiles[direction].entry_var.get() or "0")
            except ValueError:
                pass
        return total

    def _custom_values_are_valid(self):
        for direction in self._active:
            text = self._tiles[direction].entry_var.get().strip()
            if not text:
                continue
            try:
                if parse_number(text) < 0:
                    return False
            except ValueError:
                return False
        return True

    def _refresh(self):
        for direction, tile in self._tiles.items():
            idle_caption = "Stay" if direction == "X" else direction
            if self._kind == "D":
                tile.render("D", direction == self._single, idle_caption, False, self._agent_name)
                continue
            active = direction in self._active
            caption = idle_caption
            if active and not self._custom:
                caption = f"{format_percent(100.0 / len(self._active))}%"
            tile.render("R", active, caption, active and self._custom, self._agent_name)
        self._refresh_footer()

    def _refresh_footer(self):
        if self._kind != "R":
            return
        if not self._custom:
            self._summary.configure(text=f"{len(self._active)} of 9 directions", text_color=MUTED_TEXT)
            self._scale_hint.grid_forget()
            return
        if not self._custom_values_are_valid():
            self._summary.configure(text="Invalid value", text_color=WARNING_TEXT)
            self._scale_hint.grid_forget()
            return
        total = self._custom_total()
        off_target = abs(total - 100.0) > TOTAL_TOLERANCE
        self._summary.configure(text=f"Total {format_percent(round(total, 1))}%",
                                text_color=WARNING_TEXT if off_target else MUTED_TEXT)
        if off_target and total > 0:
            self._scale_hint.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        else:
            self._scale_hint.grid_forget()

    def _notify(self):
        if self._on_change is not None:
            self._on_change()
