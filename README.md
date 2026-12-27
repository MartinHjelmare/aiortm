# aiortm

<p align="center">
  <a href="https://github.com/MartinHjelmare/aiortm/actions/workflows/ci.yml?query=branch%3Amain">
    <img src="https://img.shields.io/github/actions/workflow/status/MartinHjelmare/aiortm/ci.yml?branch=main&label=CI&logo=github&style=flat-square" alt="CI Status" >
  </a>
  <a href="https://codecov.io/gh/MartinHjelmare/aiortm">
    <img src="https://img.shields.io/codecov/c/github/MartinHjelmare/aiortm.svg?logo=codecov&logoColor=fff&style=flat-square" alt="Test coverage percentage">
  </a>
</p>
<p align="center">
  <a href="https://github.com/astral-sh/uv">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv">
  </a>
  <a href="https://github.com/astral-sh/ruff">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff">
  </a>
  <a href="https://github.com/j178/prek">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/j178/prek/master/docs/assets/badge-v0.json" alt="prek">
  </a>
</p>
<p align="center">
  <a href="https://pypi.org/project/aiortm/">
    <img src="https://img.shields.io/pypi/v/aiortm.svg?logo=python&logoColor=fff&style=flat-square" alt="PyPI Version">
  </a>
  <img src="https://img.shields.io/pypi/pyversions/aiortm.svg?style=flat-square&logo=python&amp;logoColor=fff" alt="Supported Python versions">
  <img src="https://img.shields.io/pypi/l/aiortm.svg?style=flat-square" alt="License">
</p>

---

**Source Code**: <a href="https://github.com/MartinHjelmare/aiortm" target="_blank">https://github.com/MartinHjelmare/aiortm </a>

---

Use the Remember the Milk API with aiohttp.

## Installation

Install this via pip (or your favourite package manager):

`pip install aiortm`

## Usage

You need an API key and a shared secret from the [Remember the Milk API](https://www.rememberthemilk.com/services/api/), and an authentication token for your account. To get the token, use the `aiortm authorize` command from the `cli` extra (see below). The example below gets the lists and adds a task.

<!-- skip: next -->

```python
import asyncio

from aiohttp import ClientSession

from aiortm import AioRTMClient, Auth


async def main() -> None:
    async with ClientSession() as session:
        auth = Auth(
            client_session=session,
            api_key="YOUR_API_KEY",
            shared_secret="YOUR_SHARED_SECRET",
            auth_token="YOUR_AUTH_TOKEN",
        )
        client = AioRTMClient(auth)

        lists = (await client.rtm.lists.get_list()).lists
        for task_list in lists:
            print(task_list.id, task_list.name)

        # Write methods need a timeline.
        timeline = (await client.rtm.timelines.create()).timeline
        result = await client.rtm.tasks.add(timeline=timeline, name="Buy milk")
        print(result.task_list.taskseries[0].name)


asyncio.run(main())
```

### Rate limit

The Remember the Milk API [limits](https://www.rememberthemilk.com/services/api/ratelimit.rtm) each client (IP address and API key) to an average of 1 request per second, with bursts of up to 3 requests per second. aiortm does not limit or retry requests. It raises `RateLimitError` when the API rejects a request with the HTTP status 503 or 429. Catch this exception and wait before you send the request again. The `retry_after` attribute is the number of seconds to wait, or `None` if the API did not give a time. A 503 can also mean that the API is unavailable for another reason. The `status` attribute of `TransportResponseError` and its subclasses, `RateLimitError` included, is the HTTP status of the response.

### Command line

The `aiortm` command line tool needs the `cli` extra: `pip install "aiortm[cli]"`. It has these commands:

- `aiortm authorize --api-key YOUR_API_KEY --secret YOUR_SHARED_SECRET`: get an authentication token. The command opens the RTM authorization page in a web browser and asks you to confirm when you have authorized the app. Then it saves the API key, the shared secret and the token in `credentials.json` in the current directory (change the path with `--credentials-file`). Keep this file private and do not add it to version control.
- `aiortm check-token`: check the authentication token.
- `aiortm api-method METHOD [name=value ...]`: call an API method, for example `aiortm api-method rtm.tasks.getList filter=status:incomplete`.

The commands read the API key, the shared secret and the token from the credentials file, thus you can leave out these options after `authorize`. Run `aiortm --help` for the options.

## Credits

[![Copier](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/copier-org/copier/master/img/badge/badge-grayscale-inverted-border-orange.json)](https://github.com/copier-org/copier)

This package was created with
[Copier](https://copier.readthedocs.io/) and the
[browniebroke/pypackage-template](https://github.com/browniebroke/pypackage-template)
project template.
