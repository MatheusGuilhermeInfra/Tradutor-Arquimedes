#!/usr/bin/env python3
"""
Tradutor FIEBDC-3/BC3 para importacao no Arquimedes.

O programa preserva a estrutura do arquivo de composicoes, codigos, precos,
quantidades e relacionamentos, traduzindo somente campos textuais conhecidos.
Por padrao usa um glossario local espanhol -> portugues voltado a construcao.

Uso:
    python Tradutor/Tradutor.py "C:\\Users\\judoc\\Downloads\\BCEXTGREM_26_v0.txt"
    python Tradutor/Tradutor.py entrada.bc3 -o saida_arquimedes.bc3

Opcionalmente, se voce instalar deep-translator, pode usar:
    python Tradutor/Tradutor.py entrada.bc3 --engine google
"""

from __future__ import annotations

import argparse
import atexit
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Callable, Iterable


DEFAULT_OUTPUT_SUFFIX = "_arquimedes_pt.bc3"
TEXT_RECORDS = {"C", "T", "L", "X"}
GOOGLE_MAX_CHARS = 4200
GOOGLE_MARKER_RE = re.compile(r"@@BC3_(\d+)@@\s*")


PHRASES = [
    ("seguridad y salud", "seguranca e saude"),
    ("seguridad e salud", "seguranca e saude"),
    ("gestion ambiental", "gestao ambiental"),
    ("gestión ambiental", "gestao ambiental"),
    ("normas de aplicacion", "normas de aplicacao"),
    ("normas de aplicación", "normas de aplicacao"),
    ("condiciones previas", "condicoes previas"),
    ("condiciónes previas", "condicoes previas"),
    ("caracteristicas tecnicas", "caracteristicas tecnicas"),
    ("características técnicas", "caracteristicas tecnicas"),
    ("control de calidad", "controle de qualidade"),
    ("medios auxiliares", "meios auxiliares"),
    ("material auxiliar", "material auxiliar"),
    ("pequeno material", "pequeno material"),
    ("mano de obra", "mao de obra"),
    ("hormigon armado", "concreto armado"),
    ("hormigon en masa", "concreto simples"),
    ("hormigonera", "betoneira"),
    ("puesta en marcha", "colocacao em funcionamento"),
    ("amasado a mano", "amassado manualmente"),
    ("amasado manualmente", "amassado manualmente"),
    ("confeccionado con", "preparado com"),
    ("mortero de cemento", "argamassa de cimento"),
    ("mortero aislante", "argamassa isolante"),
    ("pasta de yeso", "pasta de gesso"),
    ("yeso negro", "gesso grosso"),
    ("agua de cal", "agua de cal"),
    ("lechada de cemento", "calda de cimento"),
    ("arcilla expandida", "argila expandida"),
    ("aridos de colores", "agregados coloridos"),
    ("granulometria", "granulometria"),
    ("encofrado", "forma"),
    ("forjados", "lajes"),
    ("sopandas metalicas", "vigas metalicas de escoramento"),
    ("sistema metalico", "sistema metalico"),
    ("alquiler", "aluguel"),
]


