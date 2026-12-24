# Справочник данных программы «Мебель «Каркас»» (вариант 09)
# Содержит заводские цены моделей, допустимые каналы продаж и параметры наценки салона.

# Справочник заводских цен моделей (в рублях)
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


def get_price(model: str):
    """Возвращает заводскую цену модели или None, если модели нет в справочнике."""
    return ModelPrices.get(model.strip().capitalize())


def is_valid_model(model: str) -> bool:
    """Проверяет, есть ли модель в справочнике."""
    return model.strip().capitalize() in ModelPrices


def is_valid_channel(channel: str) -> bool:
    """Проверяет, допустим ли канал продаж."""
    return channel.strip().lower() in ValidChannels


if __name__ == "__main__":
    print("Справочник — Мебель «Каркас» (вариант 09)")
    print("-" * 42)
    print("Модели и заводские цены (канал «цех»):")
    for name, price in ModelPrices.items():
        salon_price = (price * SalonMultiplier) // SalonDivisor
        print(f"  {name:<20} цех: {price:>6}  |  салон (+20%): {salon_price:>6}")
    print("-" * 42)
    print("Допустимые каналы:", ", ".join(ValidChannels))
    print(f"Наценка салона: {SalonMultiplier}/{SalonDivisor} (+{SalonMultiplier - SalonDivisor}%)")
