from WebHostLib import app
from flask import Response

from .seo import canonical_origin


@app.route('/robots.txt')
def robots():
    # Keep private URLs crawlable so crawlers can see their noindex metadata.
    # robots.txt is not an access-control mechanism.
    lines = ["User-agent: *", "Allow: /"]
    origin = canonical_origin()
    if origin:
        lines.extend(("", f"Sitemap: {origin}/sitemap.xml"))
    return Response("\n".join(lines) + "\n", mimetype="text/plain")
