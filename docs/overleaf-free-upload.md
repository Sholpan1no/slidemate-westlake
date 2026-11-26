# Uploading to Overleaf without Git support

Overleaf's Git integration is a paid feature. The free plan cannot receive
`git push`, so this repository provides a free upload workflow that keeps the
same source files.

From the repository root, run:

```bash
python tools/export_overleaf.py
```

This creates `build/overleaf-upload.zip` from `.paper-draft/`, excluding its
Git metadata and LaTeX build by-products. In the Overleaf project, open the
[project](https://www.overleaf.com/project/6afee771a5003129efe86ebe), choose
**Upload**, and upload that ZIP. Overleaf will unpack the folders and keep
`main.tex` as the document entry point.

Repeat the command after local changes and upload the new ZIP. This does not
require a paid account or expose repository credentials.
