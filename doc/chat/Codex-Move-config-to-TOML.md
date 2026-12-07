# Move config to TOML

> move the repo config from config.py to config.toml
>
> for downstream forks of this repo, add a migration script "scripts/import-config.py" to import the new config.toml from an old config.py (or from an even older 000-config.py and 100-hocr2epub.py)
>
> you can find an example of the old config files (000-config.py and 100-hocr2epub.py) in the git history of this repo
>
> also update the config parser "load_config" in src/epub_fxl_scanner/shared.py
>
> most of the config stores book metadata, so the item names should be same (or at least similar) to the "Dublin Core" metadata schema item names, because one use case of this metadata is the declaration of the book metadata in the resulting EPUB's OEBPS/content.opf file (and in the resulting OEBPS/fulltext.xhtml file)
>
> for now, i want to keep all the config values in the main config namespace like config.author, config.title, ...
>
> (so for now, i do NOT want to move the book metadata to a subsection like config.metadata.title, etc)
>
> some examples of complex values in config.py:
>
> multiple authors:
> ```ini
> author = [
>   {"name": "Author 1", "url": "https://a1.org/"},
>   {"name": "Author 2", "url": "https://a2.org/"},
> ]
> ```
>
> original book:
> ```makefile
> original = {
>   "language": "en",
>   "title": "Some Title",
>   "subtitle": "Some Subtitle",
>   "date": 2020,
>   "isbn": 12345,
>   "goodreads": 12345,
>   "store_url": "https://www.amazon.com/dp/12345",
> }
> ```
>
> as before, the load_config function should return a SimpleNamespace (not a dict),
>
> so all the existing code with read access to the config object stays the same (config.title, etc)

<details><summary>4 previous messages</summary>

