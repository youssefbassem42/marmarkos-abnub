"""Blog-post API tests (Phase 7.2)."""

import string
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from _pytest.monkeypatch import MonkeyPatch
from httpx import AsyncClient
from sqlalchemy import select, update

from app.modules.blog.application.commands import post_commands
from app.modules.blog.infrastructure.persistence.models import BlogPost
from app.modules.comments.infrastructure.persistence.models import Comment
from app.modules.users.domain.enums.role_name import RoleName
from app.shared.infrastructure.services import image_upload as image_upload_module
from tests.utils import DEFAULT_PASSWORD, bearer, create_user_direct

PUBLIC_URL = "/api/v1/blog/posts"


async def _auth_headers(
    client: AsyncClient,
    db_engine,
    *,
    email: str,
    role: RoleName,
) -> dict[str, str]:
    await create_user_direct(engine=db_engine, email=email, role_name=role)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


def _post_payload(
    title: str = "موضوع",
    *,
    tags: list[str] | None = None,
    excerpt: str | None = "مقتطف",
    published_at: datetime | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": title,
        "excerpt": excerpt,
        "body": "نص الموضوع",
        "cover_image": "https://res.cloudinary.com/demo/image/upload/post.jpg",
        "tags": tags or [],
    }
    if published_at is not None:
        payload["published_at"] = published_at.isoformat()
    return payload


async def _create_post(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    title: str = "موضوع",
    tags: list[str] | None = None,
    published_at: datetime | None = None,
) -> dict[str, object]:
    response = await client.post(
        PUBLIC_URL,
        json=_post_payload(title, tags=tags, published_at=published_at),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_admin_creates_a_draft_and_the_public_list_hides_it(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-create@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-create@example.com",
        role=RoleName.MEMBER,
    )

    created = await _create_post(client, admin, title="مسودة جديدة", tags=["الشباب"])
    assert created["status"] == "DRAFT"
    assert created["title"] == "مسودة جديدة"
    assert [tag["name"] for tag in created["tags"]] == ["الشباب"]
    assert created["published_at"] is None

    public = await client.get(PUBLIC_URL, headers=member)
    assert public.status_code == 200
    assert public.json()["items"] == []


async def test_the_list_never_widens_a_members_view_with_a_status_filter(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-filter-view@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-filter-view@example.com",
        role=RoleName.MEMBER,
    )
    draft = await _create_post(client, admin, title="مسودة مخفية")
    published = await _create_post(
        client,
        admin,
        title="منشور ظاهر",
        published_at=datetime.now(UTC) - timedelta(minutes=1),
    )

    member_list = await client.get(
        PUBLIC_URL,
        params={"status": "DRAFT"},
        headers=member,
    )
    assert member_list.status_code == 200
    assert [item["id"] for item in member_list.json()["items"]] == [published["id"]]

    admin_list = await client.get(PUBLIC_URL, headers=admin)
    assert {item["id"] for item in admin_list.json()["items"]} == {
        draft["id"],
        published["id"],
    }

    admin_drafts = await client.get(
        PUBLIC_URL,
        params={"status": "DRAFT"},
        headers=admin,
    )
    assert [item["id"] for item in admin_drafts.json()["items"]] == [draft["id"]]


async def test_a_draft_detail_is_visible_to_its_author_and_an_admin_but_not_a_member(
    client: AsyncClient, db_engine
) -> None:
    author = await _auth_headers(
        client,
        db_engine,
        email="blog-draft-author@example.com",
        role=RoleName.SERVANT,
    )
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-draft-admin@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-draft-member@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(client, author, title="مسودة خاصة")

    by_author = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=author)
    by_admin = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=admin)
    by_member = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=member)

    assert by_author.status_code == 200
    assert by_admin.status_code == 200
    assert by_member.status_code == 404


async def test_servant_can_write_but_member_cannot(client: AsyncClient, db_engine) -> None:
    servant = await _auth_headers(
        client,
        db_engine,
        email="blog-servant@example.com",
        role=RoleName.SERVANT,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-write@example.com",
        role=RoleName.MEMBER,
    )

    created = await client.post(
        PUBLIC_URL,
        json=_post_payload("موضوع الخادم"),
        headers=servant,
    )
    assert created.status_code == 201, created.text

    refused = await client.post(
        PUBLIC_URL,
        json=_post_payload("موضوع العضو"),
        headers=member,
    )
    assert refused.status_code == 403

    member_list = await client.get(PUBLIC_URL, headers=member)
    assert member_list.status_code == 200
    assert member_list.json()["items"] == []


