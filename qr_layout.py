"""
qr_layout.py — верстка та друк.
Бере список карток (текст + тип) і розкладає їх сіткою на A4/A5,
відтворюючи вигляд оригінальної наклейки: QR зверху, великий код,
дрібний підпис "Склад-ВНЦ" знизу. Результат — PDF, готовий до друку.
"""

import io
import os
from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from qr_core import make_qr_png

# Реєструємо шрифт з підтримкою кирилиці (для "Склад-ВНЦ").
# Порядок пошуку:
#   1) поряд із цим файлом (DejaVuSans.ttf) — найнадійніше, кладемо в папку
#   2) системний DejaVu (Linux)
#   3) Arial (Windows — теж має кирилицю)
# Якщо нічого не знайдено — відкат на Helvetica (тоді кирилиця = квадратики).
_HERE = os.path.dirname(os.path.abspath(__file__))
_FONT = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"

_CANDIDATES = [
    (os.path.join(_HERE, "DejaVuSans.ttf"),
     os.path.join(_HERE, "DejaVuSans-Bold.ttf")),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf",
     "C:/Windows/Fonts/arialbd.ttf"),
]

for reg, bold in _CANDIDATES:
    if os.path.exists(reg):
        pdfmetrics.registerFont(TTFont("UAFont", reg))
        _FONT = "UAFont"
        if os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("UAFont-Bold", bold))
            _FONT_BOLD = "UAFont-Bold"
        else:
            _FONT_BOLD = "UAFont"
        break

# Розмір однієї картки-наклейки (ширина x висота), мм.
# Підібрано близько до реальної наклейки складу.
CARD_W = 64 * mm
CARD_H = 40 * mm
MARGIN = 8 * mm          # поле від краю аркуша
GAP = 4 * mm             # проміжок між картками


def _draw_card(c, x, y, text, footer="Склад-ВНЦ"):
    """Малює одну картку в координатах (x, y) — лівий нижній кут."""
    # Рамка картки (тонка, як межа наклейки)
    c.setLineWidth(0.4)
    c.roundRect(x, y, CARD_W, CARD_H, 4 * mm, stroke=1, fill=0)

    # QR-код (квадрат у верхній частині картки)
    qr_bytes = make_qr_png(text)
    qr_img = ImageReader(io.BytesIO(qr_bytes))
    qr_size = 20 * mm
    qr_x = x + (CARD_W - qr_size) / 2
    qr_y = y + CARD_H - qr_size - 3 * mm
    c.drawImage(qr_img, qr_x, qr_y, qr_size, qr_size)

    # Великий текст коду (по центру)
    c.setFont(_FONT_BOLD, 13)
    c.drawCentredString(x + CARD_W / 2, y + 9 * mm, text)

    # Дрібний підпис знизу
    c.setFont(_FONT, 7)
    c.drawString(x + 4 * mm, y + 3 * mm, footer)


def build_pdf(items, page="A4", footer="Склад-ВНЦ"):
    """
    items  — список рядків (текстів кодів), напр. ['D-16-02-06', 'G-01-01-01']
    page   — 'A4' або 'A5'
    Повертає PDF як байти.
    """
    pagesize = A4 if page.upper() == "A4" else A5
    page_w, page_h = pagesize

    # Скільки карток влізе по горизонталі та вертикалі
    cols = int((page_w - 2 * MARGIN + GAP) // (CARD_W + GAP))
    rows = int((page_h - 2 * MARGIN + GAP) // (CARD_H + GAP))
    cols = max(cols, 1)
    rows = max(rows, 1)
    per_page = cols * rows

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=pagesize)

    for i, text in enumerate(items):
        slot = i % per_page
        col = slot % cols
        row = slot // cols

        x = MARGIN + col * (CARD_W + GAP)
        # рахуємо зверху вниз
        y = page_h - MARGIN - (row + 1) * CARD_H - row * GAP

        _draw_card(c, x, y, text, footer)

        # Заповнили сторінку — починаємо нову
        if slot == per_page - 1 and i != len(items) - 1:
            c.showPage()

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read(), per_page


def build_pdf_big(items, page="A4", footer="Склад-ВНЦ"):
    """
    Один великий QR на одну сторінку (по центру, на пів-аркуша).
    Зручно для швидкого сканування здалеку.
    items — список текстів кодів. Кожен код = окрема сторінка.
    Повертає (pdf_bytes, 1).
    """
    pagesize = A4 if page.upper() == "A4" else A5
    page_w, page_h = pagesize

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=pagesize)

    # Розмір QR — менша зі сторін мінус поля (квадрат)
    qr_size = min(page_w, page_h) - 2 * (20 * mm)
    qr_x = (page_w - qr_size) / 2
    qr_y = (page_h - qr_size) / 2 + 15 * mm  # трохи вище центру, текст знизу

    for i, text in enumerate(items):
        # QR
        qr_bytes = make_qr_png(text)
        qr_img = ImageReader(io.BytesIO(qr_bytes))
        c.drawImage(qr_img, qr_x, qr_y, qr_size, qr_size)

        # Великий код під QR
        c.setFont(_FONT_BOLD, 40)
        c.drawCentredString(page_w / 2, qr_y - 22 * mm, text)

        # Підпис
        c.setFont(_FONT, 16)
        c.drawCentredString(page_w / 2, qr_y - 35 * mm, footer)

        c.showPage()  # кожен код — нова сторінка

    c.save()
    buf.seek(0)
    return buf.read(), 1
