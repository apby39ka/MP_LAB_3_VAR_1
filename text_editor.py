import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font
import json, os, re


# =============================================================================
# MODEL
# =============================================================================
class TextEditorModel:
    def __init__(self):
        self.filepath: str | None = None
        self.is_modified: bool = False
        self.settings_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")
        self.font_family: str = "Consolas"
        self.font_size: int = 12
        self._load_settings()

    def read_file(self, path: str) -> str:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def write_file(self, path: str, content: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    def _load_settings(self) -> None:
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.font_family = data.get("font_family", self.font_family)
                self.font_size = int(data.get("font_size", self.font_size))
            except (json.JSONDecodeError, ValueError):
                pass

    def save_settings(self) -> None:
        with open(self.settings_file, "w", encoding="utf-8") as f:
            json.dump({"font_family": self.font_family, "font_size": self.font_size},
                      f, ensure_ascii=False, indent=2)


# =============================================================================
# VIEW
# =============================================================================
class TextEditorView:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Текстовый редактор")
        self.root.geometry("900x650")
        self.root.minsize(600, 400)

        self.font_family_var = tk.StringVar()
        self.font_size_var = tk.StringVar()
        self.search_var = tk.StringVar()
        self.replace_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Готов")
        self.case_sensitive_var = tk.BooleanVar(value=False)

        # Все колбэки через один словарь — Controller подменит их после создания View
        self._cb: dict = {}

        self._build_menu()
        self._build_toolbar()
        self._build_editor()
        self._build_search_panel()
        self._build_statusbar()

    def _cb_call(self, name):
        """Возвращает lambda, которая при вызове ищет колбэк в self._cb."""
        return lambda: self._cb.get(name, lambda: None)()

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="Файл", menu=file_menu)
        file_menu.add_command(label="Новый        Ctrl+N",  command=self._cb_call("new"))
        file_menu.add_command(label="Открыть...   Ctrl+O",  command=self._cb_call("open"))
        file_menu.add_command(label="Сохранить    Ctrl+S",  command=self._cb_call("save"))
        file_menu.add_command(label="Сохранить как...",     command=self._cb_call("save_as"))
        file_menu.add_separator()
        file_menu.add_command(label="Выход",                command=self._cb_call("exit"))

        edit_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="Правка", menu=edit_menu)
        edit_menu.add_command(label="Отменить     Ctrl+Z",  command=lambda: self.text_area.edit_undo())
        edit_menu.add_command(label="Повторить    Ctrl+Y",  command=lambda: self.text_area.edit_redo())
        edit_menu.add_separator()
        edit_menu.add_command(label="Вырезать     Ctrl+X",  command=lambda: self.root.event_generate("<<Cut>>"))
        edit_menu.add_command(label="Копировать   Ctrl+C",  command=lambda: self.root.event_generate("<<Copy>>"))
        edit_menu.add_command(label="Вставить     Ctrl+V",  command=lambda: self.root.event_generate("<<Paste>>"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Выделить всё Ctrl+A",
                              command=lambda: (self.text_area.tag_add(tk.SEL, "1.0", tk.END)))

        view_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="Вид", menu=view_menu)
        view_menu.add_command(label="Поиск и замена  Ctrl+H", command=self._toggle_search_panel)

    def _build_toolbar(self) -> None:
        toolbar = ttk.Frame(self.root, relief=tk.RAISED, padding=3)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(toolbar, text="Шрифт:").pack(side=tk.LEFT, padx=(4, 2))
        self.font_combo = ttk.Combobox(
            toolbar, textvariable=self.font_family_var,
            values=sorted(font.families()), width=22, state="readonly"
        )
        self.font_combo.pack(side=tk.LEFT, padx=2)

        ttk.Label(toolbar, text="Размер:").pack(side=tk.LEFT, padx=(10, 2))
        self.size_spin = ttk.Spinbox(
            toolbar, textvariable=self.font_size_var,
            values=[str(s) for s in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72)],
            width=5, from_=6, to=96
        )
        self.size_spin.pack(side=tk.LEFT, padx=2)

        # ИСПРАВЛЕНИЕ: _cb_call создаёт closure, которая при нажатии ищет актуальный колбэк
        ttk.Button(toolbar, text="Применить", command=self._cb_call("apply_font")).pack(side=tk.LEFT, padx=6)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Button(toolbar, text="Новый",     command=self._cb_call("new")).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Открыть",   command=self._cb_call("open")).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Сохранить", command=self._cb_call("save")).pack(side=tk.LEFT, padx=2)

    def _build_editor(self) -> None:
        editor_frame = ttk.Frame(self.root)
        editor_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))

        self.line_numbers = tk.Text(
            editor_frame, width=4, padx=4, state=tk.DISABLED,
            background="#f0f0f0", foreground="#888888",
            relief=tk.FLAT, font=("Consolas", 12)
        )
        self.line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        scrollbar_y = ttk.Scrollbar(editor_frame, orient=tk.VERTICAL)
        scrollbar_x = ttk.Scrollbar(self.root, orient=tk.HORIZONTAL)

        self.text_area = tk.Text(
            editor_frame, undo=True, wrap=tk.NONE,
            yscrollcommand=self._on_text_scroll_y,
            xscrollcommand=scrollbar_x.set,
            font=("Consolas", 12),
            relief=tk.FLAT, padx=6, pady=4,
            insertbackground="black",
            selectbackground="#3399ff", selectforeground="white",
        )
        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        scrollbar_y.config(command=self._sync_scroll_y)
        scrollbar_x.config(command=self.text_area.xview)

        self.text_area.tag_configure("highlight", background="#ffff00", foreground="#000000")

    def _on_text_scroll_y(self, *args):
        self.line_numbers.yview_moveto(args[0])

    def _sync_scroll_y(self, *args):
        self.text_area.yview(*args)
        self.line_numbers.yview(*args)

    def _build_search_panel(self) -> None:
        self.search_frame = ttk.LabelFrame(self.root, text="Поиск и замена", padding=6)
        self._search_panel_visible = False

        row1 = ttk.Frame(self.search_frame)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="Найти:", width=10).pack(side=tk.LEFT)
        self.search_entry = ttk.Entry(row1, textvariable=self.search_var, width=30)
        self.search_entry.pack(side=tk.LEFT, padx=4)
        ttk.Checkbutton(row1, text="С учётом регистра",
                        variable=self.case_sensitive_var).pack(side=tk.LEFT, padx=8)

        row2 = ttk.Frame(self.search_frame)
        row2.pack(fill=tk.X, pady=2)
        ttk.Label(row2, text="Заменить на:", width=10).pack(side=tk.LEFT)
        self.replace_entry = ttk.Entry(row2, textvariable=self.replace_var, width=30)
        self.replace_entry.pack(side=tk.LEFT, padx=4)

        btn_frame = ttk.Frame(self.search_frame)
        btn_frame.pack(fill=tk.X, pady=4)
        ttk.Button(btn_frame, text="Найти далее",  command=self._cb_call("find_next")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Найти все",    command=self._cb_call("find_all")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Заменить",     command=self._cb_call("replace_one")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Заменить все", command=self._cb_call("replace_all")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="✕ Закрыть",   command=self._toggle_search_panel).pack(side=tk.RIGHT, padx=2)

    def _build_statusbar(self) -> None:
        status_bar = ttk.Frame(self.root, relief=tk.SUNKEN)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Label(status_bar, textvariable=self.status_var, anchor=tk.W, padding=(6, 2)).pack(side=tk.LEFT)
        self.cursor_var = tk.StringVar(value="Стр 1, Кол 1")
        ttk.Label(status_bar, textvariable=self.cursor_var, anchor=tk.E, padding=(0, 2, 8, 2)).pack(side=tk.RIGHT)

    # ---- Публичные методы для Controller ----

    def get_text(self) -> str:
        return self.text_area.get("1.0", tk.END)

    def set_text(self, content: str) -> None:
        self.text_area.delete("1.0", tk.END)
        self.text_area.insert("1.0", content)
        self.text_area.edit_reset()
        self.update_line_numbers()

    def set_title(self, title: str) -> None:
        self.root.title(title)

    def set_status(self, msg: str) -> None:
        self.status_var.set(msg)

    def apply_font(self, family: str, size: int) -> None:
        self.text_area.config(font=(family, size))
        self.line_numbers.config(font=(family, size))

    def set_font_vars(self, family: str, size: int) -> None:
        self.font_family_var.set(family)
        self.font_size_var.set(str(size))

    def update_line_numbers(self, event=None) -> None:
        self.line_numbers.config(state=tk.NORMAL)
        self.line_numbers.delete("1.0", tk.END)
        lines = self.text_area.get("1.0", tk.END).count("\n")
        self.line_numbers.insert("1.0", "\n".join(str(i) for i in range(1, lines + 2)))
        self.line_numbers.config(state=tk.DISABLED)

    def update_cursor_position(self, event=None) -> None:
        row, col = self.text_area.index(tk.INSERT).split(".")
        self.cursor_var.set(f"Стр {row}, Кол {int(col)+1}")

    def _toggle_search_panel(self) -> None:
        if self._search_panel_visible:
            self.search_frame.pack_forget()
            self._search_panel_visible = False
        else:
            self.search_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=4, pady=2)
            self._search_panel_visible = True
            self.search_entry.focus_set()


