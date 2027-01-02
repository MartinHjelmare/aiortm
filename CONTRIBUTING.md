# Contributing

Contributions are welcome, and they are greatly appreciated! Every little helps, and credit will always be given.

You can contribute in many ways:

## Types of Contributions

### Report Bugs

Report bugs to [our issue page][gh-issues]. If you are reporting a bug, please include:

- Your operating system name and version.
- Any details about your local setup that might be helpful in troubleshooting.
- Detailed steps to reproduce the bug.

### Fix Bugs

Look through the GitHub issues for bugs. Anything tagged with "bug" and "help wanted" is open to whoever wants to implement it.

### Implement Features

Look through the GitHub issues for features. Anything tagged with "enhancement" and "help wanted" is open to whoever wants to implement it.

### Write Documentation

aiortm could always use more documentation, whether as part of the official aiortm docs, in docstrings, or even on the web in blog posts, articles, and such.

### Submit Feedback

The best way to send feedback [our issue page][gh-issues] on GitHub. If you are proposing a feature:

- Explain in detail how it would work.
- Keep the scope as narrow as possible, to make it easier to implement.
- Remember that this is a volunteer-driven project, and that contributions are welcome 😊

## Get Started!

Ready to contribute? Here's how to set yourself up for local development.

1. Fork the repo on GitHub.

2. Clone your fork locally:

   ```shell
   $ git clone git@github.com:your_name_here/aiortm.git
   ```

3. Install the project dependencies with [uv](https://docs.astral.sh/uv/):

   ```shell
   $ uv sync --all-extras
   ```

4. Create a branch for local development:

   ```shell
   $ git checkout -b name-of-your-bugfix-or-feature
   ```

   Now you can make your changes locally.

5. When you're done making changes, check that your changes pass our tests:

   ```shell
   $ uv run pytest
   ```

6. Linting is done through [prek](https://prek.j178.dev/). Provided you have the tool installed globally, you can run them all as one-off:

   ```shell
   $ prek run -a
   ```

   Or better, install the hooks once and have them run automatically each time you commit:

   ```shell
   $ prek install -f
   ```

7. Commit your changes and push your branch to GitHub:

   ```shell
   $ git add .
   $ git commit -m "feat(something): your detailed description of your changes"
   $ git push origin name-of-your-bugfix-or-feature
   ```

   Note: the commit message should follow [the conventional commits](https://www.conventionalcommits.org). We run [`commitlint` on CI](https://github.com/marketplace/actions/commit-linter) to validate it, and if you've installed prek hooks at the previous step, the message will be checked at commit time.

8. Submit a pull request through the GitHub website or using the GitHub CLI (if you have it installed):

   ```shell
   $ gh pr create --fill
   ```

## Pull Request Guidelines

We like to have the pull request open as soon as possible, that's a great place to discuss any piece of work, even unfinished. You can use draft pull request if it's still a work in progress. Here are a few guidelines to follow:

1. Include tests for feature or bug fixes.
2. Update the documentation for significant features.
3. Ensure tests are passing on CI.

## Tips

To run a subset of tests:

```shell
$ pytest tests
```

## Recording live API responses

The test fixtures in `tests/fixtures/` must have the shapes that the Remember The Milk API really sends. The API documentation is not always correct. Use `script/record_fixtures.py` to call each API method with your own account and record the responses.

Use a separate RTM test account if you can. The script changes only data that it creates (lists, tasks, a group and a script with the name prefix `aiortm-recording-<timestamp>`) and deletes this data at the end of the run. The new tasks can start your existing push subscriptions and integrations, for example a webhook for new tasks.

1. Get an API key and a shared secret from RTM. Write them to `credentials.json` (`{"api_key": "...", "secret": "..."}`). This file is in `.gitignore`.

2. Run the script:

   ```shell
   $ uv run python script/record_fixtures.py
   ```

   If `credentials.json` has no token, the script starts with the sign-in flow: it opens the RTM authorization page in the browser, waits until you have authorized the app and saves the new token in the file. Later runs use that token. Use `--auth-flow` to record the sign-in flow again (each time RTM gives a new token) or `--skip-auth-flow` to never run it. A full run makes approximately 200 requests, with 5 seconds between the requests, and takes approximately 20 minutes. This is slower than the RTM rate limit (1 request each second), to prevent a block from bot protection. If RTM blocks a request, the run stops. The script then waits a minute before it tries to delete the scratch data, and the report lists the data that it could not delete.

   Some methods are only called when you set an option:

   - `--contact-username NAME`: add an RTM user as a contact and to a group, then remove the contact. This changes the contacts of the other user too, thus use a second account of your own.
   - `--set-default-list`: set the default list to the scratch list, then set it back. The script skips this if the account has no default list.
   - `--push-url URL`: subscribe a public HTTPS URL to push events, then remove the subscription.

   Use `--group` to run only some groups, for example `--group tasks`. If you stop the script with Ctrl+C, it deletes the created data and writes the report before it stops. A second Ctrl+C stops the cleanup: the report then lists the data that is left.

3. Read the output in `recordings/` (also in `.gitignore`):

   - `raw/`: the responses as RTM sent them, with your private data. Do not share or commit these files.
   - `sanitized/`: the same responses with the API key, the token, the user, the ids and the text of your account replaced. These files are the candidates for `tests/fixtures/`. Each file passed a leak check, but read a file before you copy it to `tests/fixtures/`. The script replaces the values of the keys that it knows. A key that the documentation does not show keeps its value.
   - `report.md`: the HTTP status and the `stat` of each call, the result of the aiortm model check, the RTM methods that the run did not call, and the data that the script could not delete. The cleanup section shows the real ids of that data: remove the section before you share the report.

## Making a new release

Releases are automated. The `release` job of the [CI workflow](https://github.com/MartinHjelmare/aiortm/actions/workflows/ci.yml) runs on each push to the `main` branch, and makes a new release if the new commits require one. The next version is based on [the commit logs](https://python-semantic-release.readthedocs.io/en/latest/concepts/commit_parsing.html). This is done by [python-semantic-release](https://python-semantic-release.readthedocs.io/en/latest/index.html) via a GitHub action.

Pull requests don't run the `release` job. To test a change of the release configuration, maintainers can start a dry run manually: run the CI workflow on a branch of this repository, either from the Actions tab ("CI", then "Run workflow") or with the GitHub CLI:

```shell
$ gh workflow run ci.yml --ref name-of-your-branch
```

The dry run doesn't publish anything.

Maintainers can also run the workflow manually on the `main` branch, to release commits that have not been released yet.

[gh-issues]: https://github.com/MartinHjelmare/aiortm/issues
