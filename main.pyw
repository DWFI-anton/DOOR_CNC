# main.pyw
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import os
import json
from string import Template

# ----------------------------------------------------------------------
# 1. Каталог подпрограмм
# ----------------------------------------------------------------------
class Catalog:
    def __init__(self, path: str):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                self.data = json.load(f)
        except Exception as e:
            messagebox.showerror("Ошибка каталога", f"Не удалось загрузить catalog.json:\n{e}")
            self.data = {}
        self.display_names = {}
        for cat in ['hinges', 'locks', 'thresholds', 'closers', 'bolts']:
            self.display_names[cat] = {}
            items = self.data.get(cat, [])
            if not items:
                print(f"Предупреждение: категория '{cat}' пуста или отсутствует в catalog.json")
            for item in items:
                name = item.get('name')
                if not name:
                    print(f"Пропущена запись без имени в категории '{cat}'")
                    continue
                desc = item.get('description', '')
                display = f"{desc} ({name})" if desc else name
                self.display_names[cat][display] = name

    def get_display_list(self, category: str) -> list:
        lst = list(self.display_names.get(category, {}).keys())
        if not lst:
            print(f"get_display_list: для категории '{category}' нет элементов")
        return lst

    # остальные методы без изменений

    def get_name(self, category: str, display: str) -> Optional[str]:
        return self.display_names.get(category, {}).get(display)

    def get_modes(self, category: str, name: str) -> Dict[int, str]:
        for item in self.data.get(category, []):
            if item['name'] == name:
                return item.get('modes', {})
        return {}

# ----------------------------------------------------------------------
# 2. Модель данных
# ----------------------------------------------------------------------
@dataclass
class HardwareItem:
    category: str
    index: int = 1
    enabled: bool = False
    model: str = ""
    side: int = 4
    pprg_list: List[int] = field(default_factory=list)
    params: Dict[str, float] = field(default_factory=dict)
    mode_vars: Dict[int, tk.BooleanVar] = field(default_factory=dict)  # <-- добавить

@dataclass
class SideParams:
    format_side: bool = False
    chamfer: bool = False
    chamfer_z: float = 14.0
    chamfer_xy: float = 12.0
    seal: bool = False
    seal_z: float = 20.0
    seal_xy: float = 18.0

@dataclass
class DoorConfig:
    x_zag: float = 2025.0
    y_zag: float = 860.0
    z_pol: float = 44.0
    x_pol: float = 2025.0
    y_pol: float = 860.0
    puos: int = 1
    opening: str = "LEFT"
    format_enabled: bool = False
    sides: List[SideParams] = field(default_factory=lambda: [SideParams() for _ in range(4)])
    hardware: List[HardwareItem] = field(default_factory=list)