WORDS = {
    "abrazadera": "abracadeira",
    "accesorios": "acessorios",
    "acero": "aco",
    "aditivos": "aditivos",
    "agua": "agua",
    "aislante": "isolante",
    "aislamiento": "isolamento",
    "albanil": "pedreiro",
    "albanileria": "alvenaria",
    "andamio": "andaime",
    "aplicacion": "aplicacao",
    "apeo": "escoramento",
    "apoyo": "apoio",
    "arena": "areia",
    "arido": "agregado",
    "aridos": "agregados",
    "armadura": "armadura",
    "baldosa": "ladrilho",
    "banda": "faixa",
    "bano": "banheiro",
    "barra": "barra",
    "base": "base",
    "bloque": "bloco",
    "bomba": "bomba",
    "cable": "cabo",
    "cal": "cal",
    "calentamiento": "aquecimento",
    "capa": "camada",
    "carpinteria": "carpintaria",
    "cemento": "cimento",
    "cerramiento": "fechamento",
    "chapa": "chapa",
    "cimentacion": "fundacao",
    "cimentaciones": "fundacoes",
    "colocacion": "colocacao",
    "color": "cor",
    "colores": "cores",
    "compactacion": "compactacao",
    "composicion": "composicao",
    "con": "com",
    "conducto": "conduto",
    "control": "controle",
    "coste": "custo",
    "corte": "corte",
    "de": "de",
    "del": "do",
    "demolicion": "demolicao",
    "densidad": "densidade",
    "desmontaje": "desmontagem",
    "diametro": "diametro",
    "ejecucion": "execucao",
    "electricidad": "eletricidade",
    "elemento": "elemento",
    "emision": "emissao",
    "energetico": "energetico",
    "energetica": "energetica",
    "encuentro": "encontro",
    "equipo": "equipamento",
    "especificacion": "especificacao",
    "estructura": "estrutura",
    "excavacion": "escavacao",
    "fachada": "fachada",
    "fabrica": "alvenaria",
    "faceta": "faceta",
    "falso": "falso",
    "fijacion": "fixacao",
    "fontaneria": "hidraulica",
    "formado": "formado",
    "gestion": "gestao",
    "global": "global",
    "grava": "brita",
    "hormigon": "concreto",
    "impermeabilizacion": "impermeabilizacao",
    "instalacion": "instalacao",
    "junta": "junta",
    "la": "a",
    "las": "as",
    "ladrillo": "tijolo",
    "limpieza": "limpeza",
    "madera": "madeira",
    "mantenimiento": "manutencao",
    "manual": "manual",
    "manualmente": "manualmente",
    "maquinaria": "maquinaria",
    "masa": "massa",
    "material": "material",
    "medicion": "medicao",
    "metalico": "metalico",
    "metalica": "metalica",
    "metalicos": "metalicos",
    "metalicas": "metalicas",
    "mortero": "argamassa",
    "muro": "muro",
    "obra": "obra",
    "o": "ou",
    "panel": "painel",
    "pavimento": "pavimento",
    "pieza": "peca",
    "piezas": "pecas",
    "pintura": "pintura",
    "placa": "placa",
    "potencial": "potencial",
    "previas": "previas",
    "proyectar": "projetar",
    "prueba": "teste",
    "pruebas": "testes",
    "puerta": "porta",
    "recibido": "assentado",
    "red": "rede",
    "relleno": "aterro",
    "residuos": "residuos",
    "revestimiento": "revestimento",
    "seguridad": "seguranca",
    "seleccionados": "selecionados",
    "sin": "sem",
    "solera": "contrapiso",
    "suministro": "fornecimento",
    "techo": "teto",
    "tecnica": "tecnica",
    "tecnicas": "tecnicas",
    "texto": "texto",
    "tipo": "tipo",
    "total": "total",
    "tubo": "tubo",
    "unidad": "unidade",
    "varios": "varios",
    "ventana": "janela",
    "volumen": "volume",
    "y": "e",
    "yeso": "gesso",
}


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def keep_case(source: str, replacement: str) -> str:
    if source.isupper():
        return replacement.upper()
    if source[:1].isupper():
        return replacement.capitalize()
    return replacement


def glossary_translate(text: str) -> str:
    if not text or not re.search(r"[A-Za-zÀ-ÿ]", text):
        return text

    translated = text

    for src, dst in PHRASES:
        pattern = re.compile(re.escape(src), re.IGNORECASE)
        translated = pattern.sub(lambda m: keep_case(m.group(0), dst), translated)

    def replace_word(match: re.Match[str]) -> str:
        original = match.group(0)
        key = strip_accents(original).lower()
        replacement = WORDS.get(key)
        if replacement is None:
            return original
        return keep_case(original, replacement)

    return re.sub(r"\b[A-Za-zÀ-ÿ]+\b", replace_word, translated)


def google_translate_factory(cache_path: Path | None = None) -> Callable[[str], str]:
    try:
        from deep_translator import GoogleTranslator  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Para usar --engine google, instale primeiro: pip install deep-translator"
        ) from exc

    translator = GoogleTranslator(source="es", target="pt")
    cache: dict[str, str] = {}
    translated_now = 0

    if cache_path and cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as file:
            loaded = json.load(file)
            if isinstance(loaded, dict):
                cache.update({str(key): str(value) for key, value in loaded.items()})

    def save_cache() -> None:
        if not cache_path:
            return
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("w", encoding="utf-8") as file:
            json.dump(cache, file, ensure_ascii=False, indent=2)

    atexit.register(save_cache)

    def translate(text: str) -> str:
        nonlocal translated_now
        clean = text.strip()
        if not clean:
            return text
        if clean not in cache:
            try:
                cache[clean] = translator.translate(clean)
            except Exception as exc:
                print(f"Aviso: falha ao traduzir automaticamente, usando glossario: {exc}", file=sys.stderr)
                cache[clean] = glossary_translate(clean)
            translated_now += 1
            if translated_now % 50 == 0:
                print(f"Textos novos traduzidos nesta execucao: {translated_now}")
                save_cache()
        return text.replace(clean, cache[clean], 1)

    return translate