# =============================================================================
# CONTROLLER
# =============================================================================
class TextEditorController:
    def __init__(self, model: TextEditorModel, view: TextEditorView):
        self.model = model
        self.view = view
        self._last_find_pos = "1.0"

        # Регистрируем все колбэки через единый словарь _cb
        view._cb.update({
            "new":         self.new_file,
            "open":        self.open_file,
            "save":        self.save_file,
            "save_as":     self.save_file_as,
            "exit":        self.exit_app,
            "apply_font":  self.apply_font,
            "find_next":   self.find_next,
            "find_all":    self.find_all,
            "replace_one": self.replace_one,
            "replace_all": self.replace_all,
        })

        root = view.root
        root.bind("<Control-n>", lambda e: self.new_file())
        root.bind("<Control-N>", lambda e: self.new_file())
        root.bind("<Control-o>", lambda e: self.open_file())
        root.bind("<Control-O>", lambda e: self.open_file())
        root.bind("<Control-s>", lambda e: self.save_file())
        root.bind("<Control-S>", lambda e: self.save_file())
        root.bind("<Control-h>", lambda e: view._toggle_search_panel())
        root.bind("<Control-H>", lambda e: view._toggle_search_panel())
        root.bind("<F3>",        lambda e: self.find_next())
        root.protocol("WM_DELETE_WINDOW", self.exit_app)

        view.text_area.bind("<KeyRelease>",      self._on_key_release)
        view.text_area.bind("<ButtonRelease-1>", view.update_cursor_position)
        view.text_area.bind("<<Modified>>",      self._on_text_modified)

        view.set_font_vars(model.font_family, model.font_size)
        view.apply_font(model.font_family, model.font_size)
        view.update_line_numbers()
        self._update_title()

    # ---- Файловые операции ----

    def new_file(self) -> None:
        if not self._check_unsaved():
            return
        self.view.set_text("")
        self.model.filepath = None
        self.model.is_modified = False
        self.view.set_status("Новый файл создан")
        self._update_title()

    def open_file(self) -> None:
        if not self._check_unsaved():
            return
        path = filedialog.askopenfilename(
            filetypes=[("Текстовые файлы", "*.txt"), ("Python файлы", "*.py"), ("Все файлы", "*.*")]
        )
        if not path:
            return
        try:
            self.view.set_text(self.model.read_file(path))
            self.model.filepath = path
            self.model.is_modified = False
            self.view.set_status(f"Открыт: {path}")
            self._update_title()
        except (OSError, UnicodeDecodeError) as e:
            messagebox.showerror("Ошибка открытия", str(e))

    def save_file(self) -> None:
        if self.model.filepath:
            self._write(self.model.filepath)
        else:
            self.save_file_as()

    def save_file_as(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Текстовые файлы", "*.txt"), ("Python файлы", "*.py"), ("Все файлы", "*.*")]
        )
        if path:
            self._write(path)

    def _write(self, path: str) -> None:
        try:
            self.model.write_file(path, self.view.get_text())
            self.model.filepath = path
            self.model.is_modified = False
            self.view.set_status(f"Сохранено: {path}")
            self._update_title()
        except OSError as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    # ---- Шрифт ----

    def apply_font(self) -> None:
        family = self.view.font_family_var.get()
        try:
            size = int(self.view.font_size_var.get())
            if not (6 <= size <= 96):
                raise ValueError
        except ValueError:
            messagebox.showwarning("Размер шрифта", "Введите корректный размер от 6 до 96.")
            return
        self.model.font_family = family
        self.model.font_size = size
        self.view.apply_font(family, size)
        self.view.update_line_numbers()
        self.model.save_settings()
        self.view.set_status(f"Шрифт: {family} {size}pt")

    # ---- Поиск и замена ----

    def find_next(self) -> None:
        pattern = self.view.search_var.get()
        if not pattern:
            return
        self.view.text_area.tag_remove("highlight", "1.0", tk.END)
        nocase = not self.view.case_sensitive_var.get()
        start = self.view.text_area.search(pattern, self._last_find_pos, stopindex=tk.END, nocase=nocase)
        if start:
            end = f"{start}+{len(pattern)}c"
            self.view.text_area.tag_add("highlight", start, end)
            self.view.text_area.see(start)
            self._last_find_pos = end
            self.view.set_status(f"Найдено: «{pattern}» в позиции {start}")
        else:
            self._last_find_pos = "1.0"
            messagebox.showinfo("Поиск", f"Текст «{pattern}» не найден")

    def find_all(self) -> None:
        pattern = self.view.search_var.get()
        if not pattern:
            return
        self.view.text_area.tag_remove("highlight", "1.0", tk.END)
        nocase = not self.view.case_sensitive_var.get()
        count, pos = 0, "1.0"
        while True:
            start = self.view.text_area.search(pattern, pos, stopindex=tk.END, nocase=nocase)
            if not start:
                break
            end = f"{start}+{len(pattern)}c"
            self.view.text_area.tag_add("highlight", start, end)
            pos, count = end, count + 1
        self._last_find_pos = "1.0"
        self.view.set_status(f"Найдено вхождений: {count}")

    def replace_one(self) -> None:
        pattern     = self.view.search_var.get()
        replacement = self.view.replace_var.get()
        if not pattern:
            return
        try:
            sel_start = self.view.text_area.index(tk.SEL_FIRST)
            sel_end   = self.view.text_area.index(tk.SEL_LAST)
            selected  = self.view.text_area.get(sel_start, sel_end)
            cmp     = selected if self.view.case_sensitive_var.get() else selected.lower()
            pat_cmp = pattern  if self.view.case_sensitive_var.get() else pattern.lower()
            if cmp == pat_cmp:
                self.view.text_area.delete(sel_start, sel_end)
                self.view.text_area.insert(sel_start, replacement)
                self.view.set_status(f"Заменено: «{pattern}» → «{replacement}»")
        except tk.TclError:
            pass
        self.find_next()

    def replace_all(self) -> None:
        pattern     = self.view.search_var.get()
        replacement = self.view.replace_var.get()
        if not pattern:
            return
        content = self.view.get_text()
        if self.view.case_sensitive_var.get():
            new_content, count = content.replace(pattern, replacement), content.count(pattern)
        else:
            count = len(re.findall(re.escape(pattern), content, flags=re.IGNORECASE))
            new_content = re.sub(re.escape(pattern), replacement, content, flags=re.IGNORECASE)
        if count > 0:
            self.view.set_text(new_content)
            self.view.set_status(f"Заменено {count} вхождений: «{pattern}» → «{replacement}»")
        else:
            messagebox.showinfo("Замена", f"Текст «{pattern}» не найден")

    # ---- Вспомогательные методы ----

    def _check_unsaved(self) -> bool:
        if self.model.is_modified:
            answer = messagebox.askyesnocancel(
                "Несохранённые изменения",
                "Есть несохранённые изменения. Сохранить перед продолжением?"
            )
            if answer is None:
                return False
            if answer:
                self.save_file()
        return True

    def exit_app(self) -> None:
        if self._check_unsaved():
            self.model.save_settings()
            self.view.root.destroy()

    def _update_title(self) -> None:
        name = os.path.basename(self.model.filepath) if self.model.filepath else "Без имени"
        modified = " •" if self.model.is_modified else ""
        self.view.set_title(f"{name}{modified} — Текстовый редактор")

    def _on_key_release(self, event=None) -> None:
        self.view.update_line_numbers()
        self.view.update_cursor_position()

    def _on_text_modified(self, event=None) -> None:
        if self.view.text_area.edit_modified():
            self.model.is_modified = True
            self._update_title()
            self.view.text_area.edit_modified(False)


# =============================================================================
# Точка входа
# =============================================================================
def main():
    root = tk.Tk()
    model = TextEditorModel()
    view  = TextEditorView(root)
    TextEditorController(model, view)
    root.mainloop()


if __name__ == "__main__":
    main()