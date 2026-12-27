# Sources

Filecore is written in Wolf from its own design. Do not read another file manager's, toolkit's, or trash implementation's source while working on it. The source of Quarry and the `trash` utilities may be read for the behaviour this library must keep. Public standards and platform manuals may be read; they are not code dependencies.

| Public source | Use |
|---|---|
| Unicode 16.0.0 `CaseFolding.txt` | Simple case-fold table, pinned by digest in `tools/casefold.py`; notice in `unicode/LICENSE`. |
| FreeDesktop Trash 1.0 specification | Interoperable per-volume trash layout and metadata. |
| Wolf standard library and language documentation | Types, error rows, and host API boundary. |

The engine may use the declared filesystem surface. It does not read the environment, print, start processes, call C, or use unsafe memory. Any later optional launcher is separate and needs an explicit policy change. Child-module names reserve the `filecore_` prefix so their final names stay distinct from those of consumers. The source check holds these local rules; it is not a proof of provenance or of interpreter support.
