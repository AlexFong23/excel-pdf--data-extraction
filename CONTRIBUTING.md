# How we work

## Rules

1. **`main` always works.** Nobody works or pushes directly to `main`.
2. **One branch per task**, with a clear name: `pdf/text-reading`, `excel/fix-countries`.
3. **Small commits**, with a message that says what changed and why.
4. **Every change goes in through a Pull Request** and the other person reviews it.
5. **`git pull` before starting** each day.
6. **Do not edit the same file at the same time.** Work is split by folder (for example, one
   person in `src/pdf/` and the other in `src/parts/`).
7. **Never push company data**: `data/`, `output/` and `CO PROVEEDORES/` are in
   `.gitignore`. Before every commit, check with `git status` that they do not appear.

## Flow of a task

```bash
git switch main
git pull
git switch -c pdf/text-reading         # new branch for the task

# ... work ...

git status                             # check what is going to be pushed
git add src/pdf/reading.py
git commit -m "Add text reading with coordinates for digital PDF"
git push -u origin pdf/text-reading
```

Then, on GitHub, open a **Pull Request** and the other person reviews it. Once approved,
it is merged into `main`; both run `git pull` and are up to date.

## Notebooks

- They are saved **without results** (done by `nbstripout`, which is activated once with
  `nbstripout --install`). To see the results, run them.
- A notebook must run completely with *Run All*, with no manual steps.
- Each notebook starts with a text that explains what it does, what it reads and what it produces.

## Code

- Names in `snake_case`, in English; small functions that do one thing, with a short docstring.
- Before pushing, `python -m pyflakes src` must show nothing.
- No absolute paths: they are computed from the project root.

## If there is a conflict

Git marks the lines where two changes do not match. In VS Code they appear with buttons
to accept one, the other or both. If it is not clear which one stays, the two people decide.