async def test_only_the_author_may_update_the_post(client: AsyncClient, db_engine) -> None:
    """BR-62: the post belongs to the one who wrote it.

    The old rule let an admin or a servant change the post of another
    one; the owner changed it: nobody touches the post of another one,
    not even another admin.
    """
    author = await _auth_headers(
        client,
        db_engine,
        email="blog-author@example.com",
        role=RoleName.SERVANT,
    )
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-update@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-update@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(client, author, title="قبل التعديل")
    post_id = created["id"]

    by_author = await client.patch(
        f"{PUBLIC_URL}/{post_id}",
        json={"title": "تعديل صاحب الموضوع"},
        headers=author,
    )
    assert by_author.status_code == 200, by_author.text
    assert by_author.json()["title"] == "تعديل صاحب الموضوع"

    # Another admin may read the post (the administration sees every
    # post) but may not change it.
    by_admin = await client.patch(
        f"{PUBLIC_URL}/{post_id}",
        json={"excerpt": "تعديل الإدارة"},
        headers=admin,
    )
    assert by_admin.status_code == 403, by_admin.text
    assert by_admin.json()["detail"]["code"] == "forbidden"

    by_member = await client.patch(
        f"{PUBLIC_URL}/{post_id}",
        json={"title": "ممنوع"},
        headers=member,
    )
    assert by_member.status_code == 403


async def test_only_the_author_may_archive_publish_schedule_or_purge_a_post(
    client: AsyncClient, db_engine
) -> None:
    """BR-62: every action of a post belongs to the one who wrote it."""
    author = await _auth_headers(
        client,
        db_engine,
        email="blog-owner-actions@example.com",
        role=RoleName.SERVANT,
    )
    other_admin = await _auth_headers(
        client,
        db_engine,
        email="blog-other-admin-actions@example.com",
        role=RoleName.ADMIN,
    )
    created = await _create_post(client, author, title="موضوع صاحب الموضوع")
    post_id = str(created["id"])

    tomorrow = datetime.now(UTC) + timedelta(days=1)

    refused_edit = await client.patch(
        f"{PUBLIC_URL}/{post_id}",
        json={"title": "تعديل غير مسموح"},
        headers=other_admin,
    )
    assert refused_edit.status_code == 403, refused_edit.text

    refused_publish = await client.post(
        f"{PUBLIC_URL}/{post_id}/publish",
        headers=other_admin,
    )
    assert refused_publish.status_code == 403, refused_publish.text

    refused_schedule = await client.post(
        f"{PUBLIC_URL}/{post_id}/schedule",
        json={"published_at": tomorrow.isoformat()},
        headers=other_admin,
    )
    assert refused_schedule.status_code == 403, refused_schedule.text

    refused_archive = await client.delete(
        f"{PUBLIC_URL}/{post_id}",
        headers=other_admin,
    )
    assert refused_archive.status_code == 403, refused_archive.text

    refused_purge = await client.delete(
        f"{PUBLIC_URL}/{post_id}/permanent",
        headers=other_admin,
    )
    assert refused_purge.status_code == 403, refused_purge.text

    # The post is untouched: it is still a draft of its author.
    still_there = await client.get(f"{PUBLIC_URL}/{post_id}", headers=author)
    assert still_there.status_code == 200, still_there.text
    assert still_there.json()["status"] == "DRAFT"
    assert still_there.json()["title"] == "موضوع صاحب الموضوع"

    # The author may do all of it.
    published = await client.post(
        f"{PUBLIC_URL}/{post_id}/publish",
        headers=author,
    )
    assert published.status_code == 200, published.text
    archived = await client.delete(f"{PUBLIC_URL}/{post_id}", headers=author)
    assert archived.status_code == 204, archived.text