> I’ll inspect how the repo loads and uses config, then check the historical files so the importer handles both legacy layouts.
>
> <details><summary>Ran 6 commands</summary>
>
> - Ran `git status --short; rg --files -g '*config*' -g 'AGENTS.md' -g '*toml' -g 'README*'; rg -n 'load_config|config\.py|config\.[a-z_]+ ' src scripts README*; git log --all --oneline -- '**/000-config.py' '**/100-hocr2epub.py' 000-config.py 100-hocr2epub.py`
> - Ran `ls -a; git ls-files | xargs -d '\n' rg -l 'config\.py|000-config\.py' ; sed -n '1,115p;390,435p' src/epub_fxl_scanner/shared.py; cat config.py; git show afc1a08^:bin/100-hocr2epub.py`
> - Ran `find .. -maxdepth 2 -name AGENTS.md; ls scripts; cat shell.nix; sed -n '1,250p' bin/100-hocr2epub.py; rg -n 'config\.py|load_config\([^)]|canonical_url_base|git_repo_mirror_urls|original_' bin scripts readme.md src --glob '*.py' --glob '*.md'; git show afc1a08:bin/000-config.py | tail -100; git show 1ad5ae5^:bin/000-config.py | head -25`
> - Ran `git show afc1a08:000-config.py | tail -110; git show 1ad5ae5 --stat; git show c5aab02:100-hocr2epub.py | tail -140; sed -n '910,1050p' src/epub_fxl_scanner/shared.py; rg -n 'crop_size|crop_odd_box|pil_image_save_kwargs|git_repo_onion_hosts|config_path' bin scripts; python3 -c 'import cv2; print(cv2.__version__)'; head -85 readme.md`
> - Ran `git show f76191d:100-hocr2epub.py | tail -115; git show afc1a08^:000-config.py | head -65; sed -n '110,164p;305,385p' src/epub_fxl_scanner/shared.py; cat scripts/git-remote-add.py; rg -n 'importlib|types\.' src/epub_fxl_scanner/shared.py; git ls-files 'trash/*level2*'`
> - Ran `git show 1ad5ae5^:000-config.py | tail -65; git show afc1a08:bin/100-hocr2epub.py | sed -n '70,155p'; git show f76191d:000-config.py | tail -50; rg -n 'config\.(book_(width|height|depth)_mm|unbinded_page_width_(front|back)|crop_x|crop_size)' --glob '*.py' bin src; ls -l scripts/*.py`
>
> </details>
>
> The historical EPUB scripts put metadata in `args` and `todo_args`. The importer can read those lists without running the EPUB build, while evaluating trusted Python config files to resolve their computed values.
>
> <details><summary>Ran 7 commands</summary>
>
> - Ran `cat > scripts/import-config.py <<'PY'
> #!/usr/bin/env python3
> """Convert a trusted legacy Python config in a downstream checkout to TOML."""
>
> import argparse
> import ast
> from datetime import date, datetime, time
> import json
> import os
> from pathlib import Path
> import runpy
> import sys
> import tomllib
> from types import ModuleType
>
>
> # Options used by historical versions of 100-hocr2epub.py.
> HOCR_OPTIONS = {
>     "--canonical-url-base": "canonical_url_base",
>     "--color-image-pages": "color_pages",
>     "--image-format": "epub_image_format",
>     "--text-format": "epub_text_format",
>     "--images-directory-path": "epub_images_directory_path",
> }
> for field in (
>     "title", "subtitle", "subject", "date", "edition", "extent", "author",
>     "introducer", "contributor", "translator", "publisher", "language",
>     "isbn", "cover-image", "description", "editor", "compiler",
> ):
>     HOCR_OPTIONS[f"--doc-{field}"] = field.replace("-", "_")
>
>
> def read_hocr_options(path, config):
>     tree = ast.parse(path.read_bytes(), filename=str(path))
>     options = {}
>
>     for statement in tree.body:
>         if isinstance(statement, ast.Assign):
>             targets = statement.targets
>             values = statement.value
>         elif isinstance(statement, ast.AugAssign) and isinstance(statement.op, ast.Add):
>             targets = [statement.target]
>             values = statement.value
>         else:
>             continue
>         if not any(
>             isinstance(target, ast.Name) and target.id in {"args", "todo_args"}
>             for target in targets
>         ) or not isinstance(values, (ast.List, ast.Tuple)):
>             continue
>
>         for flag, value in zip(values.elts, values.elts[1:]):
>             if not isinstance(flag, ast.Constant) or not isinstance(flag.value, str):
>                 continue
>             field = HOCR_OPTIONS.get(flag.value)
>             if field is None or field in config:
>                 continue
>             try:
>                 entry = ast.literal_eval(value)
>             except ValueError as exc:
>                 raise ValueError(
>                     f"{path}:{value.lineno}: set {field} in the Python config "
>                     f"to import the computed value for {flag.value}"
>                 ) from exc
>             options.setdefault(field, []).append(entry)
>
>     return {
>         field: values if len(values) > 1 and field in {
>             "author", "editor", "compiler", "introducer", "contributor", "translator",
>         } else values[-1]
>         for field, values in options.items()
>     }
>
>
> def toml_value(value):
>     if isinstance(value, str):
>         return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")
>     if isinstance(value, bool):
>         return str(value).lower()
>     if isinstance(value, (int, float)):
>         return str(value)
>     if isinstance(value, (datetime, date, time)):
>         return value.isoformat()
>     if isinstance(value, os.PathLike):
>         return toml_value(os.fspath(value))
>     if isinstance(value, (tuple, list, range)):
>         return "[" + ", ".join(map(toml_value, value)) + "]"
>     if isinstance(value, dict):
>         entries = (
>             f"{toml_value(key)} = {toml_value(item)}"
>             for key, item in value.items()
>             if isinstance(key, str) and item is not None
>         )
>         if any(not isinstance(key, str) for key in value):
>             raise TypeError("TOML table keys must be strings")
>         return "{ " + ", ".join(entries) + " }"
>     raise TypeError(f"unsupported TOML value {value!r} ({type(value).__name__})")
>
>
> def import_config(directory):
>     source = next(
>         (path for path in (Path("config.py"), Path("000-config.py")) if path.is_file()),
>         None,
>     )
>     if source is None:
>         raise FileNotFoundError(f"{directory} has no config.py or 000-config.py")
>
>     # Run with the downstream checkout as cwd and allow its local imports.
>     sys.path[:0] = [str(directory), str(directory / "src")]
>     config = {
>         name: value
>         for name, value in runpy.run_path(str(source)).items()
>         if not name.startswith("_")
>         and value is not None
>         and not isinstance(value, ModuleType)
>         and not callable(value)
>     }
>     if source.name == "000-config.py":
>         # Later historical versions moved the script to bin/.
>         for path in (Path("100-hocr2epub.py"), Path("bin/100-hocr2epub.py")):
>             if path.is_file():
>                 config = read_hocr_options(path, config) | config
>                 break
>
>     if "color_image_pages" in config:
>         config.setdefault("color_pages", config.pop("color_image_pages"))
>     if isinstance(config.get("color_pages"), str):
>         config["color_pages"] = [
>             int(page) for page in config["color_pages"].split(",") if page.strip()
>         ]
>
>     if "date" not in config and config.get("year"):
>         year, month, day = (config.get(key) for key in ("year", "month", "day"))
>         config["date"] = str(year)
>         if month:
>             config["date"] += f"-{int(month):02d}"
>             if day:
>                 config["date"] += f"-{int(day):02d}"
>     if "extent" not in config and config.get("pages"):
>         config["extent"] = f"{config['pages']} pages"
>
>     original = {
>         field: config.pop(f"original_{field}")
>         for field in ("language", "title", "subtitle", "date", "isbn", "goodreads", "store_url")
>         if f"original_{field}" in config
>     }
>     if original:
>         config["original"] = original | config.get("original", {})
>
>     lines = []
>     for key, value in config.items():
>         try:
>             lines.append(f"{key} = {toml_value(value)}")
>         except TypeError as exc:
>             raise ValueError(f"{source}: {key}: {exc}") from exc
>     return "\n".join(lines) + "\n"
>
>
> def main():
>     parser = argparse.ArgumentParser(description=__doc__)
>     parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
>     parser.add_argument("-o", "--output", type=Path, default=Path("config.toml"),
>                         help="output path relative to the checkout (default: config.toml)")
>     args = parser.parse_args()
>     directory = args.directory.resolve()
>     try:
>         os.chdir(directory)
>         if args.output.exists():
>             raise FileExistsError(f"{args.output} already exists. Choose another --output path.")
>         contents = import_config(directory)
>         tomllib.loads(contents)
>         with args.output.open("x", encoding="utf-8") as file:
>             file.write(contents)
>     except (OSError, ValueError, ImportError) as exc:
>         parser.exit(1, f"{parser.prog}: {exc}\n")
>     print(f"Wrote {args.output.resolve()}")
>
>
> if __name__ == "__main__":
>     main()
> PY
> chmod +x scripts/import-config.py
> python3 - <<'PY'
> from pathlib import Path
> p = Path('src/epub_fxl_scanner/shared.py')
> s = p.read_text().replace('import importlib.util','import runpy\nimport tomllib').replace('import types','from types import ModuleType').replace('config_path = Path("config.py")\n\nnew_config_path = Path("config.py")','config_path = Path("config.toml")')
> s = s.replace('    "title",','    "title",\n    "subject",',1)
> s = s.replace('    "original_language",\n    "original_title",\n    "original_subtitle",\n    "original_date",\n    "original_isbn",','    "original",')
> s = s.replace('def _set_book_metadata_defaults(config):','''def _set_book_metadata_defaults(config):
>     original = getattr(config, "original", None) or {}
>     for field in ("language", "title", "subtitle", "date", "isbn", "goodreads", "store_url"):
>         attr = f"original_{field}"
>         if not hasattr(config, attr):
>             setattr(config, attr, original.get(field))
> ''')
> start = s.index('def load_config(')
> end = s.index('    # allow appending some pages', start)
> s = s[:start] + '''def load_config(config_path=config_path, base_config=None):
>     """Load a TOML file and compute the settings used by the scanner."""
>     config_path = Path(config_path)
>     if debug_load_config:
>         print(f"loading config: {config_path}")
>
>     if config_path == Path("config.toml") and not config_path.exists():
>         # Retain support for the original measurement files.
>         config = None
>         if old_config_path_030_txt.exists():
>             config = load_bash_config(old_config_path_030_txt)
>         if old_config_path_050_py.exists():
>             base_config = config
>             values = {
>                 name: value
>                 for name, value in runpy.run_path(str(old_config_path_050_py)).items()
>                 if not name.startswith("_") and not isinstance(value, ModuleType)
>             }
>         elif old_config_path_050_txt.exists() or config is not None:
>             if old_config_path_050_txt.exists():
>                 config = load_bash_config(old_config_path_050_txt, base_config=config)
>             _set_book_metadata_defaults(config)
>             return config
>         elif Path("config.py").exists() or Path("000-config.py").exists():
>             raise FileNotFoundError("Run scripts/import-config.py to create config.toml.")
>         else:
>             raise FileNotFoundError(config_path)
>     else:
>         with config_path.open("rb") as file:
>             values = tomllib.load(file)
>
>     config = base_config if base_config is not None else SimpleNamespace()
>     for key, value in values.items():
>         if debug_load_config:
>             print(f"setting config: {key}={value!r}")
>         setattr(config, key, value)
>
> ''' + s[end:]
> i = s.index('    if not hasattr(config, "cover_pages"):')
> s = s[:i] + '''    for name, value in (
>         ("front_cover_page", config.num_pages + 1),
>         ("back_cover_page", config.num_pages + 2),
>         ("front_flap_page", 0),
>         ("back_flap_page", 0),
>         ("extra_cover_pages", []),
>     ):
>         vars(config).setdefault(name, value)
>     vars(config).setdefault("spine_cover_page", config.back_cover_page)
>
> ''' + s[i:]
> p.write_text(s)
> for name in ['scripts/git-remote-add.py', 'bin/0630-remove-blue-ink.py']:
>     p = Path(name)
>     p.write_text(p.read_text().replace('000-config.py', 'config.toml').replace('"config.py', '"config.toml').replace('in config.py.', 'in config.toml.'))
> PY
> sed -i '/# TODO? move these config items to 000-config.py/d' bin/100-hocr2epub.py`
> - Ran `sed -n '220,309p' src/epub_fxl_scanner/shared.py; git show afc1a08^:000-config.py | rg '^\w+ ?='; git show f76191d:000-config.py | rg '^\w+ ?='; rg -n 'config\.py|000-config\.py' --glob '*.sh' --glob '*.md' --glob '!doc/**' --glob '!fixme.1/**'`
> - Ran ````cat > config.toml <<'TOML'
> # Book metadata. Uncomment the fields that apply.
> # title = ""
> # subtitle = ""
> # author = ""
> # author = [
> #     { name = "Author 1", url = "https://a1.org/" },
> #     { name = "Author 2", url = "https://a2.org/" },
> # ]
> # editor = ""
> # compiler = ""
> # introducer = ""
> # translator = ""
> # contributor = ""
> # subject = ""
> # publisher = { name = "", url = "" }
> # publisher_url = ""
> # date = 2025
> # edition = 1
> # extent = "123 pages"
> # language = "en"
> # isbn = "" # Use a string to preserve leading zeroes.
> # asin = ""
> # doi = ""
> # goodreads = 0
> # store_url = ""
> # cover_image = "075-level/001.tiff"
> # description = """
> # Book description.
> # """
>
> # Cover pages default to num_pages + 1 and num_pages + 2.
> num_pages = 0
> # front_cover_page = 1
> # back_cover_page = 2
> # The spine defaults to the back cover page.
> # spine_cover_page = 2
> spine_width_px = 0
> front_flap_page = 0
> back_flap_page = 0
> extra_cover_pages = []
> color_pages = []
> # image_pages defaults to color_pages, including the covers.
>
> # Physical dimensions before unbinding.
> page_width_mm = 0
> page_height_mm = 0
> pages_block_depth_mm = 0
> # Override the default softcover allowances if needed.
> # book_width_mm = 0.5
> # book_height_mm = 0
> # book_depth_mm = 0.6
> # Unbinding removes 5 mm by default. Override individual widths when measured.
> # unbinded_page_width_mm = -5
> # unbinded_page_width_front_top_mm = -5
> # unbinded_page_width_front_bottom_mm = -5
> # unbinded_page_width_back_top_mm = -5
> # unbinded_page_width_back_bottom_mm = -5
>
> # Text block height runs from the first ascender line to the last baseline.
> text_block_width_mm = 0
> text_block_height_mm = 0
>
> # Scanner limits and the physical edge fed into the scanner first.
> max_scan_width_mm = 215.88
> max_scan_height_mm = 355.567
> scan_top_edge = "inside"
> outside_edge_detection_min_margin_mm = 2.0
> scan_margin_mm = 10
> scan_resolution = 600
> scan_format = "tiff"
> scan_mode = "True Gray"
> scan_source = "Automatic Document Feeder(left aligned,Duplex)"
>
> # OpenCV TIFF compression tag 259, Adobe Deflate value 8.
> cv2_imwrite_params = [259, 8]
> pil_image_save_kwargs = { format = "TIFF", compression = "tiff_adobe_deflate" }
> compressed_image_format = "jpg"
>
> cover_scanner_calibration_file = "data/scanner-calibration/canon-canoscan-lide-100/sn-KDKD91310/012-fix-colors.calibration.json"
>
> # Crop boxes use [left, top, right, bottom] and default to crop_size and crop_x.
> do_crop = false
> crop_size = [1580, 2480]
> crop_x = 168
> # crop_odd_box = [168, 0, 1748, 2480]
> # crop_even_box = [0, 0, 1580, 2480]
>
> cover_lowthresh = 0.2
> cover_highthresh = 0.9
> text_lowthresh = 0.3
> images_lowthresh = 0.05
> do_level = true
> lowthresh = 0.3
> image_viewer = "feh"
>
> fill_white_pages_lightness_file = "0683-lightness.txt"
> fill_white_pages_white_lightness_threshold = 0.9999
> # deskew_lightness_file = "0683-lightness.txt"
> # deskew_white_lightness_threshold = 0.9995
> # deskew_black_lightness_threshold = 0.0005
> # deskew_dark_lightness_threshold = 0.25
> # deskew_ignore_pages = []
> # deskew_fix_page_size_keep_small_pages = false
>
> ocr_lang = "deu+eng"
> tessdata_dir = "tessdata_best"
> tessdata_cache_dir = "$HOME/.cache/tessdata_best"
> tessdata_base_url = "https://github.com/tesseract-ocr/tessdata_best/raw/main"
>
> # EPUB output settings.
> # epub_image_format = "avif"
> # epub_text_format = "html"
> # epub_images_directory_path = "OEBPS/images"
>
> github_repo_owner = ""
> github_repo_name = ""
> # Override the generated GitHub Pages URL and mirror URLs if needed.
> # canonical_url_base = "https://owner.github.io/repo/"
> # git_repo_mirror_urls = ["https://github.com/owner/repo"]
>
> # Original edition. Uncomment the table header and the fields that apply.
> # [original]
> # language = "en"
> # title = "Some Title"
> # subtitle = "Some Subtitle"
> # date = 2020
> # isbn = "12345"
> # goodreads = 12345
> # store_url = "https://www.amazon.com/dp/12345"
>
> [git_repo_onion_hosts]
> "righttoprivacy.onion" = "gg6zxtreajiijztyy5g6bt5o6l3qu32nrg7eulyemlhxwwl6enk6ghad.onion"
> "darkforest.onion" = "git.dkforestseeaaq2dqz2uflmlsybvnq2irzn4ygyvu53oazyorednviid.onion"
> "darktea.onion" = "it7otdanqu7ktntxzm427cba6i53w6wlanlh23v5i3siqmos47pzhvyd.onion"
> "gdatura.onion" = "gdatura24gtdy23lxd7ht3xzx6mi7mdlkabpvuefhrjn4t5jduviw5ad.onion"
> TOML
> python3 - <<'PY'
> from pathlib import Path
> p = Path('src/epub_fxl_scanner/shared.py')
> s = p.read_text()
> s = s.replace('''        # Retain support for the original measurement files.
> ''','''        if Path("config.py").exists() or Path("000-config.py").exists():
>             raise FileNotFoundError("Run scripts/import-config.py to create config.toml.")
>         # Retain support for the original measurement files.
> ''').replace('''        elif Path("config.py").exists() or Path("000-config.py").exists():
>             raise FileNotFoundError("Run scripts/import-config.py to create config.toml.")
> ''','')
> index = s.index('    # Scanner geometry:')
> s = s[:index] + '''    settings = vars(config)
>     settings.setdefault("book_width_mm", config.page_width_mm + 0.5)
>     settings.setdefault("book_height_mm", config.page_height_mm)
>     if "pages_block_depth_mm" in settings:
>         settings.setdefault("book_depth_mm", config.pages_block_depth_mm + 0.6)
>     for position in ("front_top", "front_bottom", "back_top", "back_bottom"):
>         settings.setdefault(f"unbinded_page_width_{position}_mm", config.unbinded_page_width_mm)
>
>     if "crop_size" in settings:
>         width, height = config.crop_size
>         settings.setdefault("crop_even_box", (0, 0, width, height))
>         if "crop_x" in settings:
>             settings.setdefault("crop_odd_box", (config.crop_x, 0, config.crop_x + width, height))
>
> ''' + s[index:]
> s = s.replace('        vars(config).setdefault(name, value)','        settings.setdefault(name, value)').replace('    vars(config).setdefault("spine_cover_page", config.back_cover_page)','    settings.setdefault("spine_cover_page", config.back_cover_page)')
> index = s.index('    _set_book_metadata_defaults(config)\n\n    return config')
> s = s[:index] + '''    if "github_repo_owner" in settings and "github_repo_name" in settings:
>         owner = config.github_repo_owner
>         repo = config.github_repo_name
>         settings.setdefault("canonical_url_base", f"https://{owner}.github.io/{repo}/")
>         if "git_repo_mirror_urls" not in settings:
>             config.git_repo_mirror_urls = [
>                 f"https://{host}/{owner}/{repo}"
>                 for host in ("github.com", "codeberg.org", "git.disroot.org")
>             ] + [
>                 f"http://{host}/{owner}/{repo}"
>                 for host in settings.get("git_repo_onion_hosts", {}).values()
>             ]
>
> ''' + s[index:]
> p.write_text(s)
> PY
> rm config.py
> cat >> readme.md <<'EOF'
>
> ## Book configuration
>
> Set the scanner options and book metadata in `config.toml`. Book fields such as
> `title`, `author`, `subject`, `publisher`, `date`, and `language` stay at the
> top level. Use an array of inline tables for multiple authors, and use the
> `[original]` table for details about the original edition.
>
> To migrate a downstream checkout, run the importer with Python 3.11 or later.
>
> ```sh
> python3 scripts/import-config.py /path/to/downstream-checkout
> ```
>
> With no directory argument, it uses the current directory. The importer executes
> `config.py` or `000-config.py`, so use it with trusted Python files and the
> dependencies those files import. For `000-config.py`, it also reads EPUB options
> from `100-hocr2epub.py` in the checkout root or in `bin/`.
>
> The importer writes `config.toml` and leaves the source files in place. If the
> destination already exists, use `--output imported-config.toml` to review the
> converted settings before applying them. Computed Python settings are imported
> as their current values.
> EOF
> git diff --stat````
> - Ran `python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text().replace('"--color-image-pages": "color_pages"', '"--color-image-pages": "color_image_pages"')
> s = s.replace('''    if "color_image_pages" in config:
>         config.setdefault("color_pages", config.pop("color_image_pages"))
>     if isinstance(config.get("color_pages"), str):
>         config["color_pages"] = [
>             int(page) for page in config["color_pages"].split(",") if page.strip()
>         ]
> ''','''    if "color_image_pages" in config:
>         pages = config.pop("color_image_pages")
>         if isinstance(pages, str):
>             pages = [int(page) for page in pages.split(",") if page.strip()]
>         config["color_pages"] = list(dict.fromkeys([*config.get("color_pages", []), *pages]))
> ''')
> # Recognize options only in flag positions; a metadata value can contain a flag string.
> s = s.replace('''        for flag, value in zip(values.elts, values.elts[1:]):
> ''','''        entries = iter(values.elts)
>         for flag in entries:
> ''').replace('''            if field is None or field in config:
>                 continue
>             try:
> ''','''            if field is None:
>                 continue
>             value = next(entries, None)
>             if value is None:
>                 raise ValueError(f"{path}:{flag.lineno}: missing value for {flag.value}")
>             if field in config:
>                 continue
>             try:
> ''')
> s = s.replace('''    except (OSError, ValueError, ImportError) as exc:''','''    except (OSError, ValueError, ImportError, SyntaxError) as exc:''')
> p.write_text(s)
> PY
> git diff --check
> PYTHONPATH=src python3 -c 'from epub_fxl_scanner.shared import load_config; c = load_config(); print(c)'
> git status --short --untracked-files=normal | rg 'config|readme|hocr2epub|remove-blue'`
> - Ran `git show f76191d:000-config.py | head -65; git diff -- src/epub_fxl_scanner/shared.py; rg -n 'config\.([[:alnum:]_]+)' bin/update-readme.py`
> - Ran `python3 - <<'PY'
> import os
> from pathlib import Path
> import pickle
> import subprocess
> import sys
> import tempfile
> import tomllib
> from types import SimpleNamespace
> from unittest.mock import patch
> import runpy
>
> root = Path.cwd()
> sys.path.insert(0, str(root / 'src'))
> from epub_fxl_scanner.shared import load_config
>
> def blob(ref, path):
>     return subprocess.check_output(['git', 'show', f'{ref}:{path}'], cwd=root)
>
> with tempfile.TemporaryDirectory() as tmp:
>     tmp = Path(tmp)
>     (tmp / 'cv2.py').write_text('IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n')
>     current = blob('HEAD', 'config.py')
>     (tmp / 'config.py').write_bytes(current)
>     def migrate(*flags):
>         return subprocess.run([sys.executable, str(root / 'scripts/import-config.py'), str(tmp), *flags], capture_output=True, text=True)
>     result = migrate()
>     assert result.returncode == 0, result.stderr
>     old_config = load_config(tmp / 'config.toml')
>     new_config = load_config(root / 'config.toml')
>     assert set(vars(old_config)) == set(vars(new_config))
>     for key, old in vars(old_config).items():
>         new = getattr(new_config, key)
>         assert old == new or (isinstance(old, list) and tuple(old) == new), (key, old, new)
>     assert migrate().returncode == 1
>     (tmp / 'config.py').write_bytes(current + b'''
> title = "Title"
> author = [{"name": "Author 1", "url": "https://a1.org/"}, {"name": "Author 2", "url": "https://a2.org/"}]
> original_language = "en"
> original = {"title": "Original", "date": 2020, "isbn": 12345}
> description = "First line.\\nSecond line."
> ''')
>     result = migrate('-o', 'modern.toml')
>     assert result.returncode == 0, result.stderr
>     config = load_config(tmp / 'modern.toml')
>     assert isinstance(config, SimpleNamespace) and pickle.loads(pickle.dumps(config)) == config
>     assert config.author[1]['url'] == 'https://a2.org/'
>     assert config.original == {'title': 'Original', 'language': 'en', 'date': 2020, 'isbn': 12345}
>     assert config.original_title == 'Original'
>     (tmp / 'config.toml').write_bytes((tmp / 'modern.toml').read_bytes())
>     (tmp / '090-ocr').mkdir()
>     os.chdir(tmp)
>     try:
>         with patch.object(subprocess, 'check_output', return_value='2026-12-01T00:00:00+00:00'), patch.object(subprocess, 'run') as command:
>             with patch.object(sys, 'argv', ['100-hocr2epub.py']):
>                 try:
>                     runpy.run_path(str(root / 'bin/100-hocr2epub.py'))
>                 except SystemExit as exc:
>                     assert exc.code == 0
>             args = command.call_args.args[0]
>             assert [value for flag, value in zip(args, args[1:]) if flag == '--doc-author'] == ['Author 1', 'Author 2']
>             assert args[args.index('--doc-title') + 1] == 'Title'
>     finally:
>         os.chdir(root)
>     (tmp / 'config.py').unlink()
>     for ref, hocr in [('afc1a08^', 'bin/100-hocr2epub.py'), ('f76191d', '100-hocr2epub.py'), ('1ad5ae5^', 'bin/100-hocr2epub.py')]:
>         (tmp / '000-config.py').write_bytes(blob(ref, '000-config.py'))
>         hocr_path = tmp / hocr
>         hocr_path.parent.mkdir(exist_ok=True)
>         hocr_path.write_bytes(blob(ref, hocr))
>         result = migrate('-o', 'history.toml')
>         assert result.returncode == 0, result.stderr
>         config = load_config(tmp / 'history.toml')
>         assert config.epub_image_format == 'avif'
>         if ref != '1ad5ae5^':
>             assert config.language == 'de' and config.isbn == '0000000000000'
>         if ref == 'afc1a08^':
>             assert {124, 125}.issubset(config.color_pages)
>         hocr_path.unlink()
>         (tmp / 'history.toml').unlink()
> print('Template parity, modern and historical migration, and EPUB argument checks passed.')
> PY
> git diff --check
> python3 -m py_compile scripts/import-config.py scripts/git-remote-add.py src/epub_fxl_scanner/shared.py bin/100-hocr2epub.py`
> - Ran `sed -i 's/^fill_white_pages_white_lightness_threshold = 0.9999$/fill_white_pages_white_lightness_threshold = 0.9998999999999999 # 99.99%/' config.toml
> PYTHONPATH=src python3 - <<'PY'
> import os
> from pathlib import Path
> import pickle
> import runpy
> import subprocess
> import sys
> import tempfile
> from types import SimpleNamespace
> from unittest.mock import patch
> from epub_fxl_scanner.shared import load_config
>
> repo = Path.cwd()
> def blob(ref, path):
>     return subprocess.check_output(['git', 'show', f'{ref}:{path}'])
>
> with tempfile.TemporaryDirectory() as work:
>     work = Path(work)
>     (work / 'cv2.py').write_text('IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n')
>     def migrate(output='config.toml', success=True):
>         result = subprocess.run([sys.executable, 'scripts/import-config.py', str(work), '-o', output], capture_output=True)
>         assert (result.returncode == 0) == success, result.stderr
>         if success:
>             config = load_config(work / output)
>             assert isinstance(config, SimpleNamespace) and pickle.loads(pickle.dumps(config)) == config
>             return config
>
>     modern = work / 'config.py'
>     source = blob('HEAD', 'config.py')
>     modern.write_bytes(source)
>     migrated = vars(migrate())
>     template = vars(load_config())
>     assert migrated.keys() == template.keys()
>     for key, value in template.items():
>         assert value == migrated[key] or isinstance(value, tuple) and list(value) == migrated[key], key
>     migrate(success=False)
>     modern.write_bytes(source + b'''
> title = "Title"
> author = [{"name": "Author 1", "url": "https://a1.org/"}, {"name": "Author 2", "url": "https://a2.org/"}]
> original_language = "en"
> original = {"title": "Original", "date": 2020, "isbn": 12345}
> description = "First line.\\nSecond line."
> ''')
>     config = migrate('modern.toml')
>     assert config.author[1]['url'] == 'https://a2.org/'
>     assert config.original == {'title': 'Original', 'language': 'en', 'date': 2020, 'isbn': 12345}
>     assert config.original_title == 'Original' and config.description.splitlines() == ['First line.', 'Second line.']
>     (work / 'config.toml').write_bytes((work / 'modern.toml').read_bytes())
>     (work / '090-ocr').mkdir()
>     os.chdir(work)
>     try:
>         with patch.object(subprocess, 'check_output', return_value='2026-12-01T00:00:00+00:00'), patch.object(subprocess, 'run') as command:
>             with patch.object(sys, 'argv', ['100-hocr2epub.py']):
>                 try:
>                     runpy.run_path(str(repo / 'bin/100-hocr2epub.py'))
>                 except SystemExit as exc:
>                     assert exc.code == 0
>             args = command.call_args.args[0]
>             assert [value for flag, value in zip(args, args[1:]) if flag == '--doc-author'] == ['Author 1', 'Author 2']
>             assert args[args.index('--doc-title') + 1] == 'Title'
>     finally:
>         os.chdir(repo)
>     modern.unlink()
>     for ref, path in [('afc1a08^', 'bin/100-hocr2epub.py'), ('f76191d', '100-hocr2epub.py'), ('1ad5ae5^', 'bin/100-hocr2epub.py')]:
>         (work / '000-config.py').write_bytes(blob(ref, '000-config.py'))
>         hocr = work / path
>         hocr.parent.mkdir(exist_ok=True)
>         hocr.write_bytes(blob(ref, path))
>         config = migrate('history.toml')
>         assert config.epub_image_format == 'avif'
>         if ref != '1ad5ae5^':
>             assert config.language == 'de' and config.isbn == '0000000000000'
>         if ref == 'afc1a08^':
>             assert {124, 125}.issubset(config.color_pages)
>         hocr.unlink()
>         (work / 'history.toml').unlink()
> print('Template parity, modern and historical migration, and EPUB argument checks passed.')
> PY
> git diff --check
> python3 -m py_compile scripts/import-config.py scripts/git-remote-add.py src/epub_fxl_scanner/shared.py bin/100-hocr2epub.py`
>
> </details>
</details>

