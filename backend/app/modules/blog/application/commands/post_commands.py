"""Blog-post command use cases (Phase 7.2).

A future publication date is a derived schedule: the row stays
``DRAFT`` and the shared scheduler publishes it when the date passes
(BR-63/BR-64).  Deletion archives the row and never removes it (BR-65).
"""

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.core.exceptions import ForbiddenError, InvalidScheduleError, NotFoundError, ValidationError
from app.core.time.clock import now_utc, platform_timezone
from app.modules.blog.application.dto.post_dto import (
    BlogPostCreateRequest,
    BlogPostScheduleRequest,
    BlogPostUpdateRequest,
)
from app.modules.blog.domain.enums.post_status import PostStatus
from app.modules.blog.domain.events.blog_post_published import BlogPostPublished
from app.modules.blog.infrastructure.persistence.models import BlogCategory, BlogPost
from app.modules.points.application.services.blog_post_points_service import (
    award_blog_post_publication_points,
)
from app.shared.contracts.users import RoleName
from app.shared.infrastructure.services.image_upload import (
    cloudinary_public_id,
    delete_public_id,
)

if TYPE_CHECKING:
    from app.modules.users.infrastructure.persistence.models import User
    from app.shared.infrastructure.persistence.unit_of_work import UnitOfWork

logger = logging.getLogger(__name__)

_TAG_SEPARATOR = re.compile(r"[^0-9a-z\u0600-\u06ff]+")

# The folders of Cloudinary that hold the pictures of the blog. Only the
# pictures of these folders belong to the platform: a picture of another
# site (a hotlinked one) is never touched, and the avatar of a member
# never goes with a post.
_POST_IMAGE_FOLDERS = ("blog-covers", "blog-images")


class _ImageCollector(HTMLParser):
    """The addresses of the pictures of a body of text.

    The body of a post is the HTML of the editor; the pictures of it
    are the ``src`` of its ``img`` tags. The parser of the standard
    library reads them without a guess.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "img":
            return
        for name, value in attrs:
            if name.lower() == "src" and value:
                self.urls.append(value)


def _body_image_urls(content: str) -> list[str]:
    collector = _ImageCollector()
    try:
        collector.feed(content)
        collector.close()
    except Exception:  # pragma: no cover - a malformed body is not a reason to fail
        logger.warning("The body of a post could not be read for its pictures")
    return collector.urls


def _post_image_urls(post: BlogPost) -> list[str]:
    """Every address of a picture that the post shows."""
    urls: list[str] = []
    if post.cover_image:
        urls.append(post.cover_image)
    urls.extend(_body_image_urls(post.content))
    # The same picture may be shown twice (the cover and the body).
    return list(dict.fromkeys(urls))


def _post_pictures(post: BlogPost) -> list[tuple[str, str]]:
    """The pictures of the post that belong to us.

    Every picture comes with two things: its address (the platform
    keeps it) and its identity in Cloudinary (the address is the only
    place the platform can read it from). A picture of another site
    (a hotlinked one) and a picture of another folder (the avatar of a
    member) are not ours and are never touched.
    """
    pictures: list[tuple[str, str]] = []
    for url in _post_image_urls(post):
        public_id = cloudinary_public_id(url)
        if public_id is None:
            continue
        folder = public_id.rsplit("/", 1)[0] if "/" in public_id else ""
        if folder not in _POST_IMAGE_FOLDERS:
            continue
        pictures.append((url, public_id))
    return pictures


def assert_writer(actor: User) -> None:
    """D-6/BR-61: only an admin or a servant may write a post."""
    if actor.role.name not in (RoleName.ADMIN, RoleName.SERVANT):
        raise ForbiddenError("Only an admin or a servant may write blog posts")


def assert_can_manage(actor: User, post: BlogPost) -> None:
    """BR-62: only the author of the post may manage it.

    The old rule let an admin or a servant change the post of another
    one. The owner changed it: the post belongs to the one who wrote
    it, and nobody else touches it - not another admin, not another
    servant. The right to **write** a post stays with the servants and
    the admins (BR-61); the right to **change** a post belongs to its
    author alone.
    """
    assert_writer(actor)
    if actor.id != post.author_id:
        raise ForbiddenError("Only the author of this post may manage it")


def _as_utc(value: datetime) -> datetime:
    """Interpret a naive date in the platform timezone and return UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=platform_timezone())
    return value.astimezone(UTC)