async def test_a_past_date_publishes_the_post_at_once(client: AsyncClient, db_engine) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-past@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-past@example.com",
        role=RoleName.MEMBER,
    )
    moment = datetime.now(UTC) - timedelta(minutes=1)

    created = await _create_post(
        client,
        admin,
        title="منشور الآن",
        published_at=moment,
    )
    assert created["status"] == "PUBLISHED"
    assert created["published_at"] is not None

    public = await client.get(PUBLIC_URL, headers=member)
    assert [item["id"] for item in public.json()["items"]] == [created["id"]]

    detail = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=member)
    assert detail.status_code == 200
    assert detail.json()["body"] == "نص الموضوع"


async def test_a_future_date_is_scheduled_and_hidden_from_the_public(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-future@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-future@example.com",
        role=RoleName.MEMBER,
    )
    tomorrow = datetime.now(UTC) + timedelta(days=1)

    created = await _create_post(
        client,
        admin,
        title="موضوع غد",
        published_at=tomorrow,
    )
    assert created["status"] == "DRAFT"
    assert created["published_at"] is not None

    public = await client.get(PUBLIC_URL, headers=member)
    assert public.json()["items"] == []
    detail = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=member)
    assert detail.status_code == 404

    administration = await client.get(PUBLIC_URL, headers=admin)
    assert [item["id"] for item in administration.json()["items"]] == [created["id"]]
    assert administration.json()["items"][0]["status"] == "DRAFT"

    scheduled = await client.get(
        PUBLIC_URL,
        params={"status": "SCHEDULED"},
        headers=admin,
    )
    assert [item["id"] for item in scheduled.json()["items"]] == [created["id"]]

    unscheduled = await client.get(
        PUBLIC_URL,
        params={"status": "DRAFT"},
        headers=admin,
    )
    assert unscheduled.json()["items"] == []


