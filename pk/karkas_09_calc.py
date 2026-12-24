import logging
import sys
from datetime import datetime
from pathlib import Path


# Справочник заводских цен моделей (хранится только в файле расчёта)
ModelPrices = {
    "Стол": 24000,
    "Шкаф": 41000,
    "Тумба": 12000,
    "Кровать": 28000,
    "Переговорный стол": 76000,
}

# Множитель и делитель для наценки салона (20%)
SalonMultiplier = 120
SalonDivisor = 100

# Допустимые каналы продаж
ValidChannels = ("цех", "салон")

# Файлы истории, журнала и лога лежат рядом с программой (работает и в .py, и в .exe)
if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent
HISTORY_FILE = APP_DIR / "history_09.txt"
JOURNAL_FILE = APP_DIR / "journal_09.txt"
LOG_FILE = APP_DIR / "karkas_09.log"

# Список строк истории запросов в памяти
history_rows = []


# Настройка двух логгеров: журнал (для сдачи) и подробный лог-файл (.log)
def setup_loggers():
    # Журнал journal_09.txt со строками вида [INFO] и [ERROR]
    j_log = logging.getLogger("karkas_09_journal")
    j_log.setLevel(logging.INFO)
    j_log.propagate = False
    if not j_log.handlers:
        j_handler = logging.FileHandler(JOURNAL_FILE, mode="a", encoding="utf-8")
        j_handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
        j_log.addHandler(j_handler)

    # Лог-файл karkas_09.log с датой, секундами и служебными событиями
    f_log = logging.getLogger("karkas_09_log")
    f_log.setLevel(logging.INFO)
    f_log.propagate = False
    if not f_log.handlers:
        f_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
        f_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        )
        f_log.addHandler(f_handler)

    return j_log, f_log


journal_logger, file_logger = setup_loggers()


# Формирование части строки с именем сотрудника (без лишней запятой, если поле пустое)
def _user_part(employee: str) -> str:
    cleaned = employee.strip()
    return f"{cleaned}, " if cleaned else ""


# Загрузка истории из файла при запуске программы
def load_history():
    history_rows.clear()
    if not HISTORY_FILE.exists():
        return []
    try:
        content = HISTORY_FILE.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    for line in content.splitlines():
        cleaned = line.strip()
        if cleaned:
            history_rows.append(cleaned)
    return list(history_rows)


# Возврат копии списка строк истории для показа на форме
def get_history():
    return list(history_rows)


# Сохранение текущей истории в файл рядом с программой (при пустом списке файл очищается)
def save_history():
    content = "\n".join(history_rows)
    if content:
        content += "\n"
    HISTORY_FILE.write_text(content, encoding="utf-8")


# Проверка ввода: положительное число, известная модель и допустимый канал
def inputAccepted(model: str, count_str: str, channel: str) -> bool:
    if not count_str.isdigit() or int(count_str) <= 0:
        return False
    if model.capitalize() not in ModelPrices:
        return False
    if channel not in ValidChannels:
        return False
    return True


# Текст отказа при неверном вводе
def makeReject() -> str:
    return "Ввод не принят"


# Запись отказа с меткой [ERROR] сразу в журнал и в лог-файл
def log_error(employee: str, model: str, count_str: str, channel: str, reject_text: str):
    now_time = datetime.now().strftime("%H:%M")
    user_part = _user_part(employee)
    msg = f"{now_time}, {user_part}{model}, {count_str}, {channel} — {reject_text}"
    journal_logger.error(msg)
    file_logger.error(msg)


# Базовый расчёт: количество умножаем на цену модели из ModelPrices
def lineTotal(model: str, count_str: str) -> int:
    count = int(count_str)
    price = ModelPrices[model.capitalize()]
    return count * price


# Проверка, выбран ли канал "салон"
def isSalon(channel: str) -> bool:
    return channel == "салон"


# Расчёт наценки для салона по константам SalonMultiplier и SalonDivisor
def salonCost(total: int) -> int:
    return (total * SalonMultiplier) // SalonDivisor


# Составление дословной фразы с результатом расчёта
def makeResult(total: int) -> str:
    return f"Заказ на изделие: {total}"


# Добавление принятого запроса в историю, сохранение и запись [INFO] в журнал и лог-файл
def add_history(employee: str, model: str, count_str: str, channel: str, result_text: str) -> str:
    now_time = datetime.now().strftime("%H:%M")
    user_part = _user_part(employee)
    row = f"{now_time}, {user_part}{model}, {count_str}, {channel} — {result_text}"
    history_rows.append(row)
    save_history()
    journal_logger.info(row)
    file_logger.info(row)
    return row


# Очистка истории в памяти и в файле истории, журнал и лог не стираются
def clear_history(employee: str):
    history_rows.clear()
    save_history()
    now_time = datetime.now().strftime("%H:%M")
    user_part = _user_part(employee)
    msg = f"{now_time}, {user_part}История очищена"
    journal_logger.info(msg)
    file_logger.info(msg)


# Служебная запись о запуске программы в лог-файл
def log_startup():
    file_logger.info(f"Запуск программы (загружено записей истории: {len(history_rows)})")


# Служебная запись о закрытии программы в лог-файл
def log_close():
    file_logger.info("Закрытие программы")


# Общая обработка заказа: проверка, расчёт, фраза результата, история и журнал
def process_order(employee: str, model: str, count_str: str, channel: str):
    employee = employee.strip()
    model = model.strip()
    count_str = count_str.strip()
    channel = channel.strip().lower()

    if not inputAccepted(model, count_str, channel):
        reject_text = makeReject()
        log_error(employee, model, count_str, channel, reject_text)
        return False, reject_text

    total = lineTotal(model, count_str)
    if isSalon(channel):
        total = salonCost(total)

    result_text = makeResult(total)
    add_history(employee, model, count_str, channel, result_text)
    return True, result_text


if __name__ == "__main__":
    print("Этот файл содержит расчёт и журнал. Запускайте файл формы karkas_09_form.py.")
    input("Нажмите Enter для выхода...")
