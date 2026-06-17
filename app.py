"""
app.py — веб-інтерфейс програми (Streamlit).

Запуск на комп'ютері складу:
    streamlit run app.py

Відкриється в браузері. Людина:
  1) перетягує фото наклейок (можна сотні одразу),
  2) обирає формат аркуша (A4 / A5),
  3) натискає "Згенерувати PDF",
  4) завантажує готовий PDF і друкує.
"""

import os
import tempfile
import streamlit as st

from qr_core import decode_qr_multi, classify, make_qr_png
from qr_layout import build_pdf, build_pdf_big

st.set_page_config(page_title="Генератор QR-наклейок складу", layout="centered")
st.title("📦 Генератор QR-наклейок складу")
st.caption("Завантаж фото наклейок або введи код вручну → отримай PDF для друку")

# --- Спільні налаштування (для обох режимів) ---
col1, col2 = st.columns(2)
with col1:
    page = st.radio("Формат аркуша", ["A4", "A5"], horizontal=True)
with col2:
    footer = st.text_input("Підпис на наклейці", value="Склад-ВНЦ")

layout_mode = st.radio(
    "Розкладка",
    ["Один великий QR на аркуш", "Багато наклейок на аркуш"],
    help="Великий — легко сканувати здалеку. Багато — економніше для друку.",
)
big = layout_mode.startswith("Один великий")
make = build_pdf_big if big else build_pdf

def dedup(seq):
    seen, out = [], set()
    result = []
    for x in seq:
        if x not in out:
            out.add(x)
            result.append(x)
    return result


tab_photo, tab_manual = st.tabs(["📷 Фото наклейок", "⌨️ Ввести код вручну"])

# ============================================================
# ВКЛАДКА 1 — масове завантаження фото
# ============================================================
with tab_photo:
    st.caption(
        "Можна фотографувати кілька наклейок одним кадром "
        "(напр. весь стелаж) — програма знайде всі коди на фото."
    )
    files = st.file_uploader(
        "Фото наклейок (можна багато одразу)",
        type=["jpg", "jpeg", "png"],
        accept_multiple_files=True,
    )

    if files and st.button("🚀 Згенерувати PDF", type="primary"):
        decoded = []     # (filename, text, type) — одна стрічка на КОЖЕН знайдений код
        failed = []      # filenames де жодного коду не знайдено

        progress = st.progress(0.0, text="Зчитування QR...")
        with tempfile.TemporaryDirectory() as tmp:
            for i, f in enumerate(files):
                path = os.path.join(tmp, f.name)
                with open(path, "wb") as out:
                    out.write(f.getbuffer())

                texts = decode_qr_multi(path)  # список, може бути 0, 1 чи кілька
                if texts:
                    for text in texts:
                        decoded.append((f.name, text, classify(text)))
                else:
                    failed.append(f.name)
                progress.progress((i + 1) / len(files),
                                  text=f"Зчитування QR... {i+1}/{len(files)}")

        progress.empty()

        # --- Підсумок ---
        total_codes = len(decoded)
        st.success(
            f"Розпізнано {total_codes} код(ів) з {len(files)} фото "
            f"({len(files) - len(failed)} фото дали результат)"
        )
        cells = [t for _, t, k in decoded if k == "cell"]
        pallets = [t for _, t, k in decoded if k == "pallet"]
        st.write(f"• Ячейки: **{len(cells)}**  • Піддони: **{len(pallets)}**")

        if failed:
            st.warning(
                f"Жодного коду не знайдено на {len(failed)} фото — перевір вручну "
                "(або введи код на вкладці «Ввести код вручну»):\n\n"
                + "\n".join(f"- {name}" for name in failed)
            )

        # --- Генерація PDF (один файл, усі коди разом) ---
        all_items = dedup([t for _, t, _ in decoded])
        if all_items:
            pdf_all, _ = make(all_items, page=page, footer=footer)
            st.download_button(f"⬇️ Завантажити PDF ({len(all_items)} наклейок)",
                               pdf_all, "qr_labels.pdf", "application/pdf")

# ============================================================
# ВКЛАДКА 2 — ручне введення коду
# ============================================================
with tab_manual:
    st.write(
        "Якщо фото не читається (зім'ята наклейка, погане світло) — "
        "просто впиши код вручну, як написано на наклейці."
    )
    manual_code = st.text_input(
        "Код ячейки/піддону", placeholder="Напр. D-16-02-06"
    ).strip()

    if manual_code:
        kind = classify(manual_code)
        kind_label = "ячейка" if kind == "cell" else "піддон"
        st.caption(f"Визначено як: **{kind_label}**")

        # Попередній перегляд QR одразу на екрані
        preview_png = make_qr_png(manual_code)
        st.image(preview_png, width=180, caption=manual_code)

        if st.button("🚀 Згенерувати PDF", type="primary", key="manual_btn"):
            pdf_one, _ = make([manual_code], page=page, footer=footer)
            st.download_button(
                f"⬇️ Завантажити PDF — {manual_code}",
                pdf_one, f"qr_{manual_code}.pdf", "application/pdf"
            )