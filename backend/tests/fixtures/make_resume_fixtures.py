"""Regenerates the FICTIONAL resume PDFs used by the tests (all people, contacts and projects are invented).

Not a project dependency: run once with `pip install fpdf2` on a machine that has Arial
(e.g. Windows: C:/Windows/Fonts/arial.ttf) — the font is needed for Cyrillic text:
    python backend/tests/fixtures/make_resume_fixtures.py [path/to/font.ttf]
"""
import sys
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).resolve().parent
FONT = sys.argv[1] if len(sys.argv) > 1 else "C:/Windows/Fonts/arial.ttf"

RESUME_EN = """Jordan Example
Python Backend Developer — Intern
Email: jordan.example@example.com | Phone: +1 555 010 0199
GitHub: github.com/jordan-example | LinkedIn: https://www.linkedin.com/in/jordan-example
Date of birth: 01.02.2004
Address: 12 Sample Street, Testville

SUMMARY
Third-year computer science student who likes building reliable APIs.

SKILLS
Python, FastAPI, PostgreSQL, SQLAlchemy, Docker, Git, pytest, Redis

PROJECTS
- Campus Events Bot: Telegram bot for student club event registration (Python, aiogram, PostgreSQL). Sole developer, about 300 users.
- Library API: REST API for a university library catalogue (FastAPI, SQLAlchemy, Docker). Wrote the endpoints and the pytest suite.

EDUCATION
BSc Computer Science (in progress), Example University, 2022-2026
"""

RESUME_RU = """Иван Примеров
Аналитик данных — стажёр
Почта: ivan.primerov@example.com, телефон: +7 (700) 000-00-00
Telegram: @ivan_primerov_example, t.me/ivan_primerov_example
Дата рождения: 15.03.2003
ИИН: 000000000000

НАВЫКИ
SQL, Python, pandas, Power BI, Excel, A/B-тесты

ПРОЕКТЫ
- Анализ оттока клиентов: учебный проект, модель оттока на pandas и дашборд в Power BI для вымышленного онлайн-сервиса.
- Дашборд продаж кофейни: SQL-запросы к PostgreSQL и визуализация выручки по дням недели в Power BI.

ОБРАЗОВАНИЕ
Бакалавриат «Прикладная информатика» (3 курс), Примерный университет, 2022-2026
"""


def write(text: str, name: str) -> None:
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Body", "", FONT)
    pdf.set_font("Body", size=11)
    for line in text.splitlines():
        pdf.multi_cell(0, 6, line or " ", new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(HERE / name))
    print("written", HERE / name)


if __name__ == "__main__":
    write(RESUME_EN, "resume_fictional_en.pdf")
    write(RESUME_RU, "resume_fictional_ru.pdf")