def detect_encoding(path: Path) -> str:
    sample = path.read_bytes()[:8192]
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            sample.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    return "latin-1"


def translate_pipe_fields(line: str, translate: Callable[[str], str]) -> str:
    newline = ""
    if line.endswith("\r\n"):
        line, newline = line[:-2], "\r\n"
    elif line.endswith("\n"):
        line, newline = line[:-1], "\n"

    if not line.startswith("~") or len(line) < 2:
        return line + newline

    record = line[1]
    if record not in TEXT_RECORDS:
        return line + newline

    parts = line.split("|")

    if record == "C" and len(parts) > 3:
        parts[3] = translate(parts[3])
    elif record == "T" and len(parts) > 2:
        parts[2] = translate(parts[2])
    elif record == "L" and len(parts) > 2:
        parts[2] = translate_backslash_descriptions(parts[2], translate)
    elif record == "X" and len(parts) > 2:
        parts[2] = translate_backslash_descriptions(parts[2], translate)

    return "|".join(parts) + newline


def translate_backslash_descriptions(value: str, translate: Callable[[str], str]) -> str:
    chunks = value.split("\\")
    if len(chunks) < 3:
        return translate(value)

    for index in range(1, len(chunks), 3):
        chunks[index] = translate(chunks[index])
    return "\\".join(chunks)


def extract_texts_from_line(line: str) -> list[str]:
    if not line.startswith("~") or len(line) < 2 or line[1] not in TEXT_RECORDS:
        return []

    parts = line.rstrip("\r\n").split("|")
    record = line[1]

    if record == "C" and len(parts) > 3:
        return [parts[3]]
    if record == "T" and len(parts) > 2:
        return [parts[2]]
    if record in {"L", "X"} and len(parts) > 2:
        chunks = parts[2].split("\\")
        if len(chunks) < 3:
            return [parts[2]]
        return [chunks[index] for index in range(1, len(chunks), 3)]

    return []


def collect_unique_texts(source: Path, input_encoding: str) -> list[str]:
    texts: dict[str, None] = {}
    with source.open("r", encoding=input_encoding, errors="replace", newline="") as file:
        for line in file:
            for text in extract_texts_from_line(line):
                clean = text.strip()
                if clean and re.search(r"[A-Za-zÀ-ÿ]", clean):
                    texts.setdefault(clean, None)
    return list(texts)


def load_cache(cache_path: Path) -> dict[str, str]:
    if not cache_path.exists():
        return {}
    with cache_path.open("r", encoding="utf-8") as file:
        loaded = json.load(file)
    if not isinstance(loaded, dict):
        return {}
    return {str(key): str(value) for key, value in loaded.items()}