async def test_explicit_publish_and_schedule_commands_change_the_state(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-actions@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-actions@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(client, admin, title="أوامر الموضوع")
    post_id = created["id"]

    tomorrow = datetime.now(UTC) + timedelta(days=1)
    scheduled = await client.post(
        f"{PUBLIC_URL}/{post_id}/schedule",
        json={"published_at": tomorrow.isoformat()},
        headers=admin,
    )
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["status"] == "DRAFT"
    assert scheduled.json()["published_at"] is not None

    published = await client.post(
        f"{PUBLIC_URL}/{post_id}/publish",
        headers=admin,
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "PUBLISHED"

    public = await client.get(PUBLIC_URL, headers=member)
    assert [item["id"] for item in public.json()["items"]] == [post_id]


async def test_delete_is_soft_and_the_archived_post_stays_in_the_administration(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-delete@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-delete@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(
        client,
        admin,
        title="موضوع محذوف",
        published_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    post_id = created["id"]

    deleted = await client.delete(f"{PUBLIC_URL}/{post_id}", headers=admin)
    assert deleted.status_code == 204

    public = await client.get(PUBLIC_URL, headers=member)
    assert public.json()["items"] == []
    detail = await client.get(f"{PUBLIC_URL}/{post_id}", headers=member)
    assert detail.status_code == 404

    administration = await client.get(PUBLIC_URL, headers=admin)
    assert administration.json()["items"][0]["id"] == post_id
    assert administration.json()["items"][0]["status"] == "ARCHIVED"


async def test_the_hard_delete_removes_the_post_and_everything_that_belongs_to_it(
    client: AsyncClient, db_engine
) -> None:
    """The hard delete leaves nothing behind (BR-100).

    The archive keeps the row; the hard delete removes the post, its
    comments, their likes, the likes of the post and the notifications
    about it.
    """
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-purge@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-purge@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(
        client,
        admin,
        title="موضوع يُحذف نهائيًا",
        published_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    post_id = str(created["id"])

    # A comment and a like of the post, so the cascade has something
    # to remove.
    comment = await client.post(
        f"{PUBLIC_URL}/{post_id}/comments",
        json={"content": "تعليق على الموضوع"},
        headers=member,
    )
    assert comment.status_code == 201, comment.text
    like = await client.post(f"{PUBLIC_URL}/{post_id}/like", headers=member)
    assert like.status_code == 200, like.text

    purged = await client.delete(f"{PUBLIC_URL}/{post_id}/permanent", headers=admin)
    assert purged.status_code == 204, purged.text

    # The post is gone for everybody.
    detail = await client.get(f"{PUBLIC_URL}/{post_id}", headers=admin)
    assert detail.status_code == 404
    administration = await client.get(PUBLIC_URL, headers=admin)
    assert all(item["id"] != post_id for item in administration.json()["items"])

    # The comment of the post is gone as well.
    comments = await client.get(f"{PUBLIC_URL}/{post_id}/comments", headers=admin)
    assert comments.status_code == 404

    async with db_engine.begin() as connection:
        rows = await connection.execute(
            select(Comment).where(Comment.post_id == uuid.UUID(post_id))
        )
        assert rows.scalars().all() == []


async def test_the_hard_delete_removes_the_pictures_of_the_post_from_cloudinary(
    client: AsyncClient, db_engine, monkeypatch: MonkeyPatch
) -> None:
    """BR-100: the pictures of a removed post go with it.

    The files of Cloudinary are removed as well, so the storage does
    not keep the pictures of a post that does not exist any more. A
    picture of another site (a hotlinked one) is not ours and stays
    where it is.
    """
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-purge-pictures@example.com",
        role=RoleName.ADMIN,
    )
    removed: list[str] = []

    async def _fake_delete(public_id: str) -> bool:
        removed.append(public_id)
        return True

    monkeypatch.setattr(post_commands, "delete_public_id", _fake_delete)
    monkeypatch.setattr(image_upload_module.settings, "CLOUDINARY_CLOUD_NAME", "demo")

    cover = "https://res.cloudinary.com/demo/image/upload/v1/blog-covers/cover123.png"
    body_image = "https://res.cloudinary.com/demo/image/upload/v1/blog-images/body456.jpg"
    hotlinked = "https://example.com/another-site/image.png"
    body = f'<p>نص</p><img src="{body_image}"><img src="{hotlinked}">'

    created = await client.post(
        PUBLIC_URL,
        json={
            "title": "موضوع بصوره",
            "excerpt": "مقتطف",
            "body": body,
            "cover_image": cover,
            "tags": [],
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    post_id = str(created.json()["id"])

    purged = await client.delete(f"{PUBLIC_URL}/{post_id}/permanent", headers=admin)
    assert purged.status_code == 204, purged.text

    assert "blog-covers/cover123" in removed
    assert "blog-images/body456" in removed
    # The picture of another site is not ours: it is never touched.
    assert not any("another-site" in public_id for public_id in removed)
    assert len(removed) == 2


async def test_the_hard_delete_keeps_a_picture_that_another_post_still_shows(
    client: AsyncClient, db_engine, monkeypatch: MonkeyPatch
) -> None:
    """A picture that another post shows must not go with this one."""
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-purge-shared@example.com",
        role=RoleName.ADMIN,
    )
    removed: list[str] = []

    async def _fake_delete(public_id: str) -> bool:
        removed.append(public_id)
        return True

    monkeypatch.setattr(post_commands, "delete_public_id", _fake_delete)
    monkeypatch.setattr(image_upload_module.settings, "CLOUDINARY_CLOUD_NAME", "demo")

    cover = "https://res.cloudinary.com/demo/image/upload/v1/blog-covers/shared.png"
    payload = {
        "title": "موضوع بصورة مشتركة",
        "excerpt": "مقتطف",
        "body": "نص",
        "cover_image": cover,
        "tags": [],
    }
    first = await client.post(PUBLIC_URL, json=payload, headers=admin)
    assert first.status_code == 201, first.text
    second = await client.post(
        PUBLIC_URL, json={**payload, "title": "موضوع آخر بالصورة نفسها"}, headers=admin
    )
    assert second.status_code == 201, second.text

    purged = await client.delete(f"{PUBLIC_URL}/{first.json()['id']}/permanent", headers=admin)
    assert purged.status_code == 204, purged.text

    # The picture stays: the second post still shows it.
    assert removed == []
    still_there = await client.get(f"{PUBLIC_URL}/{second.json()['id']}", headers=admin)
    assert still_there.status_code == 200, still_there.text


async def test_the_hard_delete_is_refused_to_a_member_and_to_a_missing_post(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-purge-guard@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-purge-guard@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(client, admin, title="موضوع محمي")
    post_id = created["id"]

    refused = await client.delete(f"{PUBLIC_URL}/{post_id}/permanent", headers=member)
    assert refused.status_code == 403

    missing = await client.delete(f"{PUBLIC_URL}/{uuid.uuid4()}/permanent", headers=admin)
    assert missing.status_code == 404

    # The post is still there.
    detail = await client.get(f"{PUBLIC_URL}/{post_id}", headers=admin)
    assert detail.status_code == 200


async def test_the_public_list_filters_by_tag_and_searches_the_title(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-filter@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-filter@example.com",
        role=RoleName.MEMBER,
    )
    published_at = datetime.now(UTC) - timedelta(minutes=1)
    youth = await _create_post(
        client,
        admin,
        title="نشاط الشباب",
        tags=["الشباب"],
        published_at=published_at,
    )
    await _create_post(
        client,
        admin,
        title="نشاط الخدام",
        tags=["الخدام"],
        published_at=published_at,
    )

    by_tag = await client.get(PUBLIC_URL, params={"tag": "الشباب"}, headers=member)
    assert [item["id"] for item in by_tag.json()["items"]] == [youth["id"]]

    by_title = await client.get(PUBLIC_URL, params={"q": "الشباب"}, headers=member)
    assert [item["id"] for item in by_title.json()["items"]] == [youth["id"]]


async def test_the_summary_carries_the_like_and_comment_counts(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-counts-admin@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-counts-member@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(
        client,
        admin,
        title="موضوع بالتفاعل",
        published_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    post_id = str(created["id"])

    liked = await client.post(f"{PUBLIC_URL}/{post_id}/like", headers=member)
    assert liked.status_code == 200, liked.text

    root = await client.post(
        f"{PUBLIC_URL}/{post_id}/comments",
        json={"content": "<p>تعليق رئيسي</p>"},
        headers=member,
    )
    assert root.status_code == 201, root.text
    reply = await client.post(
        f"{PUBLIC_URL}/{post_id}/comments",
        json={
            "content": "<p>رد على التعليق</p>",
            "parent_comment_id": root.json()["id"],
        },
        headers=member,
    )
    assert reply.status_code == 201, reply.text

    listing = await client.get(PUBLIC_URL, headers=member)
    assert listing.status_code == 200
    summary = listing.json()["items"][0]
    assert summary["likes_count"] == 1
    assert summary["comments_count"] == 2

    detail = await client.get(f"{PUBLIC_URL}/{post_id}", headers=member)
    assert detail.status_code == 200
    assert detail.json()["likes_count"] == 1
    assert detail.json()["comments_count"] == 2

    updated = await client.patch(
        f"{PUBLIC_URL}/{post_id}",
        json={"excerpt": "مقتطف جديد"},
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["likes_count"] == 1
    assert updated.json()["comments_count"] == 2


async def test_the_public_list_is_paginated(client: AsyncClient, db_engine) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-page@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-page@example.com",
        role=RoleName.MEMBER,
    )
    published_at = datetime.now(UTC) - timedelta(minutes=1)
    for number in range(3):
        await _create_post(
            client,
            admin,
            title=f"موضوع {number}",
            published_at=published_at,
        )

    first = await client.get(
        PUBLIC_URL,
        params={"page": 1, "size": 2},
        headers=member,
    )
    assert first.status_code == 200
    assert first.json()["total"] == 3
    assert first.json()["pages"] == 2
    assert first.json()["has_next"] is True
    assert len(first.json()["items"]) == 2

    second = await client.get(
        PUBLIC_URL,
        params={"page": 2, "size": 2},
        headers=member,
    )
    assert len(second.json()["items"]) == 1
    assert second.json()["has_next"] is False


async def test_the_cover_upload_uses_the_five_megabyte_limit(
    client: AsyncClient,
    db_engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-upload@example.com",
        role=RoleName.ADMIN,
    )
    calls: list[dict[str, object]] = []

    async def _fake_upload(
        data: bytes,
        content_type: str,
        folder: str = "avatars",
        max_bytes: int = 2 * 1024 * 1024,
    ) -> str:
        calls.append(
            {
                "size": len(data),
                "content_type": content_type,
                "folder": folder,
                "max_bytes": max_bytes,
            }
        )
        return "https://res.cloudinary.com/demo/image/upload/blog.jpg"

    monkeypatch.setattr(
        "app.modules.blog.presentation.router.upload_image",
        _fake_upload,
    )
    response = await client.post(
        f"{PUBLIC_URL}/cover",
        files={"file": ("cover.jpg", b"x" * 16, "image/jpeg")},
        headers=admin,
    )

    assert response.status_code == 201, response.text
    assert response.json()["url"].endswith("/blog.jpg")
    assert calls == [
        {
            "size": 16,
            "content_type": "image/jpeg",
            "folder": "blog-covers",
            "max_bytes": 5 * 1024 * 1024,
        }
    ]


async def test_the_post_image_upload_uses_the_five_megabyte_limit(
    client: AsyncClient,
    db_engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-image-admin@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-image-member@example.com",
        role=RoleName.MEMBER,
    )
    calls: list[dict[str, object]] = []

    async def _fake_upload(
        data: bytes,
        content_type: str,
        folder: str = "avatars",
        max_bytes: int = 2 * 1024 * 1024,
    ) -> str:
        calls.append(
            {
                "size": len(data),
                "content_type": content_type,
                "folder": folder,
                "max_bytes": max_bytes,
            }
        )
        return "https://res.cloudinary.com/demo/image/upload/body.jpg"

    monkeypatch.setattr(
        "app.modules.blog.presentation.router.upload_image",
        _fake_upload,
    )
    accepted = await client.post(
        f"{PUBLIC_URL}/images",
        files={"file": ("body.jpg", b"x" * 16, "image/jpeg")},
        headers=admin,
    )

    assert accepted.status_code == 201, accepted.text
    assert accepted.json() == {"url": "https://res.cloudinary.com/demo/image/upload/body.jpg"}
    assert calls == [
        {
            "size": 16,
            "content_type": "image/jpeg",
            "folder": "blog-images",
            "max_bytes": 5 * 1024 * 1024,
        }
    ]

    refused = await client.post(
        f"{PUBLIC_URL}/images",
        files={"file": ("body.jpg", b"x" * (5 * 1024 * 1024 + 1), "image/jpeg")},
        headers=admin,
    )
    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["code"] == "validation_error"
    assert len(calls) == 1

    forbidden = await client.post(
        f"{PUBLIC_URL}/images",
        files={"file": ("body.jpg", b"x" * 16, "image/jpeg")},
        headers=member,
    )
    assert forbidden.status_code == 403


async def test_openapi_declares_the_blog_answers(client: AsyncClient) -> None:
    from app.core.openapi import build_openapi_schema
    from app.main import create_app

    schema = build_openapi_schema(create_app())
    public = schema["paths"]["/api/v1/blog/posts"]["get"]
    create = schema["paths"]["/api/v1/blog/posts"]["post"]
    image = schema["paths"]["/api/v1/blog/posts/images"]["post"]

    assert "200" in public["responses"]
    assert "201" in create["responses"]
    assert "201" in image["responses"]
    assert public["responses"]["200"]["content"]["application/json"]["schema"]
    assert create["responses"]["201"]["content"]["application/json"]["schema"]
    assert "/api/v1/admin/blog/posts" not in schema["paths"]
    assert "/api/v1/admin/blog/posts/{post_id}" not in schema["paths"]


async def test_the_old_administration_blog_routes_do_not_exist(client: AsyncClient) -> None:
    """The blog leaves the administration panel; the old URLs are gone."""
    response = await client.get("/api/v1/admin/blog/posts")

    assert response.status_code == 404


async def test_an_anonymous_reader_sees_only_a_published_post(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-anonymous-admin@example.com",
        role=RoleName.ADMIN,
    )
    published = await _create_post(
        client,
        admin,
        title="منشور للجميع",
        published_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    await _create_post(client, admin, title="مسودة لا تُرى")

    listing = await client.get(PUBLIC_URL)
    detail = await client.get(f"{PUBLIC_URL}/{published['id']}")

    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["items"]] == [published["id"]]
    assert detail.status_code == 200
    assert detail.json()["status"] == "PUBLISHED"


async def test_the_short_code_resolves_to_the_post_and_never_changes(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-short-code-admin@example.com",
        role=RoleName.ADMIN,
    )
    created = await _create_post(client, admin, title="موضوع قابل للمشاركة")
    code = str(created["short_code"])

    assert len(code) == 8
    assert code.isalnum()
    assert set(code) <= set(string.ascii_letters + string.digits)

    lookup = await client.get(f"{PUBLIC_URL}/short/{code}")
    assert lookup.status_code == 200, lookup.text
    assert lookup.json()["post_id"] == created["id"]

    async with db_engine.begin() as connection:
        slug = (
            await connection.execute(
                select(BlogPost.slug).where(BlogPost.id == uuid.UUID(str(created["id"])))
            )
        ).scalar_one()
    assert lookup.json()["slug"] == slug

    unknown = await client.get(f"{PUBLIC_URL}/short/unknowncode")
    assert unknown.status_code == 404

    updated = await client.patch(
        f"{PUBLIC_URL}/{created['id']}",
        json={"title": "عنوان جديد"},
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["short_code"] == code

    detail = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=admin)
    assert detail.status_code == 200
    assert detail.json()["short_code"] == code


async def test_the_literal_cover_route_precedes_the_parameterised_post_route(
    client: AsyncClient,
) -> None:
    response = await client.request("OPTIONS", "/api/v1/blog/posts/cover")

    assert response.status_code == 405
    allowed = {method.strip() for method in response.headers["allow"].split(",")}
    assert allowed == {"POST"}


async def test_the_tick_publishes_the_scheduled_post_when_its_date_comes(
    client: AsyncClient, db_engine
) -> None:
    """A scheduled post goes live by itself when the date passes (BR-64).

    The shared scheduler tick publishes it; the public list shows it after
    the tick, and a second tick does not publish it twice.
    """
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-tick@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-tick@example.com",
        role=RoleName.MEMBER,
    )
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    created = await _create_post(client, admin, title="موضوع غد", published_at=tomorrow)
    assert created["status"] == "DRAFT"

    # The date passes: the row keeps its schedule, the tick finds it.
    async with db_engine.begin() as conn:
        await conn.execute(
            update(BlogPost)
            .where(BlogPost.id == uuid.UUID(str(created["id"])))
            .values(published_at=datetime.now(UTC) - timedelta(minutes=2))
        )

    before = await client.get(PUBLIC_URL, headers=member)
    assert before.json()["items"] == []

    from app.core.database import async_session_factory
    from app.modules.blog.application.services.publication_service import publish_due

    result = await publish_due(async_session_factory)
    assert result["published"] == 1

    after = await client.get(PUBLIC_URL, headers=member)
    assert [item["id"] for item in after.json()["items"]] == [created["id"]]

    # The runner is idempotent: a second tick publishes nothing.
    again = await publish_due(async_session_factory)
    assert again["published"] == 0
    assert again["skipped"] == 0


async def test_the_administration_reads_one_post_with_its_fields(
    client: AsyncClient, db_engine
) -> None:
    """The merged detail gives the editor the draft and its state."""
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-one@example.com",
        role=RoleName.ADMIN,
    )
    created = await _create_post(client, admin, title="موضوع واحد")

    response = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=admin)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == created["id"]
    assert body["title"] == "موضوع واحد"
    assert body["body"] == "نص الموضوع"
    assert body["status"] == "DRAFT"


async def test_a_member_does_not_read_the_post_of_the_administration(
    client: AsyncClient, db_engine
) -> None:
    admin = await _auth_headers(
        client,
        db_engine,
        email="blog-admin-two@example.com",
        role=RoleName.ADMIN,
    )
    member = await _auth_headers(
        client,
        db_engine,
        email="blog-member-two@example.com",
        role=RoleName.MEMBER,
    )
    created = await _create_post(client, admin, title="موضوع محمي")

    response = await client.get(f"{PUBLIC_URL}/{created['id']}", headers=member)

    assert response.status_code == 404
