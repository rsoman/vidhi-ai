"""Keeps one comment of a kind on a PR and writes it again instead of posting another."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.markers import read_markers


def keep_comment(
    context: PrContext[GitHub], pr: int, kind: str, text: str, *, start: bool = True
) -> None:
    """Write the PR's comment of this kind. With start off, only a comment that exists already is
    written."""
    project = context.project.id
    body = f"<!-- harness-{kind} v1 project={project} -->\n{text}"
    for comment in context.github.comments(pr):
        if comment.author in context.trusted and read_markers(
            comment.body, kind=kind, project=project
        ):
            if comment.body != body:
                context.github.update_comment(comment.id, body)
            return
    if start:
        context.github.create_comment(pr, body)