# ----------------------------------------------------------------------
# 3. Генератор кода (адаптирован под новую логику)
# ----------------------------------------------------------------------
class RoverCodeGenerator:
    def __init__(self, template_path: str):
        with open(template_path, 'r', encoding='utf-8') as f:
            self.template = Template(f.read())

    def generate(self, config: DoorConfig, program_name: str) -> str:
        subs = {
            'commento': program_name,
            'ly': f"{config.y_zag:.3f}",
            'lx': f"{config.x_zag:.3f}",
            'plpz': f"{config.z_pol:.3f}",
            'pcsg': "0.000",
            'puos': config.puos,
            'x_zag': f"{config.x_zag:.3f}",
            'y_zag': f"{config.y_zag:.3f}",
            'x_pol': f"{config.x_pol:.3f}",
            'y_pol': f"{config.y_pol:.3f}",
            'z_pol': f"{config.z_pol:.3f}",
            'del_x': "0.000",
            'del_y': "0.000",
            'opening_comment': f";OTKRIVANIE {config.opening}"  # <-- добавить
        }

        # Форматирование (CHnF)
        format_lines = []
        for i, side in enumerate(config.sides, 1):
            if config.format_enabled and side.format_side:
                format_lines.append(f";FORMAT PO SIDE {i}")
                format_lines.append(f"N85 CH{i}F=1")
            else:
                format_lines.append(f";FORMAT PO SIDE {i}")
                format_lines.append(f"N85 CH{i}F=0")
        subs['sides_format'] = '\n'.join(format_lines)

        # Четверти
        chamfer_lines = []
        for i, side in enumerate(config.sides, 1):
            if config.format_enabled and side.chamfer:
                chamfer_lines.append(f";CHETVERT SVERHU PO SIDE {i}")
                chamfer_lines.append(f"N85 CH{i}U=1")
                chamfer_lines.append(f"N90 ZC{i}U={side.chamfer_z:.3f}")
                if i in (1, 3):
                    chamfer_lines.append(f"N95 XC{i}U={side.chamfer_xy:.3f}")
                else:
                    chamfer_lines.append(f"N95 YC{i}U={side.chamfer_xy:.3f}")
            else:
                chamfer_lines.append(f";CHETVERT SVERHU PO SIDE {i}")
                chamfer_lines.append(f"N85 CH{i}U=0")
        subs['sides_chamfer'] = '\n'.join(chamfer_lines)

        # Уплотнители
        seal_lines = []
        for i, side in enumerate(config.sides, 1):
            if config.format_enabled and side.seal:
                seal_lines.append(f";UPLOTNITEL PO SIDE {i}")
                seal_lines.append(f"N85 UP{i}U=1")
                seal_lines.append(f"N90 ZU{i}U={side.seal_z:.3f}")
                if i in (1, 3):
                    seal_lines.append(f"N95 XU{i}U={side.seal_xy:.3f}")
                else:
                    seal_lines.append(f"N95 YU{i}U={side.seal_xy:.3f}")
            else:
                seal_lines.append(f";UPLOTNITEL PO SIDE {i}")
                seal_lines.append(f"N85 UP{i}U=0")
        subs['sides_seal'] = '\n'.join(seal_lines)

        # Параметры фурнитуры (глобальные переменные)
        hw_params = []
        # Петли – общие ZPET, YPPT и XXPA, XXPB...
        hinges = [h for h in config.hardware if h.category == 'hinges' and h.enabled]
        if hinges:
            hw_params.append(";==PETLI")
            # предполагаем, что у всех петель одна модель и общие Z, YPPT
            first_hinge = hinges[0]
            z_pet = first_hinge.params.get('z_pet', 22.0)
            y_ppt = first_hinge.params.get('y_ppt', 0.0)
            for idx, hinge in enumerate(hinges):
                x = hinge.params.get(f'x_{hinge.index}', 0.0)
                label = chr(ord('A') + idx)
                hw_params.append(f"N{50+10*idx} XXP{label}={x:.3f}")
            hw_params.append(f"N80 ZPET={z_pet:.3f}")
            hw_params.append(f"N90 YPPT={y_ppt:.3f}")

        # Замки – берём первый (или можно перебирать, но используем первый для XXXR, ZZAM, YPZM)
        locks = [h for h in config.hardware if h.category == 'locks' and h.enabled]
        if locks:
            lock = locks[0]  # предполагаем, что параметры замка одинаковы (как в оригинале)
            hw_params.append(";==ZAMOK")
            hw_params.append(f"N60 XXXR={lock.params.get('xxx_r', 990.0):.3f}")
            hw_params.append(f"N70 ZZAM={lock.params.get('z_zam', 22.0):.3f}")
            hw_params.append(f"N80 YPZM={lock.params.get('y_pzm', 0.0):.3f}")

        # Порог
        thresholds = [h for h in config.hardware if h.category == 'thresholds' and h.enabled]
        if thresholds:
            th = thresholds[0]
            hw_params.append(";==POROGEK")
            hw_params.append(f"N70 ZPOR={th.params.get('z_por', 22.0):.3f}")
            hw_params.append(f"N80 XPPR={th.params.get('x_ppr', 0.0):.3f}")

        # Доводчик
        closers = [h for h in config.hardware if h.category == 'closers' and h.enabled]
        if closers:
            cl = closers[0]
            hw_params.append(";==DOVODCHIK")
            hw_params.append(f"N50 ZDOV={cl.params.get('z_dov', 24.0):.3f}")
            hw_params.append(f"N60 XPDV={cl.params.get('x_pdv', 0.0):.3f}")

        # Шпингалеты (используем ZSPG, YPSP, сторону)
        bolts = [h for h in config.hardware if h.category == 'bolts' and h.enabled]
        for bolt in bolts:
            # Имена переменных могут быть специфичными, добавим комментарий
            pos = bolt.params.get('position', 'unknown')
            hw_params.append(f";==SPINGALET {'VERHNIY' if pos == 'upper' else 'NIZHNIY'}")
            hw_params.append(f"N50 ZSPG={bolt.params.get('z_spg', 22.0):.3f}")
            hw_params.append(f"N60 YPSP={bolt.params.get('y_psp', 0.0):.3f}")
            hw_params.append(f"N70 SIDE={bolt.side}")

        subs['hardware_params'] = '\n'.join(hw_params) if hw_params else ""

        # Вызовы подпрограмм
        calls = []
        # Сначала стороны 1..4
        for side_num in (1, 2, 3, 4):
            side_items = [h for h in config.hardware if h.enabled and h.side == side_num]
            if not side_items:
                continue
            calls.append(f";===============================STORONA {side_num}")
            calls.append(f":{side_num*10}")
            calls.append(f"N50 SIDE={side_num}")

            # Сортируем по порядку: порог на стороне 1, петли на 2, доводчик на 3, замок и шпингалеты на 4
            for item in side_items:
                if item.category == 'hinges':
                    label = chr(ord('A') + (item.index - 1))
                    for pprg in item.pprg_list:
                        calls.append(f"N{190+20*(item.index-1)} XPET=XXP{label} PPRG={pprg} L={item.model}")
                elif item.category == 'locks':
                    for pprg in item.pprg_list:
                        calls.append(f"N240 PPRG={pprg} L={item.model}")
                elif item.category == 'thresholds':
                    for pprg in item.pprg_list:
                        calls.append(f"N100 PPRG={pprg} L={item.model}")
                elif item.category == 'closers':
                    for pprg in item.pprg_list:
                        calls.append(f"N100 PPRG={pprg} L={item.model}")
                elif item.category == 'bolts':
                    for pprg in item.pprg_list:
                        calls.append(f"N100 PPRG={pprg} L={item.model}")  # или другой номер строки
            calls.append(f":{side_num*10+5}")

        calls.append(":50")
        print("=== DEBUG: hardware_calls ===")
        for i, item in enumerate(config.hardware):
            if item.enabled:
                print(f"Item {i}: category={item.category}, model={item.model}, side={item.side}, pprg_list={item.pprg_list}")
        print("Calls generated:")
        for line in calls:
            print(line)        
        
        subs['hardware_calls'] = '\n'.join(calls) if calls else ""

        # Технологические отверстия (простой пример, можно добавить флаг)
        subs['tech_holes'] = "%"  # пустой блок

        # Обработка шаблона
        return self.template.substitute(subs)

