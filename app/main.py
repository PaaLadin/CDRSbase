# -*- coding: utf-8 -*-
"""CDRS — локальный каталог видеозаписей. Только ручной ввод, без сканирования."""

from __future__ import annotations

import logging
import os
import re
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from database import Database, display_date, display_duration

APP_TITLE = "CDRS — Каталог видеозаписей"
APP_VERSION = "1.0.0"


def app_root() -> Path:
    return Path(__file__).resolve().parent.parent


def configure_logging(root: Path) -> None:
    log_dir = root / "Логи"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_dir / "cdrs.log",
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        encoding="utf-8",
    )


def parse_date(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError("Дата должна быть в формате ДД.ММ.ГГГГ, например 25.12.2026. Поле можно оставить пустым.")


def parse_duration(value: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}", value):
        raise ValueError("Длительность укажите как ЧЧ:ММ:СС или ММ:СС, например 00:04:35.")
    parts = [int(x) for x in value.split(":")]
    if len(parts) == 2:
        minutes, seconds = parts
        hours = 0
    elif len(parts) == 3:
        hours, minutes, seconds = parts
    else:
        hours, minutes, seconds = 0, 0, parts[0]
    if minutes > 59 or seconds > 59:
        raise ValueError("В минутах и секундах должно быть значение от 00 до 59.")
    return hours * 3600 + minutes * 60 + seconds


class VideoDialog(tk.Toplevel):
    def __init__(self, parent: "MainWindow", video_id: int | None = None):
        super().__init__(parent)
        self.parent = parent
        self.db = parent.db
        self.video_id = video_id
        self.result = False
        self.saved_id: int | None = None
        self.title("Новая запись" if video_id is None else "Редактирование записи")
        dialog_width = max(900, min(1050, self.winfo_screenwidth() - 80))
        dialog_height = max(620, min(730, self.winfo_screenheight() - 70))
        parent.update_idletasks()
        pos_x = max(0, parent.winfo_rootx() + (parent.winfo_width() - dialog_width) // 2)
        pos_y = max(0, parent.winfo_rooty() + (parent.winfo_height() - dialog_height) // 2)
        self.geometry(f"{dialog_width}x{dialog_height}+{pos_x}+{pos_y}")
        self.minsize(900, 620)
        self.transient(parent)
        self.grab_set()
        self.configure(bg="#f3f5f8")
        self._build()
        if video_id is not None:
            self._load()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _e: self.destroy())

    def _build(self) -> None:
        shell = ttk.Frame(self, padding=12)
        shell.pack(fill="both", expand=True)
        ttk.Label(
            shell,
            text="Карточка видеозаписи",
            style="DialogTitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        content = ttk.Frame(shell)
        content.pack(fill="both", expand=True)
        left = ttk.Frame(content)
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        right = ttk.Frame(content, width=275)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        self.vars = {
            key: tk.StringVar()
            for key in ("date", "title", "address", "event", "duration", "resolution", "quality")
        }
        left.columnconfigure(0, weight=1)
        left.columnconfigure(1, weight=1)

        def entry_field(row: int, column: int, label: str, key: str, hint: str = "", span: int = 1) -> ttk.Frame:
            frame = ttk.Frame(left)
            frame.grid(row=row, column=column, columnspan=span, sticky="ew", padx=(0, 8 if column == 0 and span == 1 else 0), pady=2)
            ttk.Label(frame, text=label).pack(anchor="w")
            ttk.Entry(frame, textvariable=self.vars[key]).pack(fill="x", pady=(3, 0))
            if hint:
                ttk.Label(frame, text=hint, style="Hint.TLabel").pack(anchor="w", pady=(2, 0))
            return frame

        entry_field(0, 0, "Дата съёмки", "date", "ДД.ММ.ГГГГ")
        entry_field(0, 1, "Длительность", "duration", "ЧЧ:ММ:СС или ММ:СС")
        entry_field(1, 0, "Название / краткая тема", "title", span=2)
        entry_field(2, 0, "Адрес / место съёмки", "address", span=2)
        entry_field(3, 0, "Что именно", "event", "Например: пожар, ДТП, вода", span=2)

        resolution_frame = ttk.Frame(left)
        resolution_frame.grid(row=4, column=0, sticky="ew", padx=(0, 8), pady=4)
        ttk.Label(resolution_frame, text="Разрешение / формат").pack(anchor="w")
        self.resolution_combo = ttk.Combobox(
            resolution_frame,
            textvariable=self.vars["resolution"],
            values=[row["value"] for row in self.db.list_resolutions()],
            state="normal",
        )
        self.resolution_combo.pack(fill="x", pady=(3, 0))
        ttk.Label(resolution_frame, text="Типовое или своё значение.", style="Hint.TLabel").pack(anchor="w", pady=(2, 0))

        quality_frame = ttk.Frame(left)
        quality_frame.grid(row=4, column=1, sticky="ew", pady=4)
        ttk.Label(quality_frame, text="Качество").pack(anchor="w")
        ttk.Entry(quality_frame, textvariable=self.vars["quality"]).pack(fill="x", pady=(3, 0))
        ttk.Label(quality_frame, text="Например: хорошее, шумы", style="Hint.TLabel").pack(anchor="w", pady=(2, 0))

        ttk.Label(left, text="Место хранения / путь к файлу").grid(row=5, column=0, columnspan=2, sticky="w", pady=(7, 2))
        self.storage_text = ScrolledText(left, height=2, wrap="word", font=("Segoe UI", 10), relief="solid", bd=1)
        self.storage_text.grid(row=6, column=0, columnspan=2, sticky="ew")
        ttk.Label(
            left,
            text="Свободный текст: локальный путь, диск, шкаф, полка, кассета, коробка и т. п.",
            style="Hint.TLabel",
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(2, 6))

        ttk.Label(left, text="Описание / дополнительные сведения").grid(row=8, column=0, columnspan=2, sticky="w", pady=(4, 2))
        self.description_text = ScrolledText(left, height=3, wrap="word", font=("Segoe UI", 10), relief="solid", bd=1)
        self.description_text.grid(row=9, column=0, columnspan=2, sticky="nsew")
        left.rowconfigure(9, weight=1)

        ttk.Label(right, text="Кто на видео", style="Section.TLabel").pack(anchor="w")
        ttk.Label(
            right,
            text="Можно выбрать несколько персон. Справочник и краткие сведения о людях доступны в настройках.",
            style="Hint.TLabel",
            wraplength=265,
        ).pack(anchor="w", pady=(4, 8))
        list_frame = ttk.Frame(right)
        list_frame.pack(fill="both", expand=True)
        self.people_list = tk.Listbox(
            list_frame,
            selectmode="extended",
            exportselection=False,
            font=("Segoe UI", 10),
            relief="solid",
            bd=1,
            activestyle="dotbox",
            selectbackground="#256b8c",
            selectforeground="white",
        )
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.people_list.yview)
        self.people_list.configure(yscrollcommand=scrollbar.set)
        self.people_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.people_rows: list[tuple[int, str]] = []
        ttk.Button(right, text="Добавить персону...", command=self._quick_add_person).pack(fill="x", pady=(8, 0))

        bottom = ttk.Frame(shell)
        bottom.pack(fill="x", pady=(8, 0))
        ttk.Button(bottom, text="Сохранить запись", style="Accent.TButton", command=self._save).pack(side="right")
        ttk.Button(bottom, text="Отмена", command=self.destroy).pack(side="right", padx=(0, 8))

        self._refresh_people()
        self.bind("<Control-Return>", lambda _e: self._save())

    def _refresh_people(self, selected: set[int] | None = None) -> None:
        current = selected if selected is not None else set()
        self.people_rows = [(int(row["id"]), row["name"]) for row in self.db.list_people()]
        self.people_list.delete(0, "end")
        for index, (person_id, name) in enumerate(self.people_rows):
            self.people_list.insert("end", name)
            if person_id in current:
                self.people_list.selection_set(index)

    def _selected_people(self) -> list[int]:
        return [self.people_rows[index][0] for index in self.people_list.curselection()]

    def _quick_add_person(self) -> None:
        dialog = PersonDialog(self, self.db)
        self.wait_window(dialog)
        if dialog.saved_id:
            self._refresh_people(set(self._selected_people()) | {dialog.saved_id})

    def _load(self) -> None:
        row = self.db.get_video(self.video_id)
        if not row:
            return
        mapping = {
            "date": display_date(row["shooting_date"]),
            "title": row["title"],
            "address": row["address"],
            "event": row["event"],
            "duration": display_duration(row["duration_seconds"]),
            "resolution": row["resolution"],
            "quality": row["quality"],
        }
        for key, value in mapping.items():
            self.vars[key].set(value or "")
        self.storage_text.insert("1.0", row["storage_location"] or "")
        self.description_text.insert("1.0", row["description"] or "")
        self._refresh_people(self.db.get_video_people(self.video_id))

    def _save(self) -> None:
        try:
            shooting_date = parse_date(self.vars["date"].get())
            duration = parse_duration(self.vars["duration"].get())
            title = self.vars["title"].get().strip()
            if not title:
                raise ValueError("Укажите название или краткую тему записи.")
            resolution = self.vars["resolution"].get().strip()
            self.db.ensure_resolution(resolution)
            data = {
                "shooting_date": shooting_date,
                "title": title,
                "address": self.vars["address"].get(),
                "event": self.vars["event"].get(),
                "duration_seconds": duration,
                "resolution": resolution,
                "quality": self.vars["quality"].get(),
                "storage_location": self.storage_text.get("1.0", "end").strip(),
                "description": self.description_text.get("1.0", "end").strip(),
            }
            saved_id = self.db.save_video(data, self._selected_people(), self.video_id)
            self.saved_id = saved_id
            logging.info("Saved video record id=%s", saved_id)
            self.result = True
            self.destroy()
        except ValueError as exc:
            messagebox.showwarning("Проверьте запись", str(exc), parent=self)
        except Exception as exc:
            logging.exception("Failed to save video record")
            messagebox.showerror("Ошибка сохранения", f"Запись не сохранена.\n\n{exc}", parent=self)


class PersonDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, db: Database, person_id: int | None = None):
        super().__init__(parent)
        self.db = db
        self.person_id = person_id
        self.saved_id: int | None = None
        self.title("Новая персона" if person_id is None else "Карточка персоны")
        self.geometry("500x400")
        self.minsize(440, 340)
        self.transient(parent)
        self.grab_set()
        frame = ttk.Frame(self, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Имя / обозначение", style="Section.TLabel").pack(anchor="w")
        self.name_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.name_var).pack(fill="x", pady=(5, 14))
        ttk.Label(frame, text="Краткая информация (about)", style="Section.TLabel").pack(anchor="w")
        self.about = ScrolledText(frame, height=9, wrap="word", font=("Segoe UI", 10))
        self.about.pack(fill="both", expand=True, pady=(5, 12))
        if person_id is not None:
            row = self.db.conn.execute("SELECT * FROM people WHERE id=?", (person_id,)).fetchone()
            if row:
                self.name_var.set(row["name"])
                self.about.insert("1.0", row["about"])
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Сохранить", style="Accent.TButton", command=self._save).pack(side="right")
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(side="right", padx=(0, 8))
        self.bind("<Control-Return>", lambda _e: self._save())

    def _save(self) -> None:
        try:
            self.saved_id = self.db.save_person(
                self.name_var.get(), self.about.get("1.0", "end"), self.person_id
            )
            self.destroy()
        except ValueError as exc:
            messagebox.showwarning("Проверьте данные", str(exc), parent=self)
        except Exception as exc:
            messagebox.showerror("Не удалось сохранить", f"Возможно, такая персона уже есть.\n\n{exc}", parent=self)


class SettingsWindow(tk.Toplevel):
    def __init__(self, parent: "MainWindow"):
        super().__init__(parent)
        self.parent = parent
        self.db = parent.db
        self.title("Настройки и администрирование")
        self.geometry("790x560")
        self.minsize(700, 480)
        self.transient(parent)
        self.grab_set()
        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Администрирование", style="DialogTitle.TLabel").pack(anchor="w", pady=(0, 10))
        notebook = ttk.Notebook(outer)
        notebook.pack(fill="both", expand=True)
        self.people_tab = ttk.Frame(notebook, padding=12)
        self.res_tab = ttk.Frame(notebook, padding=12)
        self.backup_tab = ttk.Frame(notebook, padding=12)
        notebook.add(self.people_tab, text="Персоналии")
        notebook.add(self.res_tab, text="Разрешения")
        notebook.add(self.backup_tab, text="База и копии")
        self._build_people()
        self._build_resolutions()
        self._build_backup()

    def _build_people(self) -> None:
        ttk.Label(
            self.people_tab,
            text="Карточки людей и других персон, которые встречаются в видеозаписях.",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        cols = ("name", "about")
        self.people_tree = ttk.Treeview(self.people_tab, columns=cols, show="headings", height=13)
        self.people_tree.heading("name", text="Имя / обозначение")
        self.people_tree.heading("about", text="Краткая информация")
        self.people_tree.column("name", width=210, minwidth=140)
        self.people_tree.column("about", width=430, minwidth=180)
        self.people_tree.pack(fill="both", expand=True)
        buttons = ttk.Frame(self.people_tab)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Добавить", command=self._add_person).pack(side="left")
        ttk.Button(buttons, text="Изменить", command=self._edit_person).pack(side="left", padx=6)
        ttk.Button(buttons, text="Удалить", command=self._delete_person).pack(side="left")
        self.people_tree.bind("<Double-1>", lambda _e: self._edit_person())
        self._refresh_people()

    def _refresh_people(self) -> None:
        for item in self.people_tree.get_children():
            self.people_tree.delete(item)
        for row in self.db.list_people():
            about = (row["about"] or "").replace("\n", " ")
            self.people_tree.insert("", "end", iid=str(row["id"]), values=(row["name"], about))

    def _selected_person_id(self) -> int | None:
        selected = self.people_tree.selection()
        return int(selected[0]) if selected else None

    def _add_person(self) -> None:
        dialog = PersonDialog(self, self.db)
        self.wait_window(dialog)
        self._refresh_people()
        self.parent.refresh()

    def _edit_person(self) -> None:
        person_id = self._selected_person_id()
        if person_id is None:
            messagebox.showinfo("Персоналии", "Сначала выберите персону.", parent=self)
            return
        dialog = PersonDialog(self, self.db, person_id)
        self.wait_window(dialog)
        self._refresh_people()
        self.parent.refresh()

    def _delete_person(self) -> None:
        person_id = self._selected_person_id()
        if person_id is None:
            messagebox.showinfo("Персоналии", "Сначала выберите персону.", parent=self)
            return
        row = self.db.conn.execute("SELECT name FROM people WHERE id=?", (person_id,)).fetchone()
        count = self.db.conn.execute(
            "SELECT COUNT(*) FROM video_people WHERE person_id=?", (person_id,)
        ).fetchone()[0]
        text = f"Удалить персону «{row['name']}»?"
        if count:
            text += f"\n\nОна указана в {count} видеозаписях. Связи с этими записями будут удалены, сами записи останутся."
        if messagebox.askyesno("Подтверждение удаления", text, parent=self):
            self.db.delete_person(person_id)
            self._refresh_people()
            self.parent.refresh()

    def _build_resolutions(self) -> None:
        ttk.Label(
            self.res_tab,
            text="Типовые значения уже добавлены. Можно добавлять собственные форматы. Используемые в записях значения удалить нельзя.",
            style="Hint.TLabel",
            wraplength=700,
        ).pack(anchor="w", pady=(0, 8))
        self.res_tree = ttk.Treeview(self.res_tab, columns=("value", "kind"), show="headings", height=13)
        self.res_tree.heading("value", text="Разрешение / формат")
        self.res_tree.heading("kind", text="Тип")
        self.res_tree.column("value", width=390)
        self.res_tree.column("kind", width=140)
        self.res_tree.pack(fill="both", expand=True)
        buttons = ttk.Frame(self.res_tab)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Добавить своё значение", command=self._add_resolution).pack(side="left")
        ttk.Button(buttons, text="Удалить выбранное", command=self._delete_resolution).pack(side="left", padx=6)
        self._refresh_resolutions()

    def _refresh_resolutions(self) -> None:
        for item in self.res_tree.get_children():
            self.res_tree.delete(item)
        for row in self.db.list_resolutions():
            kind = "Типовое" if row["is_default"] else "Пользовательское"
            self.res_tree.insert("", "end", iid=str(row["id"]), values=(row["value"], kind))

    def _add_resolution(self) -> None:
        value = simple_prompt(self, "Новое разрешение", "Введите название формата или разрешения:")
        if value:
            try:
                self.db.add_resolution(value)
                self._refresh_resolutions()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc), parent=self)

    def _delete_resolution(self) -> None:
        selected = self.res_tree.selection()
        if not selected:
            messagebox.showinfo("Разрешения", "Сначала выберите значение.", parent=self)
            return
        row = self.db.conn.execute("SELECT * FROM resolutions WHERE id=?", (int(selected[0]),)).fetchone()
        if row["is_default"]:
            messagebox.showinfo("Разрешения", "Типовые значения входят в комплект программы и не удаляются.", parent=self)
            return
        ok, used = self.db.delete_resolution(int(selected[0]))
        if not ok and used:
            messagebox.showwarning("Значение используется", f"Это значение указано в {used} видеозаписях. Сначала исправьте соответствующие записи.", parent=self)
        elif ok:
            self._refresh_resolutions()

    def _build_backup(self) -> None:
        ttk.Label(
            self.backup_tab,
            text="База данных хранится в одном файле. Резервные копии создаются в отдельной папке с датой и временем.",
            style="Hint.TLabel",
            wraplength=700,
        ).pack(anchor="w", pady=(0, 14))
        db_path = self.parent.db.path
        ttk.Label(self.backup_tab, text=f"Файл базы данных: {db_path}", wraplength=700).pack(anchor="w", pady=(0, 5))
        ttk.Label(self.backup_tab, text=f"Записей в каталоге: {self.db.count_videos()}").pack(anchor="w", pady=(0, 14))
        ttk.Button(self.backup_tab, text="Создать резервную копию", style="Accent.TButton", command=self.parent.create_backup).pack(anchor="w", pady=4)
        ttk.Button(self.backup_tab, text="Восстановить из копии...", command=self.parent.restore_backup).pack(anchor="w", pady=4)
        ttk.Label(
            self.backup_tab,
            text="Перед восстановлением программа автоматически создаёт дополнительную копию текущей базы.",
            style="Hint.TLabel",
            wraplength=700,
        ).pack(anchor="w", pady=(12, 0))


