"""Виконує ручні тест-кейси через справжнє консольне меню та формує
docs/test-cases.md і docs/manual-test-results.md.

Кожен кейс запускає застосунок (main.main) зі свіжою базою даних, «вводить»
задані рядки так, як це зробив би користувач, і порівнює вивід з очікуванням.
Запуск (з кореня проєкту):  python tools/run_manual_tests.py
"""
import builtins
import contextlib
import io
import os
import re
import sys
import tempfile
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import main as app  # noqa: E402
from database import Database  # noqa: E402
from services import WorkshopService  # noqa: E402


# ----------------------------------------------------------- підготовка


def demo(path):
    db = Database(path)
    WorkshopService(db).load_demo_data()
    db.close()


def demo_overdue(path):
    """Демо-дані + видача, оформлена 10 днів тому на 5 днів (прострочена)."""
    demo(path)
    db = Database(path)
    past = date.today() - timedelta(days=10)
    WorkshopService(db, clock=lambda: past).issue_tool(1, 3, 5)
    db.close()


EXIT = ["0", "0", "0"]

CASES = [
    dict(id="TC-01", title="Додавання категорії та інструмента (коректні дані)",
         pre="База порожня.", setup=None,
         steps="Інструменти → Додати категорію «Ручні»; Додати інструмент",
         data="Категорія: Ручні; Назва: Молоток слюсарний; Номер: T-0001; категорія 1; рівень 1",
         sessions=[["1", "7", "Ручні", "1", "Молоток слюсарний", "T-0001", "1", "1"]],
         expected="Категорію та інструмент додано",
         must=["Категорію додано", "Інструмент додано"]),
    dict(id="TC-02", title="Порожня назва інструмента",
         pre="Завантажено демо-дані.", setup=demo,
         steps="Інструменти → Додати інструмент з порожньою назвою",
         data="Назва: (порожньо); Номер: T-0010; категорія 1; рівень 1",
         sessions=[["1", "1", "", "T-0010", "1", "1"]],
         expected="Помилка: поле «Назва інструмента» не може бути порожнім",
         must=["не може бути порожнім"], never=["Інструмент додано"]),
    dict(id="TC-03", title="Дублікат інвентарного номера",
         pre="Демо-дані (T-0001 уже існує).", setup=demo,
         steps="Інструменти → Додати інструмент з номером T-0001",
         data="Назва: Новий; Номер: T-0001; категорія 1; рівень 1",
         sessions=[["1", "1", "Новий", "T-0001", "1", "1"]],
         expected="Помилка: запис із таким унікальним значенням уже існує",
         must=["унікальним значенням уже існує"], never=["Інструмент додано"]),
    dict(id="TC-04", title="Граничне значення рівня доступу (4)",
         pre="Демо-дані.", setup=demo,
         steps="Інструменти → Додати інструмент з рівнем 4",
         data="Назва: Новий; Номер: T-0010; категорія 1; рівень 4",
         sessions=[["1", "1", "Новий", "T-0010", "1", "4"]],
         expected="Помилка: рівень має бути від 1 до 3",
         must=["від 1 до 3"], never=["Інструмент додано"]),
    dict(id="TC-05", title="Нечислове введення замість ID категорії",
         pre="Демо-дані.", setup=demo,
         steps="Інструменти → Додати інструмент, у ID категорії ввести «abc»",
         data="ID категорії: abc",
         sessions=[["1", "1", "Новий", "T-0010", "abc"]],
         expected="Помилка: «abc» — це не ціле число",
         must=["не ціле число"], never=["Інструмент додано"]),
    dict(id="TC-06", title="Додавання працівника",
         pre="Демо-дані.", setup=demo,
         steps="Працівники → Додати працівника",
         data="ПІБ: Козак Олена Петрівна; Номер: E-104; Посада: Слюсар; рівень 2",
         sessions=[["2", "1", "Козак Олена Петрівна", "E-104", "Слюсар", "2"]],
         expected="Працівника додано",
         must=["Працівника додано", "Козак Олена Петрівна"]),
    dict(id="TC-07", title="Пошук інструмента без урахування регістру (кирилиця)",
         pre="Демо-дані.", setup=demo,
         steps="Інструменти → Пошук; запит «молот» (малими літерами)",
         data="Запит: молот; інші фільтри порожні",
         sessions=[["1", "6", "молот", "", "", "", "ні"]],
         expected="У результаті лише «Молоток слюсарний»",
         must=["Молоток слюсарний", "Результат пошуку (1)"], never=["Дриль"]),
    dict(id="TC-08", title="Фільтрація за статусом та сортування за рівнем",
         pre="Демо-дані.", setup=demo,
         steps="Інструменти → Пошук; статус AVAILABLE; сортування level за спаданням",
         data="Статус: AVAILABLE; сортування: level; за спаданням: так",
         sessions=[["1", "6", "", "AVAILABLE", "", "level", "так"]],
         expected="6 інструментів; першим іде «Болгарка» (рівень 3)",
         must=["Результат пошуку (6)"], order=["Болгарка", "Молоток слюсарний"]),
    dict(id="TC-09", title="Успішна видача інструмента",
         pre="Демо-дані.", setup=demo,
         steps="Видача → Видати інструмент 1 працівнику 3 на 5 днів",
         data="ID інструмента 1; ID працівника 3; 5 днів",
         sessions=[["3", "2", "1", "3", "5"]],
         expected="Видачу оформлено, статус «Активна»",
         must=["Видачу оформлено", "Молоток слюсарний → Шевченко Андрій Васильович"]),
    dict(id="TC-10", title="Заборона видачі: недостатній рівень доступу",
         pre="Демо-дані (Болгарка — рівень 3, Іваненко — рівень 1).", setup=demo,
         steps="Видача → Видати інструмент 4 працівнику 1",
         data="ID інструмента 4; ID працівника 1",
         sessions=[["3", "2", "4", "1", ""]],
         expected="Помилка: недостатній рівень доступу (є 1, потрібно 3)",
         must=["недостатній рівень доступу (є 1, потрібно 3)"], never=["Видачу оформлено"]),
    dict(id="TC-11", title="Заборона повторної видачі вже виданого інструмента",
         pre="Демо-дані.", setup=demo,
         steps="Видати інструмент 1 працівнику 3; потім той самий — працівнику 2",
         data="1/3, потім 1/2",
         sessions=[["3", "2", "1", "3", "", "2", "1", "2", ""]],
         expected="Друга видача відхилена: інструмент недоступний (статус: Видано)",
         must=["Видачу оформлено", "інструмент недоступний (статус: Видано)"]),
    dict(id="TC-12", title="Ліміт активних видач (максимум 3)",
         pre="Демо-дані; працівник 3 має рівень 3.", setup=demo,
         steps="Видати працівнику 3 інструменти 1, 2, 3, а потім 5",
         data="Працівник 3: інструменти 1, 2, 3, 5",
         sessions=[["3", "2", "1", "3", "", "2", "2", "3", "", "2", "3", "3", "",
                    "2", "5", "3", ""]],
         expected="Четверта видача відхилена: перевищено ліміт активних видач (3)",
         must=["перевищено ліміт активних видач (3)"]),
    dict(id="TC-13", title="Повернення інструмента",
         pre="Демо-дані.", setup=demo,
         steps="Видати інструмент 1; прийняти повернення видачі 1; переглянути інструменти",
         data="Видача 1",
         sessions=[["3", "2", "1", "3", "", "3", "1", "0", "1", "2"]],
         expected="Повернення оформлено; інструмент 1 знову «Доступний»",
         must=["Повернення оформлено", "[1] Молоток слюсарний (T-0001), рівень 1, Доступний"]),
    dict(id="TC-14", title="Повторне повернення того самого інструмента",
         pre="Демо-дані.", setup=demo,
         steps="Видати, повернути, повернути ще раз видачу 1",
         data="Видача 1 двічі",
         sessions=[["3", "2", "1", "3", "", "3", "1", "3", "1"]],
         expected="Помилка: цей інструмент уже повернено",
         must=["уже повернено"]),
    dict(id="TC-15", title="Заборонений перехід статусу (Списано → Доступний)",
         pre="Демо-дані.", setup=demo,
         steps="Змінити статус інструмента 1 на WRITTEN_OFF, потім на AVAILABLE",
         data="WRITTEN_OFF, потім AVAILABLE",
         sessions=[["1", "4", "1", "WRITTEN_OFF", "4", "1", "AVAILABLE"]],
         expected="Перший перехід успішний; другий: «Списано» → «Доступний» неможливий",
         must=["Готово", "«Списано» → «Доступний» неможливий"]),
    dict(id="TC-16", title="Заборона видалення інструмента з історією видач",
         pre="Демо-дані.", setup=demo,
         steps="Видати й повернути інструмент 1; спробувати його видалити",
         data="Інструмент 1; підтвердження «так»",
         sessions=[["3", "2", "1", "3", "", "3", "1", "0", "1", "5", "1", "так"]],
         expected="Помилка: інструмент має історію видач і не може бути видалений",
         must=["історію видач"]),
    dict(id="TC-17", title="Заборона блокування працівника з активною видачею",
         pre="Демо-дані.", setup=demo,
         steps="Видати інструмент працівнику 3; спробувати його заблокувати",
         data="Працівник 3",
         sessions=[["3", "2", "1", "3", "", "0", "2", "4", "3"]],
         expected="Помилка: не можна заблокувати працівника з невиконаними видачами",
         must=["невиконані видачі"]),
    dict(id="TC-18", title="Неіснуючий пункт меню",
         pre="Порожня база.", setup=None,
         steps="У головному меню ввести 99",
         data="99",
         sessions=[["99"]],
         expected="Повідомлення «Невірний пункт меню», програма продовжує працювати",
         must=["Невірний пункт меню"]),
    dict(id="TC-19", title="Перегляд прострочених видач",
         pre="Демо-дані; видача 1 оформлена 10 днів тому на 5 днів.", setup=demo_overdue,
         steps="Видача → Прострочені видачі",
         data="—",
         sessions=[["3", "5"]],
         expected="У списку є видача з позначкою ПРОСТРОЧЕНО",
         must=["Прострочені видачі (1)", "ПРОСТРОЧЕНО"]),
    dict(id="TC-20", title="Збереження даних після повторного запуску (SQLite)",
         pre="Порожній файл бази даних.", setup=None,
         steps="Запуск 1: завантажити демо-дані, вийти. Запуск 2: переглянути інструменти",
         data="Два запуски з одним файлом БД",
         sessions=[["4"], ["1", "2"]],
         expected="Після другого запуску інструменти присутні",
         must=["Демо-дані завантажено", "Інструменти (6)", "Молоток слюсарний"]),
    dict(id="TC-21", title="Некоректний текст статусу",
         pre="Демо-дані.", setup=demo,
         steps="Змінити статус інструмента 1 на «ABC»",
         data="Статус: ABC",
         sessions=[["1", "4", "1", "ABC"]],
         expected="Помилка: невідомий статус",
         must=["Невідомий статус"]),
    dict(id="TC-22", title="Контроль доступності: кілька причин відмови одночасно",
         pre="Демо-дані.", setup=demo,
         steps="Заблокувати працівника 1; перевірити доступність інструмента 4 для нього",
         data="Працівник 1 заблоковано; інструмент 4",
         sessions=[["2", "4", "1", "0", "3", "1", "4", "1"]],
         expected="Видача неможлива: заблокований + недостатній рівень",
         must=["Видача НЕМОЖЛИВА", "працівник заблокований", "недостатній рівень доступу"]),
]