# ----------------------------------------------------------------------
# 4. GUI приложение
# ----------------------------------------------------------------------
class DoorApp:
    def __init__(self, root):
        self.root = root
        root.title("Генератор УП для дверей Biesse Rover")
        root.geometry("1100x850")

        script_dir = os.path.dirname(os.path.abspath(__file__))
        catalog_path = os.path.join(script_dir, "library", "catalog.json")
        print(f"Путь к каталогу: {catalog_path}")  # отладка
        if not os.path.exists(catalog_path):
            messagebox.showerror("Ошибка", f"Файл каталога не найден:\n{catalog_path}")
            root.destroy()
            return
        self.catalog = Catalog(catalog_path)

        # Проверка наличия категорий
        if not any(self.catalog.data.get(cat) for cat in ['hinges','locks','thresholds','closers','bolts']):
            messagebox.showwarning("Предупреждение", "В каталоге нет записей. Заполните catalog.json с помощью редактора.")

        # Исходный список фурнитуры
        self.hardware_items = [
            HardwareItem(category='locks', index=1, side=4),
            HardwareItem(category='locks', index=2, side=4),
            HardwareItem(category='hinges', index=1, side=2),
            HardwareItem(category='hinges', index=2, side=2),
            HardwareItem(category='hinges', index=3, side=2),
            HardwareItem(category='hinges', index=4, side=2),
            HardwareItem(category='closers', index=1, side=3),
            HardwareItem(category='thresholds', index=1, side=1),
            HardwareItem(category='bolts', index=1, side=4, params={'position': 'upper'}),
            HardwareItem(category='bolts', index=2, side=4, params={'position': 'lower'})
        ]

        # Переменные размеров
        self.x_zag_var = tk.StringVar(value="2025")
        self.y_zag_var = tk.StringVar(value="860")
        self.z_pol_var = tk.StringVar(value="44")
        self.x_pol_var = tk.StringVar(value="2025")
        self.y_pol_var = tk.StringVar(value="860")
        self.opening_var = tk.StringVar(value="LEFT")
        self.puos_var = tk.IntVar(value=1)
        self.format_enabled = tk.BooleanVar(value=False)

        # Список настроек сторон (будет заполнен)
        self.side_vars = []

        self.build_ui()

    def build_ui(self):
        # Основной контейнер: левая (геометрия) и правая (фурнитура) с прокруткой
        main_pw = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pw.pack(fill=tk.BOTH, expand=True)

        # Левая часть
        left_frame = ttk.Frame(main_pw, width=450)
        main_pw.add(left_frame, weight=1)

        # Правая часть
        right_frame = ttk.Frame(main_pw)
        main_pw.add(right_frame, weight=2)

        # ----- Левая панель -----
        # Информация
        info_frame = ttk.LabelFrame(left_frame, text="Информация о программе", padding=5)
        info_frame.pack(fill='x', padx=5, pady=5)
        ttk.Label(info_frame, text="Имя файла (без расширения):").grid(row=0, column=0, sticky='w')
        self.filename_entry = ttk.Entry(info_frame, width=30)
        self.filename_entry.insert(0, "DOOR_PROG")
        self.filename_entry.grid(row=0, column=1, padx=5, pady=2, sticky='w')

        ttk.Label(info_frame, text="Открывание:").grid(row=1, column=0, sticky='w')
        ttk.Combobox(info_frame, textvariable=self.opening_var, values=["LEFT", "RIGHT"],
                     state="readonly", width=6).grid(row=1, column=1, padx=5, sticky='w')
        self.opening_var.trace_add('write', self._update_puos)

        ttk.Label(info_frame, text="PUOS:").grid(row=1, column=2, sticky='w')
        ttk.Spinbox(info_frame, from_=1, to=4, textvariable=self.puos_var, width=3).grid(row=1, column=3, padx=5)

        # Размеры
        dims_frame = ttk.LabelFrame(left_frame, text="Размеры (мм)", padding=5)
        dims_frame.pack(fill='x', padx=5, pady=5)

        ttk.Label(dims_frame, text="Заготовка X:").grid(row=0, column=0, sticky='e')
        ttk.Entry(dims_frame, textvariable=self.x_zag_var, width=8).grid(row=0, column=1, padx=2)
        ttk.Label(dims_frame, text="Y:").grid(row=0, column=2)
        ttk.Entry(dims_frame, textvariable=self.y_zag_var, width=8).grid(row=0, column=3, padx=2)
        ttk.Label(dims_frame, text="Z:").grid(row=0, column=4)
        ttk.Entry(dims_frame, textvariable=self.z_pol_var, width=8).grid(row=0, column=5, padx=2)

        ttk.Label(dims_frame, text="Чистовое X:").grid(row=1, column=0, sticky='e')
        ttk.Entry(dims_frame, textvariable=self.x_pol_var, width=8).grid(row=1, column=1, padx=2)
        ttk.Label(dims_frame, text="Y:").grid(row=1, column=2)
        ttk.Entry(dims_frame, textvariable=self.y_pol_var, width=8).grid(row=1, column=3, padx=2)

        # Флаг форматирования
        ttk.Checkbutton(left_frame, text="Форматирование", variable=self.format_enabled).pack(anchor='w', padx=5, pady=5)

        # Схема и настройки сторон
        self.scheme_frame = ttk.Frame(left_frame)
        self.scheme_frame.pack(fill='both', expand=True, padx=5, pady=5)   # всегда показываем

        # Canvas с дверью
        self.canvas = tk.Canvas(self.scheme_frame, width=220, height=130, bg='white')
        self.canvas.grid(row=1, column=1, padx=5, pady=5)
        self._draw_door_scheme()

        # Фреймы сторон
        f4 = ttk.Frame(self.scheme_frame)
        f4.grid(row=0, column=1, sticky='ew')
        self._build_side_widgets(f4, 3, "4 (замковая)")

        f1 = ttk.Frame(self.scheme_frame)
        f1.grid(row=1, column=0, sticky='ns')
        self._build_side_widgets(f1, 0, "1 (низ)")

        f3 = ttk.Frame(self.scheme_frame)
        f3.grid(row=1, column=2, sticky='ns')
        self._build_side_widgets(f3, 2, "3 (верх)")

        f2 = ttk.Frame(self.scheme_frame)
        f2.grid(row=2, column=1, sticky='ew')
        self._build_side_widgets(f2, 1, "2 (петлевая)")

        # Изначально всё скрыто, т.к. форматирование выключено
        #self.toggle_format()

        # ----- Правая панель: фурнитура -----
        ttk.Label(right_frame, text="Фурнитура", font=('Arial', 12, 'bold')).pack(anchor='w', padx=5, pady=5)

        canvas = tk.Canvas(right_frame, borderwidth=0)
        scrollbar = ttk.Scrollbar(right_frame, orient="vertical", command=canvas.yview)
        self.hw_scroll_frame = ttk.Frame(canvas)
        self.hw_scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.hw_scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.populate_hardware_list()

        # Кнопки внизу
        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Предпросмотр", command=self.preview).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Сохранить", command=self.save).pack(side='left', padx=5)

    def _update_puos(self, *args):
        if self.opening_var.get() == "LEFT":
            self.puos_var.set(1)
        else:
            self.puos_var.set(4)

    def _draw_door_scheme(self):
        self.canvas.delete("all")
        w, h = 200, 100
        self.canvas.create_rectangle(20, 15, 20+w, 15+h, outline='black')
        # подписи фиксированы: слева - 1, справа - 3, сверху - 4, снизу - 2
        self.canvas.create_text(10, 15+h/2, text="1 (низ)", angle=90)
        self.canvas.create_text(20+w+10, 15+h/2, text="3 (верх)", angle=90)
        self.canvas.create_text(20+w/2, 5, text="4 (замковая)")
        self.canvas.create_text(20+w/2, 15+h+10, text="2 (петлевая)")

    def _build_side_widgets(self, parent, idx, name):
        parent.columnconfigure(0, weight=1)
        lbl = ttk.Label(parent, text=name, font=('Arial', 9, 'bold'))
        lbl.grid(row=0, column=0, columnspan=2, pady=2)

        fmt_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(parent, text="Форм.", variable=fmt_var).grid(row=1, column=0, sticky='w')

        ch_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(parent, text="Четв.", variable=ch_var).grid(row=2, column=0, sticky='w')

        chamfer_frame = ttk.Frame(parent)
        chamfer_frame.grid(row=2, column=1, sticky='w')
        ttk.Label(chamfer_frame, text="Z:").pack(side='left')
        ch_z = ttk.Entry(chamfer_frame, width=5)
        ch_z.insert(0, "14.0")
        ch_z.pack(side='left')
        ttk.Label(chamfer_frame, text="X/Y:").pack(side='left')
        ch_xy = ttk.Entry(chamfer_frame, width=5)
        ch_xy.insert(0, "12.0")
        ch_xy.pack(side='left')
        # Не делаем pack_forget, поля видны всегда

        up_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(parent, text="Упл.", variable=up_var).grid(row=3, column=0, sticky='w')

        seal_frame = ttk.Frame(parent)
        seal_frame.grid(row=3, column=1, sticky='w')
        ttk.Label(seal_frame, text="Z:").pack(side='left')
        up_z = ttk.Entry(seal_frame, width=5)
        up_z.insert(0, "20.0")
        up_z.pack(side='left')
        ttk.Label(seal_frame, text="X/Y:").pack(side='left')
        up_xy = ttk.Entry(seal_frame, width=5)
        up_xy.insert(0, "18.0")
        up_xy.pack(side='left')

        self.side_vars.append({
            'frame': parent,
            'format': fmt_var,
            'chamfer': ch_var,
            'ch_z': ch_z,
            'ch_xy': ch_xy,
            'chamfer_frame': chamfer_frame,
            'seal': up_var,
            'up_z': up_z,
            'up_xy': up_xy,
            'seal_frame': seal_frame
        })

    # ----- Фурнитура -----
    def populate_hardware_list(self):
        for widget in self.hw_scroll_frame.winfo_children():
            widget.destroy()
        self.hw_widgets = []
        for item in self.hardware_items:
            self.hw_widgets.append(self._create_hardware_row(item))

    def _create_hardware_row(self, item: HardwareItem):
        frame = ttk.Frame(self.hw_scroll_frame, relief='groove', padding=5)
        frame.pack(fill='x', pady=2)

        # Название строки
        if item.category == 'locks':
            text = f"Замок {item.index}"
        elif item.category == 'hinges':
            text = f"Петля {item.index}"
        elif item.category == 'closers':
            text = "Доводчик"
        elif item.category == 'thresholds':
            text = "Порог"
        elif item.category == 'bolts':
            text = "Шпингалет верхний" if item.params.get('position') == 'upper' else "Шпингалет нижний"
        else:
            text = "???"

        # Чекбокс врезки
        enabled_var = tk.BooleanVar(value=item.enabled)
        cb = ttk.Checkbutton(frame, text=text, variable=enabled_var,
                             command=lambda f=frame, v=enabled_var: self._toggle_hw_fields(f, v))
        cb.pack(side='left', padx=5)

        fields_frame = ttk.Frame(frame)
        fields_frame.pack(side='left', fill='x', expand=True)

        # Выбор модели
        models = self.catalog.get_display_list(item.category)
        if not models:
                print(f"Для {text} нет моделей в каталоге (категория {item.category})")
                models = ["Нет данных в каталоге"]
        model_var = tk.StringVar()
        combo = ttk.Combobox(fields_frame, textvariable=model_var, values=models, state='readonly', width=35)
        combo.pack(side='left', padx=2)
        combo.bind('<<ComboboxSelected>>', lambda e, cat=item.category, var=model_var, it=item, frm=fields_frame:
                   self._on_model_change(cat, var, it, frm))

        # Установка начальной модели
        if models[0] != "Нет данных в каталоге":
            model_var.set(models[0])
            item.model = self.catalog.get_name(item.category, models[0])

        # Фрейм для режимов
        modes_frame = ttk.Frame(fields_frame)
        modes_frame.pack(side='left', padx=5)

        # Параметры
        params_frame = ttk.Frame(fields_frame)
        params_frame.pack(side='left', padx=5)

        # Сохраним всё в атрибуты
        frame.item_ref = item
        frame.enabled_var = enabled_var
        frame.model_var = model_var
        frame.modes_frame = modes_frame
        frame.mode_vars = {}
        frame.params_frame = params_frame
        frame.fields_frame = fields_frame

        if item.enabled:
            fields_frame.pack()
            self._populate_modes(item.category, model_var.get(), modes_frame, item)
            self._build_params_widgets(item, params_frame)
        else:
            fields_frame.pack_forget()

        return frame

    def _toggle_hw_fields(self, row_frame, enabled_var):
        fields_frame = row_frame.fields_frame
        if enabled_var.get():
            fields_frame.pack(side='left', fill='x', expand=True)
            item = row_frame.item_ref
            # Синхронизировать модель
            display = row_frame.model_var.get()
            name = self.catalog.get_name(item.category, display)
            if name:
                item.model = name
            self._populate_modes(item.category, display, row_frame.modes_frame, item)
            self._build_params_widgets(item, row_frame.params_frame)
        else:
            fields_frame.pack_forget()

    def _on_model_change(self, category, model_var, item, fields_frame):
        name = self.catalog.get_name(category, model_var.get())
        if name:
            item.model = name
            # Обновить режимы в соответствующем виджете
            for w in self.hw_widgets:
                if w.item_ref is item:
                    self._populate_modes(category, model_var.get(), w.modes_frame, item)
                    break

    def _populate_modes(self, category, display_name, parent_frame, item):
        for child in parent_frame.winfo_children():
            child.destroy()
        item.pprg_list = []
        item.mode_vars.clear()   # <-- ОЧИСТИТЬ старый словарь
        name = self.catalog.get_name(category, display_name)
        if not name:
            return
        modes = self.catalog.get_modes(category, name)
        for pprg, desc in sorted(modes.items()):
            var = tk.BooleanVar(value=pprg in item.pprg_list)
            cb = ttk.Checkbutton(parent_frame, text=f"{pprg} - {desc}", variable=var,
                                 command=lambda p=pprg, v=var: self._update_modes(item, p, v))
            cb.pack(anchor='w')
            item.mode_vars[pprg] = var   # <-- уже было, но теперь точно будет

    def _update_modes(self, item, pprg, var):
        if var.get():
            if pprg not in item.pprg_list:
                item.pprg_list.append(pprg)
        else:
            if pprg in item.pprg_list:
                item.pprg_list.remove(pprg)

    def _build_params_widgets(self, item, parent):
        for w in parent.winfo_children():
            w.destroy()
        cat = item.category
        if cat == 'hinges':
            if item.index == 1:  # общие Z и YPPT для первой петли
                ttk.Label(parent, text="Z:").pack(side='left')
                z_var = tk.StringVar(value=str(item.params.get('z_pet', 22.0)))
                ttk.Entry(parent, textvariable=z_var, width=6).pack(side='left')
                ttk.Label(parent, text="YPPT:").pack(side='left')
                y_var = tk.StringVar(value=str(item.params.get('y_ppt', 0.0)))
                ttk.Entry(parent, textvariable=y_var, width=6).pack(side='left')
                parent.z_var = z_var
                parent.y_var = y_var
            # координата X для каждой петли
            ttk.Label(parent, text="X:").pack(side='left')
            x_var = tk.StringVar(value=str(item.params.get(f'x_{item.index}', 142.5 if item.index==1 else 1762.5)))
            ttk.Entry(parent, textvariable=x_var, width=6).pack(side='left')
            parent.x_var = x_var

        elif cat == 'locks':
            ttk.Label(parent, text="XXXR:").pack(side='left')
            x_var = tk.StringVar(value=str(item.params.get('xxx_r', 990.0)))
            ttk.Entry(parent, textvariable=x_var, width=6).pack(side='left')
            ttk.Label(parent, text="YPZM:").pack(side='left')
            y_var = tk.StringVar(value=str(item.params.get('y_pzm', 0.0)))
            ttk.Entry(parent, textvariable=y_var, width=6).pack(side='left')
            ttk.Label(parent, text="ZZAM:").pack(side='left')
            z_var = tk.StringVar(value=str(item.params.get('z_zam', 22.0)))
            ttk.Entry(parent, textvariable=z_var, width=6).pack(side='left')
            parent.xxx_var = x_var
            parent.ypzm_var = y_var
            parent.zzam_var = z_var

        elif cat == 'thresholds':
            ttk.Label(parent, text="ZPOR:").pack(side='left')
            z_var = tk.StringVar(value=str(item.params.get('z_por', 22.0)))
            ttk.Entry(parent, textvariable=z_var, width=6).pack(side='left')
            ttk.Label(parent, text="XPPR:").pack(side='left')
            x_var = tk.StringVar(value=str(item.params.get('x_ppr', 0.0)))
            ttk.Entry(parent, textvariable=x_var, width=6).pack(side='left')
            parent.z_var = z_var
            parent.x_var = x_var

        elif cat == 'closers':
            ttk.Label(parent, text="ZDOV:").pack(side='left')
            z_var = tk.StringVar(value=str(item.params.get('z_dov', 24.0)))
            ttk.Entry(parent, textvariable=z_var, width=6).pack(side='left')
            ttk.Label(parent, text="XPDV:").pack(side='left')
            x_var = tk.StringVar(value=str(item.params.get('x_pdv', 0.0)))
            ttk.Entry(parent, textvariable=x_var, width=6).pack(side='left')
            parent.z_var = z_var
            parent.x_var = x_var

        elif cat == 'bolts':
            ttk.Label(parent, text="ZSPG:").pack(side='left')
            z_var = tk.StringVar(value=str(item.params.get('z_spg', 22.0)))
            ttk.Entry(parent, textvariable=z_var, width=6).pack(side='left')
            ttk.Label(parent, text="YPSP:").pack(side='left')
            y_var = tk.StringVar(value=str(item.params.get('y_psp', 0.0)))
            ttk.Entry(parent, textvariable=y_var, width=6).pack(side='left')
            ttk.Label(parent, text="Сторона:").pack(side='left')
            side_var = tk.StringVar(value=str(item.side))
            ttk.Spinbox(parent, from_=1, to=4, textvariable=side_var, width=2).pack(side='left')
            parent.z_var = z_var
            parent.y_var = y_var
            parent.side_var = side_var

    # ----- Сбор конфигурации -----
    def collect_config(self):
        config = DoorConfig()
        config.x_zag = float(self.x_zag_var.get())
        config.y_zag = float(self.y_zag_var.get())
        config.z_pol = float(self.z_pol_var.get())
        config.x_pol = float(self.x_pol_var.get())
        config.y_pol = float(self.y_pol_var.get())
        config.opening = self.opening_var.get()
        config.puos = self.puos_var.get()
        config.format_enabled = self.format_enabled.get()

        config.sides = []
        for i, v in enumerate(self.side_vars):
            sp = SideParams()
            sp.format_side = v['format'].get()
            if sp.format_side and config.format_enabled:
                sp.chamfer = v['chamfer'].get()
                if sp.chamfer:
                    sp.chamfer_z = float(v['ch_z'].get())
                    sp.chamfer_xy = float(v['ch_xy'].get())
                sp.seal = v['seal'].get()
                if sp.seal:
                    sp.seal_z = float(v['up_z'].get())
                    sp.seal_xy = float(v['up_xy'].get())
            config.sides.append(sp)

        # Сбор фурнитуры из виджетов
        for w in self.hw_widgets:
            item = w.item_ref
            item.enabled = w.enabled_var.get()
            if not item.enabled:
                continue

            # Модель уже установлена через обработчик, но если нет, то прочитаем
            if not item.model:
                name = self.catalog.get_name(item.category, w.model_var.get())
                print(f"WARNING: {item.category} {item.index} has empty model!")
                if name:
                    item.model = name

            # Режимы из mode_vars
            print(f"Collecting {item.category} {item.index}: mode_vars = {w.mode_vars}")
            item.pprg_list = [pprg for pprg, var in item.mode_vars.items() if var.get()]

            # Параметры
            pf = w.params_frame
            if item.category == 'hinges':
                if item.index == 1:
                    item.params['z_pet'] = float(pf.z_var.get())
                    item.params['y_ppt'] = float(pf.y_var.get())
                item.params[f'x_{item.index}'] = float(pf.x_var.get())

            elif item.category == 'locks':
                item.params['xxx_r'] = float(pf.xxx_var.get())
                item.params['y_pzm'] = float(pf.ypzm_var.get())
                item.params['z_zam'] = float(pf.zzam_var.get())

            elif item.category == 'thresholds':
                item.params['z_por'] = float(pf.z_var.get())
                item.params['x_ppr'] = float(pf.x_var.get())

            elif item.category == 'closers':
                item.params['z_dov'] = float(pf.z_var.get())
                item.params['x_pdv'] = float(pf.x_var.get())

            elif item.category == 'bolts':
                item.params['z_spg'] = float(pf.z_var.get())
                item.params['y_psp'] = float(pf.y_var.get())
                item.side = int(pf.side_var.get())

        config.hardware = self.hardware_items
        return config

    # ----- Генерация и сохранение -----
    def _generate_code(self):
        config = self.collect_config()
        program_name = self.filename_entry.get().strip() or "output"
        script_dir = os.path.dirname(os.path.abspath(__file__))
        template_path = os.path.join(script_dir, "templates", "template.anc")
        if not os.path.exists(template_path):
            raise FileNotFoundError(f"Шаблон не найден: {template_path}")
        gen = RoverCodeGenerator(template_path)
        return gen.generate(config, program_name)

    def preview(self):
        try:
            code = self._generate_code()
            top = tk.Toplevel(self.root)
            top.title("Предпросмотр")
            text = tk.Text(top, wrap=tk.NONE, width=100, height=40)
            text.pack(fill=tk.BOTH, expand=True)
            text.insert(tk.END, code)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def save(self):
        try:
            code = self._generate_code()
            filename = self.filename_entry.get().strip()
            if not filename:
                filename = "output"
            if not filename.endswith('.anc'):
                filename += '.anc'
            path = filedialog.asksaveasfilename(defaultextension=".anc", initialfile=filename,
                                                filetypes=[("ANC files", "*.anc")])
            if path:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(code)
                messagebox.showinfo("Успех", f"Файл сохранён:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

if __name__ == '__main__':
    root = tk.Tk()
    app = DoorApp(root)
    root.mainloop()