Moved the repository configuration to [config.toml](./config.toml). `load_config()` still returns a `SimpleNamespace`, so callers can keep using `config.author`, `config.title`, and other top-level fields. Multiple authors use an array of tables, and details about the original edition go in `[original]`.

To migrate a downstream fork, run:

```sh
python3 scripts/import-config.py /path/to/downstream-checkout
```

The importer accepts `config.py` or the older `000-config.py` and `100-hocr2epub.py` layout. It evaluates trusted Python config files to resolve computed settings, reads historical EPUB options without running the build, and refuses to overwrite an existing destination.

Verified migration against three versions from Git history, checked that the TOML template preserves the previous effective settings, and confirmed that multiple author names reach the EPUB command. Full EPUB generation was not run.

> ok, but these config values were not migrated:
>
> ```python
> canonical_url_base = f"https://{github_repo_owner}.github.io/{github_repo_name}/"
>
> git_repo_mirror_urls = [
>     f"https://github.com/{github_repo_owner}/{github_repo_name}",
>     f"https://codeberg.org/{github_repo_owner}/{github_repo_name}",
>     f"https://git.disroot.org/{github_repo_owner}/{github_repo_name}",
>     # https://github.com/milahu/darknet-git-hosting-services
>     f"http://gg6zxtreajiijztyy5g6bt5o6l3qu32nrg7eulyemlhxwwl6enk6ghad.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://git.dkforestseeaaq2dqz2uflmlsybvnq2irzn4ygyvu53oazyorednviid.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://it7otdanqu7ktntxzm427cba6i53w6wlanlh23v5i3siqmos47pzhvyd.onion/{github_repo_owner}/{github_repo_name}",
>     f"http://gdatura24gtdy23lxd7ht3xzx6mi7mdlkabpvuefhrjn4t5jduviw5ad.onion/{github_repo_owner}/{github_repo_name}",
> ]
> ```
>
> the challenge here are the python format strings, which have no equivalent in TOML
>
> so i would turn the python f-strings into normal strings,
>
> but keep the curly brace placeholders like "...{github_repo_owner}...",
>
> and then in the load_config function, try to expand all format strings (also recursively for strings in in lists and dicts)
>
> or do you have a better idea....?
>
> one alternative i can think of is to use a different config file format that TOML, with native support for "string interpolations with recursive self-references".... something like the Nix expression language.... or maybe something like "JSON with functions"..... ideas?

