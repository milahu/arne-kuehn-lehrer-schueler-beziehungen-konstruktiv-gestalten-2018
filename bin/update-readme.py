#!/usr/bin/env python3

"""Update the marked sections of readme.md in the current book directory."""

import os
import re
import sys
from pathlib import Path

# also import files from parent dir
sys.path.insert(0, f"{os.path.dirname(os.path.dirname(__file__))}/src")

# prefer to import files from workdir
sys.path.insert(0, f"{os.getcwd()}/src")

from epub_fxl_scanner.shared import (
    load_config,
    filename_of_page,
)


SECTION = re.compile(
    r"^(?P<opening><!-- <(?P<tag>[\w-]+)> -->)(?P<newline>\r?\n)"
    r"(?P<body>.*?)"
    r"^(?P<closing><!-- </(?P=tag)> -->)(?=\r?$)",
    re.MULTILINE | re.DOTALL,
)

LANGUAGE_NAMES = {
    "de": "Deutsch",
    "en": "English",
}

# translate field labels from english to ...
field_label_map_by_language = {
    # german
    "de": {
        "Editor": "Herausgeber",
        "Compiler": "Zusammensteller",
        "Author": "Autor",
        "Introducer": "Vorwort",
        "Translator": "Übersetzer",
        "Contributor": "Mitarbeiter",
        "Publisher": "Verlag",
        "Published": "Veröffentlicht",
        "Edition": "Auflage",
        "Language": "Sprache",
        "Extent": "Umfang",
        "Pages": "Seiten",
    },
}


def isbn_fields(value):
    if not value:
        return ()

    isbn = re.sub(r"[\s-]", "", str(value)).upper()
    if type(value) is int and 0 < value < 10**10:
        isbn = isbn.zfill(10)

    if re.fullmatch(r"[0-9]{9}[0-9X]", isbn):
        body = isbn[:9]
        original_field = ("ISBN-10", isbn)
    elif re.fullmatch(r"[0-9]{13}", isbn):
        original_field = ("ISBN-13", isbn)
        if not isbn.startswith("978"):
            return (original_field,)
        body = isbn[3:12]
    else:
        return ()

    checksum10 = -sum(weight * int(digit) for weight, digit in zip(range(10, 1, -1), body)) % 11
    isbn10 = body + ("X" if checksum10 == 10 else str(checksum10))

    body13 = "978" + body
    checksum13 = -sum(weight * int(digit) for weight, digit in zip((1, 3) * 6, body13)) % 10
    isbn13 = body13 + str(checksum13)

    fields = (("ISBN-10", isbn10), ("ISBN-13", isbn13))
    return fields if original_field in fields else (original_field,)


def extent_field(value):
    if value is not None and (match := re.fullmatch(r"([0-9]+) pages", value)):
        value = match.group(1)
        return ("Pages", value)
    return ("Extent", value)


def goodreads_fields(value):
    # TODO handle multiple values = list of book IDs
    if value:
        value = f"[{value}](https://www.goodreads.com/book/show/{value})"
    return [("Goodreads", value)]


def metadata_fields(config, key, label=None):
    if not label:
        # example: key="author" -> label="Author"
        label = key.capitalize()
    values = getattr(config, key, None)
    if not values:
        return [(label, values)]
    if not isinstance(values, list):
        values = [values]
    def render_value(value):
        if not isinstance(value, dict):
            return value
        result = value["name"]
        if url := value.get("url"):
            result = f"[{result}]({url})"
        return result
    values = list(map(render_value, values))
    return [(label, values)]


def readme_sections(config):
    title = config.title
    date = str(config.date or "")
    year = date.split("-", 1)[0]
    book_name = title or ""
    title_subtitle = book_name
    def render_authors(authors):
        if not authors:
            return
        if isinstance(authors, str):
            return authors
        assert isinstance(authors, list)
        def render_author(author):
            if isinstance(author, str):
                return author
            assert isinstance(author, dict)
            return author["name"]
        authors = ", ".join(map(render_author, authors))
        return authors
    if title:
        if config.subtitle:
            if not book_name.endswith((".", ":", "?", "!")):
                book_name += ":"
            book_name += " " + config.subtitle
        title_subtitle = book_name
        if config.editor:
            book_name = f"{render_authors(config.editor)} - {book_name}"
        elif config.author:
            book_name = f"{render_authors(config.author)} - {book_name}"
        if year:
            book_name = f"{book_name} ({year})"

    description = []
    if title:
        description.append(title_subtitle)
    if config.description:
        description.append(config.description.strip("\r\n"))

    language = config.language
    fields = (
        *metadata_fields(config, "editor"),
        *metadata_fields(config, "compiler"),
        *metadata_fields(config, "author"),
        *metadata_fields(config, "introducer"),
        *metadata_fields(config, "translator"),
        *metadata_fields(config, "contributor"),
        *metadata_fields(config, "publisher"),
        ("Published", date),
        ("Edition", config.edition),
        ("Language", LANGUAGE_NAMES.get(language, language)),
        extent_field(config.extent),
        *isbn_fields(config.isbn),
        *goodreads_fields(config.goodreads),
        # TODO render: original_language, original_title, original_subtitle, original_date, original_isbn, ...
    )
    translate_label = lambda x: x
    if language in field_label_map_by_language:
        # translate field labels to config.language
        label_map = field_label_map_by_language[language]
        def translate_label(label, label_map=label_map):
            "translate label"
            return label_map.get(label, label)
    def render_value(value):
        if isinstance(value, list) and len(value) == 1:
            value = value[0]
        if isinstance(value, list):
            return "\n  " + ",\n  ".join(value)
        return f" {value}"
    metadata = [f"- {translate_label(label)}:{render_value(value)}" for label, value in fields if value]
    if metadata:
        description.append("\n".join(metadata))

    sections = {}
    if book_name:
        sections["h1-author-title-year"] = f"# {book_name}"
    if description:
        sections["description"] = "\n\n".join(description)
    if config.store_url:
        sections["store-url"] = config.store_url
    cover = config.cover_image or config.front_cover_page
    if isinstance(cover, int) and cover:
        # resolve cover page number to cover image path
        page_num = cover
        cover = os.path.join(
            config.epub_images_directory_path,
            filename_of_page(page_num, config, extension=f".{config.epub_image_format}")
        )
    if isinstance(cover, (str, Path)) and cover:
        # TODO when do we need angle brackets "<...>" around "{cover}"
        # sections["cover-image"] = f"![{book_name}](<{cover}>)"
        sections["cover-image"] = f"![{book_name}]({cover})"
    if config.git_repo_mirror_urls is not None:
        sections["mirrors-list"] = "\n".join(
            f"- {url}" for url in config.git_repo_mirror_urls
        )
    return sections


def main():
    sections = readme_sections(load_config())
    readme = Path("readme.md")
    original = readme.read_bytes().decode("utf-8")

    def replace_section(match):
        body = sections.get(match["tag"])
        if body is None:
            return match[0]
        newline = match["newline"]
        body = body.replace("\r\n", "\n").replace("\n", newline)
        return newline.join((match["opening"], "", body, "", match["closing"]))

    updated = SECTION.sub(replace_section, original)
    if updated != original:
        readme.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()
