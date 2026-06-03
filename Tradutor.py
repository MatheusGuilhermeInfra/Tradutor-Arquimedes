#!/usr/bin/env python3
"""
Tradutor BC3/FIEBDC-3 para importacao no Arquimedes.

Traduz apenas campos textuais e preserva codigos, precos, quantidades e
decomposicoes. Usa cache JSON para permitir continuar traducoes grandes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Callable, Iterable


TEXT_RECORDS = {"C", "T", "L", "X"}
TEXT_RE = re.compile(r"[A-Za-zÀ-ÿ]")
MARKER_RE = re.compile(r"@@BC3_(\d+)@@\s*")
DEFAULT_ENCODING = "cp1252"
DEFAULT_SUFFIX = "_arquimedes_pt.bc3"
MAX_BATCH_CHARS = 4200


def detect_encoding(path: Path) -> str:
    sample = path.read_bytes()[:8192]
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            sample.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            pass
    return "latin-1"


def load_cache(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Cache invalido: {path}")

    return {str(key): str(value) for key, value in data.items()}


def save_cache(path: Path, cache: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def split_bc3_line(line: str) -> tuple[str, str]:
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    return line, ""


def text_fields(line: str) -> list[str]:
    body, _ = split_bc3_line(line)
    if len(body) < 2 or not body.startswith("~") or body[1] not in TEXT_RECORDS:
        return []

    parts = body.split("|")
    record = body[1]

    if record == "C" and len(parts) > 3:
        return [parts[3]]
    if record == "T" and len(parts) > 2:
        return [parts[2]]
    if record in {"L", "X"} and len(parts) > 2:
        return backslash_descriptions(parts[2])

    return []


def backslash_descriptions(value: str) -> list[str]:
    chunks = value.split("\\")
    if len(chunks) < 3:
        return [value]
    return [chunks[index] for index in range(1, len(chunks), 3)]


def collect_texts(source: Path, encoding: str) -> list[str]:
    unique: dict[str, None] = {}

    with source.open("r", encoding=encoding, errors="replace", newline="") as file:
        for line in file:
            for field in text_fields(line):
                text = field.strip()
                if text and TEXT_RE.search(text):
                    unique.setdefault(text, None)

    return list(unique)


def batches(items: list[str], max_chars: int = MAX_BATCH_CHARS) -> Iterable[list[str]]:
    batch: list[str] = []
    size = 0

    for item in items:
        item_size = len(item) + 24
        if batch and size + item_size > max_chars:
            yield batch
            batch = []
            size = 0
        batch.append(item)
        size += item_size

    if batch:
        yield batch


def parse_batch(text: str, expected: int) -> list[str] | None:
    parts = MARKER_RE.split(text)
    found: dict[int, str] = {}

    for index in range(1, len(parts) - 1, 2):
        found[int(parts[index])] = parts[index + 1].strip()

    if sorted(found) != list(range(expected)):
        return None

    return [found[index] for index in range(expected)]


def translate_with_google(texts: list[str], cache: dict[str, str], cache_path: Path) -> None:
    try:
        from deep_translator import GoogleTranslator  # type: ignore
    except ImportError as exc:
        raise SystemExit("Instale a dependencia: pip install deep-translator") from exc

    pending = [text for text in texts if text not in cache]
    if not pending:
        print(f"Cache completo: {len(cache)} textos.")
        return

    translator = GoogleTranslator(source="es", target="pt")
    work = list(batches(pending))
    print(f"Textos unicos: {len(texts)}")
    print(f"Textos pendentes: {len(pending)}")
    print(f"Lotes: {len(work)}")

    for number, batch in enumerate(work, start=1):
        payload = "\n".join(f"@@BC3_{i}@@\n{text}" for i, text in enumerate(batch))
        translated = parse_batch(translator.translate(payload), len(batch))

        if translated is None:
            translated = [translator.translate(text) for text in batch]

        cache.update(zip(batch, translated))

        if number % 10 == 0 or number == len(work):
            save_cache(cache_path, cache)
            print(f"Lotes concluidos: {number}/{len(work)}", flush=True)


def translate_backslash_value(value: str, translate: Callable[[str], str]) -> str:
    chunks = value.split("\\")
    if len(chunks) < 3:
        return translate(value)

    for index in range(1, len(chunks), 3):
        chunks[index] = translate(chunks[index])

    return "\\".join(chunks)


def translate_line(line: str, translate: Callable[[str], str]) -> str:
    body, newline = split_bc3_line(line)
    if len(body) < 2 or not body.startswith("~") or body[1] not in TEXT_RECORDS:
        return line

    parts = body.split("|")
    record = body[1]

    if record == "C" and len(parts) > 3:
        parts[3] = translate(parts[3])
    elif record == "T" and len(parts) > 2:
        parts[2] = translate(parts[2])
    elif record in {"L", "X"} and len(parts) > 2:
        parts[2] = translate_backslash_value(parts[2], translate)

    return "|".join(parts) + newline


def write_translated_file(
    source: Path,
    target: Path,
    input_encoding: str,
    output_encoding: str,
    cache: dict[str, str],
) -> tuple[int, int]:
    lines = records = 0

    def translate(text: str) -> str:
        clean = text.strip()
        if not clean:
            return text
        return text.replace(clean, cache.get(clean, clean), 1)

    with source.open("r", encoding=input_encoding, errors="replace", newline="") as src:
        with target.open("w", encoding=output_encoding, errors="replace", newline="") as dst:
            for line in src:
                lines += 1
                records += int(len(line) > 1 and line.startswith("~") and line[1] in TEXT_RECORDS)
                dst.write(translate_line(line, translate))

    return lines, records


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Traduz arquivos BC3/FIEBDC-3 mantendo compatibilidade com Arquimedes."
    )
    parser.add_argument("entrada", type=Path, help="Arquivo BC3/FIEBDC-3 original")
    parser.add_argument("-o", "--saida", type=Path, help="Arquivo BC3 traduzido")
    parser.add_argument("--cache", type=Path, help="Cache JSON das traducoes")
    parser.add_argument("--encoding-entrada", help="Encoding de leitura")
    parser.add_argument("--encoding-saida", default=DEFAULT_ENCODING, help="Encoding de gravacao")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = args.entrada.expanduser().resolve()

    if not source.exists():
        print(f"Arquivo nao encontrado: {source}", file=sys.stderr)
        return 1

    target = (args.saida or source.with_name(source.stem + DEFAULT_SUFFIX)).expanduser().resolve()
    cache_path = (args.cache or target.with_suffix(target.suffix + ".cache.json")).expanduser().resolve()
    input_encoding = args.encoding_entrada or detect_encoding(source)

    cache = load_cache(cache_path)
    texts = collect_texts(source, input_encoding)
    translate_with_google(texts, cache, cache_path)
    save_cache(cache_path, cache)

    lines, records = write_translated_file(
        source=source,
        target=target,
        input_encoding=input_encoding,
        output_encoding=args.encoding_saida,
        cache=cache,
    )

    print("Arquivo traduzido para importacao no Arquimedes.")
    print(f"Entrada: {source}")
    print(f"Saida:   {target}")
    print(f"Cache:   {cache_path}")
    print(f"Linhas processadas: {lines}")
    print(f"Registros textuais tratados: {records}")
    print(f"Encoding entrada: {input_encoding}")
    print(f"Encoding saida:   {args.encoding_saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
