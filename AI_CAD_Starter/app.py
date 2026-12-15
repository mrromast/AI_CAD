from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path

import streamlit as st
import ollama

from dxf_extract import extract_dxf

st.set_page_config(page_title="Локальный ИИ-помощник проектировщика", page_icon="📐", layout="wide")
st.title("Локальный ИИ-помощник проектировщика")
st.caption("MVP для проверки локального Ollama, извлечения DXF и визуального анализа. Файлы обрабатываются на этом компьютере.")

with st.sidebar:
    st.header("Настройки")
    model = st.text_input("Имя локальной модели Ollama", value=os.getenv("OLLAMA_MODEL", "qwen3.5:9b"))
    st.write("API: http://127.0.0.1:11434")
    st.info("Не используйте теги :cloud. Для локального режима отключите облачные функции Ollama в server.json.")

task = st.selectbox(
    "Что выполнить?",
    [
        "Извлечь данные из DXF",
        "Прочитать фрагмент чертежа по изображению",
        "Нормализовать CAD-подписи",
    ],
)

if task == "Извлечь данные из DXF":
    st.subheader("Загрузка DXF")
    uploaded = st.file_uploader("Выберите копию DXF (не DWG)", type=["dxf"])
    if uploaded is not None:
        with tempfile.TemporaryDirectory() as tmp:
            dxf_path = Path(tmp) / uploaded.name
            dxf_path.write_bytes(uploaded.getvalue())
            try:
                data = extract_dxf(dxf_path)
                st.success(f"Извлечено объектов: {data['entity_count']}; слоёв: {len(data['layers'])}")
                col1, col2, col3 = st.columns(3)
                col1.metric("Всего объектов", data["entity_count"])
                col2.metric("Слоёв", len(data["layers"]))
                col3.metric("Текстовых объектов", sum(1 for e in data["entities"] if e.get("text")))
                with st.expander("Список слоёв", expanded=False):
                    st.dataframe(data["layers"], use_container_width=True)
                text_rows = [e for e in data["entities"] if e.get("text")]
                st.write("Текстовые объекты")
                st.dataframe(text_rows, use_container_width=True)
                st.download_button(
                    "Скачать результат извлечения JSON",
                    data=json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                    file_name=f"{Path(uploaded.name).stem}_extracted.json",
                    mime="application/json",
                )
                st.warning("Это MVP: проверьте, что парсер захватил блоки, атрибуты, подписи на листах и специальные CAD-объекты именно в вашем DXF.")
            except Exception as exc:
                st.error(f"Не удалось прочитать DXF: {exc}")
                st.info("Попробуйте сохранить копию чертежа из AutoCAD в DXF 2018. Исходный DWG не перезаписывайте.")

elif task == "Прочитать фрагмент чертежа по изображению":
    st.subheader("Визуальное распознавание")
    image_file = st.file_uploader("Загрузите PNG/JPG фрагмент чертежа", type=["png", "jpg", "jpeg"])
    prompt = st.text_area(
        "Инструкция модели",
        value=(
            "Ты помощник инженера-проектировщика. Внимательно прочитай только видимые данные на фрагменте. "
            "Не додумывай отсутствующие значения. Для каждой найденной подписи укажи буквальное чтение, "
            "тип объекта, возможные диаметр/материал/длину/отметку и уверенность. Если нельзя установить связь "
            "подписи с трассой, прямо напиши «не удалось однозначно связать». Ответь структурированно на русском языке."
        ),
        height=160,
    )
    if image_file is not None:
        st.image(image_file, caption=image_file.name, use_container_width=True)
        if st.button("Проанализировать локальной моделью", type="primary"):
            try:
                result = ollama.chat(
                    model=model,
                    messages=[{
                        "role": "user",
                        "content": prompt,
                        "images": [image_file.getvalue()],
                    }],
                    options={"temperature": 0},
                )
                st.subheader("Ответ модели")
                st.write(result.message.content)
                st.download_button(
                    "Скачать ответ TXT",
                    data=result.message.content.encode("utf-8"),
                    file_name="vision_result.txt",
                    mime="text/plain",
                )
            except Exception as exc:
                st.error(f"Вызов Ollama не выполнен: {exc}")
                st.info("Проверьте, что Ollama запущена, модель скачана командой `ollama pull`, а имя модели в боковой панели совпадает с `ollama list`.")

else:
    st.subheader("Нормализация подписей")
    raw = st.text_area(
        "Вставьте строки, извлечённые из DXF",
        value="Ф225 пэ L=48,2\nф225 ПЭ100 SDR17\nФ355 футляр L=4,0\n50.94вин",
        height=180,
    )
    prompt = (
        "Ты нормализуешь подписи инженерных чертежей. Не исправляй неоднозначные значения без основания. "
        "Для каждой строки сохрани original_text и предложи canonical_text, object_type, network, diameter_mm, "
        "material, length_m, elevation_m, notes, confidence. Если данных нет — null; если неоднозначно — объясни.\n\n"
        "Строки:\n" + raw
    )
    if st.button("Нормализовать локальной моделью", type="primary"):
        try:
            result = ollama.chat(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": 0},
            )
            st.write(result.message.content)
        except Exception as exc:
            st.error(f"Вызов Ollama не выполнен: {exc}")

st.divider()
st.caption("Важно: MVP не выполняет инженерное согласование, не подтверждает соответствие нормам и не формирует утверждённую спецификацию. Любой результат проверяет инженер.")
