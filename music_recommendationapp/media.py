"""Serve uploaded files on your own computer. The web host does this itself."""
import re

from django.conf import settings
from django.http import HttpResponse
from django.utils._os import safe_join
from django.views.static import serve


def serve_media(request, path):
    """Like Django's own view, but it can send part of a file, so you can skip within a song."""
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    response["Accept-Ranges"] = "bytes"
    wanted = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("Range", ""))
    if response.status_code != 200 or not wanted:
        return response
    size = int(response["Content-Length"])
    content_type = response["Content-Type"]
    response.close()
    start = int(wanted[1])
    end = min(int(wanted[2] or size - 1), size - 1)
    if start > end:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    with open(safe_join(settings.MEDIA_ROOT, path), "rb") as file:
        file.seek(start)
        part = file.read(end - start + 1)
    return HttpResponse(part, status=206, content_type=content_type,
                        headers={"Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}"})
