# Git – Commands & Workflow (ML5T)

Repo: https://gitlab.esiea.fr/geoffrey.prevot/ml5t

---

## 0. First-time setup (once per computer)

```bash
git config --global user.name "Firstname LASTNAME"
git config --global user.email "firstname.lastname@et.esiea.fr"
git clone https://gitlab.esiea.fr/geoffrey.prevot/ml5t.git
cd ml5t
```

**Login when Git asks:**
- Username: your GitLab handle (e.g. `geoffrey.prevot`)
- Password: a **Personal Access Token**, not your ESIEA password
  - GitLab → avatar → Edit profile → Access tokens → Add new token
  - Scopes: `read_repository` + `write_repository`
  - Copy it immediately (shown only once). macOS saves it in Keychain after the first use.
- ⚠️ The **Feed Token** is NOT for Git (it's only for RSS/calendar feeds).

**Open the project in Cursor:** `cursor .`

---

## 1. Golden rules

1. **Never work directly on `main`.** Always use your own branch.
2. **Pull before you start working**, push when you stop.
3. **Commit small and often** with clear messages.
4. Check `git status` whenever you're unsure.
5. Never commit datasets, models, `.env`, `.venv/` → use `.gitignore`.

---

## 2. Check what's going on

```bash
git status              # current branch + modified/staged files
git branch              # local branches (* = current one)
git branch -a           # local + remote branches
git log --oneline --graph --all   # compact history of all branches
git diff                # changes not yet staged
git diff --staged       # changes staged, not yet committed
```

---

## 3. Daily workflow (on your branch)

```bash
git switch my-branch        # go to your branch
git pull origin main        # bring the latest main into your branch
# ... work ...
git add .                   # stage everything (or: git add file.py)
git commit -m "clear message of what changed"
git push                    # send to GitLab
```

Commit message examples: `add data preprocessing`, `fix accuracy computation`, `update README`

---

## 4. Branches

```bash
git switch -c my-branch         # create a new branch from the current one + switch to it
git push -u origin my-branch    # first push of a new branch (after that: just `git push`)
git switch main                 # go back to main
git switch my-branch            # go to an existing branch
git fetch                       # download new remote info (branches, commits) without merging
git switch friend-branch        # check out a teammate's branch (after git fetch)
git branch -d my-branch         # delete a local branch (after it's merged)
git push origin --delete my-branch   # delete it on GitLab
```

Naming: `feature/xxx`, `fix/xxx`, or `firstname-xxx`

---

## 5. Merge my branch into `main`

### ✅ Recommended: Merge Request on GitLab
1. `git push` your branch
2. GitLab → **Merge requests** → **New merge request**
3. Source = `my-branch` → Target = `main` → **Create** → teammate checks it → **Merge**
4. Update your local main:
```bash
   git switch main
   git pull
```

### Alternative: locally
```bash
git switch main
git pull
git merge my-branch
git push
```

---

## 6. Bring `main` into my branch (stay up to date)

```bash
git switch my-branch
git pull origin main
git push
```
Do this **often** → smaller conflicts.

---

## 7. Merge conflicts

Git stops and marks files like this:
```
<<<<<<< HEAD
your version
=======
their version
>>>>>>> main
```
1. Open each conflicting file (`git status` lists them)
2. Keep the right version (Cursor: **Accept Current / Incoming / Both**), delete the markers
3. Finish:
```bash
   git add .
   git commit
   git push
```
Cancel the merge instead: `git merge --abort`

---

## 8. Put work aside temporarily (stash)

When you need to switch branch but aren't ready to commit:
```bash
git stash           # hide current changes
git switch other-branch
# ...
git switch my-branch
git stash pop       # get them back
```

---

## 9. Undo things

```bash
git restore file.py            # discard uncommitted changes in a file ⚠️ lost for good
git restore --staged file.py   # unstage a file (keeps the changes)
git commit --amend -m "new msg"   # fix the LAST commit message (only if NOT pushed yet)
git reset --soft HEAD~1        # undo the last commit, keep changes staged (only if NOT pushed)
git revert <commit-id>         # undo a pushed commit safely (creates a new commit)
```
⚠️ Never use `git push --force` on `main`, or on a branch someone else uses.

---

## 10. `.gitignore` (create at the root of the project)

```
# macOS
.DS_Store

# Python
__pycache__/
*.pyc
.venv/
venv/
.ipynb_checkpoints/

# Secrets
.env

# Data & models (too heavy for Git)
data/
datasets/
*.csv
*.pkl
*.pt
*.h5
*.ckpt

# IDE
.idea/
.vscode/
```
If a file was already committed before being ignored:
```bash
git rm --cached file_or_folder -r
git commit -m "stop tracking ignored files"
```

---

## 11. Quick cheat sheet

| I want to…                         | Command                              |
|-----------------------------------|--------------------------------------|
| See where I am                    | `git status`                         |
| Save my work                      | `git add .` → `git commit -m "..."`  |
| Send to GitLab                    | `git push`                           |
| Get latest from GitLab            | `git pull`                           |
| Create a branch                   | `git switch -c name`                 |
| Change branch                     | `git switch name`                    |
| Get main's updates in my branch   | `git pull origin main`               |
| Put my branch into main           | Merge Request on GitLab              |
| See history                       | `git log --oneline --graph --all`    |
| Hide changes temporarily          | `git stash` / `git stash pop`        |