"""
LinkedIn home feed and post search tools.

Reuses ``LinkedInExtractor.extract_page`` / ``search_posts`` for the same
browser navigation, scroll, and innerText extraction path as company posts
and people search.
"""

import logging
from typing import Annotated, Any

from fastmcp import Context, FastMCP
from pydantic import Field

from linkedin_mcp_server.constants import TOOL_TIMEOUT_SECONDS
from linkedin_mcp_server.core.exceptions import AuthenticationError
from linkedin_mcp_server.dependencies import get_ready_extractor, handle_auth_error
from linkedin_mcp_server.error_handler import raise_tool_error
from linkedin_mcp_server.scraping.extractor import _RATE_LIMITED_MSG
from linkedin_mcp_server.scraping.link_metadata import Reference

logger = logging.getLogger(__name__)


def register_feed_tools(mcp: FastMCP) -> None:
    """Register feed and post-search tools."""

    @mcp.tool(
        timeout=TOOL_TIMEOUT_SECONDS,
        title="Get Feed",
        annotations={"readOnlyHint": True, "openWorldHint": True},
        tags={"feed", "scraping"},
        exclude_args=["extractor"],
    )
    async def get_feed(
        ctx: Context,
        max_scrolls: Annotated[int, Field(ge=1, le=50)] | None = None,
        extractor: Any | None = None,
    ) -> dict[str, Any]:
        """
        Load the signed-in member's LinkedIn home feed and return visible posts
        as raw text from the main column (same extraction approach as company posts).

        Args:
            ctx: FastMCP context for progress reporting
            max_scrolls: Max scroll-to-bottom iterations to load more feed items
                (default 10, same budget as activity/post pages in extract_page).

        Returns:
            Dict with url, sections (feed -> raw text), optional references and
            section_errors. Parse the text to identify individual posts.
        """
        try:
            extractor = extractor or await get_ready_extractor(
                ctx, tool_name="get_feed"
            )
            logger.info("Scraping home feed (max_scrolls=%s)", max_scrolls)

            await ctx.report_progress(
                progress=0, total=100, message="Starting home feed scrape"
            )

            url = "https://www.linkedin.com/feed/"
            scrolls = max_scrolls if max_scrolls is not None else 10
            extracted = await extractor.extract_page(
                url, section_name="feed", max_scrolls=scrolls
            )

            sections: dict[str, str] = {}
            references: dict[str, list[Reference]] = {}
            section_errors: dict[str, dict[str, Any]] = {}
            if extracted.text and extracted.text != _RATE_LIMITED_MSG:
                sections["feed"] = extracted.text
                if extracted.references:
                    references["feed"] = extracted.references
            elif extracted.error:
                section_errors["feed"] = extracted.error

            await ctx.report_progress(progress=100, total=100, message="Complete")

            result: dict[str, Any] = {"url": url, "sections": sections}
            if references:
                result["references"] = references
            if section_errors:
                result["section_errors"] = section_errors
            return result

        except AuthenticationError as e:
            try:
                await handle_auth_error(e, ctx)
            except Exception as relogin_exc:
                raise_tool_error(relogin_exc, "get_feed")
        except Exception as e:
            raise_tool_error(e, "get_feed")  # NoReturn

    @mcp.tool(
        timeout=TOOL_TIMEOUT_SECONDS,
        title="Search Posts",
        annotations={"readOnlyHint": True, "openWorldHint": True},
        tags={"search", "posts"},
        exclude_args=["extractor"],
    )
    async def search_posts(
        keywords: str,
        ctx: Context,
        location: str | None = None,
        extractor: Any | None = None,
    ) -> dict[str, Any]:
        """
        Search LinkedIn for posts (content search) by keywords and optional location.

        Uses the same browser session and extraction pipeline as people search.

        Args:
            keywords: Search keywords (topics, hashtags, company names, etc.)
            ctx: FastMCP context for progress reporting
            location: Optional location filter

        Returns:
            Dict with url, sections (search_results -> raw text), optional references.
            Parse the text to extract individual posts and authors.
        """
        try:
            extractor = extractor or await get_ready_extractor(
                ctx, tool_name="search_posts"
            )
            logger.info(
                "Searching posts: keywords='%s', location='%s'",
                keywords,
                location,
            )

            await ctx.report_progress(
                progress=0, total=100, message="Starting post search"
            )

            result = await extractor.search_posts(keywords, location)

            await ctx.report_progress(progress=100, total=100, message="Complete")

            return result

        except AuthenticationError as e:
            try:
                await handle_auth_error(e, ctx)
            except Exception as relogin_exc:
                raise_tool_error(relogin_exc, "search_posts")
        except Exception as e:
            raise_tool_error(e, "search_posts")  # NoReturn