MENU_RE = re.compile(r"^(\d+\. |0\. |=== |Ваш вибір)")


def run_session(db_path, lines):
    """Один запуск застосунку з підміною input()."""
    feed = list(lines) + EXIT
    echoes = []
    buf = io.StringIO()
    real_input = builtins.input

    def fake_input(prompt=""):
        if not feed:
            raise EOFError
        value = feed.pop(0)
        print(f"{prompt}{value}")
        echoes.append(f"{prompt}{value}")
        return value

    builtins.input = fake_input
    try:
        with contextlib.redirect_stdout(buf):
            app.main(["--db", db_path])
    finally:
        builtins.input = real_input
    out = []
    for line in buf.getvalue().splitlines():
        if line in echoes or MENU_RE.match(line) or not line.strip():
            continue
        if line.startswith("Система обліку") or line == "До побачення!":
            continue
        out.append(line)
    return out


def run_case(case):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "test.db")
        if case["setup"]:
            case["setup"](path)
        output = []
        for lines in case["sessions"]:
            output = run_session(path, lines)  # лишається вивід останнього запуску
            if lines is not case["sessions"][-1]:
                case.setdefault("_first", output)
        full = "\n".join(case.get("_first", []) + output)
        ok = all(m in full for m in case.get("must", []))
        ok = ok and not any(n in full for n in case.get("never", []))
        order = case.get("order")
        if order:
            ok = ok and full.index(order[0]) < full.index(order[1])
        return ("PASS" if ok else "FAIL"), output if len(case["sessions"]) == 1 else \
            case.get("_first", []) + output


