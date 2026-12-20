# LocalCite

**A local-first reference manager for Linux — no account, login, cloud service, or browser requirement.**

LocalCite is an independent MIT-licensed project, not an official port of or affiliated with EndNote or Clarivate. It implements interoperable citation workflows with an original native GTK4 interface. No proprietary code, artwork, or authentication components are included.

## Features

- Linux-native GTK4 desktop interface, with Chinese and English labels, menu shortcuts, sortable compact reference table and card view.
- SQLite libraries stored entirely on the local machine; separate libraries via `--library`.
- Import and export RIS, EndNote tagged (ENW), and BibTeX.
- Import provenance (database name, original filename, time), DOI deduplication, title/year fallback and non-destructive metadata enrichment.
- Groups, keyword/author/title/DOI search, inline metadata and reading-note editing.
- Attach/open local PDFs without uploading or moving them.
- Numbered reference-list export in a GB/T 7714 **style subset** and Vancouver-style formatting; copy plain-text bibliography and numbered citations.
- Consistent SQLite backups, with no silent overwrite.
- Fully offline runtime. No registration, activation, telemetry, keys, account or network API.

## Install

Requires Python 3.11+, GTK 4.10+ and PyGObject from your distribution. No Wine or browser engine is required.

| Distro | Dependencies |
|---|---|
| Arch Linux | `sudo pacman -S python python-gobject gtk4` |
| Debian/Ubuntu | `sudo apt install python3 python3-gi gir1.2-gtk-4.0` (GTK 4.10+ required) |
| Fedora | `sudo dnf install python3 python3-gobject gtk4` |

Clone and install the user-local application (no root access or runtime installation downloads):

```sh
git clone https://github.com/LIghtJUNction/localcite.git
cd localcite
./data/install.sh
~/.local/bin/localcite gui
```

The installer adds a desktop entry. From the source tree, run `python3 -m localcite gui`.

## Command line

The CLI works without GTK installed; metadata processing uses Python's standard library.

```sh
localcite import references.ris --source "Web of Science" --group "Mine safety"
localcite import references.enw --source "CNKI" --group "Mine safety"
localcite list --group "Mine safety" --query "gas"
localcite export references.bib --format bib --group "Mine safety"
localcite export bibliography.txt --format gbt --group "Mine safety"
localcite backup localcite-backup.sqlite3
localcite --library research.sqlite3 gui
```

The default library is `$XDG_DATA_HOME/localcite/library.sqlite3` (or `~/.local/share/localcite/library.sqlite3`). PDFs are linked by path; keep PDF files alongside a backup if you move the library. Originals are never modified or deleted when you import. Existing output files are not silently overwritten.

## 中文说明

LocalCite 是从零实现的 Linux 原生文献管理工具。所有数据保存在本机，不需要登录、注册、联网或许可证激活。支持 RIS、ENW、BibTeX、分组、DOI 去重、数据库来源记录、PDF 关联、笔记和编号参考文献输出。通过 `--library` 可以创建独立的课程或论文文献库。

## Interoperability and limits

- Import legitimately exported records from research databases. Accessing a subscription database, downloading its records, or resolving human verification is separate from LocalCite.
- The bibliography formats cover common journal, book, thesis, conference, report, patent and web reference metadata. They are not a fully certified implementation of every GB/T 7714 edition or CSL style.
- The GUI formats and copies plain text, not live Microsoft Word or WPS citation fields. Native LibreOffice integration, disambiguation and full CSL support are planned rather than claimed to be implemented.
- BibTeX handles common nested-brace and quoted records; complex macros and TeX rendering are not implemented.
- References without DOI are conservatively matched by normalized title and year. Correct inaccurate source metadata in the editor.

## Development

```sh
python3 -m unittest discover -s tests -v
xvfb-run -a python3 tests/gui_smoke.py
```

Tests cover parsers, round-trips, source tracking, deduplication, grouping, search, transaction rollback, backup, bibliography rendering, CLI and GTK4 widget operations.

MIT license.
