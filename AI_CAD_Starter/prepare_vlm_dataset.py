"""Convert the VLM_Вопросы Excel sheet exported as CSV into a reviewed JSONL manifest.

This produces a data-preparation manifest, not a model-specific training file.
The model-specific VLM trainer must load image paths and build the appropriate
processor/conversation format for the selected architecture.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

IMAGE_COL = "Файл изображения (относительный путь)"
PROMPT_COL = "Задача/инструкция для модели"
ANSWER_COL = "Эталонный ответ (как должен ответить ИИ)"
STATUS_COL = "Статус проверки"
SPLIT_COL = "Выборка (Train/Validation/Test)"
ID_COL = "ID примера"
SOURCE_COL = "Источник истины (чертёж/спецификация/инженер)"
WHY_COL = "Почему этот ответ верный / комментарий"


def main() -> None:
    parser = argparse.ArgumentParser(description="Подготовка проверенного датасета VLM из CSV Excel")
    parser.add_argument("csv_file", help="CSV-экспорт листа VLM_Вопросы (UTF-8)")
    parser.add_argument("--images-root", default=".", help="Корень папки, относительно которого указаны пути к изображениям")
    parser.add_argument("--output-dir", default="dataset/export", help="Куда сохранить JSONL split-файлы")
    parser.add_argument("--approved-status", default="Утверждено", help="Статус проверки, допускающий строку в датасет")
    parser.add_argument("--allow-unreviewed", action="store_true", help="Включить неутверждённые записи (только для отладки)")
    args = parser.parse_args()

    csv_path = Path(args.csv_file).resolve()
    root = Path(args.images_root).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs = {
        "Train": (out_dir / "train_manifest.jsonl").open("w", encoding="utf-8"),
        "Validation": (out_dir / "validation_manifest.jsonl").open("w", encoding="utf-8"),
        "Test": (out_dir / "test_manifest.jsonl").open("w", encoding="utf-8"),
    }
    counts = {name: 0 for name in outputs}
    skipped = 0
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = [IMAGE_COL, PROMPT_COL, ANSWER_COL, STATUS_COL, SPLIT_COL]
            missing = [col for col in required if col not in (reader.fieldnames or [])]
            if missing:
                raise SystemExit("В CSV отсутствуют колонки: " + ", ".join(missing) +
                                 ". Экспортируйте именно лист VLM_Вопросы.")

            for row_no, row in enumerate(reader, start=2):
                sample_id = (row.get(ID_COL) or f"row-{row_no}").strip()
                status = (row.get(STATUS_COL) or "").strip()
                split = (row.get(SPLIT_COL) or "").strip().title()
                rel_image = (row.get(IMAGE_COL) or "").strip()
                prompt = (row.get(PROMPT_COL) or "").strip()
                answer = (row.get(ANSWER_COL) or "").strip()

                if not any((rel_image, prompt, answer)):
                    continue
                if not args.allow_unreviewed and status.casefold() != args.approved_status.casefold():
                    skipped += 1
                    continue
                if split not in outputs:
                    raise SystemExit(f"Строка {row_no}: неизвестный split '{split}'. Используйте Train/Validation/Test.")
                if not rel_image or not prompt or not answer:
                    skipped += 1
                    continue

                image_path = (root / rel_image).resolve()
                if not image_path.is_file():
                    raise SystemExit(f"Строка {row_no} ({sample_id}): не найден файл изображения: {image_path}")
                try:
                    image_rel = image_path.relative_to(root).as_posix()
                except ValueError:
                    raise SystemExit(f"Строка {row_no}: путь изображения выходит за пределы --images-root")

                record = {
                    "id": sample_id,
                    "image": image_rel,
                    "prompt": prompt,
                    "answer": answer,
                    "split": split,
                    "source_of_truth": (row.get(SOURCE_COL) or "").strip(),
                    "review_comment": (row.get(WHY_COL) or "").strip(),
                }
                outputs[split].write(json.dumps(record, ensure_ascii=False) + "\n")
                counts[split] += 1
    finally:
        for stream in outputs.values():
            stream.close()

    print("Готово. Созданы manifest-файлы (это ещё не обучение модели).")
    for split, count in counts.items():
        print(f"{split}: {count}")
    print(f"Пропущено/не утверждено: {skipped}")
    print("Следующий шаг: проверить JSONL и адаптировать manifest под формат выбранного VLM trainer.")


if __name__ == "__main__":
    main()
