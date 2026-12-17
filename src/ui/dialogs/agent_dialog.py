import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox

import customtkinter as ctk

from ui.widgets.direction_picker import DirectionPicker, MUTED_TEXT, parse_number

TYPE_LABELS = {"R": "Random", "D": "Deterministic"}


@dataclass
class AgentDraft:
    kind: str
    position: tuple | None
    delta_p: float | None
    pattern: list


class AgentDialog(ctk.CTkToplevel):
    def __init__(self, master, spawner, on_submit, agent=None, position=None, delta_p_mode="Global"):
        super().__init__(master)
        self.withdraw()
        self._master = master
        self._spawner = spawner
        self._on_submit = on_submit
        self._agent = agent
        self._initial_delta_p_text = ""

        editing = agent is not None
        self.title(f"Edit Agent {agent.nome}" if editing else "Add New Agent")
        self.resizable(False, False)
        self.transient(master)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="x", padx=22, pady=(18, 0))

        if editing:
            self._build_summary(body)
        else:
            self._build_type_and_position(body, position)
        self._build_delta_p(body, delta_p_mode)

        self._direction_title = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=13, weight="bold"), height=20)
        self._direction_title.pack(pady=(18, 0))
        self._direction_hint = ctk.CTkLabel(body, text="", text_color=MUTED_TEXT, font=ctk.CTkFont(size=11),
                                            height=16)
        self._direction_hint.pack(pady=(0, 8))

        self._picker = DirectionPicker(body, on_change=self._update_submit_state)
        self._picker.pack()

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=22, pady=20)
        ctk.CTkButton(buttons, text="Cancel", width=120, fg_color="transparent", border_width=1,
                      border_color="#4b5563", hover_color="#30343b", command=self.close).pack(side="right")
        self._submit_button = ctk.CTkButton(buttons, text="Save" if editing else "Add", width=120,
                                            command=self._submit)
        self._submit_button.pack(side="right", padx=(0, 8))

        if editing:
            self._apply_kind(agent.tipo)
            self._picker.load_pattern(agent.padrao_movimento)
        else:
            self._apply_kind(self._kind_var.get())

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda event: self.close())
        self._show_centered()

    def close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        try:
            if self._master.winfo_exists():
                self._master.grab_set()
        except tk.TclError:
            pass

    def _build_summary(self, parent):
        agent = self._agent
        x, y = agent.posicao
        ctk.CTkLabel(parent, text=agent.nome, font=ctk.CTkFont(size=20, weight="bold"), height=26).pack()
        ctk.CTkLabel(parent, text=f"{TYPE_LABELS.get(agent.tipo, agent.tipo)}  ·  position ({x}, {y})",
                     text_color=MUTED_TEXT, font=ctk.CTkFont(size=12), height=18).pack()

    def _build_type_and_position(self, parent, position):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x")

        type_frame = ctk.CTkFrame(row, fg_color="transparent")
        type_frame.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(type_frame, text="Agent Type", font=ctk.CTkFont(size=13, weight="bold")).pack()
        self._kind_var = ctk.StringVar(value="R")
        for kind in ("R", "D"):
            ctk.CTkRadioButton(type_frame, text=f"{TYPE_LABELS[kind]} ({kind})", variable=self._kind_var,
                               value=kind, command=lambda: self._apply_kind(self._kind_var.get())
                               ).pack(anchor="w", padx=10, pady=2)

        position_frame = ctk.CTkFrame(row, fg_color="transparent")
        position_frame.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(position_frame, text="Position (X, Y)", font=ctk.CTkFont(size=13, weight="bold")).pack()
        entries = ctk.CTkFrame(position_frame, fg_color="transparent")
        entries.pack(pady=4)
        self._entry_x = ctk.CTkEntry(entries, width=60, placeholder_text="X", justify="center")
        self._entry_x.pack(side="left", padx=4)
        self._entry_y = ctk.CTkEntry(entries, width=60, placeholder_text="Y", justify="center")
        self._entry_y.pack(side="left", padx=4)
        if position is not None:
            self._entry_x.insert(0, str(position[0]))
            self._entry_y.insert(0, str(position[1]))
        ctk.CTkLabel(position_frame, text="(Optional)", text_color=MUTED_TEXT, font=ctk.CTkFont(size=10),
                     height=14).pack()

    def _build_delta_p(self, parent, delta_p_mode):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", pady=(14, 0))
        ctk.CTkLabel(frame, text="Influence (Δp)", font=ctk.CTkFont(size=13, weight="bold")).pack()
        placeholder = "" if self._agent is not None else "e.g., 0.1 (Optional)"
        self._entry_delta_p = ctk.CTkEntry(frame, width=140, placeholder_text=placeholder, justify="center")
        self._entry_delta_p.pack(pady=(4, 0))
        if self._agent is not None and self._agent.delta_p is not None:
            self._initial_delta_p_text = f"{self._agent.delta_p:.6g}"
            self._entry_delta_p.insert(0, self._initial_delta_p_text)
        if delta_p_mode == "Global":
            ctk.CTkLabel(frame, text="Ignored while the Δp mode is Global", text_color=MUTED_TEXT,
                         font=ctk.CTkFont(size=11), height=16).pack(pady=(4, 0))

    def _apply_kind(self, kind):
        if self._agent is not None:
            name = self._agent.nome
        else:
            name = self._spawner._get_next_name(kind)
        self._picker.set_agent(kind, name)
        if kind == "R":
            self._direction_title.configure(text="Directions")
            self._direction_hint.configure(text="Click the tiles to turn directions on or off")
        else:
            self._direction_title.configure(text="Direction")
            self._direction_hint.configure(text="Click a tile to choose where the agent moves")
        self._update_submit_state()

    def _update_submit_state(self):
        self._submit_button.configure(state="normal" if self._picker.has_selection() else "disabled")

    def _read_position(self):
        x_text, y_text = self._entry_x.get().strip(), self._entry_y.get().strip()
        if not x_text and not y_text:
            return None
        if not x_text or not y_text:
            raise ValueError("Fill in both X and Y, or leave both empty.")
        try:
            x, y = int(x_text), int(y_text)
        except ValueError:
            raise ValueError("X and Y must be whole numbers.")
        width, height = self._spawner.world.largura, self._spawner.world.altura
        if not 0 <= x < width:
            raise ValueError(f"X must be between 0 and {width - 1}.")
        if not 0 <= y < height:
            raise ValueError(f"Y must be between 0 and {height - 1}.")
        return x, y

    def _read_delta_p(self):
        text = self._entry_delta_p.get().strip()
        if self._agent is not None and text == self._initial_delta_p_text:
            return self._agent.delta_p
        if not text:
            if self._agent is not None:
                raise ValueError("Enter a value for Δp.")
            return None
        try:
            value = parse_number(text)
        except ValueError:
            raise ValueError("Δp must be a number.")
        if value < 0:
            raise ValueError("Δp cannot be negative.")
        return value

    def _collect(self):
        if self._agent is not None:
            kind, position = self._agent.tipo, tuple(self._agent.posicao)
        else:
            kind, position = self._kind_var.get(), self._read_position()
        return AgentDraft(kind=kind, position=position, delta_p=self._read_delta_p(),
                          pattern=self._picker.get_pattern())

    def _submit(self):
        if not self._picker.has_selection():
            return
        try:
            draft = self._collect()
        except ValueError as error:
            messagebox.showerror("Invalid value", str(error), parent=self)
            return
        try:
            self._on_submit(draft)
        except Exception as error:
            messagebox.showerror("Error", f"Could not save the agent:\n{error}", parent=self)
            return
        self.close()

    def _show_centered(self):
        self.update_idletasks()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        x = self._master.winfo_rootx() + (self._master.winfo_width() - width) // 2
        y = self._master.winfo_rooty() + (self._master.winfo_height() - height) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self.grab_set)
