# Release Process

Releases work like `kluvs-backend`'s. With everything for the release merged into `develop`, run:

```bash
./tools/release-process.sh 1.2.0
```

The script:
1. Updates `main` and `develop`, and runs `make test`
2. Creates `release/1.2.0` and sets the version in `version.py`
3. Merges it into `main`, tags `1.2.0` (no `v`), and merges `main` back into `develop`
4. Pushes `main`, `develop` and the tag together

The tag starts `.github/workflows/release.yml`, which creates the GitHub Release with a changelog made from the commit messages. **It doesn't deploy the bot.**

Don't change `version.py` by hand. `/version`, the `X-Kluvs-Client` header and Sentry all use it.

## Before you release

- Release the backend first if the bot uses a new or changed API operation
- Try the changed commands on the test server

## Version numbers

`MAJOR.MINOR.PATCH`: major for breaking changes, minor for new features, patch for fixes.

## If it fails

The script stops at the first error, and nothing reaches GitHub until the last step. To start over, first check that `git status` is clean, then undo the local changes:

```bash
git merge --abort                       # only if a merge was in progress
git checkout develop
git reset --hard origin/develop
git branch -f main origin/main
git tag -d 1.2.0                        # if the tag was created
git branch -D release/1.2.0             # if the branch was created
```
