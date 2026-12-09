"""Rasterized views of uploaded PDF pages. No document is sent to a third party."""
from threading import Lock

from fastapi import HTTPException
import pymupdf


_render_lock = Lock()


def render_page(content: bytes, number: int) -> tuple[bytes, int]:
    try:
        with _render_lock, pymupdf.open(stream=content, filetype='pdf') as pdf:
            if not pdf.page_count or pdf.needs_pass:
                raise ValueError('PDF unavailable')
            if number > pdf.page_count:
                raise HTTPException(404, 'Esa página no existe.')
            page = pdf[number - 1]
            bounds = page.rect
            if bounds.is_empty or bounds.is_infinite:
                raise ValueError('Invalid page dimensions')
            # Keep graphics legible on a phone without allocating a poster-sized bitmap.
            scale = min(2, 1600 / max(bounds.width, bounds.height))
            image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
            return image.tobytes('png'), pdf.page_count
    except (ValueError, RuntimeError, pymupdf.FileDataError) as error:
        raise HTTPException(422, 'No se pudo mostrar esta página. Puedes consultar el texto o descargar el archivo.') from error
