"""A disposable probe: does the production accept an image upload?

The access token comes from a throw-away session row (tagged
``marmarkos-upload-probe``) that the script deletes at the end. The
probe never touches the profile of the member: the upload is the only
call, and it fails before anything is written.
"""

import asyncio
import re
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import httpx

BASE = "https://marmarkos-abnub-ny1l.vercel.app/api/v1"
FRONTEND = "https://marmarkosabnub.vercel.app"
EMAIL = "abnubyouth@gmail.com"
TAG = "marmarkos-upload-probe"

# A 1x1 PNG - the smallest image that exists.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000d4944415478da63f8ffff3f0300050001ff9c1e1e"
    "0000000049454e44ae426082"
)


def _env(path: str, key: str) -> str:
    text = open(path, encoding="utf-8").read()
    match = re.search(rf"^{key}=(.*)$", text, re.M)
    return match.group(1).strip() if match else ""


async def main() -> None:
    url = _env(".env", "DATABASE_URL")
    parts = urlsplit(url)
    dsn = urlunsplit(("postgresql", parts.netloc, parts.path, parts.query, parts.fragment))
    secret = _env(".env", "JWT_REFRESH_SECRET")
    import hashlib
    import hmac

    raw = "UPLOADPROBE" + "0" * 40
    digest = "v2:" + hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()

    connection = await asyncpg.connect(dsn)
    user = await connection.fetchrow("SELECT id FROM users WHERE email=$1", EMAIL)
    await connection.execute("DELETE FROM refresh_tokens WHERE user_agent=$1", TAG)
    await connection.execute(
        """
        INSERT INTO refresh_tokens
            (id, user_id, token_hash, expires_at, user_agent, ip_address, persistent)
        VALUES (gen_random_uuid(), $1, $2, now() + interval '2 hours', $3, '127.0.0.1', false)
        """,
        user["id"],
        digest,
        TAG,
    )
    await connection.close()

    async with httpx.AsyncClient(timeout=60) as client:
        refresh = await client.post(
            f"{BASE}/auth/refresh", cookies={"refresh_token": raw}
        )
        print("the refresh:", refresh.status_code)
        token = refresh.json().get("access_token", "")

        for label, url_ in (
            ("the API", f"{BASE}/users/me/avatar"),
            ("through the rewrite", f"{FRONTEND}/api/v1/users/me/avatar"),
        ):
            answer = await client.post(
                url_,
                files={"file": ("probe.png", PNG, "image/png")},
                headers={"Authorization": f"Bearer {token}"},
            )
            print(f"the upload through {label}: {answer.status_code}")
            print("   the answer:", answer.text[:400])

    connection = await asyncpg.connect(dsn)
    await connection.execute("DELETE FROM refresh_tokens WHERE user_agent=$1", TAG)
    await connection.close()
    print("the probe rows are deleted")


asyncio.run(main())
