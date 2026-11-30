# -*- coding: utf-8 -*-
# Copyright 2026 Softteknik Bilisim
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""PlutoPrint rendering of QWeb PDF reports.

Odoo converts QWeb PDF reports with the ``wkhtmltopdf`` binary: a separate
process per print, a patched Qt build and a number of rendering quirks. This
module lets a report action opt into `PlutoPrint
<https://plutoprint.readthedocs.io>`_ instead, which converts the HTML
in-process.

The engine deliberately reuses Odoo's own report preparation: ``_render_qweb_html``
produces the HTML, ``_prepare_html`` splits it into body/header/footer and
resolves the paperformat arguments. Only the final HTML -> PDF conversion is
replaced, so the record splitting, the attachments and the paperformat stay
owned by Odoo.

Header and footer are re-injected into the document as CSS paged media running
elements (``position: running()`` + ``@page`` margin boxes), which is what makes
them repeat on every page without any JavaScript.
"""

import io
import logging
import re
from contextlib import contextmanager
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.http import root
from odoo.service import security

_logger = logging.getLogger(__name__)

try:
    import plutoprint
except ImportError:  # pragma: no cover - depends on the server environment
    plutoprint = None

DEFAULT_PAGE_WIDTH_MM = 210.0
DEFAULT_PAGE_HEIGHT_MM = 297.0
FETCH_TIMEOUT = 5
TEXT_MIME_PREFIXES = ("text/",)
TEXT_MIME_TYPES = ("application/xml", "application/json", "image/svg+xml")

#: Applied on top of the ``@page`` rule built from the paperformat.
ENGINE_CSS = """
html, body, body.o_body_pdf {
    height: auto !important;
    overflow: visible !important;
}
/* The body is a Bootstrap container: its max-width depends on the viewport
   width, which is the virtual page here, so it would centre the content and
   leave wide empty gutters. Reports are laid out on the full page width. */
body.o_body_pdf.container,
body.o_body_pdf > .container {
    max-width: none !important;
    width: 100% !important;
}
#pluto_report_header {
    position: running(pluto_header);
    width: 100%;
    display: block !important;
    visibility: visible !important;
}
#pluto_report_footer {
    position: running(pluto_footer);
    width: 100%;
    display: block !important;
    visibility: visible !important;
}
#pluto_report_header .header,
#pluto_report_footer .footer {
    display: block !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
}
/* Odoo pads the header by the default report margin because wkhtmltopdf draws
   it above the page content; the running element is already positioned by the
   @page margin box, so the padding would push it into the content. */
#pluto_report_header .header {
    padding-top: 0 !important;
}
span.page::after {
    content: counter(page);
}
span.topage::after {
    content: counter(pages);
}
thead {
    display: table-header-group !important;
}
tbody tr {
    page-break-inside: avoid;
}
"""


def _to_float(value, default):
    """Return ``value`` as float, ``default`` when it is not a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default or 0.0)