def simple_prompt(parent: tk.Misc, title: str, prompt: str) -> str | None:
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.geometry("420x160")
    dialog.transient(parent)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=prompt, wraplength=380).pack(anchor="w")
    variable = tk.StringVar()
    entry = ttk.Entry(frame, textvariable=variable)
    entry.pack(fill="x", pady=12)
    result: dict[str, str | None] = {"value": None}

    def accept() -> None:
        value = variable.get().strip()
        if value:
            result["value"] = value
        dialog.destroy()

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Добавить", style="Accent.TButton", command=accept).pack(side="right")
    ttk.Button(buttons, text="Отмена", command=dialog.destroy).pack(side="right", padx=(0, 8))
    entry.focus_set()
    dialog.bind("<Return>", lambda _e: accept())
    parent.wait_window(dialog)
    return result["value"]


class HelpWindow(tk.Toplevel):
    HELP_TEXT = r"""CDRS — КАТАЛОГ ВИДЕОЗАПИСЕЙ

НАЗНАЧЕНИЕ
Программа предназначена для ручного учёта видеозаписей. Она не сканирует диски, не анализирует видео и не перемещает исходные файлы.

ГЛАВНАЯ ТАБЛИЦА
Каждая строка — одна запись каталога. Нажмите на заголовок столбца, чтобы отсортировать все записи целиком. Повторное нажатие меняет направление сортировки. Даты и длительность сортируются как значения, а не как текст.

ДОБАВЛЕНИЕ И ИЗМЕНЕНИЕ
Нажмите «Новая запись» или дважды щёлкните по существующей строке. Название обязательно. Дата вводится как ДД.ММ.ГГГГ. Длительность — ЧЧ:ММ:СС или ММ:СС. Эти поля можно оставить пустыми, если сведения неизвестны.

МЕСТО ХРАНЕНИЯ / ПУТЬ
Это свободное текстовое поле. Можно указать локальный путь, сетевой адрес, внешний диск, компакт-диск, шкаф, полку, номер VHS-кассеты, кассету стримера или любое другое физическое место. Программа не проверяет существование указанного пути.

РАЗРЕШЕНИЕ
В списке есть типовые форматы от VHS до 4K. Можно вписать новое значение прямо в карточке записи. Оно автоматически попадёт в список. Дополнительными значениями можно управлять через шестерёнку → «Разрешения».

ПЕРСОНАЛИИ
В карточке видео можно выбрать несколько персон. В настройках → «Персоналии» создаются карточки с именем и краткой информацией (about). Удаление персоны убирает только её связи с записями, сами видеозаписи остаются.

ПОИСК И ФИЛЬТРЫ
Четыре фильтра работают одновременно: дата, место, персоналии и название. Фильтр места ищет и адрес съёмки, и место хранения (шкаф, кассету, диск или путь). Фильтр названия ищет в названии, событии и описании. Если ввести обычный текст, он будет искаться по вхождению. Поддерживаются маски: * — любое количество символов, ? — один символ. Например, адрес «Брест*» или дата «*.08.2026».

РЕЗЕРВНОЕ КОПИРОВАНИЕ
Кнопка «Резервная копия» создаёт новую папку внутри «База\Резервные копии» с датой и временем. Внутри находится файл catalog.db и информация о копии. Для восстановления откройте шестерёнку → «База и копии» → «Восстановить из копии». Перед восстановлением текущая база автоматически сохраняется отдельно.

ГДЕ ЛЕЖАТ ДАННЫЕ
Все записи находятся в файле «База\catalog.db» внутри папки C:\CDRSbase. Для переноса каталога или самостоятельного резервирования можно копировать всю папку «База» при закрытой программе.

СОВЕТ
Делайте резервную копию перед большими изменениями. Программа не изменяет и не удаляет исходные видеофайлы.

ГОРЯЧИЕ КЛАВИШИ
F1 — эта справка
Ctrl+N — новая запись
Enter / двойной щелчок — изменить выбранную запись
Esc — закрыть текущее окно
"""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        self.title("Справка — CDRS")
        self.geometry("780x690")
        self.minsize(620, 500)
        self.transient(parent)
        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        text = ScrolledText(frame, wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
        text.pack(fill="both", expand=True)
        text.insert("1.0", self.HELP_TEXT)
        text.configure(state="disabled")
        ttk.Button(frame, text="Закрыть", command=self.destroy).pack(anchor="e", pady=(10, 0))
        self.bind("<Escape>", lambda _e: self.destroy())


class MainWindow(tk.Tk):
    def __init__(self, root: Path):
        super().__init__()
        self.root_dir = root
        self.database_dir = root / "База"
        self.backup_dir = self.database_dir / "Резервные копии"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.database_dir)
        self.title(APP_TITLE)
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = max(1080, min(1460, screen_width - 80))
        window_height = max(650, min(830, screen_height - 90))
        self.geometry(f"{window_width}x{window_height}")
        self.minsize(1080, 650)
        self.configure(bg="#f3f5f8")
        self.sort_key = "date"
        self.sort_descending = True
        self._setup_style()
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<F1>", lambda _e: HelpWindow(self))
        self.bind("<Control-n>", lambda _e: self.add_video())
        self.bind("<Return>", self._enter_edit)
        logging.info("Application started; database=%s", self.db.path)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#f3f5f8")
        style.configure("TLabel", background="#f3f5f8", foreground="#263746", font=("Segoe UI", 10))
        style.configure("Hint.TLabel", foreground="#687887", font=("Segoe UI", 9))
        style.configure("Section.TLabel", foreground="#20394d", font=("Segoe UI Semibold", 11))
        style.configure("DialogTitle.TLabel", foreground="#183e56", font=("Segoe UI Semibold", 17))
        style.configure("Title.TLabel", foreground="#183e56", font=("Segoe UI Semibold", 21))
        style.configure("Subtitle.TLabel", foreground="#657786", font=("Segoe UI", 9))
        style.configure("TButton", font=("Segoe UI", 9), padding=(10, 6))
        style.configure("Accent.TButton", background="#1c6688", foreground="white", font=("Segoe UI Semibold", 9), padding=(12, 7))
        style.map("Accent.TButton", background=[("active", "#165574"), ("disabled", "#9baeb8")], foreground=[("disabled", "#e8edf0")])
        style.configure("Treeview", font=("Segoe UI", 9), rowheight=29, background="white", fieldbackground="white", foreground="#263746")
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 9), background="#e6edf2", foreground="#28495d", padding=(7, 8))
        style.map("Treeview", background=[("selected", "#cfe4ef")], foreground=[("selected", "#153b50")])
        style.configure("TNotebook", background="#f3f5f8")
        style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 9))

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=(18, 14, 18, 12))
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x")
        title_area = ttk.Frame(header)
        title_area.pack(side="left", fill="x", expand=True)
        ttk.Label(title_area, text="CDRS", style="Title.TLabel").pack(anchor="w")
        ttk.Label(title_area, text=f"Локальный каталог видеозаписей · ручной учёт без сканирования · версия {APP_VERSION}", style="Subtitle.TLabel").pack(anchor="w", pady=(1, 0))
        actions = ttk.Frame(header)
        actions.pack(side="right", anchor="e")
        ttk.Button(actions, text="Новая запись", style="Accent.TButton", command=self.add_video).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="Изменить", command=self.edit_video).pack(side="left", padx=3)
        ttk.Button(actions, text="Удалить", command=self.delete_video).pack(side="left", padx=3)
        ttk.Button(actions, text="Резервная копия", command=self.create_backup).pack(side="left", padx=3)
        ttk.Button(actions, text="⚙", width=4, command=self.open_settings).pack(side="left", padx=(6, 0))

        filters = ttk.LabelFrame(outer, text="Поиск и фильтры", padding=(12, 9))
        filters.pack(fill="x", pady=(14, 10))
        self.filter_vars = {key: tk.StringVar() for key in ("date", "address", "person", "title")}
        items = [
            ("date", "Дата", 18),
            ("address", "Место / адрес / хранение", 26),
            ("person", "Персоналия", 22),
            ("title", "Название", 24),
        ]
        for col, (key, label, width) in enumerate(items):
            block = ttk.Frame(filters)
            block.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 10, 0))
            ttk.Label(block, text=label).pack(anchor="w")
            entry = ttk.Entry(block, textvariable=self.filter_vars[key], width=width)
            entry.pack(fill="x", pady=(3, 0))
            entry.bind("<Return>", lambda _e: self.refresh())
            block.columnconfigure(0, weight=1)
        for filter_column in range(4):
            filters.columnconfigure(filter_column, weight=1)
        filter_buttons = ttk.Frame(filters)
        filter_buttons.grid(row=0, column=4, sticky="ns", padx=(12, 0))
        ttk.Button(filter_buttons, text="Найти", style="Accent.TButton", command=self.refresh).pack(fill="x")
        ttk.Button(filter_buttons, text="Сбросить", command=self.clear_filters).pack(fill="x", pady=(5, 0))
        ttk.Label(
            filters,
            text="Фильтры объединяются. Место ищется в адресе и месте хранения; название — также в событии и описании. Маски: * и ?.",
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=5, sticky="w", pady=(8, 0))

        table_frame = ttk.Frame(outer)
        table_frame.pack(fill="both", expand=True)
        columns = (
            ("date", "Дата", 85, "center"),
            ("title", "Название", 150, "w"),
            ("address", "Адрес / место", 150, "w"),
            ("event", "Что именно", 95, "w"),
            ("participants", "Кто на видео", 125, "w"),
            ("duration", "Длительность", 85, "center"),
            ("resolution", "Разрешение", 90, "center"),
            ("quality", "Качество", 95, "w"),
            ("description", "Описание", 160, "w"),
            ("storage", "Место хранения / путь", 170, "w"),
        )
        self.tree = ttk.Treeview(table_frame, columns=[c[0] for c in columns], show="headings", selectmode="browse")
        for key, label, width, anchor in columns:
            self.tree.heading(key, text=label, command=lambda k=key: self.sort_by(k))
            self.tree.column(key, width=width, minwidth=65, anchor=anchor, stretch=True)
        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.tree.tag_configure("odd", background="#f7fafc")
        self.tree.tag_configure("even", background="#ffffff")
        self.tree.bind("<Double-1>", lambda _e: self.edit_video())

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(8, 0))
        self.status_var = tk.StringVar(value="Готово")
        ttk.Label(footer, textvariable=self.status_var, style="Hint.TLabel").pack(side="left")
        ttk.Label(footer, text="F1 — справка    Ctrl+N — новая запись", style="Hint.TLabel").pack(side="right")

    def _current_filters(self) -> dict[str, str]:
        return {key: variable.get().strip() for key, variable in self.filter_vars.items()}

    def refresh(self) -> None:
        try:
            rows = self.db.list_videos(self._current_filters(), self.sort_key, self.sort_descending)
            for item in self.tree.get_children():
                self.tree.delete(item)
            for index, row in enumerate(rows):
                values = (
                    display_date(row["shooting_date"]),
                    row["title"],
                    row["address"],
                    row["event"],
                    row["participants"],
                    display_duration(row["duration_seconds"]),
                    row["resolution"],
                    row["quality"],
                    (row["description"] or "").replace("\n", " "),
                    (row["storage_location"] or "").replace("\n", " "),
                )
                self.tree.insert("", "end", iid=str(row["id"]), values=values, tags=("even" if index % 2 == 0 else "odd",))
            total = self.db.count_videos()
            self.status_var.set(f"Показано: {len(rows)} из {total} записей")
            self._update_heading_arrows()
        except Exception as exc:
            logging.exception("Failed to refresh table")
            messagebox.showerror("Ошибка базы данных", str(exc), parent=self)

    def _update_heading_arrows(self) -> None:
        labels = {
            "date": "Дата", "title": "Название", "address": "Адрес / место",
            "event": "Что именно", "participants": "Кто на видео", "duration": "Длительность",
            "resolution": "Разрешение", "quality": "Качество", "description": "Описание", "storage": "Место хранения / путь",
        }
        for key, label in labels.items():
            suffix = (" ↓" if self.sort_descending else " ↑") if key == self.sort_key else ""
            self.tree.heading(key, text=label + suffix)

    def sort_by(self, key: str) -> None:
        if key == self.sort_key:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_key = key
            self.sort_descending = key in ("date", "duration")
        self.refresh()

    def clear_filters(self) -> None:
        for variable in self.filter_vars.values():
            variable.set("")
        self.refresh()

    def selected_video_id(self) -> int | None:
        selected = self.tree.selection()
        return int(selected[0]) if selected else None

    def add_video(self) -> None:
        dialog = VideoDialog(self)
        self.wait_window(dialog)
        if dialog.result:
            self.refresh()
            if dialog.saved_id is not None and self.tree.exists(str(dialog.saved_id)):
                self.tree.selection_set(str(dialog.saved_id))
                self.tree.focus(str(dialog.saved_id))
                self.tree.see(str(dialog.saved_id))

    def edit_video(self) -> None:
        video_id = self.selected_video_id()
        if video_id is None:
            messagebox.showinfo("Изменение записи", "Выберите запись в таблице.", parent=self)
            return
        dialog = VideoDialog(self, video_id)
        self.wait_window(dialog)
        if dialog.result:
            self.refresh()
            if self.tree.exists(str(video_id)):
                self.tree.selection_set(str(video_id))

    def _enter_edit(self, event: tk.Event) -> str | None:
        if event.widget == self.tree and self.selected_video_id() is not None:
            self.edit_video()
            return "break"
        return None

    def delete_video(self) -> None:
        video_id = self.selected_video_id()
        if video_id is None:
            messagebox.showinfo("Удаление записи", "Выберите запись в таблице.", parent=self)
            return
        row = self.db.get_video(video_id)
        title = row["title"] if row else f"№ {video_id}"
        if messagebox.askyesno(
            "Удаление записи",
            f"Удалить запись «{title}» из каталога?\n\nСам видеофайл (если он существует) не затрагивается.",
            parent=self,
        ):
            self.db.delete_video(video_id)
            logging.info("Deleted video record id=%s", video_id)
            self.refresh()

    def create_backup(self) -> None:
        try:
            folder = self.db.create_backup(self.backup_dir)
            logging.info("Backup created: %s", folder)
            messagebox.showinfo("Резервная копия создана", f"Копия сохранена в папке:\n\n{folder}", parent=self)
        except Exception as exc:
            logging.exception("Backup failed")
            messagebox.showerror("Ошибка резервного копирования", str(exc), parent=self)

    def restore_backup(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите файл резервной копии",
            initialdir=self.backup_dir if self.backup_dir.exists() else self.database_dir,
            filetypes=(("База CDRS", "catalog.db"), ("Файлы SQLite", "*.db"), ("Все файлы", "*.*")),
        )
        if not path:
            return
        try:
            Database.validate_backup(Path(path))
        except Exception as exc:
            messagebox.showerror("Неподходящая копия", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "Подтверждение восстановления",
            "Текущая база будет заменена выбранной копией.\n\nПеред заменой программа автоматически сохранит текущую базу. Продолжить?",
            parent=self,
        ):
            return
        try:
            safety = self.db.restore_backup(Path(path), self.backup_dir)
            logging.info("Database restored from %s; safety backup=%s", path, safety)
            messagebox.showinfo("Восстановление завершено", f"База восстановлена.\n\nТекущая база перед восстановлением сохранена здесь:\n{safety}", parent=self)
            self.refresh()
        except Exception as exc:
            logging.exception("Restore failed")
            messagebox.showerror("Ошибка восстановления", f"Не удалось восстановить базу.\n\n{exc}", parent=self)
            try:
                self.refresh()
            except Exception:
                pass

    def open_settings(self) -> None:
        SettingsWindow(self)

    def _on_close(self) -> None:
        try:
            self.db.close()
        except Exception:
            logging.exception("Failed to close database")
        self.destroy()


def main() -> int:
    root = app_root()
    configure_logging(root)
    try:
        app = MainWindow(root)
        app.mainloop()
        return 0
    except Exception as exc:
        logging.exception("Fatal application error")
        try:
            messagebox.showerror("CDRS — ошибка запуска", f"Программа не смогла запуститься.\n\n{exc}\n\nПодробности: {root / 'Логи' / 'cdrs.log'}")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