<details><summary>2 previous messages</summary>

> I’ll check the URL defaults and importer, then add placeholder expansion so those URL templates can live directly in TOML.
>
> <details><summary>Ran 3 commands</summary>
>
> - Ran `git status --short --untracked-files=no; rg -n 'canonical_url_base|git_repo_mirror_urls|def import_config|def load_config|Computed Python' config.toml scripts/import-config.py src/epub_fxl_scanner/shared.py readme.md; sed -n '90,175p' scripts/import-config.py`
> - Ran ``python3 - <<'PY'
> from pathlib import Path
> p = Path('config.toml')
> s = p.read_text()
> a = s.index('# Override the generated')
> b = s.index('# Original edition.', a)
> hosts = [
>     line.split('"')[3] for line in s.split('[git_repo_onion_hosts]\n', 1)[1].splitlines()
>     if line.startswith('"')
> ]
> urls = ['https://' + host for host in ('github.com', 'codeberg.org', 'git.disroot.org')]
> urls += ['http://' + host for host in hosts]
> s = s[:a] + '''# URLs can reference other top-level config values by name.
> canonical_url_base = "https://{github_repo_owner}.github.io/{github_repo_name}/"
> git_repo_mirror_urls = [
> ''' + ''.join(f'    "{url}/{{github_repo_owner}}/{{github_repo_name}}",\n' for url in urls) + ']\n\n' + s[b:]
> p.write_text(s)
>
> p = Path('src/epub_fxl_scanner/shared.py')
> s = p.read_text()
> i = s.index('def load_config(')
> s = s[:i] + '''_CONFIG_REFERENCE = re.compile(r"\\{\\{([A-Za-z_][A-Za-z0-9_]*)\\}\\}|\\{([A-Za-z_][A-Za-z0-9_]*)\\}")
>
>
> def _expand_config_references(values):
>     resolved = {}
>     pending = []
>
>     def resolve(name):
>         if name in resolved:
>             return resolved[name]
>         if name in pending:
>             chain = " -> ".join([*pending, name])
>             raise ValueError(f"Circular config reference: {chain}")
>         pending.append(name)
>         resolved[name] = expand(values[name])
>         pending.pop()
>         return resolved[name]
>
>     def substitute(match):
>         escaped, name = match.groups()
>         if escaped:
>             return "{" + escaped + "}"
>         if name not in values:
>             return match.group()
>         value = resolve(name)
>         if isinstance(value, (list, dict)):
>             raise ValueError(f"Config reference {{{name}}} must refer to a scalar value")
>         return str(value)
>
>     def expand(value):
>         if isinstance(value, str):
>             return _CONFIG_REFERENCE.sub(substitute, value)
>         if isinstance(value, list):
>             return [expand(item) for item in value]
>         if isinstance(value, dict):
>             return {key: expand(item) for key, item in value.items()}
>         return value
>
>     return {name: resolve(name) for name in values}
>
>
> ''' + s[i:]
> s = s.replace('''            values = tomllib.load(file)
>
>     config''','''            values = tomllib.load(file)
>         if base_config is not None:
>             values = vars(base_config) | values
>         values = _expand_config_references(values)
>
>     config''')
> a = s.index('    if "github_repo_owner" in settings and')
> b = s.index('    _set_book_metadata_defaults(config)', a)
> s = s[:a] + s[b:]
> p.write_text(s)
> PY
> python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text()
> i = s.index('def import_config(directory):')
> s = s[:i] + '''def preserve_templates(source, config):
>     """Recover simple f-strings when they match the evaluated config value."""
>
>     def recover(node, value):
>         if isinstance(node, ast.JoinedStr) and isinstance(value, str):
>             template = []
>             evaluated = []
>             has_reference = False
>             for part in node.values:
>                 if isinstance(part, ast.Constant):
>                     template.append(part.value.replace("{", "{{").replace("}", "}}"))
>                     evaluated.append(part.value)
>                 elif (
>                     isinstance(part, ast.FormattedValue)
>                     and isinstance(part.value, ast.Name)
>                     and part.conversion == -1
>                     and part.format_spec is None
>                     and isinstance(config.get(part.value.id), (str, bool, int, float, date, time))
>                 ):
>                     name = part.value.id
>                     template.append("{" + name + "}")
>                     evaluated.append(str(config[name]))
>                     has_reference = True
>                 else:
>                     return value
>             if has_reference and "".join(evaluated) == value:
>                 return "".join(template)
>         if isinstance(node, (ast.List, ast.Tuple)) and isinstance(value, (list, tuple)):
>             if len(node.elts) == len(value):
>                 return [recover(item, entry) for item, entry in zip(node.elts, value)]
>         if isinstance(node, ast.Dict) and isinstance(value, dict):
>             result = value.copy()
>             for key, item in zip(node.keys, node.values):
>                 if isinstance(key, ast.Constant) and key.value in value:
>                     result[key.value] = recover(item, result[key.value])
>             return result
>         return value
>
>     expressions = {}
>     for statement in ast.parse(source.read_bytes(), filename=str(source)).body:
>         if isinstance(statement, ast.Assign):
>             for target in statement.targets:
>                 if isinstance(target, ast.Name):
>                     expressions[target.id] = statement.value
>         elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
>             if statement.value is not None:
>                 expressions[statement.target.id] = statement.value
>         elif isinstance(statement, ast.AugAssign) and isinstance(statement.target, ast.Name):
>             expressions.pop(statement.target.id, None)
>
>     return {
>         name: recover(expressions.get(name), value)
>         for name, value in config.items()
>     }
>
>
> ''' + s[i:]
> s = s.replace('    if source.name == "000-config.py":','    config = preserve_templates(source, config)\n    if source.name == "000-config.py":')
> # Escape literal brace pairs in recovered f-strings using the same syntax as the TOML loader.
> s = s.replace('import os\n','import os\nimport re\n')
> s = s.replace('part.value.replace("{", "{{").replace("}", "}}")','re.sub(r"\\{([A-Za-z_][A-Za-z0-9_]*)\\}", r"{{\\1}}", part.value)')
> p.write_text(s)
> p = Path('readme.md')
> s = p.read_text().replace('Computed Python settings are imported\nas their current values.', '''Simple Python f-strings such as
> `f"https://{github_repo_owner}.github.io/{github_repo_name}/"` keep their
> placeholders. Other Python expressions are imported as their current values.
>
> In TOML, `{name}` in a string references the top-level setting named `name`.
> References also work in arrays and tables and can refer to strings that contain
> other references. Unknown names stay literal, and `{{name}}` produces a literal
> `{name}`. A circular reference raises an error.''')
> p.write_text(s)
> PY
> git diff --check
> PYTHONPATH=src python3 -c 'from epub_fxl_scanner.shared import load_config; c = load_config(); assert len(c.git_repo_mirror_urls) == 7; print(c.canonical_url_base)'``
> - Ran `python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text().replace('''    def recover(node, value):
> ''','''    def escape(value):
>         return re.sub(r"\\{([A-Za-z_][A-Za-z0-9_]*)\\}", r"{{\\1}}", value)
>
>     def recover(node, value):
> ''').replace('''                    template.append(re.sub(r"\\{([A-Za-z_][A-Za-z0-9_]*)\\}", r"{{\\1}}", part.value))''','''                    template.append(escape(part.value))''').replace('''                else:
>                     return value
>             if has_reference''','''                else:
>                     return escape(value)
>             if has_reference''')
> a = s.index('        if isinstance(node, (ast.List, ast.Tuple))')
> b = s.index('        return value', a)
> s = s[:a] + '''        if isinstance(value, str):
>             return escape(value)
>         if isinstance(value, (list, tuple)):
>             if isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) == len(value):
>                 return [recover(item, entry) for item, entry in zip(node.elts, value)]
>             return [recover(None, entry) for entry in value]
>         if isinstance(value, dict):
>             nodes = {}
>             if isinstance(node, ast.Dict):
>                 nodes = {
>                     key.value: item for key, item in zip(node.keys, node.values)
>                     if isinstance(key, ast.Constant)
>                 }
>             return {key: recover(nodes.get(key), entry) for key, entry in value.items()}
> ''' + s[b:]
> p.write_text(s)
> PY
> PYTHONPATH=src python3 - <<'PY'
> from pathlib import Path
> import subprocess
> import sys
> import tempfile
> import tomllib
> from epub_fxl_scanner.shared import load_config, _expand_config_references
> from types import SimpleNamespace
> source = subprocess.check_output(['git', 'show', 'HEAD:config.py'])
> with tempfile.TemporaryDirectory() as work:
>     work = Path(work)
>     (work / 'cv2.py').write_text('IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n')
>     (work / 'config.py').write_bytes(source + b'''
> label = "book"
> literal = "{label} {{label}}"
> nested = {"links": [f"{canonical_url_base}{label}", "other"]}
> computed = f"{label.upper()}"
> ''')
>     subprocess.run([sys.executable, 'scripts/import-config.py', str(work)], check=True)
>     target = work / 'config.toml'
>     raw = tomllib.loads(target.read_text())
>     assert raw['canonical_url_base'] == 'https://{github_repo_owner}.github.io/{github_repo_name}/'
>     assert raw['git_repo_mirror_urls'] == tomllib.loads(Path('config.toml').read_text())['git_repo_mirror_urls']
>     target.write_text(target.read_text().replace('github_repo_owner = ""', 'github_repo_owner = "alice"').replace('github_repo_name = ""', 'github_repo_name = "scans"'))
>     config = load_config(target)
>     assert isinstance(config, SimpleNamespace)
>     assert config.canonical_url_base == 'https://alice.github.io/scans/'
>     assert all(url.endswith('/alice/scans') for url in config.git_repo_mirror_urls)
>     assert config.nested['links'] == ['https://alice.github.io/scans/book', 'other']
>     assert config.literal == '{label} {{label}}' and config.computed == 'BOOK'
> assert _expand_config_references({'x': '{missing}'}) == {'x': '{missing}'}
> try:
>     _expand_config_references({'a': ['{b}'], 'b': '{a}'})
> except ValueError as exc:
>     assert 'a -> b -> a' in str(exc)
> else:
>     raise AssertionError('Expected circular reference error')
> print('URL migration, nested interpolation, literal braces, and cycle checks passed.')
> PY
> git diff --check
> python3 -m py_compile scripts/import-config.py src/epub_fxl_scanner/shared.py`
>
> </details>
</details>

