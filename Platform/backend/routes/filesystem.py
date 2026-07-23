"""Filesystem browsing endpoint for local path selection."""
import os
from fastapi import APIRouter, Query
from pydantic import BaseModel

router = APIRouter(prefix="/api/filesystem", tags=["filesystem"])


class DirEntry(BaseModel):
    name: str
    path: str
    is_dir: bool


class BrowseResponse(BaseModel):
    path: str
    parent: str | None = None
    entries: list[DirEntry] = []
    error: str | None = None


@router.get("/browse")
async def browse(
    path: str = Query(default=""),
    show_files: bool = Query(default=False),
):
    """List directory contents for path browsing.

    Args:
        path: Directory to list. Defaults to user home.
        show_files: If True, include files in the listing.
    """
    if not path:
        path = os.path.expanduser("~")

    try:
        full = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(full):
            return BrowseResponse(
                path=full, error="Not a directory"
            )

        entries: list[DirEntry] = []
        try:
            names = sorted(os.listdir(full), key=lambda n: n.lower())
        except PermissionError:
            return BrowseResponse(path=full, error="Permission denied")

        for name in names:
            fp = os.path.join(full, name)
            is_dir = os.path.isdir(fp)
            if is_dir or show_files:
                # Skip hidden files (starting with .)
                if name.startswith("."):
                    continue
                entries.append(DirEntry(name=name, path=fp, is_dir=is_dir))

        parent = os.path.dirname(full) if full != "/" else None
        return BrowseResponse(path=full, parent=parent, entries=entries)
    except Exception as e:
        return BrowseResponse(path=path, error=str(e))