def _slug_part(value: str, *, fallback: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().lower()
    slug = _TAG_SEPARATOR.sub("-", normalized).strip("-")
    return slug or fallback


def _post_slug(title: str) -> str:
    """Build a stable, URL-safe and unique slug from an Arabic title."""
    base = _slug_part(title, fallback="post")[:220]
    return f"{base}-{uuid.uuid4().hex[:12]}"


def _tag_name(value: str) -> str:
    name = " ".join(value.split())
    if not name:
        raise ValidationError("Tag names must not be empty")
    if len(name) > 80:
        raise ValidationError("Tag names must be at most 80 characters")
    return name


async def _resolve_tags(uow: UnitOfWork, raw_tags: list[str]) -> list[BlogCategory]:
    """Find or create the categories that carry the post's tags (D-4/BR-66)."""
    categories: list[BlogCategory] = []
    seen: set[str] = set()
    for raw_name in raw_tags:
        name = _tag_name(raw_name)
        if name in seen:
            continue
        seen.add(name)

        result = await uow.session.execute(select(BlogCategory).where(BlogCategory.name == name))
        category = result.scalar_one_or_none()
        if category is None:
            base = _slug_part(name, fallback="tag")[:80]
            slug = f"{base}-{uuid.uuid4().hex[:12]}"
            category = BlogCategory(name=name, slug=slug)
            await uow.blog_categories.add(category)
        categories.append(category)
    return categories


def _record_published(uow: UnitOfWork, post: BlogPost) -> None:
    uow.record(
        BlogPostPublished(
            aggregate_id=post.id,
            author_id=post.author_id,
            title=post.title,
            slug=post.slug,
        )
    )


async def _audit(
    uow: UnitOfWork,
    actor: User,
    action: str,
    post: BlogPost,
    metadata: dict[str, str] | None = None,
) -> None:
    await uow.audit.record(
        action=action,
        entity_type="blog_post",
        entity_id=str(post.id),
        actor_user_id=actor.id,
        metadata=metadata,
    )


async def create_post(uow: UnitOfWork, actor: User, payload: BlogPostCreateRequest) -> BlogPost:
    """Create a draft, an immediately published post, or a scheduled post."""
    assert_writer(actor)
    tags = await _resolve_tags(uow, payload.tags)
    moment = _as_utc(payload.published_at) if payload.published_at is not None else None
    is_published = moment is not None and moment <= now_utc()

    post = BlogPost(
        author_id=actor.id,
        title=payload.title,
        slug=_post_slug(payload.title),
        excerpt=payload.excerpt,
        content=payload.body,
        cover_image=payload.cover_image,
        status=PostStatus.PUBLISHED if is_published else PostStatus.DRAFT,
        published_at=moment,
        categories=tags,
    )
    await uow.blog_posts.add(post)
    if is_published:
        await award_blog_post_publication_points(
            uow,
            user_id=post.author_id,
            blog_post_id=post.id,
            awarded_at=now_utc(),
        )
        _record_published(uow, post)
    await _audit(uow, actor, "blog_post.create", post)
    return post


async def update_post(
    uow: UnitOfWork,
    actor: User,
    post_id: uuid.UUID,
    payload: BlogPostUpdateRequest,
) -> BlogPost:
    """Update a post; changing its date also changes its derived visibility."""
    assert_writer(actor)
    post = await uow.blog_posts.get_by_id(post_id)
    if post is None or post.status is PostStatus.ARCHIVED:
        raise NotFoundError("Post not found")
    assert_can_manage(actor, post)

    fields = payload.model_fields_set
    if "title" in fields:
        if payload.title is None:
            raise ValidationError("The title must not be empty")
        post.title = payload.title
    if "excerpt" in fields:
        post.excerpt = payload.excerpt
    if "body" in fields:
        if payload.body is None:
            raise ValidationError("The body must not be empty")
        post.content = payload.body
    if "cover_image" in fields:
        post.cover_image = payload.cover_image
    if "tags" in fields:
        post.categories = await _resolve_tags(uow, payload.tags or [])

    if "published_at" in fields:
        was_published = post.status is PostStatus.PUBLISHED
        if payload.published_at is None:
            post.published_at = None
            post.status = PostStatus.DRAFT
        else:
            moment = _as_utc(payload.published_at)
            post.published_at = moment
            if moment <= now_utc():
                post.status = PostStatus.PUBLISHED
                if not was_published:
                    await award_blog_post_publication_points(
                        uow,
                        user_id=post.author_id,
                        blog_post_id=post.id,
                        awarded_at=now_utc(),
                    )
                    _record_published(uow, post)
            else:
                post.status = PostStatus.DRAFT

    await _audit(uow, actor, "blog_post.update", post)
    return post


async def delete_post(uow: UnitOfWork, actor: User, post_id: uuid.UUID) -> BlogPost:
    """Soft-delete a post by archiving it (BR-65)."""
    assert_writer(actor)
    post = await uow.blog_posts.get_by_id(post_id)
    if post is None:
        raise NotFoundError("Post not found")
    assert_can_manage(actor, post)
    post.status = PostStatus.ARCHIVED
    await _audit(uow, actor, "blog_post.archive", post)
    return post


async def purge_post(uow: UnitOfWork, actor: User, post_id: uuid.UUID) -> None:
    """Remove a post and everything that belongs to it (BR-100).

    The archive keeps the row and the history of the post; the hard
    delete does not. The comments of the post, their likes, the likes
    of the post and its categories go with it (the schema cascades),
    and the notifications about it are removed as well - a member must
    not find a notification that points at a post that does not exist
    any more. The audit trail keeps the record of the deletion.

    The **pictures** of the post go with it as well: the files are
    removed from Cloudinary, so the storage does not keep the pictures
    of a post that does not exist any more. A picture that another post
    still shows stays (the removal of one post must not empty the
    pictures of another one), and a refusal of the service is written
    in the log - the post is gone either way, because the truth of the
    platform is not the picture of a post that no longer exists.
    """
    assert_writer(actor)
    post = await uow.blog_posts.get_by_id(post_id)
    if post is None:
        raise NotFoundError("Post not found")
    assert_can_manage(actor, post)

    pictures = _post_pictures(post)
    await _audit(
        uow,
        actor,
        "blog_post.purge",
        post,
        metadata={
            "title": post.title,
            "author_id": str(post.author_id),
            "pictures": str(len(pictures)),
        },
    )
    await uow.notifications.delete_about_post(post_id)
    await uow.blog_posts.delete(post)

    removed = 0
    for url, public_id in pictures:
        if await uow.blog_posts.uses_image(url, exclude_post_id=post_id):
            logger.info("The picture %s is still shown by another post: it stays", public_id)
            continue
        if await delete_public_id(public_id):
            removed += 1
    if removed:
        logger.info("The pictures of the removed post are gone from Cloudinary: %s", removed)


async def publish_post(uow: UnitOfWork, actor: User, post_id: uuid.UUID) -> BlogPost:
    """Publish a post immediately; a scheduled post loses its future date."""
    assert_writer(actor)
    post = await uow.blog_posts.get_by_id(post_id)
    if post is None or post.status is PostStatus.ARCHIVED:
        raise NotFoundError("Post not found")
    assert_can_manage(actor, post)

    was_published = post.status is PostStatus.PUBLISHED
    moment = now_utc()
    post.status = PostStatus.PUBLISHED
    if post.published_at is None or post.published_at > moment:
        post.published_at = moment
    if not was_published:
        await award_blog_post_publication_points(
            uow,
            user_id=post.author_id,
            blog_post_id=post.id,
            awarded_at=moment,
        )
        _record_published(uow, post)
    await _audit(uow, actor, "blog_post.publish", post)
    return post


async def schedule_post(
    uow: UnitOfWork,
    actor: User,
    post_id: uuid.UUID,
    payload: BlogPostScheduleRequest,
) -> BlogPost:
    """Schedule a post for a strictly future date (BR-63)."""
    assert_writer(actor)
    post = await uow.blog_posts.get_by_id(post_id)
    if post is None or post.status is PostStatus.ARCHIVED:
        raise NotFoundError("Post not found")
    assert_can_manage(actor, post)

    moment = _as_utc(payload.published_at)
    if moment <= now_utc():
        raise InvalidScheduleError()
    post.published_at = moment
    post.status = PostStatus.DRAFT
    await _audit(
        uow,
        actor,
        "blog_post.schedule",
        post,
        metadata={"published_at": moment.isoformat()},
    )
    return post