if plutoprint:

    class OdooResourceFetcher(plutoprint.ResourceFetcher):
        """Fetch the resources of a report document through the Odoo server.

        PlutoPrint resolves every resource of the document itself (stylesheets,
        fonts, images). Odoo references them with absolute ``/web/...`` urls,
        which may need the cookies of the user who triggered the print, hence
        the session cookie and the report model as the download entry point.

        Fetched resources are cached for the whole print job: PlutoPrint creates
        one book per record, and fetching the assets again for every record of a
        bulk print would be pointless.
        """

        def __init__(self, report, base_url, cookie, cache):
            super().__init__()
            self._report = report
            self._base_url = base_url.rstrip("/")
            self._cookie = cookie
            self._cache = cache

        def fetch_url(self, url):
            if url.startswith(("data:", "file:")):
                return super().fetch_url(url)
            absolute_url = urljoin(self._base_url + "/", url)
            if absolute_url not in self._cache:
                content, mimetype = self._report._pluto_fetch_resource(
                    absolute_url, self._cookie
                )
                self._cache[absolute_url] = plutoprint.ResourceData(
                    content, mimetype, self._text_encoding(mimetype)
                )
            return self._cache[absolute_url]

        @staticmethod
        def _text_encoding(mimetype):
            if not mimetype:
                return "utf-8"
            if mimetype.startswith(TEXT_MIME_PREFIXES) or mimetype in TEXT_MIME_TYPES:
                return "utf-8"
            return ""


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    pluto_pdf_engine = fields.Selection(
        selection=[
            ("wkhtmltopdf", "wkhtmltopdf"),
            ("pluto", "PlutoPrint"),
        ],
        string="PDF Engine",
        default="wkhtmltopdf",
        required=True,
        help="Engine used to render this report. wkhtmltopdf requires the binary "
        "installed on the server; PlutoPrint runs inside the Odoo worker and only "
        "needs the 'plutoprint' Python package.",
    )

    # ------------------------------------------------------------------
    # Stream preparation
    # ------------------------------------------------------------------
    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None):
        report = self._get_report(report_ref)
        if report.pluto_pdf_engine != "pluto":
            return super()._render_qweb_pdf_prepare_streams(
                report_ref, data, res_ids=res_ids
            )
        if plutoprint is None:
            raise UserError(
                _(
                    "The report %(report)s is configured to use the PlutoPrint engine, "
                    "but the 'plutoprint' Python package is not installed on this server.",
                    report=report.name,
                )
            )
        return self._pluto_prepare_streams(report, data or {}, res_ids=res_ids)

    def _pluto_prepare_streams(self, report, data, res_ids=None):
        """Same contract as the standard implementation, rendered by PlutoPrint.

        Mirrors the behaviour of ``ir.actions.report._render_qweb_pdf_prepare_streams``
        so the caller (``_render_qweb_pdf``) keeps handling the attachments and
        the merge exactly as it does for wkhtmltopdf.
        """
        data = dict(data)
        data.setdefault("report_type", "pdf")
        has_duplicated_ids = bool(res_ids) and len(res_ids) != len(set(res_ids))

        collected_streams = {}
        if res_ids:
            for record in self.env[report.model].browse(res_ids):
                if record.id in collected_streams:
                    continue
                stream = None
                attachment = None
                if (
                    not has_duplicated_ids
                    and report.attachment
                    and not self.env.context.get("report_pdf_no_attachment")
                ):
                    attachment = report.retrieve_attachment(record)
                    if attachment and report.attachment_use:
                        stream = self._pluto_stream_from_attachment(attachment)
                collected_streams[record.id] = {
                    "stream": stream,
                    "attachment": attachment,
                }

        if has_duplicated_ids or not res_ids:
            # Without a single record there is nothing to split: render the
            # whole document and let the caller return it as is.
            collected_streams[False] = {"stream": None, "attachment": None}
            res_ids_to_render = [False]
        else:
            res_ids_to_render = [
                res_id
                for res_id, stream_data in collected_streams.items()
                if not stream_data["stream"]
            ]

        if res_ids_to_render:
            resource_cache = {}
            with self._pluto_asset_cookie() as cookie:
                for res_id in res_ids_to_render:
                    collected_streams[res_id]["stream"] = self._pluto_render(
                        report, res_id, data, cookie, resource_cache
                    )
        return collected_streams

    @staticmethod
    def _pluto_stream_from_attachment(attachment):
        """Reload an existing attachment as a PDF stream, like the core does."""
        stream = io.BytesIO(attachment.raw)
        if attachment.mimetype.startswith("image"):
            image = Image.open(stream)
            pdf_stream = io.BytesIO()
            image.convert("RGB").save(pdf_stream, format="pdf")
            stream.close()
            return pdf_stream
        return stream

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def _pluto_render(self, report, res_id, data, cookie, resource_cache):
        """Render one record (or the whole document when ``res_id`` is False)."""
        report_ctx = report.with_context(debug=False)
        html = self.with_context(debug=False)._render_qweb_html(
            report, [res_id] if res_id else [], data=dict(data)
        )[0]
        prepared = report_ctx._prepare_html(html, report_model=report.model) or {}
        if prepared:
            bodies, _res_ids, header, footer, specific_args = prepared
        else:
            bodies, header, footer, specific_args = [html], None, None, {}
        body = bodies[0] if bodies else html

        paperformat = report_ctx.get_paperformat()
        width, height = self._pluto_page_size(paperformat, specific_args)
        margins = self._pluto_margins(paperformat, specific_args)
        # Odoo's wkhtmltopdf output is scaled by the paperformat dpi and the
        # smart shrinking, see _pluto_zoom(). The document is laid out on a
        # virtual page (size / zoom) and drawn back on the real page, which
        # reproduces the same amount of content per page.
        zoom = self._pluto_zoom(paperformat)
        virtual_size = (width / zoom, height / zoom)
        virtual_margins = tuple(margin / zoom for margin in margins)
        css = self._pluto_page_css(
            virtual_size[0], virtual_size[1], virtual_margins, bool(header), bool(footer)
        )
        document = self._pluto_build_document(body, header, footer, css)

        # PlutoPrint silently ignores keyword arguments on PageMargins, only the
        # positional order (top, right, bottom, left) is honoured.
        page_size = plutoprint.PageSize(
            virtual_size[0] * plutoprint.UNITS_MM,
            virtual_size[1] * plutoprint.UNITS_MM,
        )
        page_margins = plutoprint.PageMargins(
            virtual_margins[0] * plutoprint.UNITS_MM,
            virtual_margins[1] * plutoprint.UNITS_MM,
            virtual_margins[2] * plutoprint.UNITS_MM,
            virtual_margins[3] * plutoprint.UNITS_MM,
        )
        book = plutoprint.Book(
            page_size, page_margins, media=plutoprint.MEDIA_TYPE_PRINT
        )
        base_url = report_ctx._get_report_url()
        book.custom_resource_fetcher = OdooResourceFetcher(
            self, base_url, cookie, resource_cache
        )
        title = self._pluto_document_title(report, res_id)
        if title:
            book.set_metadata(plutoprint.PDF_METADATA_TITLE, title)
        book.load_data(
            document.encode("utf-8"),
            mime_type="text/html",
            text_encoding="utf-8",
            base_url=base_url,
        )
        return self._pluto_write_pdf(book, width, height, zoom, title)

    def _pluto_write_pdf(self, book, width, height, zoom, title=None):
        """Serialise the book to a PDF stream at the real page size."""
        stream = io.BytesIO()
        if abs(zoom - 1.0) < 1e-6:
            book.write_to_pdf_stream(stream)
        else:
            real_size = plutoprint.PageSize(
                width * plutoprint.UNITS_MM, height * plutoprint.UNITS_MM
            )
            scale = plutoprint.UNITS_PX * zoom
            with plutoprint.PDFCanvas.create_for_stream(stream, real_size) as canvas:
                if title:
                    canvas.set_metadata(plutoprint.PDF_METADATA_TITLE, title)
                for index in range(book.get_page_count()):
                    canvas.set_size(real_size)
                    canvas.save_state()
                    canvas.scale(scale, scale)
                    book.render_page(canvas, index)
                    canvas.restore_state()
                    canvas.show_page()
        stream.seek(0)
        return stream

    def _pluto_document_title(self, report, res_id):
        title = report.name or report.report_name or ""
        if res_id:
            record = self.env[report.model].browse(res_id).sudo()
            if record.exists() and record.display_name:
                title = f"{record.display_name} - {title}"
        return title

    # ------------------------------------------------------------------
    # Paperformat -> CSS paged media
    # ------------------------------------------------------------------
    def _pluto_page_size(self, paperformat, specific_args=None):
        """Page width/height in millimetres.

        ``print_page_width``/``print_page_height`` are computed by Odoo and
        already reflect the paperformat orientation (including custom sizes),
        so they are used as is. An orientation explicitly requested by the
        caller (``landscape`` context key or the ``data-report-landscape``
        attribute of the report template) flips them when it differs.
        """
        width = float(paperformat.print_page_width or DEFAULT_PAGE_WIDTH_MM)
        height = float(paperformat.print_page_height or DEFAULT_PAGE_HEIGHT_MM)
        current_landscape = (paperformat.orientation or "").lower() == "landscape"
        requested = self._pluto_landscape_request(specific_args)
        if requested is not None and requested != current_landscape:
            width, height = height, width
        return width, height

    def _pluto_margins(self, paperformat, specific_args):
        """Page margins (top, right, bottom, left) in millimetres."""
        specific_args = specific_args or {}
        top = _to_float(
            specific_args.get("data-report-margin-top"), paperformat.margin_top
        )
        bottom = _to_float(
            specific_args.get("data-report-margin-bottom"), paperformat.margin_bottom
        )
        return (
            top,
            _to_float(paperformat.margin_right, 0.0),
            bottom,
            _to_float(paperformat.margin_left, 0.0),
        )

    def _pluto_landscape_request(self, specific_args):
        """Return the orientation explicitly requested for this print, if any.

        ``None`` means "use the paperformat orientation". The
        ``data-report-*`` attributes are strings, so ``"False"`` must stay
        falsy instead of being evaluated as a truthy string.
        """
        landscape = self.env.context.get("landscape")
        if landscape is not None:
            return bool(landscape)
        specific = (specific_args or {}).get("data-report-landscape")
        if specific is not None:
            return str(specific).strip().lower() in ("true", "1", "yes")
        return None

    def _pluto_zoom(self, paperformat):
        """Scale factor that reproduces Odoo's wkhtmltopdf rendering.

        Odoo runs wkhtmltopdf with ``--dpi <paperformat.dpi>`` and
        ``--zoom 96/dpi``; smart shrinking (enabled unless the paperformat sets
        ``disable_shrinking``) scales the content by a further 0.8. PlutoPrint
        lays out true CSS units, so the same factor is applied by laying the
        document out on a virtual page (size / zoom) and drawing it back on the
        real page: font sizes, paddings and the number of pages then match what
        the same template produces with wkhtmltopdf.
        """
        dpi = _to_float(paperformat.dpi, 96.0) or 96.0
        zoom = 96.0 / dpi
        if not paperformat.disable_shrinking:
            zoom *= 0.8
        return zoom

    def _pluto_page_css(self, width, height, margins, has_header, has_footer):
        top, right, bottom, left = margins
        lines = [
            "@page {",
            f"    size: {width:.2f}mm {height:.2f}mm;",
            f"    margin: {top:.2f}mm {right:.2f}mm {bottom:.2f}mm {left:.2f}mm;",
        ]
        if has_header:
            lines.append("    @top-center { content: element(pluto_header); }")
        if has_footer:
            lines.append("    @bottom-center { content: element(pluto_footer); }")
        lines.append("}")
        return "\n".join(lines) + ENGINE_CSS

    def _pluto_build_document(self, body, header, footer, css):
        """Inject the page CSS and the running header/footer into the document."""
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        # ``_prepare_html`` returns Markup instances; adding plain strings to a
        # Markup escapes them, so work on a plain str and keep the markup raw.
        body = str(body or "")
        # web.minimal_layout sets ``height: 0`` on <html> for wkhtmltopdf, which
        # ignores it. PlutoBook honours it and collapses the whole page, so the
        # attribute is dropped and the engine CSS restores the normal flow.
        body = re.sub(
            r"(<html\b[^>]*?)\s+style=\"[^\"]*\"", r"\1", body, count=1, flags=re.IGNORECASE
        )
        style = f"<style>{css}</style>"
        fragments = []
        for element_id, rendered in (
            ("pluto_report_header", header),
            ("pluto_report_footer", footer),
        ):
            content, body_class = self._pluto_extract_body_content(rendered)
            if not content:
                continue
            # The source <body> carries the Bootstrap ``container`` of the
            # report; a running element lives in the page margin box, out of
            # the body flow, so it needs the same classes to stay aligned with
            # the body content (otherwise the header starts at the page edge
            # while the body is centred inside its container).
            class_attr = f' class="{body_class}"' if body_class else ""
            fragments.append(
                f'<div id="{element_id}"{class_attr}>{content}</div>'
            )
        injection = "".join(fragments)

        head_end = body.find("</head>")
        if head_end == -1:
            return (
                "<!DOCTYPE html><html><head><meta charset=\"utf-8\"/>"
                f"{style}</head><body>{injection}{body}</body></html>"
            )
        body = body[:head_end] + style + body[head_end:]

        body_start = body.find("<body")
        if body_start == -1:
            return f"{body}{style}{injection}"
        body_open_end = body.find(">", body_start)
        if body_open_end == -1:
            return f"{body}{injection}"
        return body[: body_open_end + 1] + injection + body[body_open_end + 1 :]

    @staticmethod
    def _pluto_extract_body_content(html):
        """Return ``(inner_html, body_class)`` of a rendered layout document.

        The class of the source ``<body>`` is returned too: it carries the
        Bootstrap ``container`` of the report bundle, and the body class list
        is what keeps the header/footer on the same horizontal grid as the
        body content once they are moved to the page margin boxes.
        """
        if not html:
            return "", ""
        if isinstance(html, bytes):
            html = html.decode("utf-8")
        body_start = html.find("<body")
        if body_start == -1:
            return str(html).strip(), ""
        body_open_end = html.find(">", body_start)
        if body_open_end == -1:
            return "", ""
        class_match = re.search(r'class="([^"]*)"', html[body_start:body_open_end])
        body_class = class_match.group(1) if class_match else ""
        body_close = html.rfind("</body>")
        content = (
            html[body_open_end + 1 : body_close]
            if body_close != -1
            else html[body_open_end + 1 :]
        )
        return str(content).strip(), body_class

    # ------------------------------------------------------------------
    # Resources
    # ------------------------------------------------------------------
    def _pluto_base_url(self):
        return self._get_report_url()

    def _pluto_fetch_resource(self, url, cookie=None):
        """Download one resource of the report document.

        :return: ``(content, mimetype)``, empty content when the download fails
            so a broken asset logs a warning instead of aborting the print.
        """
        headers = {}
        if cookie and urlparse(url).netloc == urlparse(self._pluto_base_url()).netloc:
            headers["Cookie"] = cookie
        try:
            response = requests.get(url, headers=headers, timeout=FETCH_TIMEOUT)
        except requests.RequestException:
            _logger.warning("PlutoPrint: unable to fetch %s", url, exc_info=True)
            return b"", "application/octet-stream"
        if response.status_code != 200:
            _logger.warning(
                "PlutoPrint: %s returned HTTP %s", url, response.status_code
            )
            return b"", "application/octet-stream"
        mimetype = (
            response.headers.get("Content-Type") or "application/octet-stream"
        ).split(";")[0].strip().lower()
        return response.content, mimetype

    @contextmanager
    def _pluto_asset_cookie(self):
        """Yield a session cookie usable by the resource fetcher, then drop it.

        ``/web/assets`` is public, but attachments and images served by
        ``/web/content`` and ``/web/image`` need the session of a logged user.
        The temporary session is deleted afterwards: leaking one session per
        printed document fills the session store for nothing.
        """
        cookie = None
        temp_session = None
        try:
            temp_session = root.session_store.new()
            temp_session.update(
                {
                    "db": self.env.registry.db_name,
                    "debug": "",
                    "_trace_disable": True,
                }
            )
            if not self.env.user._is_public():
                temp_session.uid = self.env.uid
                temp_session.session_token = security.compute_session_token(
                    temp_session, self.env
                )
            root.session_store.save(temp_session)
            cookie = f"session_id={temp_session.sid}"
        except Exception:
            _logger.warning(
                "PlutoPrint: unable to create a temporary session for report "
                "assets, the print continues without cookies",
                exc_info=True,
            )
            temp_session = None
        try:
            yield cookie
        finally:
            if temp_session is not None:
                try:
                    root.session_store.delete(temp_session)
                except Exception:
                    _logger.debug(
                        "PlutoPrint: unable to delete the temporary session",
                        exc_info=True,
                    )