def save_cache(cache_path: Path, cache: dict[str, str]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as file:
        json.dump(cache, file, ensure_ascii=False, indent=2)


def iter_google_batches(texts: list[str]) -> Iterable[list[str]]:
    batch: list[str] = []
    size = 0

    for text in texts:
        item_size = len(text) + 24
        if batch and size + item_size > GOOGLE_MAX_CHARS:
            yield batch
            batch = []
            size = 0
        batch.append(text)
        size += item_size

    if batch:
        yield batch


def parse_google_batch(translated: str, expected_count: int) -> list[str] | None:
    pieces = GOOGLE_MARKER_RE.split(translated)
    if len(pieces) < 3:
        return None

    result: dict[int, str] = {}
    index = 1
    while index + 1 < len(pieces):
        marker = int(pieces[index])
        result[marker] = pieces[index + 1].strip()
        index += 2

    if sorted(result) != list(range(expected_count)):
        return None

    return [result[index] for index in range(expected_count)]


def translate_missing_with_google(texts: list[str], cache: dict[str, str], cache_path: Path) -> None:
    from deep_translator import GoogleTranslator  # type: ignore

    missing = [text for text in texts if text not in cache]
    if not missing:
        print(f"Cache de traducao ja completo: {len(cache)} textos.")
        return

    translator = GoogleTranslator(source="es", target="pt")
    batches = list(iter_google_batches(missing))

    print(f"Textos unicos: {len(texts)}")
    print(f"Textos novos para traduzir: {len(missing)}")
    print(f"Lotes de traducao: {len(batches)}")

    for batch_index, batch in enumerate(batches, start=1):
        payload = "\n".join(
            f"@@BC3_{index}@@\n{text}" for index, text in enumerate(batch)
        )

        try:
            translated_payload = translator.translate(payload)
            translated_batch = parse_google_batch(translated_payload, len(batch))
            if translated_batch is None:
                raise ValueError("separadores do lote nao voltaram completos")
        except Exception as exc:
            print(f"Aviso: lote {batch_index} falhou ({exc}); usando glossario nele.", file=sys.stderr)
            translated_batch = [glossary_translate(text) for text in batch]

        for source_text, translated_text in zip(batch, translated_batch):
            cache[source_text] = translated_text

        if batch_index % 10 == 0 or batch_index == len(batches):
            save_cache(cache_path, cache)
            print(f"Lotes concluidos: {batch_index}/{len(batches)}")


def cached_translate_factory(cache: dict[str, str]) -> Callable[[str], str]:
    def translate(text: str) -> str:
        clean = text.strip()
        if not clean:
            return text
        translated = cache.get(clean, glossary_translate(clean))
        return text.replace(clean, translated, 1)

    return translate


def translate_file(
    source: Path,
    target: Path,
    input_encoding: str,
    output_encoding: str,
    translate: Callable[[str], str],
) -> tuple[int, int]:
    lines = 0
    translated_records = 0

    with source.open("r", encoding=input_encoding, errors="replace", newline="") as src:
        with target.open("w", encoding=output_encoding, errors="replace", newline="") as dst:
            for line in src:
                lines += 1
                if line.startswith("~") and len(line) > 1 and line[1] in TEXT_RECORDS:
                    translated_records += 1
                dst.write(translate_pipe_fields(line, translate))

    return lines, translated_records


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Traduz arquivos FIEBDC-3/BC3 mantendo compatibilidade com Arquimedes."
    )
    parser.add_argument("entrada", type=Path, help="Arquivo FIEBDC/BC3 de origem")
    parser.add_argument("-o", "--saida", type=Path, help="Arquivo gerado para importar no Arquimedes")
    parser.add_argument(
        "--engine",
        choices=("glossario", "google"),
        default="glossario",
        help="Motor de traducao. O glossario e local; google exige deep-translator e internet.",
    )
    parser.add_argument(
        "--encoding-entrada",
        help="Encoding da origem. Se omitido, tenta detectar entre utf-8, cp1252 e latin-1.",
    )
    parser.add_argument(
        "--encoding-saida",
        default="cp1252",
        help="Encoding da saida. cp1252/ANSI costuma ser o mais aceito pelo Arquimedes.",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        help="Cache JSON para traducoes automaticas. Permite parar e continuar depois.",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    source = args.entrada.expanduser().resolve()

    if not source.exists():
        print(f"Arquivo nao encontrado: {source}", file=sys.stderr)
        return 1

    target = args.saida
    if target is None:
        target = source.with_name(source.stem + DEFAULT_OUTPUT_SUFFIX)
    target = target.expanduser().resolve()

    input_encoding = args.encoding_entrada or detect_encoding(source)
    cache_path = args.cache
    if args.engine == "google" and cache_path is None:
        cache_path = target.with_suffix(target.suffix + ".cache.json")

    if args.engine == "google":
        assert cache_path is not None
        try:
            cache = load_cache(cache_path)
            texts = collect_unique_texts(source, input_encoding)
            translate_missing_with_google(texts, cache, cache_path)
            save_cache(cache_path, cache)
            translate = cached_translate_factory(cache)
        except ImportError as exc:
            raise SystemExit(
                "Para usar --engine google, instale primeiro: pip install deep-translator"
            ) from exc
    else:
        translate = glossary_translate

    lines, translated_records = translate_file(
        source=source,
        target=target,
        input_encoding=input_encoding,
        output_encoding=args.encoding_saida,
        translate=translate,
    )

    print("Arquivo traduzido para importacao no Arquimedes.")
    print(f"Entrada: {source}")
    print(f"Saida:   {target}")
    print(f"Linhas processadas: {lines}")
    print(f"Registros textuais tratados: {translated_records}")
    print(f"Encoding entrada: {input_encoding}")
    print(f"Encoding saida:   {args.encoding_saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
