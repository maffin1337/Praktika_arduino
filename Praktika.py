import tkinter as tk
from tkinter import filedialog, messagebox
import random
import csv
from datetime import datetime
import threading
import time
import matplotlib.pyplot as plt
import mplcursors

try:
    import serial
    ARDUINO_AVAILABLE = True
except ImportError:
    ARDUINO_AVAILABLE = False


class NumberRecorderApp:
    def __init__(self, root):
        self.root = root
        self.root.title('Регистратор чисел')

        self.running = False
        self.current_field = 0

        # ---------- Текстовые поля ----------
        self.entries = [tk.Text(root, height=15, width=30) for _ in range(3)]
        for i, entry in enumerate(self.entries):
            entry.grid(row=0, column=i, padx=5, pady=5)

        # ---------- Чекбоксы ----------
        self.check_vars = [tk.BooleanVar() for _ in range(3)]
        for i in range(3):
            tk.Checkbutton(
                root,
                text=f'Анализировать поле {i + 1}',
                variable=self.check_vars[i]
            ).grid(row=1, column=i)

        # ---------- Источник данных ----------
        self.source_var = tk.StringVar(value='Random')
        tk.Radiobutton(root, text='Случайные числа', variable=self.source_var, value='Random').grid(row=2, column=0)
        tk.Radiobutton(root, text='Arduino', variable=self.source_var, value='Arduino').grid(row=2, column=1)

        # ---------- Кнопки ----------
        buttons = [
            ('Начать', self.start),
            ('Закончить', self.stop),
            ('Сохранить', self.save),
            ('Открыть', self.open_file),
            ('Анализировать', self.analyze)
        ]
        for i, (text, cmd) in enumerate(buttons):
            tk.Button(root, text=text, command=cmd).grid(row=3, column=i, padx=5)

        self.data = [[] for _ in range(3)]

        self.arduino = None
        if ARDUINO_AVAILABLE:
            try:
                self.arduino = serial.Serial('COM3', 9600, timeout=1)
            except:
                self.arduino = None

    # ---------- Получение числа ----------
    def get_number(self):
        if self.source_var.get() == 'Random' or self.arduino is None:
            return random.randint(0, 100)
        try:
            return int(self.arduino.readline().decode().strip())
        except:
            return random.randint(0, 100)

    # ---------- Старт ----------
    def start(self):
        if not self.running:
            self.running = True
            i = self.current_field
            self.entries[i].delete('1.0', tk.END)
            self.data[i] = []
            threading.Thread(target=self.record_numbers, daemon=True).start()

    # ---------- Стоп ----------
    def stop(self):
        self.running = False
        self.current_field = (self.current_field + 1) % 3

    # ---------- Запись ----------
    def record_numbers(self):
        while self.running:
            now = datetime.now()
            value = self.get_number()

            i = self.current_field
            self.entries[i].insert(
                tk.END,
                f'{now.strftime("%H:%M:%S.%f")[:-3]}: {value}\n'
            )
            self.entries[i].see(tk.END)
            self.data[i].append((now, value))
            time.sleep(0.1)

    # ---------- Сохранение ----------
    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.csv')
        if not path:
            return

        with open(path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Time', 'Field1', 'Field2', 'Field3'])

            max_len = max(len(d) for d in self.data)
            for i in range(max_len):
                time_val = self.data[0][i][0].isoformat() if i < len(self.data[0]) else ''
                row = [self.data[j][i][1] if i < len(self.data[j]) else '' for j in range(3)]
                writer.writerow([time_val] + row)

        messagebox.showinfo('Готово', 'Данные сохранены')

    # ---------- Открытие ----------
    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[('CSV файлы', '*.csv')])
        if not path:
            return

        self.data = [[] for _ in range(3)]
        for e in self.entries:
            e.delete('1.0', tk.END)

        with open(path) as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                t = datetime.fromisoformat(row[0])
                for i in range(3):
                    if row[i + 1]:
                        v = int(row[i + 1])
                        self.data[i].append((t, v))
                        self.entries[i].insert(
                            tk.END,
                            f'{t.strftime("%H:%M:%S.%f")[:-3]}: {v}\n'
                        )

    # ---------- Анализ ----------
    def analyze(self):
        selected = [i for i, v in enumerate(self.check_vars) if v.get()]
        if len(selected) < 2:
            messagebox.showwarning('Ошибка', 'Выберите минимум два поля')
            return

        plt.figure(figsize=(10, 6))
        combined = []
        plot_lines = []

        # собираем все данные выбранных полей
        for i in selected:
            times = [t for t, _ in self.data[i]]
            values = [v for _, v in self.data[i]]

            if not values:
                continue

            t0 = times[0]
            rel_time = [(t - t0).total_seconds() for t in times]

            for t, v in zip(rel_time, values):
                combined.append((t, v))

            line, = plt.plot(rel_time, values, marker='o', label=f'Поле {i + 1}')
            plot_lines.append((line, rel_time, values))

        if not combined:
            messagebox.showinfo('Нет данных', 'Нет данных для анализа')
            return

        # сортировка по времени
        combined.sort(key=lambda x: x[0])
        times_all = [t for t, _ in combined]
        values_all = [v for _, v in combined]

        # скользящее среднее (накопительное, для всей длины)
        moving_avg = []
        running_sum = 0
        for i, v in enumerate(values_all):
            running_sum += v
            moving_avg.append(running_sum / (i + 1))

        ma_line, = plt.plot(
            times_all,
            moving_avg,
            '--',
            linewidth=2,
            color='red',
            label='Скользящее среднее'
        )

        plt.xlabel('Время, с')
        plt.ylabel('Значение')
        plt.title('Анализ данных во времени')
        plt.legend()
        plt.tight_layout()

        # создаем курсор только с объектами линий
        cursor = mplcursors.cursor([line for line, _, _ in plot_lines] + [ma_line], hover=True)

        @cursor.connect("add")
        def on_add(sel):
            if sel.artist == ma_line:
                # находим ближайший индекс к X
                xdata = sel.target[0]
                closest_index = min(range(len(times_all)), key=lambda i: abs(times_all[i] - xdata))
                sel.annotation.set_text(f'Скользящее среднее: {moving_avg[closest_index]:.2f}')
            else:
                # ищем индекс выбранного графика
                for line, x_vals, y_vals in plot_lines:
                    if sel.artist == line:
                        xdata = sel.target[0]
                        closest_index = min(range(len(x_vals)), key=lambda i: abs(x_vals[i] - xdata))
                        sel.annotation.set_text(f'Значение: {y_vals[closest_index]}')
                        break

        plt.show()


if __name__ == '__main__':
    root = tk.Tk()
    app = NumberRecorderApp(root)
    root.mainloop()
