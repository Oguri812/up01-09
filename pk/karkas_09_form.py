import getpass
import os
import sys
import traceback
import tkinter as tk
from tkinter import messagebox

# Добавляем папку скрипта в sys.path, чтобы импорт работал при любом способе запуска
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

# Если файл расчёта не найден или выдал ошибку, окно не закроется мгновенно
try:
    import karkas_09_calc as calc
except Exception:
    traceback.print_exc()
    try:
        input("\nОшибка при загрузке karkas_09_calc.py. Нажмите Enter для выхода...")
    except Exception:
        pass
    sys.exit(1)


# Получение имени текущего пользователя Windows (при ошибке оставляем пустым)
def get_windows_user() -> str:
    try:
        name = os.environ.get("USERNAME", "").strip()
        if not name:
            name = getpass.getuser().strip()
        return name
    except Exception:
        return ""


# Очистка прошлого результата перед расчётом
def start():
    lbl_result.config(text="")


# Чтение введённых значений из полей формы без лишних пробелов
def readFields():
    employee = entry_employee.get().strip()
    model = entry_model.get().strip()
    count_str = entry_count.get().strip()
    channel = entry_channel.get().strip()
    return employee, model, count_str, channel


# Показ сообщения об отказе на экране
def showReject(msg: str):
    lbl_result.config(text=msg)


# Конец ветки отказа
def stopReject():
    pass


# Показ результата расчёта на экране
def showResult(msg: str):
    lbl_result.config(text=msg)


# Обновление блока истории на экране (можно выделять и копировать строки)
def render_history(rows):
    text_history.config(state="normal")
    text_history.delete("1.0", tk.END)
    if not rows:
        text_history.insert(tk.END, "История пуста")
    else:
        text_history.insert(tk.END, "\n".join(rows))
        text_history.see(tk.END)
    text_history.config(state="disabled")


# Конец ветки расчёта
def stop():
    pass


# Обработчик кнопки "Рассчитать": только читает поля и передаёт их в файл расчёта
def on_calculate():
    start()
    employee, model, count_str, channel = readFields()
    accepted, message = calc.process_order(employee, model, count_str, channel)

    if not accepted:
        showReject(message)
        stopReject()
        return

    showResult(message)
    render_history(calc.get_history())
    stop()


# Обработчик кнопки "Очистить": просит файл расчёта очистить историю и обновляет экран
def on_clear():
    employee = entry_employee.get().strip()
    calc.clear_history(employee)
    render_history(calc.get_history())


# Обработчик кнопки "Передать на телефон": открывает окно показа QR-кодов
def on_transfer():
    try:
        import qr_transfer_09
    except Exception:
        traceback.print_exc()
        messagebox.showerror(
            "Передача на телефон",
            "Не удалось загрузить qr_transfer_09.py.\nПроверьте, что файл лежит в папке pk рядом с karkas_09_form.py.",
            parent=root,
        )
        return

    file_history, file_journal = qr_transfer_09.load_records()
    try:
        mem_history = list(calc.get_history())
    except Exception:
        mem_history = []

    history_lines = mem_history if mem_history else file_history
    journal_lines = file_journal
    qr_transfer_09.open_qr_transfer(
        root,
        history_lines=history_lines,
        journal_lines=journal_lines,
    )


# Обработчик закрытия окна
def on_close():
    calc.log_close()
    root.destroy()


# Создание окна и элементов формы
root = tk.Tk()
root.title("Мебель «Каркас»")
root.geometry("560x410")
root.resizable(False, False)
root.protocol("WM_DELETE_WINDOW", on_close)

tk.Label(root, text="Заказ на изделие", font=("Segoe UI", 11, "bold")).place(x=20, y=12)

# Поле для имени сотрудника (заполняется автоматически из Windows, можно править руками)
tk.Label(root, text="Сотрудник", font=("Segoe UI", 9)).place(x=20, y=48)
entry_employee = tk.Entry(root, font=("Segoe UI", 9))
entry_employee.place(x=110, y=45, width=220, height=24)
initial_user = get_windows_user()
if initial_user:
    entry_employee.insert(0, initial_user)

# Поле для модели мебели
tk.Label(root, text="Модель", font=("Segoe UI", 9)).place(x=20, y=83)
entry_model = tk.Entry(root, font=("Segoe UI", 9))
entry_model.place(x=110, y=80, width=220, height=24)

# Поле для количества
tk.Label(root, text="Число", font=("Segoe UI", 9)).place(x=20, y=118)
entry_count = tk.Entry(root, font=("Segoe UI", 9))
entry_count.place(x=110, y=115, width=220, height=24)

# Поле для канала продаж
tk.Label(root, text="Канал", font=("Segoe UI", 9)).place(x=20, y=153)
entry_channel = tk.Entry(root, font=("Segoe UI", 9))
entry_channel.place(x=110, y=150, width=220, height=24)

# Кнопки запуска расчёта и очистки истории рядом
btn_calc = tk.Button(root, text="Рассчитать", font=("Segoe UI", 9), command=on_calculate)
btn_calc.place(x=110, y=190, width=105, height=30)

btn_clear = tk.Button(root, text="Очистить", font=("Segoe UI", 9), command=on_clear)
btn_clear.place(x=225, y=190, width=105, height=30)

btn_transfer = tk.Button(root, text="Передать на телефон", font=("Segoe UI", 9), command=on_transfer)
btn_transfer.place(x=340, y=190, width=200, height=30)

# Поле вывода результата или сообщения об отказе
lbl_result = tk.Label(root, text="", font=("Segoe UI", 10, "bold"), anchor="w")
lbl_result.place(x=20, y=232, width=520, height=26)

# Блок истории запросов под формой
tk.Label(root, text="История запросов:", font=("Segoe UI", 9, "bold")).place(x=20, y=264)

history_frame = tk.Frame(root)
history_frame.place(x=20, y=286, width=520, height=106)

scrollbar = tk.Scrollbar(history_frame)
scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

text_history = tk.Text(
    history_frame,
    font=("Consolas", 9),
    wrap="word",
    yscrollcommand=scrollbar.set,
    state="disabled",
)
text_history.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
scrollbar.config(command=text_history.yview)

# Автоматическая загрузка истории при запуске без отдельной кнопки
render_history(calc.load_history())
calc.log_startup()

if __name__ == "__main__":
    root.mainloop()