I’d keep TOML for this repo. The URL settings now live explicitly in `config.toml` as templates, and editing `github_repo_owner` or `github_repo_name` updates the canonical URL and all seven mirrors on the next load.

`load_config()` expands `{name}` references in strings, including strings inside arrays and tables. References can chain, cycles raise an error, and `{{name}}` produces a literal `{name}`. The importer preserves simple Python f-strings as templates and imports more complex expressions as their evaluated values.

I verified that importing the historical `config.py` preserves all seven mirror templates and that changing the owner and repo name updates every URL. Nix would make sense if the config eventually needs conditionals or reusable functions. For substitution alone, TOML keeps the file easier to edit and the expansion rules small.

> scripts/import-config.py works, but produces ugly config.toml files (machine-readable, but hard to read for humans)
> ideally scripts/import-config.py should update the existing config.toml with a minmal diff (keep comments and empty lines, keep the original line positions of config items, use triple-quote strings for multiline strings)

<details><summary>2 previous messages</summary>

> I’ll make the importer patch the existing TOML in place, preserving comments, blank lines, and key order, and formatting multiline strings with triple quotes.
>
> <details><summary>Ran 12 commands</summary>
>
> - Ran `cat scripts/import-config.py; tail -45 readme.md; python3 -c 'import importlib.util; print(importlib.util.find_spec("tomlkit"))'; git status --short --untracked-files=no`
> - Ran `ls; rg -n 'import-config|python3.withPackages|\[original\]' readme.md config.toml shell.nix; command -v nix; python3 -m pip cache list; rg --files /usr/lib /usr/share /opt -g '*tomlkit*' 2>/dev/null | head`
> - Ran `ls -d /nix/store/*tomlkit* 2>/dev/null; cat config.toml; ls doc | head; git status --short | head -15`
> - Ran `TOMLKIT_DIR=/nix/store/p7vl56ywg6j1a9py4ivlwgb13nvbrd0v-python3.13-tomlkit-0.14.0/lib/python3.13/site-packages/tomlkit
> rg -n 'def (string|__setitem__|multiline|body|add|__setitem__|trivia|_insert_at)' "$TOMLKIT_DIR"
> python3 --version; git log -4 --oneline; rg -n 'import-config' --glob '*.md' --glob '!doc/chat/**'`
> - Ran `TOMLKIT_DIR=/nix/store/p7vl56ywg6j1a9py4ivlwgb13nvbrd0v-python3.13-tomlkit-0.14.0/lib/python3.13/site-packages/tomlkit
> sed -n '125,175p' "$TOMLKIT_DIR/api.py"; sed -n '655,744p' "$TOMLKIT_DIR/container.py"; sed -n '1335,1369p' "$TOMLKIT_DIR/items.py"; rg -n 'config.toml|template' scripts/git-merge-upstream.py`
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR" python3 - <<'PY'
> import tomlkit as t, tomllib
> for s in ('one\ntwo', '\nstart\nend\n', 'one\n"""\nclose\\\nnext', 'one\r\ntwo'):
>     x=t.string(s,multiline=True)
>     rep='x = '+x.as_string()
>     print(repr(rep), tomllib.loads(rep)['x']==s)
> d=t.parse('a = [\n  "x", # one\n  "y", # two\n]\n# yes\n\n[b]\nc=3\n')
> d['a'][0]='X'
> d['a'].append('z')
> print(t.dumps(d))
> d['b']['new']=5
> print(t.dumps(d))
> PY`
> - Ran `python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text().replace('import json\n', '').replace('import sys\n','import sys\nimport tempfile\n')
> a = s.index('def toml_value(')
> b = s.index('def preserve_templates(', a)
> s = s[:a] + '''def format_value(value, *, inline=False):
>     if isinstance(value, str) and "\\n" in value:
>         string = tomlkit.string(value, multiline=True).as_string()
>         # TOML trims the first newline and normalizes literal CRLF.
>         if not string.startswith('"""\\n'):
>             string = '"""\\n' + string[3:]
>         return tomlkit.value(string.replace("\\r", r"\\r"))
>     if isinstance(value, dict):
>         table = tomlkit.inline_table() if inline else tomlkit.table()
>         for key, entry in value.items():
>             if entry is not None:
>                 table[key] = format_value(entry, inline=inline)
>         return table
>     if isinstance(value, (tuple, list, range)):
>         array = tomlkit.array()
>         for entry in value:
>             array.append(format_value(entry, inline=True))
>         if not inline and any(isinstance(entry, dict) for entry in value):
>             array.multiline(True)
>         return array
>     if isinstance(value, os.PathLike):
>         value = os.fspath(value)
>     return tomlkit.item(value)
>
>
> def update_table(table, incoming):
>     for key, value in incoming.items():
>         current = table.get(key)
>         try:
>             if isinstance(current, (tomlkit.items.Table, tomlkit.items.InlineTable)) and isinstance(value, dict):
>                 update_table(current, value)
>             elif isinstance(current, tomlkit.items.Array) and isinstance(value, (tuple, list, range)):
>                 update_array(current, value)
>             else:
>                 replacement = format_value(value, inline=current is not None or isinstance(table, tomlkit.items.InlineTable))
>                 if not same_value(current, replacement):
>                     table[key] = replacement
>         except (TypeError, ValueError) as exc:
>             raise ValueError(f"{key}: {exc}") from exc
>
>
> def same_value(current, replacement):
>     if isinstance(current, tomlkit.items.Item):
>         current = current.unwrap()
>     replacement = replacement.unwrap()
>     return type(current) is type(replacement) and current == replacement
>
>
> def update_array(array, values):
>     for index, value in enumerate(values):
>         replacement = format_value(value, inline=True)
>         if index == len(array):
>             array.append(replacement)
>         elif isinstance(array[index], tomlkit.items.InlineTable) and isinstance(value, dict):
>             update_table(array[index], value)
>         elif not same_value(array[index], replacement):
>             array[index] = replacement
>     del array[len(values):]
>
>
> def use_commented_slots(contents, incoming):
>     """Place new settings beside matching commented examples when possible."""
>     existing = tomllib.loads(contents)
>     for key, value in incoming.items():
>         if key in existing or not re.fullmatch(r"[A-Za-z0-9_-]+", key):
>             continue
>         slot = rf"{re.escape(key)}[ \\t]*=" if not isinstance(value, dict) or key != "original" else rf"\\[{key}\\]"
>         match = re.search(rf"^[ \\t]*#[ \\t]*{slot}", contents, re.MULTILINE)
>         if match is None:
>             continue
>         addition = tomlkit.document()
>         addition[key] = format_value(value, inline=key != "original")
>         candidate = contents[:match.start()] + tomlkit.dumps(addition) + contents[match.start():]
>         try:
>             parsed = tomllib.loads(candidate)
>         except tomllib.TOMLDecodeError:
>             continue
>         # The matching comment may be inside a table or a multiline string.
>         if key in parsed and {name: item for name, item in parsed.items() if name != key} == existing:
>             contents = candidate
>             existing = parsed
>     return contents
>
>
> def render_config(contents, incoming):
>     # Preserve CRLF files while letting the TOML writer work with its native LF.
>     newline = "\\r\\n" if "\\r\\n" in contents and "\\n" not in contents.replace("\\r\\n", "") else "\\n"
>     if newline == "\\r\\n":
>         contents = contents.replace("\\r\\n", "\\n")
>     document = tomlkit.parse(use_commented_slots(contents, incoming))
>     update_table(document, incoming)
>     return tomlkit.dumps(document).replace("\\n", newline)
>
>
> def write_config(path, contents):
>     existing = path.read_bytes() if path.exists() else None
>     data = contents.encode("utf-8")
>     if existing == data:
>         return False
>
>     with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
>         temporary = Path(file.name)
>         try:
>             with file:
>                 file.write(data)
>             if existing is not None:
>                 temporary.chmod(path.stat().st_mode & 0o777)
>             temporary.replace(path)
>         finally:
>             temporary.unlink(missing_ok=True)
>     return True
>
>
> ''' + s[b:]
> a = s.index('    lines = []\n    for key, value in config.items():')
> b = s.index('    except (OSError', a)
> s = s[:a] + '''    return config
>
>
> def main():
>     parser = argparse.ArgumentParser(description=__doc__)
>     parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
>     parser.add_argument("-o", "--output", type=Path, default=Path("config.toml"),
>                         help="output path relative to the checkout (default: config.toml)")
>     args = parser.parse_args()
>     directory = args.directory.resolve()
>     template = Path(__file__).resolve().parents[1] / "config.toml"
>     try:
>         os.chdir(directory)
>         output = args.output.resolve()
>         base = next((path for path in (output, Path("config.toml"), template) if path.is_file()), None)
>         contents = base.read_bytes().decode("utf-8") if base is not None else ""
>         contents = render_config(contents, import_config(directory))
>         tomllib.loads(contents)
>         changed = write_config(output, contents)
> ''' + s[b:]
> s = s.replace('    print(f"Wrote {args.output.resolve()}")', '    print(f"{\'Wrote\' if changed else \'Already up to date\'} {output}")')
> s = s.replace('    directory = args.directory.resolve()', '''    try:
>         import tomlkit
>     except ImportError:
>         parser.exit(1, "import-config.py requires tomlkit. Use nix-shell or install tomlkit.\\n")
>     directory = args.directory.resolve()''')
> # Keep the serializer imports available to its helpers.
> s = s.replace('    try:\n        import tomlkit', '    global tomlkit\n    try:\n        import tomlkit')
> p.write_text(s)
> p = Path('shell.nix')
> s = p.read_text().replace('      pillow\n','      tomlkit\n      pillow\n')
> p.write_text(s)
> PY
> python3 -m py_compile scripts/import-config.py`
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR" python3 - <<'PY'
> import os
> from pathlib import Path
> import subprocess
> import sys
> import tempfile
> import tomllib
>
> repo = Path.cwd()
> with tempfile.TemporaryDirectory() as tmp:
>     work = Path(tmp)
>     (work / 'config.toml').write_bytes((repo / 'config.toml').read_bytes())
>     (work / 'config.py').write_text('''title = "Title"
> author = [{"name": "A", "url": "https://a.org"}, {"name": "B"}]
> description = 'Line 1\\nLine 2\\r\\n"""'
> original = {"title": "Original", "date": 2020}
> cv2_imwrite_params = [259, 8]
>  github_repo_owner = "alice"
> '''.replace('\n github','\ngithub'))
>     args = [sys.executable, 'scripts/import-config.py', tmp]
>     subprocess.run(args, check=True)
>     file = work / 'config.toml'
>     contents = file.read_text()
>     print(subprocess.run(['diff', '-u', 'config.toml', str(file)], capture_output=True, text=True).stdout)
>     data = tomllib.loads(contents)
>     assert data['original']['title'] == 'Original'
>     assert data['description'] == 'Line 1\nLine 2\r\n"""'
>     assert 'description = """\nLine 1' in contents
>     assert contents.index('title = "Title"') < contents.index('num_pages =')
>     subprocess.run(args, check=True)
>     assert contents == file.read_text()
> PY`
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR" python3 - <<'PY'
> import tomlkit as t
> for n in (0,1,2):
>  d=t.parse('a = [\n  "x", # one\n  "y", # two\n]\n')
>  del d['a'][n:]
>  print(n,repr(t.dumps(d)))
> PY
> git diff --stat`
> - Ran ````python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text()
> s = s.replace('from types import ModuleType\n','''from types import ModuleType
>
> try:
>     import tomlkit
> except ImportError:
>     tomlkit = None
> ''')
> s = s.replace('''                replacement = format_value(value, inline=current is not None or isinstance(table, tomlkit.items.InlineTable))''','''                inline = isinstance(table, tomlkit.items.InlineTable) or (
>                     isinstance(value, dict) and key in table
>                 )
>                 replacement = format_value(value, inline=inline)''')
> s = s.replace('''        slot = rf"{re.escape(key)}[ \\t]*=" if not isinstance(value, dict) or key != "original" else rf"\\[{key}\\]"
> ''','''        original_table = key == "original" and isinstance(value, dict)
>         slot = r"\\[original\\]" if original_table else rf"{key}[ \\t]*="
> ''')
> s = s.replace('''        addition[key] = format_value(value, inline=key != "original")''','''        addition[key] = format_value(value, inline=isinstance(value, dict) and not original_table)''')
> s = s.replace('''    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
>         temporary = Path(file.name)
>         try:
>             with file:
>                 file.write(data)
>             if existing is not None:
>                 temporary.chmod(path.stat().st_mode & 0o777)
>             temporary.replace(path)
>         finally:
>             temporary.unlink(missing_ok=True)
> ''','''    file = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
>     temporary = Path(file.name)
>     try:
>         with file:
>             file.write(data)
>         if existing is not None:
>             temporary.chmod(path.stat().st_mode & 0o777)
>         temporary.replace(path)
>     finally:
>         temporary.unlink(missing_ok=True)
> ''')
> s = s.replace('''    global tomlkit
>     try:
>         import tomlkit
>     except ImportError:
> ''','''    if tomlkit is None:
> ''')
> s = s.replace('except (OSError, ValueError, ImportError, SyntaxError) as exc:', 'except (OSError, TypeError, ValueError, ImportError, SyntaxError, tomlkit.exceptions.TOMLKitError) as exc:')
> p.write_text(s)
> p = Path('readme.md')
> s = p.read_text()
> i = s.index('## epub readers')
> s = s[:i] + '''## Migrating book configuration
>
> Run the importer from the Nix shell, or with Python 3.11 or later and `tomlkit` installed.
>
> ```sh
> python3 scripts/import-config.py /path/to/downstream-checkout
> ```
>
> The importer executes the checkout's legacy Python config, so use it with trusted
> files. It updates `config.toml` in place and leaves the legacy files in place. If
> `config.toml` is missing, it starts with the repository template. Use
> `--output imported-config.toml` to review the changes in a separate file.
>
> ''' + s[i:]
> p.write_text(s)
> PY
> git diff --check
> TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR" python3 - <<'PY'
> from pathlib import Path
> import runpy
> import subprocess
> import sys
> import tempfile
> import tomllib
> render = runpy.run_path('scripts/import-config.py')['render_config']
> current = '# intro\r\n\r\ntitle  =  "old"  # title comment\r\nlinks = [\r\n  "old", # first link\r\n  "keep",\r\n]\r\n\r\n[original]\r\n# original comment\r\ntitle = "old"\r\nother = true\r\n'
> updated = render(current, {'title': 'new', 'links': ['new', 'keep'], 'original': {'title': 'Original'}})
> assert updated == current.replace('"old"  # title', '"new"  # title').replace('"old", # first', '"new", # first').replace('title = "old"', 'title = "Original"'), repr(updated)
> assert updated == render(updated, {'title': 'new', 'links': ['new', 'keep'], 'original': {'title': 'Original'}})
> assert tomllib.loads(render('text = """\n# author = ""\n"""\n', {'author': ['A']})) == {'text': '# author = ""\n', 'author': ['A']}
> for value in ['one\ntwo', '\n\nstart\nend\n', 'one\n"""\nlast\\\nnext', 'one\r\ntwo', '\r\nstart', 'one\n\ttwo']:
>     new = render('# description = ""\n', {'description': value})
>     assert 'description = """\n' in new and tomllib.loads(new)['description'] == value, repr(new)
> with tempfile.TemporaryDirectory() as work:
>     work = Path(work)
>     (work / 'config.py').write_text('title = "New"\nauthor = [{"name": "A"}, {"name": "B"}]\n')
>     args = [sys.executable, 'scripts/import-config.py', str(work)]
>     subprocess.run(args, check=True)
>     target = work / 'config.toml'
>     before = target.read_bytes()
>     assert b'author = [\n' in before and b'# Book metadata.' in before
>     subprocess.run([*args, '-o', 'preview.toml'], check=True)
>     assert (work / 'preview.toml').read_bytes() == before
>     subprocess.run(args, check=True)
>     assert target.read_bytes() == before
>     target.write_text('broken = [\n')
>     assert subprocess.run(args, capture_output=True).returncode == 1
>     assert target.read_text() == 'broken = [\n'
> print('Formatting, template fallback, preview, idempotency, and invalid-file checks passed.')
> PY
> python3 -m py_compile scripts/import-config.py````
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages/tomlkit
> sed -n '1950,2025p' "$TOMLKIT_DIR/items.py"; git diff --stat; git status --short --untracked-files=no`
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR:src" python3 - <<'PY'
> from pathlib import Path
> import subprocess
> import sys
> import tempfile
> from epub_fxl_scanner.shared import load_config
> with tempfile.TemporaryDirectory() as work:
>     work = Path(work)
>     (work / 'cv2.py').write_text('IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n')
>     for ref, script in [('f76191d', '100-hocr2epub.py'), ('afc1a08^', 'bin/100-hocr2epub.py')]:
>         (work / '000-config.py').write_bytes(subprocess.check_output(['git', 'show', f'{ref}:000-config.py']))
>         hocr = work / script
>         hocr.parent.mkdir(exist_ok=True)
>         hocr.write_bytes(subprocess.check_output(['git', 'show', f'{ref}:{script}']))
>         subprocess.run([sys.executable, 'scripts/import-config.py', str(work)], check=True)
>         config = load_config(work / 'config.toml')
>         assert config.language == 'de' and config.isbn == '0000000000000'
>         hocr.unlink()
>         (work / 'config.toml').unlink()
> print('Historical imports still load successfully.')
> PY
> git diff --check`
>
> </details>
</details>

`scripts/import-config.py` now updates `config.toml` in place. It keeps existing keys in order, preserves comments and blank lines around edited settings, and writes multiline text with triple quotes. New settings go next to matching commented examples when possible.

If the checkout has no `config.toml`, the importer starts from the repository template. Use `--output imported-config.toml` to preview changes in a separate file. The importer uses `tomlkit`, which is now included in `shell.nix`.

Verified that both historical layouts still import, an invalid destination stays untouched, and running the same import twice produces no further changes.

> ok, another thing that got lost in the migration from config.py to config.toml are arithmetic expressions like
> ```ini
> front_cover_page = num_pages + 1
> back_cover_page = num_pages + 2
>
> unbinded_page_width_front_top_mm = unbinded_page_width_mm + 0
> unbinded_page_width_front_bottom_mm = unbinded_page_width_mm + 0
> unbinded_page_width_back_top_mm = unbinded_page_width_mm + 0
> unbinded_page_width_back_bottom_mm = unbinded_page_width_mm + 0
>
> fill_white_pages_white_lightness_threshold = 99.99 / 100 # 99.99%
> ```
>
> possible solution:
> ```ini
> front_cover_page = {"expr": "{num_pages} + 1"}
> ```
>
> `"{num_pages} + 1"` is a simple arithmetic expression, including curly-brace-placeholders for other config values

<details><summary>2 previous messages</summary>

> I’ll add `{ expr = "…" }` support for arithmetic and update the importer to preserve formulas like `num_pages + 1`.
>
> <details><summary>Explored 2 files, ran 5 commands</summary>
>
> - Ran `sed -n '1,150p' src/epub_fxl_scanner/shared.py; rg -n 'import ast|import operator|def preserve_templates|def format_value|^#? ?(front_cover|back_cover|unbinded_page_width|fill_white)' src/epub_fxl_scanner/shared.py scripts/import-config.py config.toml; git status --short --untracked-files=no`
>
> <details><summary>Explored 2 files</summary>
>
> - Read `./src/epub_fxl_scanner/shared.py`
> - Read `./config.toml`
>
> </details>
>
> - Ran `git show 6aa0758^:config.py | rg -n '^\w+.* = .*([+*/-]|^_)|^spine_cover_page|^book_height_mm' | head -55; sed -n '145,182p' scripts/import-config.py; ls -d /nix/store/*python3.14-tomlkit*/lib/python3.14/site-packages`
>
> - Ran ````python3 - <<'PY'
> from pathlib import Path
> p = Path('src/epub_fxl_scanner/shared.py')
> s = p.read_text().replace('from pathlib import Path\n', 'import ast\nimport operator\nfrom pathlib import Path\n', 1)
> s = s.replace('import ast\nimport operator\nimport re\nfrom types import SimpleNamespace\n\ndef load_bash_config', 'def load_bash_config')
> i = s.index('def _expand_config_references(values):')
> s = s[:i] + '''_ARITHMETIC_OPERATORS = {
>     ast.Add: operator.add,
>     ast.Sub: operator.sub,
>     ast.Mult: operator.mul,
>     ast.Div: operator.truediv,
>     ast.FloorDiv: operator.floordiv,
>     ast.Mod: operator.mod,
> }
>
>
> def evaluate_config_expression(expression, resolve):
>     """Evaluate numeric arithmetic with braced config references."""
>     def evaluate(node):
>         if isinstance(node, ast.Constant) and type(node.value) in (int, float):
>             return node.value
>         if isinstance(node, ast.Set) and len(node.elts) == 1 and isinstance(node.elts[0], ast.Name):
>             name = node.elts[0].id
>             value = resolve(name)
>             if type(value) not in (int, float):
>                 raise ValueError(f"{{{name}}} must refer to a number")
>             return value
>         if isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC_OPERATORS:
>             return _ARITHMETIC_OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
>         if isinstance(node, ast.UnaryOp):
>             if isinstance(node.op, ast.UAdd):
>                 return +evaluate(node.operand)
>             if isinstance(node.op, ast.USub):
>                 return -evaluate(node.operand)
>         raise ValueError(f"Unsupported arithmetic syntax: {ast.unparse(node)}")
>
>     try:
>         return evaluate(ast.parse(expression.strip(), mode="eval").body)
>     except KeyError as exc:
>         raise ValueError(f"Unknown config reference {{{exc.args[0]}}}") from exc
>     except (SyntaxError, ArithmeticError) as exc:
>         raise ValueError(f"Invalid arithmetic expression {expression!r}: {exc}") from exc
>
>
> ''' + s[i:]
> s = s.replace('''        if isinstance(value, dict):
>             return {key: expand(item) for key, item in value.items()}
> ''','''        if isinstance(value, dict):
>             if value.keys() == {"expr"}:
>                 expression = value["expr"]
>                 if not isinstance(expression, str):
>                     raise ValueError(f"Config expression in {pending[-1]} must be a string")
>                 try:
>                     return evaluate_config_expression(expression, resolve)
>                 except ValueError as exc:
>                     raise ValueError(f"Config expression in {pending[-1]}: {exc}") from exc
>             return {key: expand(item) for key, item in value.items()}
> ''')
> s = s.replace('''        pending.append(name)
>         resolved[name] = expand(values[name])
>         pending.pop()
>         return resolved[name]''','''        pending.append(name)
>         try:
>             resolved[name] = expand(values[name])
>             return resolved[name]
>         finally:
>             pending.pop()''')
> p.write_text(s)
> p = Path('scripts/import-config.py')
> s = p.read_text().replace('from datetime import date, datetime, time','from copy import deepcopy\nfrom datetime import date, datetime, time')
> i = s.index('# Options used')
> s = s[:i] + '''sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
> from epub_fxl_scanner.shared import evaluate_config_expression
>
>
> ''' + s[i:]
> s = s.replace('''        table = tomlkit.inline_table() if inline else tomlkit.table()''','''        table = tomlkit.inline_table() if inline or value.keys() == {"expr"} else tomlkit.table()''')
> s = s.replace('''def preserve_templates(source, config):
>     """Recover simple f-strings when they match the evaluated config value."""
> ''','''class ArithmeticReferences(ast.NodeTransformer):
>     def visit_Name(self, node):
>         return ast.Set(elts=[node])
>
>
> def preserve_templates(source, config):
>     """Recover supported formulas and f-strings that match the evaluated values."""
> ''')
> s = s.replace('''    def recover(node, value):
>         if isinstance(node, ast.JoinedStr)''','''    def recover(node, value):
>         if type(value) in (int, float) and isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Name)):
>             expression = ast.unparse(ArithmeticReferences().visit(deepcopy(node)))
>             try:
>                 result = evaluate_config_expression(expression, config.__getitem__)
>             except ValueError:
>                 pass
>             else:
>                 if type(result) is type(value) and result == value:
>                     return {"expr": expression}
>         if isinstance(node, ast.JoinedStr)''')
> # Legacy field conversions need the resolved values for derived metadata.
> s = s.replace('    config = preserve_templates(source, config)\n','')
> i = s.index('    original = {\n')
> s = s[:i] + '    config = preserve_templates(source, config)\n\n' + s[i:]
> p.write_text(s)
> p = Path('config.toml')
> s = p.read_text()
> a = s.index('# Cover pages default')
> b = s.index('spine_width_px', a)
> s = s[:a] + '''# Cover pages follow the content pages. The spine shares the back cover page.
> num_pages = 0
> front_cover_page = { expr = "{num_pages} + 1" }
> back_cover_page = { expr = "{num_pages} + 2" }
> spine_cover_page = { expr = "{back_cover_page}" }
> ''' + s[b:]
> a = s.index('# Override the default softcover')
> b = s.index('\n# Text block height', a)
> s = s[:a] + '''# Override the default softcover allowances if needed.
> book_width_mm = { expr = "{page_width_mm} + 0.5" }
> book_height_mm = { expr = "{page_height_mm}" }
> book_depth_mm = { expr = "{pages_block_depth_mm} + 0.6" }
> # Unbinding removes 5 mm by default. Override individual widths when measured.
> unbinded_page_width_mm = { expr = "{page_width_mm} - 5" }
> unbinded_page_width_front_top_mm = { expr = "{unbinded_page_width_mm} + 0" }
> unbinded_page_width_front_bottom_mm = { expr = "{unbinded_page_width_mm} + 0" }
> unbinded_page_width_back_top_mm = { expr = "{unbinded_page_width_mm} + 0" }
> unbinded_page_width_back_bottom_mm = { expr = "{unbinded_page_width_mm} + 0" }
> ''' + s[b:]
> s = s.replace('0.9998999999999999 # 99.99%', '{ expr = "99.99 / 100" } # 99.99%')
> p.write_text(s)
> p = Path('readme.md')
> s = p.read_text()
> i = s.index('## epub readers')
> s = s[:i] + '''Use an inline table to keep a numeric setting linked to other settings.
>
> ```toml
> front_cover_page = { expr = "{num_pages} + 1" }
> ```
>
> Expressions can reference top-level numeric settings and use parentheses, unary
> signs, and `+`, `-`, `*`, `/`, `//`, and `%`. The importer preserves supported
> Python formulas when they match the evaluated legacy setting.
>
> ''' + s[i:]
> p.write_text(s)
> PY
> git diff --check
> PYTHONPATH=src python3 -c 'from epub_fxl_scanner.shared import load_config; c = load_config(); assert c.front_cover_page == 1 and c.fill_white_pages_white_lightness_threshold == 99.99 / 100'````
>
> - Ran `TOMLKIT_DIR=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages
> PYTHONPATH="$TOMLKIT_DIR:src" python3 - <<'PY'
> from pathlib import Path
> import subprocess
> import sys
> import tempfile
> import tomllib
> from epub_fxl_scanner.shared import _expand_config_references, load_config
>
> assert _expand_config_references({
>     'count': 8, 'page': {'expr': '({count} + 1) * -2 // 3 % 5'},
>     'label': 'Page {page}', 'nested': [{'expr': '{page} / 2'}],
> }) == {'count': 8, 'page': 4, 'label': 'Page 4', 'nested': [2.0]}
> for expression, message in [
>     ('{missing} + 1', 'Unknown config reference'),
>     ('{text}', 'must refer to a number'),
>     ('1 / 0', 'division by zero'),
>     ('abs(1)', 'Unsupported arithmetic syntax'),
>     ('{value} + 1', 'Circular config reference'),
> ]:
>     try:
>         _expand_config_references({'text': '8', 'value': {'expr': expression}})
>     except ValueError as exc:
>         assert message in str(exc), exc
>     else:
>         raise AssertionError(expression)
>
> with tempfile.TemporaryDirectory() as work:
>     work = Path(work)
>     (work / 'cv2.py').write_text('IMWRITE_TIFF_COMPRESSION = 259\nIMWRITE_TIFF_COMPRESSION_ADOBE_DEFLATE = 8\n')
>     legacy = subprocess.check_output(['git', 'show', '6aa0758^:config.py'])
>     (work / 'config.py').write_bytes(legacy)
>     command = [sys.executable, 'scripts/import-config.py', str(work)]
>     subprocess.run(command, check=True)
>     file = work / 'config.toml'
>     before = file.read_bytes()
>     subprocess.run(command, check=True)
>     assert file.read_bytes() == before
>     raw = tomllib.loads(before.decode())
>     assert raw['front_cover_page'] == {'expr': '{num_pages} + 1'}
>     assert raw['fill_white_pages_white_lightness_threshold'] == {'expr': '99.99 / 100'}
>     file.write_text(before.decode().replace('num_pages = 0', 'num_pages = 200').replace('page_width_mm = 0', 'page_width_mm = 150'))
>     config = load_config(file)
>     assert (config.front_cover_page, config.back_cover_page, config.spine_cover_page) == (201, 202, 202)
>     assert config.unbinded_page_width_back_bottom_mm == 145
>     assert config.fill_white_pages_white_lightness_threshold == 99.99 / 100
>     assert len(config.git_repo_mirror_urls) == 7
> print('Arithmetic, error handling, historical migration, and repeat import passed.')
> PY
> git diff --check
> python3 -m py_compile scripts/import-config.py src/epub_fxl_scanner/shared.py
> git status --short --untracked-files=no`
>
> - Ran `python3 - <<'PY'
> from pathlib import Path
> p = Path('scripts/import-config.py')
> s = p.read_text()
> s = s.replace('    def recover(node, value):','    def recover(node, value, available):')
> s = s.replace('''            try:
>                 result = evaluate_config_expression(expression, config.__getitem__)
> ''','''            try:
>                 result = evaluate_config_expression(expression, available.__getitem__)
> ''')
> s = s.replace('recover(item, entry) for item, entry in zip(node.elts, value)', 'recover(item, entry, available) for item, entry in zip(node.elts, value)')
> s = s.replace('recover(None, entry) for entry in value', 'recover(None, entry, available) for entry in value')
> s = s.replace('recover(nodes.get(key), entry) for key, entry in value.items()', 'recover(nodes.get(key), entry, available) for key, entry in value.items()')
> s = s.replace('''    return {
>         name: recover(expressions.get(name), value)
>         for name, value in config.items()
>     }
> ''','''    recovered = {}
>     for name, value in config.items():
>         node = expressions.get(name)
>         # A later assignment may have replaced the value originally used by this formula.
>         available = {
>             key: entry for key, entry in config.items()
>             if key != name and (key not in expressions or node is None
>                                 or expressions[key].lineno < node.lineno)
>         }
>         recovered[name] = recover(node, value, available)
>     return recovered
> ''')
> p.write_text(s)
> PY
> git diff --check
> PYTHONPATH=/nix/store/zbna8ld0al5caf421lrhz1iswqrbs2dh-python3.14-tomlkit-0.15.2/lib/python3.14/site-packages:src python3 - <<'PY'
> import runpy
> import tempfile
> from pathlib import Path
> with tempfile.TemporaryDirectory() as work:
>     legacy = Path(work) / 'config.py'
>     legacy.write_text('num_pages = 10\nfront_cover_page = num_pages + 1\na = 1\nb = a\na = b\n')
>     preserve = runpy.run_path('scripts/import-config.py')['preserve_templates']
>     result = preserve(legacy, runpy.run_path(str(legacy)))
>     assert result['front_cover_page'] == {'expr': '{num_pages} + 1'}
>     assert result['a'] == {'expr': '{b}'} and result['b'] == 1
> PY`
>
> </details>
</details>

Added arithmetic expressions to `config.toml` using the proposed syntax:

```toml
front_cover_page = { expr = "{num_pages} + 1" }
```

The template now uses formulas for cover pages, book dimensions, unbinding widths, and the white-page threshold. `load_config()` evaluates them before returning the `SimpleNamespace`, so callers still receive ordinary numbers.

The importer preserves supported Python formulas and keeps the evaluated value for more complex expressions. Verified that changing `num_pages` and `page_width_mm` after migration updates the dependent settings, and that circular references and invalid expressions raise clear errors.
