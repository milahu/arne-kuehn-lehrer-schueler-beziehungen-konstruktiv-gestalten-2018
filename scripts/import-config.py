#!/usr/bin/env python3
"""Convert a trusted legacy Python config in a downstream checkout to TOML."""

import argparse
import ast
from datetime import date, datetime, time
import json
import os
import re
from pathlib import Path
import runpy
import sys
import tomllib
from types import ModuleType


# Options used by historical versions of 100-hocr2epub.py.
HOCR_OPTIONS = {
    "--canonical-url-base": "canonical_url_base",
    "--color-image-pages": "color_image_pages",
    "--image-format": "epub_image_format",
    "--text-format": "epub_text_format",
    "--images-directory-path": "epub_images_directory_path",
}
for field in (
    "title", "subtitle", "subject", "date", "edition", "extent", "author",
    "introducer", "contributor", "translator", "publisher", "language",
    "isbn", "cover-image", "description", "editor", "compiler",
):
    HOCR_OPTIONS[f"--doc-{field}"] = field.replace("-", "_")


def read_hocr_options(path, config):
    tree = ast.parse(path.read_bytes(), filename=str(path))
    options = {}

    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = statement.targets
            values = statement.value
        elif isinstance(statement, ast.AugAssign) and isinstance(statement.op, ast.Add):
            targets = [statement.target]
            values = statement.value
        else:
            continue
        if not any(
            isinstance(target, ast.Name) and target.id in {"args", "todo_args"}
            for target in targets
        ) or not isinstance(values, (ast.List, ast.Tuple)):
            continue

        entries = iter(values.elts)
        for flag in entries:
            if not isinstance(flag, ast.Constant) or not isinstance(flag.value, str):
                continue
            field = HOCR_OPTIONS.get(flag.value)
            if field is None:
                continue
            value = next(entries, None)
            if value is None:
                raise ValueError(f"{path}:{flag.lineno}: missing value for {flag.value}")
            if field in config:
                continue
            try:
                entry = ast.literal_eval(value)
            except ValueError as exc:
                raise ValueError(
                    f"{path}:{value.lineno}: set {field} in the Python config "
                    f"to import the computed value for {flag.value}"
                ) from exc
            options.setdefault(field, []).append(entry)

    return {
        field: values if len(values) > 1 and field in {
            "author", "editor", "compiler", "introducer", "contributor", "translator",
        } else values[-1]
        for field, values in options.items()
    }


def toml_value(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, os.PathLike):
        return toml_value(os.fspath(value))
    if isinstance(value, (tuple, list, range)):
        return "[" + ", ".join(map(toml_value, value)) + "]"
    if isinstance(value, dict):
        entries = (
            f"{toml_value(key)} = {toml_value(item)}"
            for key, item in value.items()
            if isinstance(key, str) and item is not None
        )
        if any(not isinstance(key, str) for key in value):
            raise TypeError("TOML table keys must be strings")
        return "{ " + ", ".join(entries) + " }"
    raise TypeError(f"unsupported TOML value {value!r} ({type(value).__name__})")


def preserve_templates(source, config):
    """Recover simple f-strings when they match the evaluated config value."""

    def escape(value):
        return re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", r"{{\1}}", value)

    def recover(node, value):
        if isinstance(node, ast.JoinedStr) and isinstance(value, str):
            template = []
            evaluated = []
            has_reference = False
            for part in node.values:
                if isinstance(part, ast.Constant):
                    template.append(escape(part.value))
                    evaluated.append(part.value)
                elif (
                    isinstance(part, ast.FormattedValue)
                    and isinstance(part.value, ast.Name)
                    and part.conversion == -1
                    and part.format_spec is None
                    and isinstance(config.get(part.value.id), (str, bool, int, float, date, time))
                ):
                    name = part.value.id
                    template.append("{" + name + "}")
                    evaluated.append(str(config[name]))
                    has_reference = True
                else:
                    return escape(value)
            if has_reference and "".join(evaluated) == value:
                return "".join(template)
        if isinstance(value, str):
            return escape(value)
        if isinstance(value, (list, tuple)):
            if isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) == len(value):
                return [recover(item, entry) for item, entry in zip(node.elts, value)]
            return [recover(None, entry) for entry in value]
        if isinstance(value, dict):
            nodes = {}
            if isinstance(node, ast.Dict):
                nodes = {
                    key.value: item for key, item in zip(node.keys, node.values)
                    if isinstance(key, ast.Constant)
                }
            return {key: recover(nodes.get(key), entry) for key, entry in value.items()}
        return value

    expressions = {}
    for statement in ast.parse(source.read_bytes(), filename=str(source)).body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    expressions[target.id] = statement.value
        elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            if statement.value is not None:
                expressions[statement.target.id] = statement.value
        elif isinstance(statement, ast.AugAssign) and isinstance(statement.target, ast.Name):
            expressions.pop(statement.target.id, None)

    return {
        name: recover(expressions.get(name), value)
        for name, value in config.items()
    }


def import_config(directory):
    source = next(
        (path for path in (Path("config.py"), Path("000-config.py")) if path.is_file()),
        None,
    )
    if source is None:
        raise FileNotFoundError(f"{directory} has no config.py or 000-config.py")

    # Run with the downstream checkout as cwd and allow its local imports.
    sys.path[:0] = [str(directory), str(directory / "src")]
    config = {
        name: value
        for name, value in runpy.run_path(str(source)).items()
        if not name.startswith("_")
        and value is not None
        and not isinstance(value, ModuleType)
        and not callable(value)
    }
    config = preserve_templates(source, config)
    if source.name == "000-config.py":
        # Later historical versions moved the script to bin/.
        for path in (Path("100-hocr2epub.py"), Path("bin/100-hocr2epub.py")):
            if path.is_file():
                config = read_hocr_options(path, config) | config
                break

    if "color_image_pages" in config:
        pages = config.pop("color_image_pages")
        if isinstance(pages, str):
            pages = [int(page) for page in pages.split(",") if page.strip()]
        config["color_pages"] = list(dict.fromkeys([*config.get("color_pages", []), *pages]))

    if "date" not in config and config.get("year"):
        year, month, day = (config.get(key) for key in ("year", "month", "day"))
        config["date"] = str(year)
        if month:
            config["date"] += f"-{int(month):02d}"
            if day:
                config["date"] += f"-{int(day):02d}"
    if "extent" not in config and config.get("pages"):
        config["extent"] = f"{config['pages']} pages"

    original = {
        field: config.pop(f"original_{field}")
        for field in ("language", "title", "subtitle", "date", "isbn", "goodreads", "store_url")
        if f"original_{field}" in config
    }
    if original:
        config["original"] = original | config.get("original", {})

    lines = []
    for key, value in config.items():
        try:
            lines.append(f"{key} = {toml_value(value)}")
        except TypeError as exc:
            raise ValueError(f"{source}: {key}: {exc}") from exc
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("-o", "--output", type=Path, default=Path("config.toml"),
                        help="output path relative to the checkout (default: config.toml)")
    args = parser.parse_args()
    directory = args.directory.resolve()
    try:
        os.chdir(directory)
        if args.output.exists():
            raise FileExistsError(f"{args.output} already exists. Choose another --output path.")
        contents = import_config(directory)
        tomllib.loads(contents)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(contents)
    except (OSError, ValueError, ImportError, SyntaxError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(f"Wrote {args.output.resolve()}")


if __name__ == "__main__":
    main()
