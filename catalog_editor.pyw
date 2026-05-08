import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import json
import os
import re
from typing import List, Dict, Any, Optional

DEFAULT_CATALOG = {
    "hinges": [],
    "locks": [],
    "thresholds": [],
    "closers": [],
    "bolts": [],
    "strike_plates": []
}

def load_catalog(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    return DEFAULT_CATALOG.copy()
                data = json.loads(content)
                for key in DEFAULT_CATALOG:
                    if key not in data:
                        data[key] = []
                return data
        except (json.JSONDecodeError, IOError):
            return DEFAULT_CATALOG.copy()
    return DEFAULT_CATALOG.copy()

def save_catalog(path: str, catalog: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)

def extract_description_from_file(filepath: str) -> Optional[str]:
    """Извлекает описание из первой строки, начинающейся с ;==== ..."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line.startswith(';===='):
                    # Убираем начальные символы ;==== и лишние пробелы
                    desc = line[5:].strip()
                    if desc:
                        return desc
    except Exception:
        pass
    return None

def guess_category_from_content(filepath: str) -> Optional[str]:
    """Пытается определить категорию по содержимому файла."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        content_upper = content.upper()
        if 'PETL' in content_upper or 'HINGE' in content_upper:
            return 'hinges'
        if 'ZAMOK' in content_upper or 'LOCK' in content_upper or 'AGB' in content_upper:
            return 'locks'
        if 'POROG' in content_upper or 'THRESHOLD' in content_upper:
            return 'thresholds'
        if 'DOVOD' in content_upper or 'CLOSER' in content_upper:
            return 'closers'
        if 'SPING' in content_upper or 'BOLT' in content_upper:
            return 'bolts'
        if 'STRIKE' in content_upper or 'PLATE' in content_upper or 'NAKLADKA' in content_upper:
            return 'strike_plates'
    except Exception:
        pass
    return None

def extract_modes_from_file(filepath: str) -> Dict[int, str]:
    modes = {}
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception:
        return modes

    for i, line in enumerate(lines):
        match = re.search(r'JM\s*\(\s*PPRG\s*<>\s*(\d+)\s*\)', line)
        if not match:
            match = re.search(r'PPRG\s*=\s*(\d+)', line)
        if match:
            num = int(match.group(1))
            comment = ""
            semi_idx = line.find(';')
            if semi_idx != -1:
                comment = line[semi_idx+1:].strip()
            else:
                if i > 0 and lines[i-1].strip().startswith(';'):
                    comment = lines[i-1].strip()[1:].strip()
            if not comment:
                comment = f"Режим {num}"
            modes[num] = comment
    return modes

class CatalogEditorApp:
    def __init__(self, root):
        self.root = root
        root.title("Редактор каталога подпрограмм")
        root.geometry("800x600")

        script_dir = os.path.dirname(os.path.abspath(__file__))
        self.catalog_path = os.path.join(script_dir, "library", "catalog.json")
        self.catalog = load_catalog(self.catalog_path)

        self.create_widgets()
        self.load_categories()
        self.clear_fields()

    def create_widgets(self):
        # Верхняя панель инструментов
        toolbar = ttk.Frame(self.root, padding=5)
        toolbar.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(toolbar, text="Файл каталога:").pack(side=tk.LEFT)
        self.catalog_path_var = tk.StringVar(value=self.catalog_path)
        ttk.Entry(toolbar, textvariable=self.catalog_path_var, width=60).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Обзор", command=self.browse_catalog).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Загрузить", command=self.load_catalog_file).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Сохранить", command=self.save_catalog_file).pack(side=tk.LEFT, padx=2)

        # Основная область
        main_frame = ttk.Frame(self.root, padding=5)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Левая панель: категории и список
        left_frame = ttk.LabelFrame(main_frame, text="Категории и записи", padding=5)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0,5))

        ttk.Label(left_frame, text="Категория:").grid(row=0, column=0, sticky="w")
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(left_frame, textvariable=self.category_var, state="readonly", width=15)
        self.category_combo.grid(row=0, column=1, padx=5, pady=2)
        self.category_combo.bind("<<ComboboxSelected>>", self.on_category_change)

        ttk.Label(left_frame, text="Подпрограммы:").grid(row=1, column=0, columnspan=2, sticky="w")
        self.items_listbox = tk.Listbox(left_frame, width=30, height=18)
        self.items_listbox.grid(row=2, column=0, columnspan=2, padx=5, pady=2)
        self.items_listbox.bind("<<ListboxSelect>>", self.on_item_select)

        btn_frame = ttk.Frame(left_frame)
        btn_frame.grid(row=3, column=0, columnspan=2, pady=5)
        ttk.Button(btn_frame, text="Новая запись", command=self.new_item).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Удалить", command=self.delete_item).pack(side=tk.LEFT, padx=2)

        # Правая панель: свойства и загрузка
        right_frame = ttk.LabelFrame(main_frame, text="Свойства подпрограммы", padding=5)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        ttk.Label(right_frame, text="Имя (L=...):").grid(row=0, column=0, sticky="e", padx=5, pady=2)
        self.name_var = tk.StringVar()
        ttk.Entry(right_frame, textvariable=self.name_var, width=30).grid(row=0, column=1, sticky="w", padx=5, pady=2)

        ttk.Label(right_frame, text="Полное описание:").grid(row=1, column=0, sticky="e", padx=5, pady=2)
        self.desc_var = tk.StringVar()
        ttk.Entry(right_frame, textvariable=self.desc_var, width=30).grid(row=1, column=1, sticky="w", padx=5, pady=2)

        # Загрузка файла и пакетная обработка
        file_frame = ttk.Frame(right_frame)
        file_frame.grid(row=2, column=0, columnspan=2, pady=5, sticky="ew")
        ttk.Label(file_frame, text="Файл подпрограммы:").pack(side=tk.LEFT)
        self.filepath_var = tk.StringVar()
        ttk.Entry(file_frame, textvariable=self.filepath_var, width=25).pack(side=tk.LEFT, padx=5)
        ttk.Button(file_frame, text="Обзор", command=self.browse_sub_file).pack(side=tk.LEFT)
        ttk.Button(file_frame, text="Извлечь всё", command=self.extract_all_from_file).pack(side=tk.LEFT, padx=5)

        # Кнопка импорта папки
        batch_frame = ttk.Frame(right_frame)
        batch_frame.grid(row=3, column=0, columnspan=2, pady=5, sticky="w")
        ttk.Label(batch_frame, text="Папка с подпрограммами:").pack(side=tk.LEFT)
        ttk.Button(batch_frame, text="Импорт из папки", command=self.batch_import).pack(side=tk.LEFT, padx=5)

        # Таблица режимов
        modes_frame = ttk.LabelFrame(right_frame, text="Режимы (PPRG - описание)", padding=5)
        modes_frame.grid(row=4, column=0, columnspan=2, pady=5, sticky="nsew")
        self.modes_table = ttk.Treeview(modes_frame, columns=("num", "desc"), show="headings", height=6)
        self.modes_table.heading("num", text="PPRG")
        self.modes_table.heading("desc", text="Описание")
        self.modes_table.column("num", width=50, anchor='center')
        self.modes_table.column("desc", width=300)
        self.modes_table.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        modes_scroll = ttk.Scrollbar(modes_frame, orient=tk.VERTICAL, command=self.modes_table.yview)
        modes_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.modes_table.configure(yscrollcommand=modes_scroll.set)

        modes_btn_frame = ttk.Frame(right_frame)
        modes_btn_frame.grid(row=5, column=0, columnspan=2, pady=2)
        ttk.Button(modes_btn_frame, text="Добавить режим", command=self.add_mode).pack(side=tk.LEFT, padx=2)
        ttk.Button(modes_btn_frame, text="Удалить режим", command=self.delete_mode).pack(side=tk.LEFT, padx=2)
        ttk.Button(modes_btn_frame, text="Редактировать описание", command=self.edit_mode_desc).pack(side=tk.LEFT, padx=2)

        action_frame = ttk.Frame(right_frame)
        action_frame.grid(row=6, column=0, columnspan=2, pady=10)
        ttk.Button(action_frame, text="Сохранить запись", command=self.save_item).pack(side=tk.LEFT, padx=5)
        ttk.Button(action_frame, text="Очистить поля", command=self.clear_fields).pack(side=tk.LEFT, padx=5)

    def browse_catalog(self):
        path = filedialog.askopenfilename(title="Выберите catalog.json", filetypes=[("JSON files", "*.json")])
        if path:
            self.catalog_path_var.set(path)
            self.catalog_path = path
            self.catalog = load_catalog(path)
            self.load_categories()
            self.clear_fields()

    def load_catalog_file(self):
        self.catalog_path = self.catalog_path_var.get()
        self.catalog = load_catalog(self.catalog_path)
        self.load_categories()
        self.clear_fields()
        messagebox.showinfo("Успех", "Каталог загружен")

    def save_catalog_file(self):
        self.catalog_path = self.catalog_path_var.get()
        save_catalog(self.catalog_path, self.catalog)
        messagebox.showinfo("Успех", f"Каталог сохранён в {self.catalog_path}")

    def load_categories(self):
        categories = list(self.catalog.keys())
        self.category_combo['values'] = categories
        if categories:
            self.category_var.set(categories[0])
            self.update_items_list()

    def on_category_change(self, event=None):
        self.update_items_list()

    def update_items_list(self):
        self.items_listbox.delete(0, tk.END)
        cat = self.category_var.get()
        if cat in self.catalog:
            for item in self.catalog[cat]:
                display = f"{item.get('name','')} - {item.get('description','')}"
                self.items_listbox.insert(tk.END, display)

    def on_item_select(self, event=None):
        sel = self.items_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        cat = self.category_var.get()
        if cat in self.catalog and idx < len(self.catalog[cat]):
            item = self.catalog[cat][idx]
            self.name_var.set(item.get('name',''))
            self.desc_var.set(item.get('description',''))
            self.populate_modes_table(item.get('modes', {}))
        else:
            self.clear_fields()

    def populate_modes_table(self, modes_dict: Dict[int, str]):
        self.modes_table.delete(*self.modes_table.get_children())
        for num in sorted(modes_dict.keys()):
            self.modes_table.insert('', tk.END, values=(num, modes_dict[num]))

    def clear_fields(self):
        self.name_var.set('')
        self.desc_var.set('')
        self.filepath_var.set('')
        self.modes_table.delete(*self.modes_table.get_children())
        self.items_listbox.selection_clear(0, tk.END)

    def new_item(self):
        self.clear_fields()

    def delete_item(self):
        sel = self.items_listbox.curselection()
        if not sel:
            messagebox.showwarning("Предупреждение", "Выберите запись")
            return
        idx = sel[0]
        cat = self.category_var.get()
        if cat in self.catalog and idx < len(self.catalog[cat]):
            del self.catalog[cat][idx]
            self.update_items_list()
            self.clear_fields()
            messagebox.showinfo("Успех", "Запись удалена")

    def browse_sub_file(self):
        path = filedialog.askopenfilename(title="Выберите файл подпрограммы",
                                          filetypes=[("All files", "*.*")])
        if path:
            self.filepath_var.set(path)
            base = os.path.splitext(os.path.basename(path))[0]
            self.name_var.set(base)

    def extract_all_from_file(self):
        """Извлекает описание модели и режимы из загруженного файла."""
        path = self.filepath_var.get()
        if not path:
            messagebox.showerror("Ошибка", "Сначала выберите файл")
            return

        # Авто-категория
        guessed_cat = guess_category_from_content(path)
        if guessed_cat and guessed_cat in self.catalog:
            self.category_var.set(guessed_cat)
            self.update_items_list()

        # Описание
        desc = extract_description_from_file(path)
        if desc:
            self.desc_var.set(desc)

        # Режимы
        modes = extract_modes_from_file(path)
        if modes:
            self.populate_modes_table(modes)
            messagebox.showinfo("Готово", f"Извлечено режимов: {len(modes)}")
        else:
            messagebox.showinfo("Результат", "Режимы не найдены")

    def batch_import(self):
        """Импорт нескольких файлов из выбранной папки."""
        folder = filedialog.askdirectory(title="Выберите папку с подпрограммами")
        if not folder:
            return

        # Запросим категорию, если нужно переопределить автоопределение
        cat_choice = simpledialog.askstring("Категория",
                                            "Введите категорию (hinges/locks/...), или оставьте пустым для автоопределения:",
                                            parent=self.root)
        # Получаем все файлы (исключаем директории)
        all_items = os.listdir(folder)
        files = []
        for item in all_items:
            item_path = os.path.join(folder, item)
            if os.path.isfile(item_path):
                files.append(item)
        
        if not files:
            messagebox.showinfo("Импорт", "Файлы не найдены")
            return

        added = 0
        for file in files:
            filepath = os.path.join(folder, file)
            name = os.path.splitext(file)[0]
            # Проверим, существует ли уже такая запись в выбранной категории
            category = cat_choice.strip() if cat_choice else guess_category_from_content(filepath)
            if not category or category not in self.catalog:
                category = 'hinges'  # fallback

            # Проверим на дубликат
            if any(item.get('name') == name for item in self.catalog[category]):
                continue  # пропускаем

            desc = extract_description_from_file(filepath) or ""
            modes = extract_modes_from_file(filepath)

            new_item = {
                "name": name,
                "description": desc,
                "modes": modes
            }
            self.catalog[category].append(new_item)
            added += 1

        if added > 0:
            self.update_items_list()
            self.save_catalog_file()
            messagebox.showinfo("Импорт завершён", f"Добавлено записей: {added}")
        else:
            messagebox.showinfo("Импорт", "Не найдено новых файлов для добавления")

    def add_mode(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Добавить режим")
        ttk.Label(dialog, text="Номер PPRG:").grid(row=0, column=0, padx=5, pady=5)
        num_var = tk.StringVar()
        ttk.Entry(dialog, textvariable=num_var, width=10).grid(row=0, column=1)
        ttk.Label(dialog, text="Описание:").grid(row=1, column=0, padx=5, pady=5)
        desc_var = tk.StringVar()
        ttk.Entry(dialog, textvariable=desc_var, width=30).grid(row=1, column=1)
        def ok():
            try:
                num = int(num_var.get())
            except ValueError:
                messagebox.showerror("Ошибка", "Введите целое число")
                return
            for child in self.modes_table.get_children():
                if int(self.modes_table.item(child, 'values')[0]) == num:
                    messagebox.showerror("Ошибка", "Такой режим уже существует")
                    return
            self.modes_table.insert('', tk.END, values=(num, desc_var.get()))
            dialog.destroy()
        ttk.Button(dialog, text="OK", command=ok).grid(row=2, column=0, columnspan=2, pady=10)

    def delete_mode(self):
        sel = self.modes_table.selection()
        if not sel:
            messagebox.showwarning("Предупреждение", "Выберите режим")
            return
        for item in sel:
            self.modes_table.delete(item)

    def edit_mode_desc(self):
        sel = self.modes_table.selection()
        if not sel:
            messagebox.showwarning("Предупреждение", "Выберите режим")
            return
        item = sel[0]
        cur_num, cur_desc = self.modes_table.item(item, 'values')
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Редактировать описание режима {cur_num}")
        ttk.Label(dialog, text="Описание:").pack(padx=5, pady=5)
        desc_var = tk.StringVar(value=cur_desc)
        ttk.Entry(dialog, textvariable=desc_var, width=40).pack(padx=5, pady=5)
        def ok():
            self.modes_table.item(item, values=(cur_num, desc_var.get()))
            dialog.destroy()
        ttk.Button(dialog, text="OK", command=ok).pack(pady=5)

    def save_item(self):
        cat = self.category_var.get()
        if not cat:
            messagebox.showerror("Ошибка", "Выберите категорию")
            return
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Ошибка", "Имя обязательно")
            return

        modes = {}
        for child in self.modes_table.get_children():
            vals = self.modes_table.item(child, 'values')
            modes[int(vals[0])] = vals[1]

        new_item = {
            "name": name,
            "description": self.desc_var.get().strip(),
            "modes": modes
        }

        if cat not in self.catalog:
            self.catalog[cat] = []
        updated = False
        for i, item in enumerate(self.catalog[cat]):
            if item.get('name') == name:
                self.catalog[cat][i] = new_item
                updated = True
                break
        if not updated:
            self.catalog[cat].append(new_item)
        self.update_items_list()
        messagebox.showinfo("Успех", f"Запись '{name}' сохранена")

if __name__ == "__main__":
    root = tk.Tk()
    app = CatalogEditorApp(root)
    root.mainloop()