"""
qr_core.py — ядро системи.
Відповідає за дві речі:
  1. decode_qr()   — прочитати QR з фото (з кількома fallback-спробами)
  2. classify()    — визначити тип об'єкта (ячейка / піддон) за форматом тексту
  3. make_qr_png() — згенерувати чистий QR-PNG з тексту
"""

import re
import io
import cv2
import numpy as np
import qrcode

try:
    from pyzbar import pyzbar
    HAS_PYZBAR = True
except Exception:
    HAS_PYZBAR = False


# --- 1. ЗЧИТУВАННЯ QR З ФОТО -------------------------------------------------

def decode_qr(image_path):
    """
    Повертає текст з QR-коду або None, якщо прочитати не вдалося.
    Пробує кілька стратегій по черзі (від найпростішої до найскладнішої).
    Знаходить лише ОДИН код — якщо на фото їх кілька, див. decode_qr_multi().
    """
    img = cv2.imread(image_path)
    if img is None:
        return None

    detector = cv2.QRCodeDetector()

    # Спроба 1: пряме декодування кольорового фото
    data, _, _ = detector.detectAndDecode(img)
    if data:
        return data.strip()

    # Готуємо grayscale один раз — він знадобиться для наступних спроб
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Спроба 2: підвищення контрасту (рівномірний розподіл яскравості)
    eq = cv2.equalizeHist(gray)
    data, _, _ = detector.detectAndDecode(eq)
    if data:
        return data.strip()

    # Спроба 3: адаптивна бінаризація (рятує від тіней і нерівного світла)
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 31, 5
    )
    data, _, _ = detector.detectAndDecode(thresh)
    if data:
        return data.strip()

    # Спроба 4: інший движок (pyzbar) — інколи ловить те, що OpenCV не бачить
    if HAS_PYZBAR:
        for candidate in (img, gray, eq, thresh):
            codes = pyzbar.decode(candidate)
            if codes:
                return codes[0].data.decode("utf-8").strip()

    return None  # не вдалося — фото піде в список "не розпізнано"


def decode_qr_multi(image_path):
    """
    Знаходить і повертає ВСІ QR-коди на одному фото (список текстів).
    Корисно, якщо одним кадром сфотографовано кілька наклейок одразу
    (напр. весь стелаж загальним планом).
    Повертає [] якщо жодного коду не знайдено.
    """
    img = cv2.imread(image_path)
    if img is None:
        return []

    detector = cv2.QRCodeDetector()
    found = set()

    def _try(candidate):
        try:
            retval, decoded_info, points, _ = detector.detectAndDecodeMulti(candidate)
        except cv2.error:
            return
        if retval:
            for text in decoded_info:
                if text:
                    found.add(text.strip())

    # Спроба 1: кольорове фото як є
    _try(img)

    # Спроба 2-3: ті ж страхувальні кроки, що й у decode_qr,
    # бо різні наклейки на фото можуть мати різну освітленість
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    eq = cv2.equalizeHist(gray)
    _try(eq)

    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 31, 5
    )
    _try(thresh)

    # Спроба 4: pyzbar знаходить усі коди на фото за один виклик "з коробки"
    if HAS_PYZBAR:
        for candidate in (img, gray, eq, thresh):
            codes = pyzbar.decode(candidate)
            for c in codes:
                found.add(c.data.decode("utf-8").strip())

    return sorted(found)


# --- 2. ВИЗНАЧЕННЯ ТИПУ ОБ'ЄКТА ----------------------------------------------

# Формат ячейки: БУКВА-ЦИФРИ-ЦИФРИ-ЦИФРИ  (напр. D-16-02-06, G-01-01-01)
CELL_PATTERN = re.compile(r"^[A-Z]-\d{2}-\d{2}-\d{2}$")

def classify(text):
    """
    Повертає 'cell' (ячейка стелажу) або 'pallet' (піддон).
    Поки що: усе, що схоже на X-NN-NN-NN — це ячейка, решта — піддон.
    Коли буде приклад піддонної наклейки — додамо точне правило.
    """
    if text and CELL_PATTERN.match(text):
        return "cell"
    return "pallet"


# --- 3. ГЕНЕРАЦІЯ ЧИСТОГО QR --------------------------------------------------

def make_qr_png(text, box_size=10, border=2):
    """
    Малює чистий QR з тексту і повертає його як PNG-байти (в пам'яті).
    error_correction=H — найвищий рівень корекції помилок (~30%),
    щоб код читався навіть якщо наклейка трохи затерлася.
    """
    qr = qrcode.QRCode(
        version=None,  # авто-підбір розміру під обсяг даних
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=box_size,
        border=border,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.read()