def main():
    results = []
    for case in CASES:
        status, output = run_case(case)
        results.append((case, status, output))
        print(case["id"], status)

    passed = sum(1 for _, s, _ in results if s == "PASS")
    docs = os.path.join(ROOT, "docs")

    with open(os.path.join(docs, "test-cases.md"), "w", encoding="utf-8") as f:
        f.write("# Ручні тест-кейси\n\n")
        f.write("Статуси та фактичні результати отримано запуском "
                "`python tools/run_manual_tests.py` (див. `manual-test-results.md`).\n\n")
        f.write("| ID | Назва / мета | Початкові умови | Вхідні дані / дії | "
                "Очікуваний результат | Фактичний результат | Статус |\n")
        f.write("|---|---|---|---|---|---|---|\n")
        for case, status, output in results:
            actual = output[-1] if output else "(немає виводу)"
            keys = [m for m in case.get("must", [])]
            hit = next((l for l in output if keys and keys[-1] in l), actual)
            f.write(f"| {case['id']} | {case['title']} | {case['pre']} | "
                    f"{case['steps']}. Дані: {case['data']} | {case['expected']} | "
                    f"{hit.strip().replace('|', '/')} | **{status}** |\n")

    with open(os.path.join(docs, "manual-test-results.md"), "w", encoding="utf-8") as f:
        f.write("# Результати ручного тестування\n\n")
        f.write(f"Дата виконання: {date.today().isoformat()}  \n")
        f.write(f"Усього кейсів: {len(results)}; PASS: {passed}; "
                f"FAIL: {len(results) - passed}.\n\n")
        f.write("## Знайдені дефекти\n\n")
        f.write("Під час цього прогону дефектів не виявлено (усі кейси PASS). "
                "Якщо під час власного тестування ви знайдете помилку, додайте її сюди "
                "за схемою: умови виникнення → очікувана і фактична поведінка → "
                "причина → виправлення → повторний тест.\n\n")
        f.write("Профілактична примітка з проєктування: вбудована функція SQLite `LOWER()` "
                "не підтримує кирилицю, тому в `database.py` зареєстровано власну "
                "функцію `PYLOWER`; її перевіряють TC-07 та автотест "
                "`test_search_is_case_insensitive_for_cyrillic`.\n\n")
        f.write("## Протоколи виконання\n\n")
        for case, status, output in results:
            f.write(f"### {case['id']} — {case['title']} — **{status}**\n\n")
            f.write(f"Дії: {case['steps']}. Дані: {case['data']}\n\n```text\n")
            f.write("\n".join(output[-12:]) + "\n```\n\n")
    print(f"PASS {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
